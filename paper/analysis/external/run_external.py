"""External evaluation on a cohort no component of the system has seen.

Every number in the main benchmark comes from the pipeline's own internal `validation`
partition. This script samples instead from FETAL_PLANES_DB's **official test split**
(6,677 images, 1,180+ patients, a different hospital cohort), which our split assigned to
the internal `test` partition and which therefore never entered training, retrieval-index
construction, strategy selection or any earlier reported number.

The task is the same plane-identification question the benchmark uses, so the labels are
gold and the metric is exact match. What this buys the paper is the one thing an internal
partition cannot: a score on data whose properties we did not get to choose.

Sampling is deterministic (seed + sha256 ordering) and one image per patient group, so the
cohort can be regenerated exactly.

Run:

  code/pipeline/.venv/bin/python analysis/external/run_external.py --limit 200 --workers 6
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
sys.path.insert(0, str(ROOT / "pipeline"))

from puma.agent import Agent  # noqa: E402
from puma.config import get_settings  # noqa: E402
from puma.data import DataStore  # noqa: E402
from puma.images import image_from_record  # noqa: E402
from puma.provider import Provider  # noqa: E402
from puma.scoring import aggregate, score_answer  # noqa: E402


def safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def sample(records, limit, seed):
    """Stratify by plane label, one image per patient, deterministic order."""
    by_label = defaultdict(list)
    seen_groups = defaultdict(set)
    for record in sorted(records, key=lambda r: hashlib.sha256(f"{seed}:{r['id']}".encode()).hexdigest()):
        label = record["answer"]
        group = record["group_id"]
        if group in seen_groups[label]:
            continue
        seen_groups[label].add(group)
        by_label[label].append(record)

    labels = sorted(by_label)
    picked = []
    index = 0
    while len(picked) < limit:
        progressed = False
        for label in labels:
            if index < len(by_label[label]) and len(picked) < limit:
                picked.append(by_label[label][index])
                progressed = True
        if not progressed:
            break
        index += 1
    return picked


async def run(args) -> None:
    settings = get_settings()
    data = DataStore(settings.data_dir)
    provider = Provider(settings)
    agent = Agent(provider, data)

    all_records = data.records
    pool = [r for r in (all_records.values() if isinstance(all_records, dict) else all_records)
            if r.get("source") == "fetal_planes" and r.get("official_split") == "test"
            and r.get("split") == "test"]
    records = sample(pool, args.limit, args.seed)
    strategies = [s for s in args.strategies.split(",") if s]
    model = safe(settings.model)

    print(f"pool={len(pool)} sampled={len(records)} model={settings.model} strategies={strategies}", flush=True)
    if not records:
        raise SystemExit("no external records sampled")

    HERE.mkdir(parents=True, exist_ok=True)
    manifest = {
        "model": settings.model,
        "cohort": "FETAL_PLANES_DB official test split (different site); internal split=test",
        "seed": args.seed,
        "limit": args.limit,
        "strategies": strategies,
        "max_output_tokens": settings.max_output_tokens,
        "protocol": "puma-v1.4",
        "record_ids": [r["id"] for r in records],
        "groups": len({r["group_id"] for r in records}),
        "label_counts": {k: sum(1 for r in records if r["answer"] == k)
                         for k in sorted({r["answer"] for r in records})},
        "manifest_version": data.version,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (HERE / f"{model}.external.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    sem = asyncio.Semaphore(args.workers)

    async def one(strategy, record):
        async with sem:
            started = time.perf_counter()
            try:
                image_url = image_from_record(data.root, record["image_path"], settings.max_image_bytes)
            except Exception as exc:  # noqa: BLE001
                return {"record_id": record["id"], "strategy": strategy, "error": f"image: {exc}"}
            try:
                answer = await agent.answer(record["question"], strategy, image_url,
                                            excluded_group=record["group_id"])
            except Exception as exc:  # noqa: BLE001
                return {"record_id": record["id"], "strategy": strategy,
                        "error": f"{type(exc).__name__}: {exc}"[:300],
                        "latency_ms": round((time.perf_counter() - started) * 1000)}
            row = {
                "record_id": record["id"], "group_id": record["group_id"], "strategy": strategy,
                "source": record.get("source"), "official_split": record.get("official_split"),
                "reference": record["answer"], "generator": settings.model,
                "latency_ms": round((time.perf_counter() - started) * 1000), **answer,
            }
            row.update(score_answer(row.get("answer", ""), record["answer"], row.get("abstained", False)))
            return row

    results = {s: [] for s in strategies}
    jobs = [one(s, r) for r in records for s in strategies]
    done = 0
    for coro in asyncio.as_completed(jobs):
        row = await coro
        results.setdefault(row["strategy"], []).append(row)
        done += 1
        if done % 20 == 0:
            print(f"  {done}/{len(jobs)}", flush=True)
        with (HERE / f"{model}.{row['strategy']}.jsonl").open("a", encoding="utf-8") as sink:
            sink.write(json.dumps(row, ensure_ascii=False) + "\n")

    scored = {s: [r for r in rows if "exact_match" in r] for s, rows in results.items()}
    summary = {
        "cohort": manifest["cohort"],
        "model": settings.model,
        "sampled": len(records),
        "groups": manifest["groups"],
        "results": [aggregate(s, rows) for s, rows in scored.items() if rows],
        "selectivity": {},
        "errors": sum(1 for rows in results.values() for r in rows if "error" in r),
    }
    for s, rows in scored.items():
        if not rows:
            continue
        ab = [r for r in rows if r.get("abstained")]
        an = [r for r in rows if not r.get("abstained")]
        summary["selectivity"][s] = {
            "answered": len(an),
            "abstained": len(ab),
            "exact_match_when_answered": round(sum(r["exact_match"] for r in an) / len(an), 4) if an else None,
            "exact_match_when_abstained": round(sum(r["exact_match"] for r in ab) / len(ab), 4) if ab else None,
            "fabrications": sum(1 for r in an if not r["exact_match"]),
        }
    (HERE / f"{model}.external.summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:2500])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--seed", default="puma-external-v1")
    parser.add_argument("--strategies", default="direct_vqa,rag_vqa")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
