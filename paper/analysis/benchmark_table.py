"""Recompute every cell of the paper's benchmark table from stored runs.

The table has two blocks, because no single run backs all of it:

  Block A -- one interleaved four-arm run (89d79bf1): direct / retrieval / staged /
             tool.  Only this run contains the non-tool arms, so the paired
             comparisons must come from here.
  Block B -- the delivered run (98364160), which contains the tool arm only and is
             therefore reported separately.  Its plane accuracy is NOT paired with
             block A.
  Block C -- the deterministic tool replayed offline on the stored candidates of the
             same 96 HC questions (no language model): the L=25 and L=50 floors.

Numbers are read from
  code/data/experiments/predictions/<run>.jsonl   per-question rows
  code/data/experiments/runs/<run>.json           run-record latencies and token totals
  analysis/hc18_observations.jsonl                per-image ring candidates (block C)

Run:  code/pipeline/.venv/bin/python analysis/benchmark_table.py
Out:  analysis/benchmark_table.json
"""

import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "refreeze"))

from dump_observations import PLAUSIBLE  # noqa: E402

PRED = ROOT / "code/data/experiments/predictions"
RUNS = ROOT / "code/data/experiments/runs"
RECORDS = ROOT / "code/data/processed/records.jsonl"
COHORT = HERE / "hc18_observations.jsonl"
OUT = HERE / "benchmark_table.json"

PAIRED_RUN = "89d79bf1a7ac402692c5a6c0d50c0360"
DELIVERED_RUN = "983641605e394c9f90adc2643c04e4db"
ARMS = ["direct_vqa", "rag_vqa", "staged_agent", "tool_vqa"]
NAMES = {"direct_vqa": "Direct", "rag_vqa": "Retrieval",
         "staged_agent": "Staged", "tool_vqa": "Tool VQA"}
TAU = 0.70
GROSS_MM = 7.0


def predictions(run: str) -> list[dict]:
    return [json.loads(line) for line in (PRED / f"{run}.jsonl").open(encoding="utf-8") if line.strip()]


def run_record(run: str) -> dict:
    return json.loads((RUNS / f"{run}.json").read_text(encoding="utf-8"))


def arm(rows: list[dict], run: str, strategy: str) -> dict:
    """Plane accuracy and HC error, both conditional on answered questions."""
    rs = [r for r in rows if r["strategy"] == strategy]
    plane = [r for r in rs if r["record_id"].startswith("fetal_planes")]
    plane_ans = [r for r in plane if not r["abstained"]]
    hc = [r for r in rs if r["record_id"].startswith("hc18")]
    hc_ans = [r for r in hc if not r["abstained"] and r.get("numeric_absolute_error_mm") is not None]
    errs = [r["numeric_absolute_error_mm"] for r in hc_ans]
    record = next(r for r in run_record(run)["results"] if r["strategy"] == strategy)
    return {
        "plane_answered": len(plane_ans),
        "plane_accuracy": round(st.mean(r["exact_match"] for r in plane_ans), 3) if plane_ans else None,
        "hc_answered": len(hc_ans),
        "hc_mae_mm": round(st.mean(errs), 2) if errs else None,
        "hc_median_mm": round(st.median(errs), 2) if errs else None,
        "hc_gross_ge7mm": sum(1 for e in errs if e >= GROSS_MM),
        "tokens_k": round((record.get("total_tokens") or 0) / 1000),
        "latency_s": round((record.get("mean_latency_ms") or 0) / 1000, 1),
        "n_scored": record.get("n"),
    }


def benchmark_image_names(rows: list[dict]) -> set[str]:
    records = {r["id"]: r for r in (json.loads(line) for line in RECORDS.open(encoding="utf-8"))}
    return {
        Path(records[r["record_id"]]["image_path"]).name
        for r in rows
        if r["strategy"] == "tool_vqa" and r["record_id"].startswith("hc18")
    }


def gold(row: dict) -> float | None:
    golds = row.get("golds") or []
    return golds[0] if len(golds) == 1 else None


def pick(pool: list[dict], lower_mm: float):
    ok = [x for x in pool if lower_mm <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= TAU]
    return max(ok, key=lambda x: x["hc_mm"]) if ok else None


def deterministic(rows: list[dict], lower_mm: float) -> dict:
    """Offline gating of the stored candidates for the benchmark's 96 HC questions."""
    names = benchmark_image_names(rows)
    cohort = {}
    for line in COHORT.open(encoding="utf-8"):
        if line.strip():
            row = json.loads(line)
            cohort[row["image"]] = row
    errs = []
    for name in names:
        row = cohort.get(name)
        if not row:
            continue
        hit = pick(row.get("single_view") or [], lower_mm)
        if hit is None and row.get("views_triggered"):
            hit = pick(row.get("views") or [], lower_mm)
        reference = gold(row)
        if hit and reference is not None:
            errs.append(abs(hit["hc_mm"] - reference))
    return {"lower_mm": lower_mm, "tau": TAU, "hc_answered": len(errs),
            "hc_mae_mm": round(st.mean(errs), 2), "hc_median_mm": round(st.median(errs), 2),
            "hc_gross_ge7mm": sum(1 for e in errs if e >= GROSS_MM)}


def main() -> None:
    paired = predictions(PAIRED_RUN)
    delivered = predictions(DELIVERED_RUN)
    payload = {
        "paired_run": PAIRED_RUN,
        "delivered_run": DELIVERED_RUN,
        "note": ("Block A is the only run holding all four arms, so paired tests must come "
                 "from it. Block B holds the tool arm only and is reported separately; its "
                 "plane accuracy is not paired with block A."),
        "block_a": {NAMES[a]: arm(paired, PAIRED_RUN, a) for a in ARMS},
        "block_b": {"Tool VQA (delivered)": arm(delivered, DELIVERED_RUN, "tool_vqa")},
        "block_c": [deterministic(paired, lo) for lo in (25.0, 50.0)],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    def line(name: str, a: dict) -> str:
        mae = f"{a['hc_mae_mm']:5.2f}" if a["hc_mae_mm"] is not None else "  ---"
        med = f"{a['hc_median_mm']:4.2f}" if a["hc_median_mm"] is not None else " ---"
        return (f"  {name:22s} plane {a['plane_answered']:3d}/{a['plane_accuracy']:.3f}  "
                f"hc {a['hc_answered']:3d}/{mae}/{med}/{a['hc_gross_ge7mm']:2d}  "
                f"{a['tokens_k']:5d}k {a['latency_s']:5.1f}s")

    print(f"Block A -- interleaved four-arm run {PAIRED_RUN[:8]}")
    for name, a in payload["block_a"].items():
        print(line(name, a))
    print(f"Block B -- delivered run {DELIVERED_RUN[:8]} (tool arm only)")
    for name, a in payload["block_b"].items():
        print(line(name, a))
    print("Block C -- deterministic replay of the stored candidates (no language model)")
    for c in payload["block_c"]:
        print(f"  L={c['lower_mm']:>4.0f} mm  hc {c['hc_answered']:3d}/{c['hc_mae_mm']:5.2f}/"
              f"{c['hc_median_mm']:4.2f}/{c['hc_gross_ge7mm']:2d}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
