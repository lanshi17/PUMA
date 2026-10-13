"""Rebuild the AI adjudication panel for a frozen PUMA run.

Fixes the two defects found in the original panel (see analysis/FINDINGS.md):
  * judge token budget was 200, which reasoning judges spend entirely on hidden
    reasoning -> empty/truncated content -> the vote is recorded as "judge failed"
    (43-50% of rows in the delivered run). Here the budget is 2000 plus a retry and
    a JSON-parse validation.
  * the surviving judges were two members of one model family that agreed on every
    row (Cohen's kappa = 1.000). This script reports Fleiss' kappa and Krippendorff's
    alpha so the panel's effective independence is visible instead of assumed.

The prompt, the majority rule and the conservative tie-break are copied verbatim from
pipeline/puma/panel.py so results stay comparable with the original panel.

Run:
  python3 analysis/panel/rebuild_panel.py --run-id 983641605e394c9f90adc2643c04e4db \
      --scope measurement --judges gpt-5.6-luna,gpt-5.6-terra,gpt-6-astra --tag regpt
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"

PANEL_SYSTEM = """你是严谨的医学影像问答评审。参考答案是金标准。对比候选答案与参考答案，输出两个维度：
semantic：1=语义等价（允许措辞不同）；0.5=方向正确但缺少关键要素或精度明显不足；0=不一致、答非所问、或候选弃答而参考答案其实可答（若参考答案本身表明无法回答，弃答记 1）。
clinical：1=该候选答案若直接用于临床诊读可接受；0=不可接受。数值测量题：与参考值偏差在 ±2% 内视为可接受，超出记 0，并在 reason 给出偏差。
候选答案的来路与策略对你无信息，请勿猜测。只输出 JSON，不要思考过程：
{"semantic":1,"clinical":1,"reason":"不超过60字的依据"}"""

MEASUREMENT_QUESTION = "头围超声测量：参考金标准读数与候选答案如下，评估候选。"


def read_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z_]+)=(.*)$", line.strip())
        if match:
            env[match.group(1)] = match.group(2)
    return env


def load_rows(run_id: str, scope: str) -> list[dict]:
    if scope == "measurement":
        path = DATA / "experiments" / "predictions" / f"{run_id}.jsonl"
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
                    "question": MEASUREMENT_QUESTION,
                    "reference": record["reference"],
                    "candidate": record["answer"],
                }
            )
        return rows

    import csv

    out_dir = DATA / "analysis" / "rescoring"
    key = {
        item["sample"]: item
        for item in json.loads((out_dir / f"{run_id}.blind_key.json").read_text(encoding="utf-8"))[
            "de_anonymisation_key"
        ]
    }
    rows = []
    with (out_dir / f"{run_id}.blind.csv").open(encoding="utf-8-sig") as stream:
        for index, line in enumerate(csv.DictReader(stream)):
            identity = key[index]
            a, b = line["参考答案A/B"], line["模型答案A/B"]
            reference, candidate = (b, a) if identity["model_answer_position"] == "A" else (a, b)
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


def parse_vote(text: str) -> dict:
    stripped = (text or "").strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    start, end = stripped.find("{"), stripped.rfind("}")
    if start == -1 or end == -1:
        return {"semantic": None, "clinical": None, "reason": "输出不可解析"}
    try:
        body = json.loads(stripped[start : end + 1])
    except ValueError:
        return {"semantic": None, "clinical": None, "reason": "输出不可解析"}
    semantic, clinical = body.get("semantic"), body.get("clinical")
    return {
        "semantic": float(semantic) if semantic in (0, 0.5, 1, "0", "0.5", "1") else None,
        "clinical": int(clinical) if clinical in (0, 1, "0", "1") else None,
        "reason": str(body.get("reason", ""))[:200],
    }


def call_judge(base: str, key: str, model: str, prompt: str, max_tokens: int, attempts: int = 2) -> dict:
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": PANEL_SYSTEM}, {"role": "user", "content": prompt}],
    }
    last = "评委调用失败"
    for attempt in range(attempts):
        request = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                body = json.load(response)
            vote = parse_vote(body["choices"][0]["message"].get("content") or "")
            if vote["clinical"] is not None or vote["semantic"] is not None:
                vote["attempts"] = attempt + 1
                return vote
            last = vote["reason"]
        except Exception as exc:  # noqa: BLE001
            last = f"调用异常 {type(exc).__name__}"
    return {"semantic": None, "clinical": None, "reason": last, "attempts": attempts}


def majority(values: list, tie):
    valid = [v for v in values if v is not None]
    if not valid:
        return None
    top = Counter(valid).most_common()
    if len(top) > 1 and top[0][1] == top[1][1]:
        return tie
    return top[0][0]


def fleiss_kappa(matrix: list[list[int]], categories: list) -> float | None:
    """matrix[i][j] = number of raters assigning subject i to category j."""
    n = len(matrix)
    if n == 0:
        return None
    counts = [sum(row) for row in matrix]
    usable = [i for i, c in enumerate(counts) if c >= 2]
    if len(usable) < 2:
        return None
    matrix = [matrix[i] for i in usable]
    n = len(matrix)
    n_raters = {sum(row) for row in matrix}
    if len(n_raters) != 1:
        return None
    k = n_raters.pop()
    p_j = [sum(row[j] for row in matrix) / (n * k) for j in range(len(categories))]
    p_i = [(sum(v * v for v in row) - k) / (k * (k - 1)) for row in matrix]
    p_bar = sum(p_i) / n
    p_e = sum(p * p for p in p_j)
    return None if abs(1 - p_e) < 1e-12 else round((p_bar - p_e) / (1 - p_e), 4)


def krippendorff_alpha(units: list[list], level: str = "nominal") -> float | None:
    """units: list of per-unit rating lists (None entries dropped)."""
    pairs = []
    for ratings in units:
        present = [r for r in ratings if r is not None]
        if len(present) < 2:
            continue
        pairs.append(present)
    if len(pairs) < 2:
        return None
    total = sum(len(p) for p in pairs)
    n = total

    def delta(a, b):
        if level == "ordinal":
            return (float(a) - float(b)) ** 2
        return 0.0 if a == b else 1.0

    do = 0.0
    for present in pairs:
        for a, b in combinations(present, 2):
            do += delta(a, b)
    do /= sum(len(p) * (len(p) - 1) / 2 for p in pairs)
    flattened = [v for p in pairs for v in p]
    de = 0.0
    counts = Counter(flattened)
    for a, b in combinations(flattened, 2):
        de += delta(a, b)
    de /= n * (n - 1) / 2
    if de == 0:
        return 1.0
    return round(1 - do / de, 4)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="983641605e394c9f90adc2643c04e4db")
    parser.add_argument("--scope", choices=["measurement", "blind"], default="measurement")
    parser.add_argument("--judges", default=None, help="comma list; falls back to PUMA_JUDGE_MODELS, then the gpt family")
    parser.add_argument("--max-tokens", type=int, default=2000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()

    env = read_env()
    judges = (
        [j for j in args.judges.split(",") if j]
        if args.judges
        else [j for j in env.get("PUMA_JUDGE_MODELS", "").split(",") if j]
        or ["gpt-5.6-luna", "gpt-5.6-terra", "gpt-6-astra"]
    )
    base = env.get("PUMA_JUDGE_BASE_URL") or env["PUMA_API_BASE_URL"]
    key = env.get("PUMA_JUDGE_API_KEY") or env["PUMA_API_KEY"]

    rows = load_rows(args.run_id, args.scope)
    print(f"{len(rows)} rows x {len(judges)} judges = {len(rows) * len(judges)} calls ({judges})", flush=True)

    jobs = [(index, judge, row) for index, row in enumerate(rows) for judge in judges]
    results: dict[int, dict] = {}

    def work(job):
        index, judge, row = job
        prompt = json.dumps(
            {"question": row["question"], "reference": row["reference"], "candidate": row["candidate"]},
            ensure_ascii=False,
        )
        return index, judge, call_judge(base, key, judge, prompt, args.max_tokens)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for done, (index, judge, vote) in enumerate(pool.map(work, jobs), 1):
            results.setdefault(index, {})[judge] = vote
            if done % 25 == 0:
                print(f"  {done}/{len(jobs)}", flush=True)

    out_rows = []
    for index, row in enumerate(rows):
        votes = results.get(index, {})
        ordered = [{"judge": j, **votes.get(j, {"semantic": None, "clinical": None, "reason": "缺失"})} for j in judges]
        out_rows.append(
            {
                **row,
                "votes": ordered,
                "semantic_final": majority([v["semantic"] for v in ordered], tie=0.5),
                "clinical_final": majority([v["clinical"] for v in ordered], tie=0),
            }
        )

    out_dir = HERE / args.tag
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{args.run_id}.{args.scope}.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in out_rows) + "\n", encoding="utf-8"
    )

    failed = Counter()
    valid_per_row = Counter()
    for row in out_rows:
        n = 0
        for vote in row["votes"]:
            if vote["clinical"] is None and vote["semantic"] is None:
                failed[vote["judge"]] += 1
            else:
                n += 1
        valid_per_row[n] += 1

    clinical_units = [[v["clinical"] for v in r["votes"]] for r in out_rows]
    semantic_units = [[v["semantic"] for v in r["votes"]] for r in out_rows]
    categories_c = [0, 1]
    matrix_c = [
        [sum(1 for v in unit if v == c) for c in categories_c] for unit in clinical_units
    ]
    categories_s = [0, 0.5, 1]
    matrix_s = [[sum(1 for v in unit if v == c) for c in categories_s] for unit in semantic_units]

    def rate(rs, key_name):
        values = [r[key_name] for r in rs if r.get(key_name) is not None]
        return {
            "n": len(values),
            "accepted": sum(1 for v in values if v == 1),
            "rate": round(sum(1 for v in values if v == 1) / len(values), 4) if values else None,
        }

    summary = {
        "run_id": args.run_id,
        "scope": args.scope,
        "judges": judges,
        "max_tokens": args.max_tokens,
        "rows": len(out_rows),
        "judge_failures": dict(failed),
        "valid_votes_per_row": {str(k): v for k, v in sorted(valid_per_row.items())},
        "clinical": rate(out_rows, "clinical_final"),
        "semantic": rate(out_rows, "semantic_final"),
        "agreement": {
            "fleiss_kappa_clinical": fleiss_kappa(matrix_c, categories_c),
            "fleiss_kappa_semantic": fleiss_kappa(matrix_s, categories_s),
            "krippendorff_alpha_clinical": krippendorff_alpha(clinical_units, "nominal"),
            "krippendorff_alpha_semantic": krippendorff_alpha(semantic_units, "ordinal"),
        },
    }
    (out_dir / f"{args.run_id}.{args.scope}.summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
