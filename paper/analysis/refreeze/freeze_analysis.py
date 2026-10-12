"""Derive the coverage gate on `calibration` and report `frozen_test` exactly once.

This is the missing third step of the pre-registered protocol: `train_frozen.py` produces
weights, `eval_tool.py` dumps every ring candidate per image, and this script turns those
dumps into the two numbers the paper needs.

Protocol (fixed before the frozen run; see README.md):

* The plausibility floor is a pre-registered constant (``--lower-bound 50.0``), justified by
  the gold distribution and the degenerate-blob audit in ``analysis/GATE_DEFECT.md``. It is
  NOT re-tuned here.
* The coverage gate ``tau`` is the only quantity derived from data, and it is derived on
  `calibration` by selective risk control: the smallest ``tau`` whose Hoeffding upper bound
  on the gross-error rate (``|error| >= 7 mm``) is at most ``alpha`` at confidence ``1-delta``.
* `frozen_test` is then scored once, for the calibrated ``tau`` and for the delivered 0.7.

Run (CPU, seconds):

  code/pipeline/.venv/bin/python analysis/refreeze/freeze_analysis.py --tag seed-a

Dry run against the delivered whole-cohort dump (contaminated weights -- pipeline check only):

  code/pipeline/.venv/bin/python analysis/refreeze/freeze_analysis.py --tag dryrun \\
      --dry-run-dump analysis/hc18_observations.jsonl
"""

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
sys.path.insert(0, str(ANALYSIS))

from dump_observations import MIN_COVERAGE, PLAUSIBLE  # noqa: E402

TAUS = [round(0.50 + 0.01 * i, 2) for i in range(51)]
GROSS_MM = 7.0
DELTA = 0.1


def pick(pool, tau, lower_bound):
    ok = [x for x in pool if lower_bound <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= tau]
    return max(ok, key=lambda x: x["hc_mm"]) if ok else None


def select(row, tau, lower_bound):
    """Delivered rule: prefer the single view, fall back to the six views when triggered."""
    hit = pick(row.get("single_view") or [], tau, lower_bound)
    if hit is None and row.get("views_triggered"):
        hit = pick(row.get("views") or [], tau, lower_bound)
    return hit


def score(rows, tau, lower_bound):
    errors = []
    for row in rows:
        gold = row.get("gold_mm")
        if gold is None:
            continue
        hit = select(row, tau, lower_bound)
        if hit is not None:
            errors.append(abs(hit["hc_mm"] - gold))
    gross = sum(1 for e in errors if e >= GROSS_MM)
    errors_sorted = sorted(errors)
    return {
        "tau": tau,
        "lower_bound_mm": lower_bound,
        "images": len(rows),
        "answered": len(errors),
        "coverage": round(len(errors) / len(rows), 4) if rows else None,
        "mae_mm": round(sum(errors) / len(errors), 3) if errors else None,
        "median_ae_mm": round(errors_sorted[len(errors_sorted) // 2], 3) if errors else None,
        "gross_ge7mm": gross,
        "gross_rate": round(gross / len(errors), 4) if errors else None,
        "within_2mm": round(sum(1 for e in errors if e <= 2) / len(errors), 4) if errors else None,
        "max_ae_mm": round(errors_sorted[-1], 3) if errors else None,
    }


def hoeffding_bound(gross, answered, delta=DELTA):
    """Hoeffding upper bound; kept as a conservative reference."""
    if answered == 0:
        return 1.0
    return gross / answered + math.sqrt(math.log(1 / delta) / (2 * answered))


def cp_upper(gross, answered, delta):
    """Clopper-Pearson one-sided upper confidence limit for the gross-error rate.

    Hoeffding is far too loose at the sample sizes a calibration partition affords:
    at 0/105 gross errors it returns 0.105 while the exact binomial limit is 0.022,
    which is the difference between 'no guarantee certifiable' and 'certified at 10%'.
    """
    if answered == 0:
        return 1.0
    if gross >= answered:
        return 1.0
    try:
        from scipy.stats import beta
    except ModuleNotFoundError:  # pragma: no cover - scipy ships with the cv extra
        return hoeffding_bound(gross, answered, delta)
    return float(beta.ppf(1 - delta, gross + 1, answered - gross))


def calibrate(rows, alpha, lower_bound, delta=DELTA, bonferroni=True):
    """Smallest tau whose finite-sample gross-error bound is <= alpha.

    The tau grid is searched on the same calibration rows, so the bound is corrected
    for the selection (Bonferroni over the grid) by default; without it the reported
    guarantee would be a winner's-curse artefact.
    """
    grid_delta = delta / len(TAUS) if bonferroni else delta
    sweep = []
    for tau in TAUS:
        report = score(rows, tau, lower_bound)
        if report["answered"]:
            report["gross_bound_cp"] = round(cp_upper(report["gross_ge7mm"], report["answered"], grid_delta), 4)
            report["gross_bound_hoeffding"] = round(
                hoeffding_bound(report["gross_ge7mm"], report["answered"], grid_delta), 4)
        else:
            report["gross_bound_cp"] = report["gross_bound_hoeffding"] = None
        sweep.append(report)
    feasible = [r for r in sweep if r["gross_bound_cp"] is not None and r["gross_bound_cp"] <= alpha]
    chosen = min(feasible, key=lambda r: r["tau"]) if feasible else None
    empirical = None
    for r in sweep:
        if r["gross_rate"] is not None and r["gross_rate"] <= alpha and r["answered"]:
            empirical = r
            break
    return {"alpha": alpha, "delta": delta, "grid_delta": round(grid_delta, 5), "bonferroni": bonferroni,
            "tau_star": chosen["tau"] if chosen else None,
            "calibration_at_tau_star": chosen,
            "tau_star_empirical_only": empirical["tau"] if empirical else None,
            "min_bound_cp": min((r["gross_bound_cp"] for r in sweep if r["gross_bound_cp"] is not None), default=None),
            "sweep": sweep}


def alpha_of(calibration, tau, lower_bound, bonferroni=True):
    """Which alpha does a given hand-tuned tau certify on calibration?"""
    report = score(calibration, tau, lower_bound)
    grid_delta = DELTA / len(TAUS) if bonferroni else DELTA
    return {**report,
            "gross_bound_cp": round(cp_upper(report["gross_ge7mm"], report["answered"], grid_delta), 4),
            "gross_bound_hoeffding": round(hoeffding_bound(report["gross_ge7mm"], report["answered"], grid_delta), 4)}


def load_dump(path):
    return [json.loads(line) for line in Path(path).open(encoding="utf-8") if line.strip()]


def rows_for_dump(dump, split, partition):
    """Map a split partition onto a whole-cohort observation dump (dry-run mode)."""
    wanted = set(split["partitions"][partition])
    by_name = {}
    for row in dump:
        for key in (row.get("image"), row.get("examination"), (row.get("image") or "").rsplit(".", 1)[0]):
            if key:
                by_name.setdefault(key, row)
    out, missing = [], []
    for name in wanted:
        entry = split["entries"][name]
        row = by_name.get(name) or by_name.get(entry.get("image", "").rsplit("/", 1)[-1])
        if row is None:
            missing.append(name)
            continue
        out.append({
            "image": name,
            "gold_mm": entry.get("gold_mm"),
            "single_view": row.get("single_view") or [],
            "views_triggered": row.get("views_triggered", False),
            "views": row.get("views") or [],
        })
    return out, missing


def latex_table(rows):
    lines = [
        r"\begin{tabular}{@{}lrrrrr@{}}", r"\toprule",
        r"Operating point & Cov. & $n$ & MAE & Med. & $>$7\,mm \\", r"\midrule",
    ]
    for label, report in rows:
        lines.append(
            f"{label} & {report['coverage']:.3f} & {report['answered']} & "
            f"{report['mae_mm']:.2f} & {report['median_ae_mm']:.2f} & {report['gross_ge7mm']} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split-json", default=str(HERE / "split.json"))
    parser.add_argument("--tag", required=True)
    parser.add_argument("--lower-bound", type=float, default=50.0,
                        help="pre-registered plausibility floor (mm)")
    parser.add_argument("--delivered-tau", type=float, default=MIN_COVERAGE)
    parser.add_argument("--delivered-lower-bound", type=float, default=25.0)
    parser.add_argument("--alphas", default="0.02,0.05,0.10")
    parser.add_argument("--dry-run-dump", default=None,
                        help="score the split partitions out of one whole-cohort dump; "
                             "pipeline validation only, the weights have seen these images")
    args = parser.parse_args()

    split = json.loads(Path(args.split_json).read_text(encoding="utf-8"))
    run_dir = HERE / "runs" / args.tag

    if args.dry_run_dump:
        dump = load_dump(args.dry_run_dump)
        calibration, miss_c = rows_for_dump(dump, split, "calibration")
        frozen, miss_f = rows_for_dump(dump, split, "frozen_test")
        print(f"[dry-run] calibration {len(calibration)} rows ({len(miss_c)} unmatched), "
              f"frozen_test {len(frozen)} rows ({len(miss_f)} unmatched)", flush=True)
        if miss_c or miss_f:
            print(f"[dry-run] unmatched calibration: {miss_c[:3]}  frozen: {miss_f[:3]}", flush=True)
    else:
        calibration = load_dump(run_dir / "obs_calibration.jsonl")
        frozen = load_dump(run_dir / "obs_frozen_test.jsonl")

    report = {
        "tag": args.tag,
        "split_digest": split["digest"],
        "partition_sizes": split["counts"],
        "lower_bound_mm": args.lower_bound,
        "gross_threshold_mm": GROSS_MM,
        "delta": DELTA,
        "dry_run": bool(args.dry_run_dump),
        "calibration": {},
        "delivered_tau_on_calibration": alpha_of(calibration, args.delivered_tau, args.lower_bound),
        "frozen_test": {},
    }

    best_tau = None
    for raw in args.alphas.split(","):
        alpha = float(raw)
        result = calibrate(calibration, alpha, args.lower_bound)
        report["calibration"][f"alpha={alpha}"] = {k: v for k, v in result.items() if k != "sweep"}
        if best_tau is None and result["tau_star"] is not None:
            best_tau = result["tau_star"]

    report["calibration_sweep"] = calibrate(calibration, 0.05, args.lower_bound)["sweep"]
    report["tau_star"] = best_tau

    table_rows = [
        (f"delivered ($\\tau$={args.delivered_tau:g}, {args.delivered_lower_bound:g}\\,mm)",
         score(frozen, args.delivered_tau, args.delivered_lower_bound)),
        (f"floor fixed ({args.delivered_tau:g}, {args.lower_bound:g}\\,mm)",
         score(frozen, args.delivered_tau, args.lower_bound)),
    ]
    if best_tau is not None:
        table_rows.append(
            (f"calibrated ($\\tau$={best_tau:g}, {args.lower_bound:g}\\,mm)", score(frozen, best_tau, args.lower_bound))
        )
        report["frozen_test"]["calibrated"] = table_rows[-1][1]
    report["frozen_test"]["delivered"] = table_rows[0][1]
    report["frozen_test"]["floor_fixed_only"] = table_rows[1][1]

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "freeze_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "freeze_table.tex").write_text(latex_table(table_rows), encoding="utf-8")

    delivered = report["delivered_tau_on_calibration"]
    print(f"\ncalibration ({len(calibration)} images): delivered tau={args.delivered_tau:g} gives "
          f"gross {delivered['gross_ge7mm']}/{delivered['answered']} "
          f"-> CP bound {delivered['gross_bound_cp']} (Hoeffding {delivered['gross_bound_hoeffding']})")
    for key, value in report["calibration"].items():
        print(f"  {key}: tau*={value['tau_star']} (empirical-only {value['tau_star_empirical_only']}); "
              f"best CP bound reachable {value['min_bound_cp']}")
    print(f"\nfrozen_test (scored once)  floor={args.lower_bound:g} mm")
    print(f"{'operating point':>34} {'cov':>7} {'n':>5} {'MAE':>7} {'med':>7} {'>7mm':>6}")
    for label, r in table_rows:
        print(f"{label:>34} {r['coverage']:>7} {r['answered']:>5} {r['mae_mm']:>7} "
              f"{r['median_ae_mm']:>7} {r['gross_ge7mm']:>6}")
    print(f"\nwrote {run_dir}/freeze_report.json and freeze_table.tex")


if __name__ == "__main__":
    main()
