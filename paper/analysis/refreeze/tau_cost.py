"""Reproduce every number the audit section of the paper reports, and write them to disk.

The paper's frozen-test table and the two paragraphs that follow it state:

  * split 1 (v1 partition, tags seed-{a,b,c}) and split 2 (v2 partition, tags
    v2-seed-{a,b,c}) evaluated at tau=0.70 with L=50/55/70            -> l_sweep()
  * "Suppressing the same three errors through tau instead requires tau >= 0.94
    ... and costs 19.0 coverage points on the split-1 frozen tests and 12.1 on
    split 2"                                                          -> tau_cost()
  * "all six calibration partitions certify L=50 at alpha=0.10 (upper bounds
    0.070--0.097)" and, at L=70 for split 2, "0.099, 0.057, 0.084"    -> calibration_bounds()

Everything is computed from the stored per-image candidate dumps in runs/<tag>/, so
no model is re-run. tau_cost.json is the artifact analysis/audit_claims.py reads to
check that these values actually reached the PDFs.

Run:  code/pipeline/.venv/bin/python analysis/refreeze/tau_cost.py
Out:  analysis/refreeze/tau_cost.json
"""

import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from freeze_analysis import DELTA, cp_upper, score, select  # noqa: E402

SPLITS = {
    "split 1": ["seed-a", "seed-b", "seed-c"],
    "split 2": ["v2-seed-a", "v2-seed-b", "v2-seed-c"],
}
LS = (50.0, 55.0, 70.0)
# The tau calibration searches 51 thresholds, so its finite-sample bound is
# Bonferroni-corrected over that grid, exactly as in freeze_analysis.calibrate().
GRID = 51
TAU_DELTA = DELTA / GRID
OUT = HERE / "tau_cost.json"


def load(tag: str, partition: str) -> list[dict]:
    path = HERE / "runs" / tag / f"obs_{partition}.jsonl"
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def evaluate(tag: str, tau: float, lower_bound: float) -> dict:
    rows = load(tag, "frozen_test")
    report = score(rows, tau, lower_bound)
    errors = [
        abs(select(r, tau, lower_bound)["hc_mm"] - r["gold_mm"])
        for r in rows
        if select(r, tau, lower_bound) and r.get("gold_mm") is not None
    ]
    return {"coverage": report["coverage"], "n": report["answered"],
            "mae": report["mae_mm"], "median": report["median_ae_mm"],
            "gross_rate": report["gross_rate"], "worst": max(errors)}


def l_sweep() -> dict:
    print("== frozen-test table: tau=0.70, L in {50, 55, 70} ==")
    out = {}
    for label, tags in SPLITS.items():
        out[label] = {}
        for lower_bound in LS:
            per_seed = [evaluate(tag, 0.70, lower_bound) for tag in tags]
            mae = [p["mae"] for p in per_seed]
            agg = {
                "coverage_mean": round(st.mean(p["coverage"] for p in per_seed), 4),
                "n_mean": round(st.mean(p["n"] for p in per_seed), 1),
                "mae_mean": round(st.mean(mae), 3),
                "mae_sd": round(st.stdev(mae), 3),
                "gross_rate_mean": round(st.mean(p["gross_rate"] for p in per_seed), 4),
                "worst": max(p["worst"] for p in per_seed),
                "per_seed": per_seed,
            }
            out[label][f"L{lower_bound:.0f}"] = agg
            print(f"  {label} L={lower_bound:>2.0f}: cov={agg['coverage_mean']:.3f} "
                  f"MAE={agg['mae_mean']:.2f}+-{agg['mae_sd']:.2f} "
                  f"gross={agg['gross_rate_mean']:.2%} worst={agg['worst']:.1f} mm")
    return out


def tau_cost() -> dict:
    print("\n== tau cost: coverage lost when the errors are suppressed through tau ==")
    out = {}
    for label, tags in SPLITS.items():
        row = {tau: [evaluate(tag, tau, 50.0) for tag in tags] for tau in (0.70, 0.94)}
        cov70 = st.mean(p["coverage"] for p in row[0.70])
        cov94 = st.mean(p["coverage"] for p in row[0.94])
        out[label] = {
            "coverage_tau70": round(cov70, 4),
            "coverage_tau94": round(cov94, 4),
            "cost_points": round((cov70 - cov94) * 100, 1),
            "worst_tau70": max(p["worst"] for p in row[0.70]),
            "worst_tau94": max(p["worst"] for p in row[0.94]),
        }
        print(f"  {label}: tau=0.70 cov={cov70:.4f} (worst {out[label]['worst_tau70']:.1f} mm) | "
              f"tau=0.94 cov={cov94:.4f} (worst {out[label]['worst_tau94']:.1f} mm) "
              f"-> cost {out[label]['cost_points']:.1f} points")
    return out


def calibration_bounds() -> dict:
    print(f"\n== calibration partitions: Clopper-Pearson bound "
          f"(alpha=0.10, Bonferroni over {GRID} thresholds, delta={TAU_DELTA:.5f}) ==")
    out = {}
    for lower_bound in (50.0, 70.0):
        key = f"L{lower_bound:.0f}"
        out[key] = {}
        for label, tags in SPLITS.items():
            per_seed = []
            for tag in tags:
                report = score(load(tag, "calibration"), 0.70, lower_bound)
                bound = cp_upper(report["gross_ge7mm"], report["answered"], TAU_DELTA)
                per_seed.append({"tag": tag, "n": report["answered"],
                                 "gross": report["gross_ge7mm"], "bound": round(bound, 4)})
            out[key][label] = per_seed
            live = [p["bound"] for p in per_seed]
            print(f"  {key} {label}: bounds {min(live):.4f}-{max(live):.4f} "
                  f"-> {'all certified' if max(live) <= 0.10 else 'NOT all certified'}")
    return out


def main() -> None:
    payload = {
        "splits": SPLITS,
        "tau_grid": GRID,
        "delta": TAU_DELTA,
        "l_sweep": l_sweep(),
        "tau_cost": tau_cost(),
        "calibration_bounds": calibration_bounds(),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
