"""Joint (L, tau) calibration on the reserved calibration partition.

Why 2D: the v1 frozen runs show that the completeness threshold tau is already at a
fixed point -- tau*=0.69 < 0.70 for two of three seeds, so the "calibrated" row is
byte-identical to the hand-set floor row -- while the residual catastrophic error
(image 977_HC.png, gold 324.6 mm, reported 53-55 mm at coverage 0.94) survives any
tau: the small ring is *complete*, so tau cannot see it. What separates it is the
anatomical admissibility floor L, which the original protocol never calibrated.

This script reuses freeze_analysis.py's own pick/select/score/cp_upper so the
methodology is identical to the paper's, and searches L and tau jointly:

    choose the operating point that maximises coverage subject to
    Clopper-Pearson upper bound on the gross-error rate <= alpha,
    Bonferroni-corrected over the whole (L, tau) grid.

Nothing is retrained and no frozen-test row is used for selection.
Run:  code/pipeline/.venv/bin/python analysis/refreeze/calibrate_2d.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from freeze_analysis import DELTA, cp_upper, score  # noqa: E402

ALPHA = 0.10
TAUS = [round(0.50 + 0.01 * i, 2) for i in range(51)]
LS = [25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 90, 100, 120, 150]
GRID = [(L, t) for L in LS for t in TAUS]


def load(tag: str, partition: str) -> list[dict]:
    path = HERE / "runs" / tag / f"obs_{partition}.jsonl"
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def calibrate_2d(rows: list[dict], alpha: float = ALPHA, bonferroni: bool = True) -> dict:
    grid_delta = DELTA / len(GRID) if bonferroni else DELTA
    feasible = []
    for lower_bound, tau in GRID:
        report = score(rows, tau, lower_bound)
        if not report["answered"]:
            continue
        bound = cp_upper(report["gross_ge7mm"], report["answered"], grid_delta)
        if bound <= alpha:
            feasible.append({**report, "gross_bound_cp": round(bound, 4)})
    if not feasible:
        return {"alpha": alpha, "grid_delta": round(grid_delta, 6), "feasible": 0, "chosen": None}
    # Maximise coverage; break ties by the tighter certified bound, then by the
    # more conservative (larger) admissibility floor.
    chosen = max(feasible, key=lambda r: (r["answered"], -r["gross_bound_cp"], r["lower_bound_mm"]))
    return {"alpha": alpha, "grid_delta": round(grid_delta, 6), "feasible": len(feasible), "chosen": chosen}


def main() -> None:
    print(f"(L, tau) grid: {len(LS)} x {len(TAUS)} = {len(GRID)} points, "
          f"Bonferroni delta = {DELTA / len(GRID):.2e}\n")
    tags = sys.argv[1:] or ["seed-a", "seed-b", "seed-c"]
    print(f"tags: {tags}\n")
    chosen_points = []
    for tag in tags:
        cal = load(tag, "calibration")
        res = calibrate_2d(cal)
        if res["chosen"] is None:
            print(f"{tag}: no feasible (L, tau) at alpha=0.10")
            continue
        c = res["chosen"]
        chosen_points.append((tag, c["lower_bound_mm"], c["tau"]))
        print(f"{tag}  calibration (n={c['images']}):  feasible={res['feasible']}/{len(GRID)}")
        print(f"   chosen L*={c['lower_bound_mm']}mm tau*={c['tau']:.2f} -> answered={c['answered']} "
              f"cov={c['coverage']:.3f} MAE={c['mae_mm']}mm gross={c['gross_ge7mm']} "
              f"(rate {c['gross_rate']}) CP bound={c['gross_bound_cp']} <= {ALPHA}")

        fz = load(tag, "frozen_test")
        out = score(fz, c["tau"], c["lower_bound_mm"])
        errs = []
        for row in fz:
            from freeze_analysis import select
            hit = select(row, c["tau"], c["lower_bound_mm"])
            if hit is not None and row.get("gold_mm") is not None:
                errs.append(abs(hit["hc_mm"] - row["gold_mm"]))
        worst = max(errs) if errs else float("nan")
        print(f"   -> frozen_test: cov={out['coverage']:.3f} n={out['answered']} MAE={out['mae_mm']}mm "
              f"median={out['median_ae_mm']} gross={out['gross_ge7mm']} ({out['gross_rate']:.2%}) "
              f"maxAE={worst:.1f}mm\n")

    print("=== 汇总（每 seed 各自选出的点，冻结集只用于报告）===")
    print("  对照：论文现状 (L=50, tau=0.70) -> MAE 3.53 mm, gross 2.69%, 最差 seed maxAE 271.3 mm")
    for tag, L, tau in chosen_points:
        print(f"  {tag}: L*={L} tau*={tau:.2f}")


if __name__ == "__main__":
    main()
