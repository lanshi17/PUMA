"""Coverage-gate analysis: risk-coverage frontier, selective risk control, and a
reproduction check against the frozen delivered run.

Input: a per-image observation dump produced by analysis/dump_observations.py
(999 labelled images, existing v2 weights) or analysis/refreeze/eval_tool.py.

Run:
  code/pipeline/.venv/bin/python analysis/gate_frontier.py \
      --dump analysis/hc18_observations.jsonl \
      --run code/data/experiments/predictions/983641605e394c9f90adc2643c04e4db.jsonl
"""

import argparse
import json
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAUSIBLE = (25.0, 450.0)
TAUS = [round(0.50 + 0.05 * i, 2) for i in range(11)]  # 0.50 .. 1.00


def gold_of(row):
    if row.get("gold_mm") is not None:
        return row["gold_mm"]
    golds = row.get("golds") or []
    return golds[0] if len(golds) == 1 else None


def pick(pool, tau, lo=PLAUSIBLE[0]):
    ok = [x for x in pool if lo <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= tau]
    return max(ok, key=lambda x: x["hc_mm"]) if ok else None


def delivered(row, tau, lo=PLAUSIBLE[0]):
    """Single view first; fall back to the six extra views only if the single view gives nothing."""
    hit = pick(row.get("single_view") or [], tau, lo)
    if hit is None and row.get("views_triggered"):
        hit = pick(row.get("views") or [], tau, lo)
    return hit


def curve(rows, tau, use_views, lo=PLAUSIBLE[0]):
    answered, errors = 0, []
    for row in rows:
        hit = delivered(row, tau, lo) if use_views else pick(row.get("single_view") or [], tau, lo)
        if hit is None:
            continue
        answered += 1
        gold = gold_of(row)
        if gold:
            errors.append(abs(hit["hc_mm"] - gold))
    n = len(rows)
    return {
        "tau": tau,
        "coverage": round(answered / n, 4) if n else None,
        "answered": answered,
        "n": n,
        "mae_mm": round(sum(errors) / len(errors), 3) if errors else None,
        "median_ae_mm": round(sorted(errors)[len(errors) // 2], 3) if errors else None,
        "gross_ge7mm": sum(1 for e in errors if e >= 7),
        "gross_rate": round(sum(1 for e in errors if e >= 7) / len(errors), 4) if errors else None,
        "within_2mm": round(sum(1 for e in errors if e <= 2) / len(errors), 4) if errors else None,
    }


def conformal_threshold(rows, alpha, delta=0.1, lo=PLAUSIBLE[0]):
    """Smallest tau whose selection keeps the gross-error count within a binomial
    upper bound at level 1-delta (selective risk control, finite-sample)."""
    for tau in TAUS:
        answered, gross = 0, 0
        for row in rows:
            hit = delivered(row, tau, lo)
            if hit is None:
                continue
            gold = gold_of(row)
            if not gold:
                continue
            answered += 1
            if abs(hit["hc_mm"] - gold) >= 7:
                gross += 1
        if answered == 0:
            continue
        # Clopper-Pearson-ish upper bound via Hoeffding on the gross-error rate.
        bound = gross / answered + math.sqrt(math.log(1 / delta) / (2 * answered))
        if bound <= alpha:
            return tau, answered, gross, round(bound, 4)
    return None, 0, 0, None


def reproduce(rows, run_path, records_path):
    """Does the offline re-implementation reproduce the frozen run's tool observations?

    The run rows carry only a record hash, so the hash -> image path map comes from
    code/data/processed/records.jsonl. For every run row whose tool observation was
    'measured' we re-derive the delivered selection from the dump and compare values.
    """
    id_to_image: dict[str, str] = {}
    with Path(records_path).open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if record.get("source") == "hc18":
                id_to_image[record["id"]] = Path(record["image_path"]).name
    by_image = {row["image"]: row for row in rows}
    run = [json.loads(line) for line in Path(run_path).open(encoding="utf-8")]

    measured = abstained = agree = disagree = unlinked = 0
    examples = []
    for row in run:
        tool = row.get("tool_observation")
        if not tool:
            continue
        image = id_to_image.get(row["record_id"])
        dump_row = by_image.get(image) if image else None
        if dump_row is None:
            unlinked += 1
            continue
        mine = delivered(dump_row, 0.70)
        heads = tool.get("heads") or []
        if tool.get("status") != "measured" or not heads:
            abstained += 1
            if mine is not None:
                disagree += 1
                examples.append({"image": image, "run": "abstained", "recomputed_mm": mine["hc_mm"]})
            else:
                agree += 1
            continue
        measured += 1
        if mine is None:
            disagree += 1
            examples.append({"image": image, "run": heads[0]["hc_mm"], "recomputed_mm": None})
        elif abs(mine["hc_mm"] - heads[0]["hc_mm"]) <= 0.05:
            agree += 1
        else:
            disagree += 1
            examples.append({"image": image, "run": heads[0]["hc_mm"], "recomputed_mm": mine["hc_mm"]})
    return {
        "run_rows_with_tool": measured + abstained,
        "measured": measured,
        "abstained": abstained,
        "agree": agree,
        "disagree": disagree,
        "unlinked": unlinked,
        "agreement_rate": round(agree / (agree + disagree), 4) if agree + disagree else None,
        "disagreement_examples": examples[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dump", required=True)
    parser.add_argument("--out", default=str(HERE / "gate_frontier.json"))
    parser.add_argument("--calibration-fraction", type=float, default=0.5)
    parser.add_argument("--seed", type=int, default=20260919)
    parser.add_argument("--run", default=None, help="frozen run jsonl, enables the reproduction check")
    parser.add_argument("--records", default=str(HERE.parent / "code/data/processed/records.jsonl"))
    args = parser.parse_args()

    rows = [json.loads(line) for line in Path(args.dump).open(encoding="utf-8")]
    rows = [r for r in rows if gold_of(r)]
    print(f"{len(rows)} labelled images with a single gold value")

    single = [curve(rows, tau, use_views=False) for tau in TAUS]
    full = [curve(rows, tau, use_views=True) for tau in TAUS]

    # calibration / evaluation split for selective risk control
    shuffled = rows[:]
    random.Random(args.seed).shuffle(shuffled)
    cut = int(len(shuffled) * args.calibration_fraction)
    calib, holdout = shuffled[:cut], shuffled[cut:]

    control = {}
    for alpha in (0.02, 0.05, 0.10, 0.20):
        tau, answered, gross, bound = conformal_threshold(calib, alpha)
        entry = {"tau_star": tau, "calibration_answered": answered, "calibration_gross": gross, "calibration_bound": bound}
        if tau is not None:
            entry["holdout"] = curve(holdout, tau, use_views=True)
        control[f"alpha={alpha}"] = entry

    result = {
        "dump": args.dump,
        "labelled_images": len(rows),
        "single_view_frontier": single,
        "delivered_frontier": full,
        "selective_risk_control": control,
        "delivered_at_0.7": curve(rows, 0.70, use_views=True),
        "lower_bound_sweep": [
            {"lower_mm": lo, **curve(rows, 0.70, use_views=True, lo=lo)}
            for lo in (25.0, 30.0, 35.0, 40.0, 45.0, 50.0, 55.0, 60.0)
        ],
        "fixed_lower_bound": {"lower_mm": 50.0, "tau_sweep": [curve(rows, t, True, 50.0) for t in (0.6, 0.65, 0.7, 0.75, 0.8, 0.9)]},
        "single_view_at_0.7": curve(rows, 0.70, use_views=False),
        "reproduction": reproduce(rows, args.run, args.records) if args.run else None,
        "note": (
            "six-view candidates exist only where the delivered trigger fired "
            "(no single-view candidate at coverage >= 0.7), so tau < 0.7 rows in "
            "'delivered_frontier' are a lower bound on what the full pipeline would answer."
        ),
    }
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n{'tau':>5} {'cov':>7} {'n':>5} {'MAE':>7} {'med':>7} {'>=7mm':>6} {'gross':>7}")
    for row in full:
        print(f"{row['tau']:>5} {row['coverage']:>7} {row['answered']:>5} {str(row['mae_mm']):>7} "
              f"{str(row['median_ae_mm']):>7} {row['gross_ge7mm']:>6} {str(row['gross_rate']):>7}")
    print("\nselective risk control:")
    for k, v in control.items():
        print(" ", k, json.dumps(v, ensure_ascii=False)[:200])
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
