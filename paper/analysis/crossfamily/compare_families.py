"""Cross-family replication: compare a second VLM family against the delivered run.

The delivered run (`983641605e394c9f90adc2643c04e4db`, model `qwen3.8-flash`) is no longer
reachable, and its 200 questions were answered with `tool_vqa` only. This script joins a
fresh run from a different family onto the *same* `record_id` set and reports:

* per-model exact match / token F1 / abstentions, overall and on the HC18 numeric subset;
* the paired per-question delta F1 (second family minus delivered) with a group bootstrap CI;
* the HC numeric behaviour (answered count, MAE, median, gross errors) under the corrected floor.

Run once `run_crossfamily.py` has finished:

  code/pipeline/.venv/bin/python analysis/crossfamily/compare_families.py --model gpt-6
"""

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "code" / "pipeline"))


DELIVERED = ROOT / "code" / "data" / "experiments" / "predictions" / "983641605e394c9f90adc2643c04e4db.jsonl"
GROSS_MM = 7.0


def load(path):
    return [json.loads(line) for line in Path(path).open(encoding="utf-8") if line.strip()]


def numeric_stats(rows):
    errors = []
    for row in rows:
        if row.get("abstained"):
            continue
        value = row.get("numeric_absolute_error_mm")
        if value is None and row.get("reference", "").endswith("mm"):
            try:
                gold = float(str(row["reference"]).split()[0])
                pred = float(str(row.get("answer", "")).split()[0])
            except (ValueError, IndexError):
                continue
            value = abs(pred - gold)
        if value is not None:
            errors.append(float(value))
    ordered = sorted(errors)
    return {
        "answered": len(errors),
        "mae_mm": round(sum(errors) / len(errors), 3) if errors else None,
        "median_ae_mm": round(ordered[len(ordered) // 2], 3) if ordered else None,
        "gross_ge7mm": sum(1 for e in errors if e >= GROSS_MM),
        "within_2mm": round(sum(1 for e in errors if e <= 2) / len(errors), 4) if errors else None,
    }


def headline(rows):
    scored = [r for r in rows if "exact_match" in r and not r.get("error")]
    return {
        "n": len(scored),
        "exact_match": round(sum(r["exact_match"] for r in scored) / len(scored), 4) if scored else None,
        "token_f1": round(sum(r["token_f1"] for r in scored) / len(scored), 4) if scored else None,
        "abstained": sum(1 for r in scored if r.get("abstained")),
        "abstention_rate": round(sum(1 for r in scored if r.get("abstained")) / len(scored), 4) if scored else None,
    }


def paired_delta(a_rows, b_rows, key="token_f1", iterations=2000, seed=20260909):
    """Paired delta over shared record_ids, with a group bootstrap CI."""
    a = {r["record_id"]: r for r in a_rows if "exact_match" in r and not r.get("error")}
    b = {r["record_id"]: r for r in b_rows if "exact_match" in r and not r.get("error")}
    shared = sorted(set(a) & set(b))
    groups = {}
    for rid in shared:
        groups.setdefault(a[rid].get("group_id") or b[rid].get("group_id") or rid, []).append(
            a[rid][key] - b[rid][key]
        )
    per_group = list(groups.values())
    observed = sum(a[r][key] - b[r][key] for r in shared) / len(shared) if shared else None
    rng = random.Random(seed)
    boots = []
    for _ in range(iterations):
        pool = []
        for _ in per_group:
            pool.extend(per_group[rng.randrange(len(per_group))])
        boots.append(sum(pool) / len(pool))
    boots.sort()
    return {
        "metric": key,
        "shared_records": len(shared),
        "groups": len(per_group),
        "delta": round(observed, 4) if observed is not None else None,
        "ci95": [round(boots[int(0.025 * len(boots))], 4), round(boots[int(0.975 * len(boots)) - 1], 4)],
        "note": "positive favours the second family",
    }


def latex(models, subsets):
    lines = [
        r"\begin{tabular}{@{}lrrrrr@{}}", r"\toprule",
        r"Model & $n$ & Exact & F1 & Abst. & HC MAE \\", r"\midrule",
    ]
    for name, stats in models.items():
        hc = subsets[name].get("hc18", {}).get("numeric", {})
        lines.append(
            f"{name} & {stats['n']} & {stats['exact_match']:.3f} & {stats['token_f1']:.3f} & "
            f"{stats['abstained']}/{stats['n']} & {hc.get('mae_mm', float('nan')):.2f} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="gpt-6")
    parser.add_argument("--delivered", default=str(DELIVERED))
    parser.add_argument("--label", default=None, help="display name for the second family")
    args = parser.parse_args()

    paths = {s: HERE / f"{args.model}.{s}.jsonl" for s in ("tool_vqa", "direct_vqa")}
    secondary = {s: load(p) for s, p in paths.items() if p.exists()}
    missing = [s for s, p in paths.items() if not p.exists()]
    if missing:
        print(f"[warn] no rows yet for {missing}")

    delivered = load(args.delivered)
    label = args.label or args.model

    # The delivered prediction dump carries no `source` column; recover it from the fresh
    # run, which answers the identical record set.
    source_by_id = {}
    for rows in secondary.values():
        for row in rows:
            if row.get("source"):
                source_by_id[row["record_id"]] = row["source"]
    for row in delivered:
        row.setdefault("source", source_by_id.get(row["record_id"], row.get("annotation_type", "?")))
    if not source_by_id:
        print("[warn] no `source` metadata available yet; HC subset stats will be empty")

    models = {"qwen3.8-flash (delivered)": headline(delivered)}
    for strategy, rows in secondary.items():
        models[f"{label} ({strategy})"] = headline(rows)

    subsets = {}
    for name, rows in [("qwen3.8-flash (delivered)", delivered)] + [
        (f"{label} ({s})", r) for s, r in secondary.items()
    ]:
        by_source = defaultdict(list)
        for row in rows:
            by_source[row.get("source", "?")].append(row)
        subsets[name] = {
            src: {"headline": headline(sr), "numeric": numeric_stats(sr)}
            for src, sr in by_source.items()
        }

    report = {
        "second_family": label,
        "models": models,
        "per_source": subsets,
        "paired": {},
        "errors": {
            "second_family": {s: sum(1 for r in rows if r.get("error")) for s, rows in secondary.items()},
            "delivered": sum(1 for r in delivered if r.get("error")),
        },
    }
    if "tool_vqa" in secondary:
        report["paired"]["tool_vqa vs delivered, token_f1"] = paired_delta(
            secondary["tool_vqa"], delivered, "token_f1")
        report["paired"]["tool_vqa vs delivered, exact_match"] = paired_delta(
            secondary["tool_vqa"], delivered, "exact_match")
    if "direct_vqa" in secondary and "tool_vqa" in secondary:
        report["paired"]["tool_vqa vs direct_vqa, token_f1"] = paired_delta(
            secondary["tool_vqa"], secondary["direct_vqa"], "token_f1")

    (HERE / f"compare_{args.model}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / f"compare_{args.model}.tex").write_text(latex(models, subsets), encoding="utf-8")

    print(f"{'model':>34} {'n':>5} {'exact':>7} {'f1':>7} {'abst':>8} {'HC MAE':>8}")
    for name, stats in models.items():
        hc = subsets[name].get("hc18", {}).get("numeric", {})
        hc_answered = hc.get("answered")
        hc_text = f"{hc['mae_mm']} (n={hc_answered})" if hc.get("mae_mm") is not None else "n/a"
        print(f"{name:>34} {stats['n']:>5} {stats['exact_match']:>7} {stats['token_f1']:>7} "
              f"{str(stats['abstained']) + '/' + str(stats['n']):>8} {hc_text:>14}")
    print()
    for key, value in report["paired"].items():
        print(f"{key}: delta={value['delta']} ci95={value['ci95']} "
              f"({value['shared_records']} shared records, {value['groups']} groups)")
    print(f"\nwrote {HERE}/compare_{args.model}.json and .tex")


if __name__ == "__main__":
    main()
