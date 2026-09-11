"""Offline re-scoring of frozen experiment artifacts. Never mutates runs/ or predictions/.

Deterministic pass: re-applies scoring.py v3 (contains_reference / reference_coverage) to the
stored (prediction, reference) pairs and writes sidecar rows plus a summary under
``<data>/analysis/rescoring/``.

--judge pass: for native_vqa rows that the loose-match signals could not clear, asks the
configured provider for a text-only semantic equivalence label (equivalent / related /
different). The judge never sees the image; its output is an artifact detector, not a
clinical verdict.

--blind pass: exports a physician blind-review CSV. Gold and model answers are presented as
A/B in a seeded random order; the de-anonymisation key lives in a separate sidecar file so
the reviewer's sheet stays unbiased.
"""

import argparse
import asyncio
import csv
import hashlib
import json
import random
import re
from pathlib import Path

from .config import get_settings
from .experiments import atomic_json
from .provider import Provider
from .scoring import score_answer

RESCORER_VERSION = "rescoring-loosematch-v3+judge-v1"
EQUIVALENCE_LABELS = {"equivalent", "related", "different"}

JUDGE_SYSTEM = """You compare two text answers to the same medical visual question for semantic equivalence.
You are not shown the image; judge only whether the candidate expresses the same finding/answer as the reference.
Label "equivalent" when they state the same clinical finding (wording, verbosity or language may differ),
"related" when they overlap but the candidate misses or replaces the key finding, "different" otherwise.
Return JSON only: {"label":"equivalent|related|different","reason":"<= 25 words"}."""


def load_questions(data_dir: Path) -> dict[str, str]:
    questions = {}
    stream = (data_dir / "processed/records.jsonl").open(encoding="utf-8")
    with stream:
        for line in stream:
            record = json.loads(line)
            questions[record["id"]] = record.get("question", "")
    return questions


def load_predictions(experiments_root: Path, run_id: str) -> list[dict]:
    path = experiments_root / "predictions" / f"{run_id}.jsonl"
    if not path.is_file():
        raise FileNotFoundError(f"预测记录不存在：{path}")
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def rescore_rows(predictions: list[dict], questions: dict[str, str]) -> list[dict]:
    rows = []
    for prediction in predictions:
        fresh = score_answer(prediction["answer"], prediction["reference"], prediction["abstained"])
        rows.append(
            {
                "record_id": prediction["record_id"],
                "question": questions.get(prediction["record_id"], ""),
                "group_id": prediction["group_id"],
                "strategy": prediction["strategy"],
                "annotation_type": prediction.get("annotation_type", "unknown"),
                "censored": bool(prediction.get("censored")),
                "abstained": prediction["abstained"],
                "reference": prediction["reference"],
                "answer": prediction["answer"],
                "token_f1": prediction.get("token_f1", fresh["token_f1"]),
                "exact_match": prediction.get("exact_match", fresh["exact_match"]),
                "contains_reference": fresh["contains_reference"],
                "reference_coverage": fresh["reference_coverage"],
                "numeric_within_2mm": fresh.get("numeric_within_2mm"),
                "judge_label": None,
                "judge_reason": None,
            }
        )
    return rows


def summarize(rows: list[dict], run: dict) -> dict:
    slices = {}
    for strategy, kind in sorted(
        {(row["strategy"], row["annotation_type"]) for row in rows if not row["censored"]}
    ):
        scored = [
            row
            for row in rows
            if not row["censored"] and row["strategy"] == strategy and row["annotation_type"] == kind
        ]
        low = [row for row in scored if row["token_f1"] < 0.2]
        cleared = [
            row
            for row in low
            if row["contains_reference"] == 1.0 or row["judge_label"] == "equivalent"
        ]
        judged = [row for row in low if row["judge_label"]]
        slices[f"{strategy}/{kind}"] = {
            "n": len(scored),
            "token_f1_mean": sum(row["token_f1"] for row in scored) / len(scored),
            "contains_match": sum(row["contains_reference"] for row in scored) / len(scored),
            "reference_coverage_mean": sum(row["reference_coverage"] for row in scored) / len(scored),
            "low_f1_rows": len(low),
            "low_f1_abstained": sum(bool(row["abstained"]) for row in low),
            "low_f1_judged": len(judged),
            "low_f1_scoring_artifacts": len(cleared),
            "artifact_share_of_low_f1": len(cleared) / len(low) if low else None,
            "low_f1_semantic_misses": sum(row["judge_label"] in {"related", "different"} for row in low),
        }
    return {
        "run_id": run["id"],
        "rescorer": RESCORER_VERSION,
        "protocol": run.get("protocol"),
        "split": run.get("split"),
        "model": run.get("model"),
        "slices": slices,
    }


def parse_judge(text: str) -> dict:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        body = json.loads(stripped)
    except ValueError:
        return {"label": None, "reason": "判分输出不可解析"}
    if not isinstance(body, dict) or body.get("label") not in EQUIVALENCE_LABELS:
        return {"label": None, "reason": "判分标签无效"}
    return {"label": body["label"], "reason": str(body.get("reason", ""))[:200]}


async def judge_rows(provider: Provider, rows: list[dict], only_native_low: bool = True) -> int:
    calls = 0
    for row in rows:
        if row["censored"] or row["abstained"] or not row["answer"]:
            continue
        if only_native_low and (
            row["annotation_type"] != "native_vqa" or row["token_f1"] >= 0.2 or row["contains_reference"]
        ):
            continue
        prompt = json.dumps(
            {"question": row["question"], "reference": row["reference"], "candidate": row["answer"]},
            ensure_ascii=False,
        )
        try:
            text, usage = await provider.complete(JUDGE_SYSTEM, prompt, None, max_tokens=160)
            calls += usage["calls"]
        except Exception:  # noqa: BLE001 -- a judge outage must not lose the deterministic sidecar
            row["judge_label"] = None
            row["judge_reason"] = "判分调用失败"
            continue
        verdict = parse_judge(text)
        row["judge_label"] = verdict["label"]
        row["judge_reason"] = verdict["reason"]
    return calls


def write_blind_review(rows: list[dict], path: Path, key_path: Path):
    candidates = [
        row
        for row in rows
        if not row["censored"] and not row["abstained"] and row["annotation_type"] == "native_vqa"
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["样本", "问题", "参考答案A/B", "模型答案A/B", "同义(1)/部分(0.5)/不同(0)", "临床可接受(1/0)", "备注"]
        )
        keys = []
        for index, row in enumerate(candidates):
            seed = int(hashlib.sha256((row["record_id"] + row["strategy"]).encode()).hexdigest()[:8], 16)
            model_is_a = random.Random(seed).random() < 0.5
            keys.append(
                {
                    "sample": index,
                    "record_id": row["record_id"],
                    "strategy": row["strategy"],
                    "model_answer_position": "A" if model_is_a else "B",
                }
            )
            writer.writerow(
                [
                    index,
                    row["question"][:500],
                    row["reference"] if not model_is_a else row["answer"],
                    row["answer"] if not model_is_a else row["reference"],
                    "",
                    "",
                    "",
                ]
            )
    atomic_json(key_path, {"de_anonymisation_key": keys})
    return len(candidates)


def run_list(manager_root: Path, requested: str | None) -> list[str]:
    valid = re.compile(r"[a-f0-9]{32}")
    if requested:
        ids = [item for item in re.split(r"[,\s]+", requested) if item]
        for run_id in ids:
            if not valid.fullmatch(run_id):
                raise ValueError("实验标识无效")
        return ids
    directory = manager_root / "runs"
    return sorted(path.stem for path in directory.glob("*.json")) if directory.exists() else []

async def amain(argv=None):
    parser = argparse.ArgumentParser(prog="puma.rescore", description="离线重评分冻结实验（不改动原产物）")
    parser.add_argument("--run", help="实验 id，逗号分隔；默认全部")
    parser.add_argument("--judge", action="store_true", help="对词面信号无法澄清的 native_vqa 低分行调用模型语义判分")
    parser.add_argument("--blind", action="store_true", help="导出医师盲评 CSV 与独立对账键")
    parser.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    data_dir = args.data_dir or settings.data_dir
    manager_root = data_dir / "experiments"
    out_dir = data_dir / "analysis" / "rescoring"
    out_dir.mkdir(parents=True, exist_ok=True)
    questions = load_questions(data_dir)
    provider = None
    if args.judge:
        provider = Provider(settings)
        provider.require_configuration()
    reports = {}
    for run_id in run_list(manager_root, args.run):
        run = json.loads((manager_root / "runs" / f"{run_id}.json").read_text(encoding="utf-8"))
        rows = rescore_rows(load_predictions(manager_root, run_id), questions)
        judge_model = None
        if provider is not None:
            judge_model = settings.model
            await judge_rows(provider, rows)
        for row in rows:
            if row["judge_label"]:
                row["judge_model"] = judge_model
        with (out_dir / f"{run_id}.jsonl").open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        summary = summarize(rows, run)
        atomic_json(out_dir / f"{run_id}.summary.json", summary)
        if args.blind:
            count = write_blind_review(rows, out_dir / f"{run_id}.blind.csv", out_dir / f"{run_id}.blind_key.json")
            summary["blind_review_rows"] = count
        reports[run_id] = summary
        print(f"[rescore] {run_id}: {len(rows)} 行 -> {out_dir / (run_id + '.summary.json')}")
    return reports


def main(argv=None):
    return asyncio.run(amain(argv))


if __name__ == "__main__":
    main()
