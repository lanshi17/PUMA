"""Cross-family VLM comparison on the frozen PUMA question set.

The delivered run `983641605e394c9f90adc2643c04e4db` used `qwen3.8-flash` as the
generator (protocol puma-v1.4, split=validation, strategies=[tool_vqa], limit=200).
That model is no longer reachable, so this driver re-runs the *same* record set with
whatever model `PUMA_MODEL` selects, and writes results into the paper workspace
instead of the repository's read-only results tree.

Outputs: analysis/crossfamily/<model>.<strategy>.jsonl and .summary.json

Run:
  code/pipeline/.venv/bin/python analysis/crossfamily/run_crossfamily.py \
      --strategies tool_vqa,direct_vqa --limit 200
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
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
from puma.measure_tool import HeadCircumferenceTool  # noqa: E402
from puma.provider import Provider  # noqa: E402
from puma.scoring import aggregate, lockable_censoring, paired_comparisons, score_answer  # noqa: E402


def safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


async def run(args) -> None:
    settings = get_settings()
    data = DataStore(settings.data_dir)
    provider = Provider(settings)
    agent = Agent(provider, data)
    measurement = HeadCircumferenceTool(settings.data_dir, min_coverage=args.min_coverage, plausible_mm=(args.lower_bound, 450.0))

    records = data.evaluation_records("validation", args.limit)
    model = safe(settings.model)
    strategies = [s for s in args.strategies.split(",") if s]
    print(f"model={settings.model} records={len(records)} strategies={strategies}", flush=True)
    print(
        f"measurement: available={measurement.available} min_coverage={args.min_coverage} plausible=({args.lower_bound},450)",
        flush=True,
    )
    if not measurement.available:
        raise SystemExit("measurement tool unavailable: weights missing")

    sem = asyncio.Semaphore(args.workers)
    with open(HERE / f"{model}.manifest.json", "w", encoding="utf-8") as sink:
        json.dump(
            {
                "model": settings.model,
                "limit": args.limit,
                "strategies": strategies,
                "min_coverage": args.min_coverage,
                "lower_bound_mm": args.lower_bound,
                "max_output_tokens": settings.max_output_tokens,
                "protocol": "puma-v1.4",
                "record_ids": [r["id"] for r in records],
                "manifest_version": data.version,
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
            sink,
            ensure_ascii=False,
            indent=1,
        )

    results: dict[str, list[dict]] = {s: [] for s in strategies}

    async def one(strategy: str, record: dict) -> dict:
        async with sem:
            started = time.perf_counter()
            try:
                image_url = image_from_record(data.root, record["image_path"], settings.max_image_bytes)
            except Exception as exc:  # noqa: BLE001
                return {"record_id": record["id"], "strategy": strategy, "error": f"image: {exc}"}
            try:
                answer = await agent.answer(
                    record["question"],
                    strategy,
                    image_url,
                    excluded_group=record["group_id"],
                    measurement_tool=(
                        (lambda q, path=record["image_path"]: measurement.observe(q, path))
                        if strategy == "tool_vqa"
                        else None
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                return {
                    "record_id": record["id"],
                    "strategy": strategy,
                    "annotation_type": record.get("annotation_type", "unknown"),
                    "source": record.get("source"),
                    "error": f"{type(exc).__name__}: {exc}"[:300],
                    "latency_ms": round((time.perf_counter() - started) * 1000),
                }
            row = {
                "record_id": record["id"],
                "group_id": record["group_id"],
                "strategy": strategy,
                "annotation_type": record.get("annotation_type", "unknown"),
                "source": record.get("source"),
                "reference": record["answer"],
                "generator": settings.model,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                **answer,
            }
            row.update(score_answer(row.get("answer", ""), record["answer"], row.get("abstained", False)))
            return row

    jobs = [one(s, r) for r in records for s in strategies]
    done = 0
    for coro in asyncio.as_completed(jobs):
        row = await coro
        results.setdefault(row["strategy"], []).append(row)
        done += 1
        if done % 10 == 0:
            print(f"  {done}/{len(jobs)}", flush=True)
        with (HERE / f"{model}.{row['strategy']}.jsonl").open("a", encoding="utf-8") as sink:
            sink.write(json.dumps(row, ensure_ascii=False) + "\n")

    scored = {s: [r for r in rows if "exact_match" in r] for s, rows in results.items()}
    summary = {
        "model": settings.model,
        "records": len(records),
        "min_coverage": args.min_coverage,
        "lower_bound_mm": args.lower_bound,
        "results": [aggregate(s, rows) for s, rows in scored.items() if rows],
        "comparisons": paired_comparisons({s: rows for s, rows in scored.items() if rows}),
        "errors": sum(1 for rows in results.values() for r in rows if "error" in r),
    }
    (HERE / f"{model}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:3000])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strategies", default="tool_vqa,direct_vqa")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--min-coverage", type=float, default=0.7)
    parser.add_argument("--lower-bound", type=float, default=50.0)
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
