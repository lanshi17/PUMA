"""多 AI 投票委员会:以模型面板表决替代（或先行于）医师盲评。

评估口径与 docs/blind-review-protocol.md 一致：委员会只看「问题 + 金标参考 + 候选答案」
三元组（图片仅作医师异常通道，投票不需要），每行由 N 个异构 judge 模型独立打分，
按多数规则合成语义一致度与临床可接受率。judge 不知道候选答案来自哪个策略
（blind_key 只在聚合时还原身份），避免策略级标准漂移。

AI 投票不构成临床结论：它是医师盲评的代理信号，输出一律带此声明。

    python -m puma.panel --run <id>[,<id>...] [--judges m1,m2,m3]
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import statistics
from collections import Counter
from pathlib import Path

from .config import get_settings
from .provider import Provider, ProviderError

PANEL_VERSION = "panel-vote-v1"
DEFAULT_JUDGES = ["qwen3.8-max-0902", "qwen3.8-27b", "deepseek-v4-flash-0731"]

PANEL_SYSTEM = """你是严谨的医学影像问答评审。参考答案是金标准。对比候选答案与参考答案，输出两个维度：
semantic：1=语义等价（允许措辞不同）；0.5=方向正确但缺少关键要素或精度明显不足；0=不一致、答非所问、或候选弃答而参考答案其实可答（若参考答案本身表明无法回答，弃答记 1）。
clinical：1=该候选答案若直接用于临床诊读可接受；0=不可接受。数值测量题：与参考值偏差在 ±2% 内视为可接受，超出记 0，并在 reason 给出偏差。
候选答案的来路与策略对你无信息，请勿猜测。只输出 JSON，不要思考过程：
{"semantic":1,"clinical":1,"reason":"不超过60字的依据"}"""


def load_panel_rows(run_id: str, data_dir: Path) -> list[dict]:
    """从盲评 CSV + 对账键还原每行的金标、候选与策略归属。"""
    out_dir = data_dir / "analysis" / "rescoring"
    csv_path = out_dir / f"{run_id}.blind.csv"
    key_path = out_dir / f"{run_id}.blind_key.json"
    if not csv_path.exists() or not key_path.exists():
        return []
    key = {item["sample"]: item for item in json.loads(key_path.read_text(encoding="utf-8"))["de_anonymisation_key"]}
    rows = []
    with csv_path.open(encoding="utf-8-sig") as stream:
        for index, line in enumerate(csv.DictReader(stream)):
            identity = key[index]
            a, b = line["参考答案A/B"], line["模型答案A/B"]
            if identity["model_answer_position"] == "A":
                reference, candidate = b, a
            else:
                reference, candidate = a, b
            rows.append(
                {
                    "sample": index,
                    "record_id": identity["record_id"],
                    "strategy": identity["strategy"],
                    "question": line["问题"],
                    "reference": reference,
                    "candidate": candidate,
                }
            )
    return rows


def load_prediction_rows(run_id: str, data_dir: Path) -> list[dict]:
    """测量行面板：冻结预测里未弃答、金标含 mm/cm 数值的行（工具采纳阈值校准的评估对象）。"""
    import re

    path = data_dir / "experiments" / "predictions" / f"{run_id}.jsonl"
    if not path.exists():
        return []
    rows = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        record = json.loads(line)
        reference = (record.get("reference") or "").lower()
        if record.get("abstained") or not re.search(r"\d+(\.\d+)?\s*(mm|cm)", reference):
            continue
        rows.append(
            {
                "sample": index,
                "record_id": record["record_id"],
                "strategy": record["strategy"],
                "question": "头围超声测量：参考金标准读数与候选答案如下，评估候选。",
                "reference": record["reference"],
                "candidate": record["answer"],
            }
        )
    return rows


def parse_vote(text: str) -> dict:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1].rsplit("```", )[0].strip()
    try:
        body = json.loads(stripped)
    except ValueError:
        return {"semantic": None, "clinical": None, "reason": "输出不可解析"}
    if not isinstance(body, dict):
        return {"semantic": None, "clinical": None, "reason": "输出非对象"}
    semantic = body.get("semantic")
    clinical = body.get("clinical")
    return {
        "semantic": float(semantic) if semantic in (0, 0.5, 1, "0", "0.5", "1") else None,
        "clinical": int(clinical) if clinical in (0, 1, "0", "1") else None,
        "reason": str(body.get("reason", ""))[:200],
    }


def majority(votes: list, tie: float) -> float | None:
    valid = [v for v in votes if v is not None]
    if not valid:
        return None
    counts = Counter(valid)
    top = counts.most_common()
    if len(top) > 1 and top[0][1] == top[1][1]:
        return tie
    return top[0][0]


async def vote_row(providers: list[Provider], row: dict) -> dict:
    prompt = json.dumps(
        {"question": row["question"], "reference": row["reference"], "candidate": row["candidate"]},
        ensure_ascii=False,
    )

    async def cast(provider: Provider) -> dict:
        try:
            text, _ = await provider.complete(PANEL_SYSTEM, prompt, None, max_tokens=200)
        except (ProviderError, Exception):  # noqa: BLE001 -- 单个评委缺席不废整行
            return {"semantic": None, "clinical": None, "reason": "评委调用失败"}
        return parse_vote(text)

    votes = await asyncio.gather(*(cast(p) for p in providers))
    return {
        **row,
        "votes": [{"judge": p.settings.model, **v} for p, v in zip(providers, votes, strict=True)],
        "semantic_final": majority([v["semantic"] for v in votes], tie=0.5),
        "clinical_final": majority([v["clinical"] for v in votes], tie=0),
    }


async def run_panel(run_ids: list[str], judges: list[str], data_dir: Path, scope: str = "blind") -> None:
    settings = get_settings()
    providers = [Provider(settings.model_copy(update={"model": model})) for model in judges]
    out_dir = data_dir / "analysis" / "rescoring"
    for run_id in run_ids:
        rows = load_panel_rows(run_id, data_dir) if scope == "blind" else load_prediction_rows(run_id, data_dir)
        if not rows:
            print(f"[panel] {run_id}: 无 {scope} 行，跳过")
            continue
        results = await asyncio.gather(*(vote_row(providers, row) for row in rows))
        suffix = "panel" if scope == "blind" else "panel-measurement"
        artifact = out_dir / f"{run_id}.{suffix}.jsonl"
        with artifact.open("w", encoding="utf-8") as stream:
            for result in results:
                stream.write(json.dumps(result, ensure_ascii=False) + "\n")
        summary = {"run_id": run_id, "panel": PANEL_VERSION, "judges": judges, "n": len(results), "by_strategy": {}}
        for strategy in sorted({r["strategy"] for r in results}):
            sub = [r for r in results if r["strategy"] == strategy]
            sem = [r["semantic_final"] for r in sub if r["semantic_final"] is not None]
            cli = [r["clinical_final"] for r in sub if r["clinical_final"] is not None]
            summary["by_strategy"][strategy] = {
                "n": len(sub),
                "semantic_mean": round(statistics.mean(sem), 3) if sem else None,
                "clinical_accept_rate": round(statistics.mean(cli), 3) if cli else None,
                "abstained_votes": sum(1 for r in sub for v in r["votes"] if v["reason"] == "评委调用失败"),
            }
        (out_dir / f"{run_id}.{suffix}_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(f"[panel] {run_id}: {len(results)} 行 -> {artifact.name}")
        for strategy, stats in summary["by_strategy"].items():
            print(f"  {strategy:>12} n={stats['n']:>2} 语义={stats['semantic_mean']} 临床可接受={stats['clinical_accept_rate']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="多 AI 投票委员会（AI 代理，不构成临床结论）")
    parser.add_argument("--run", required=True, help="实验 id，逗号分隔（需已有 blind.csv）")
    parser.add_argument("--scope", choices=["blind", "measurement"], default="blind")
    parser.add_argument("--judges", default=",".join(DEFAULT_JUDGES))
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args()
    asyncio.run(run_panel(args.run.split(","), args.judges.split(","), Path(args.data_dir), args.scope))


if __name__ == "__main__":
    main()
