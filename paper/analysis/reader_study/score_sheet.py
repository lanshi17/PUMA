"""Score completed reader-study sheets against the AI panel.

`build_sheet.py` produces the blinded instrument and the private key; this script joins the
returned ratings back and reports what the paper needs: agreement between each human rater and
the AI panel, agreement among humans, and whether the attention checks passed.

Run:

  code/pipeline/.venv/bin/python analysis/reader_study/score_sheet.py \\
      --sheets analysis/reader_study/sheet/completed/*.csv

A `--simulate` flag writes an AI-derived sheet so the scoring path can be exercised without a
clinician; the resulting numbers validate the code and are NOT evidence of human agreement.
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEY = HERE / "sheet" / "key.json"


def read_sheet(path):
    import csv
    out = {}
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            item = (row.get("item_id") or "").strip()
            if not item:
                continue
            acc = (row.get("rater_acceptable") or "").strip()
            sem = (row.get("rater_semantic") or "").strip()
            if acc == "" and sem == "":
                continue
            out[item] = {
                "acceptable": int(float(acc)) if acc not in ("", None) else None,
                "semantic": float(sem) if sem not in ("", None) else None,
                "comment": (row.get("comment") or "").strip(),
            }
    return out


def cohen_kappa(pairs):
    """pairs: list of (a, b) integer labels. Returns kappa or None."""
    usable = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(usable)
    if n == 0:
        return None, None, 0
    labels = sorted({x for pair in usable for x in pair})
    observed = sum(1 for a, b in usable if a == b) / n
    expected = 0.0
    for label in labels:
        pa = sum(1 for a, _ in usable if a == label) / n
        pb = sum(1 for _, b in usable if b == label) / n
        expected += pa * pb
    kappa = (observed - expected) / (1 - expected) if expected < 1 else 1.0
    return round(kappa, 4), round(observed, 4), n


def fleiss_kappa(ratings):
    """ratings: list (per item) of lists of integer labels, equal length, no missing."""
    if not ratings:
        return None
    n_items = len(ratings)
    n_raters = len(ratings[0])
    labels = sorted({x for item in ratings for x in item})
    counts = defaultdict(int)
    p_i = []
    for item in ratings:
        tally = [item.count(label) for label in labels]
        counts.update({label: item.count(label) for label in labels})
        p_i.append((sum(c * c for c in tally) - n_raters) / (n_raters * (n_raters - 1)))
    p_bar = sum(p_i) / n_items
    p_e = sum((counts[label] / (n_items * n_raters)) ** 2 for label in labels)
    return round((p_bar - p_e) / (1 - p_e), 4) if p_e < 1 else 1.0


def krippendorff_alpha(units, ordinal=False):
    """units: list of lists of values (>=2 raters). Nominal or ordinal difference."""
    pairs = []
    values = []
    for unit in units:
        for i in range(len(unit)):
            for j in range(i + 1, len(unit)):
                pairs.append((unit[i], unit[j]))
        values.extend(unit)
    n = len(values)
    if not pairs:
        return None
    if ordinal:
        ordered = sorted(set(values))
        rank = {v: i for i, v in enumerate(ordered)}
        counts = {k: sum(1 for v in values if rank[v] == k) for k in range(len(ordered))}

        def delta(a, b):
            lo, hi = sorted((rank[a], rank[b]))
            span = sum(counts[k] for k in range(lo, hi + 1))
            return (span - (counts[lo] + counts[hi]) / 2) ** 2
    else:
        def delta(a, b):
            return 0.0 if a == b else 1.0

    do = sum(delta(a, b) for a, b in pairs) / len(pairs)
    de = 0.0
    for a in values:
        for b in values:
            de += delta(a, b)
    de /= n * n
    return round(1 - do / de, 4) if de > 0 else 1.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default=str(KEY))
    parser.add_argument("--sheets", nargs="*", default=[])
    parser.add_argument("--simulate", action="store_true",
                        help="write and score an AI-derived sheet to exercise this code path")
    parser.add_argument("--out", default=str(HERE / "sheet"))
    args = parser.parse_args()

    key = json.loads(Path(args.key).read_text(encoding="utf-8"))
    items = key["items"]

    if args.simulate:
        import csv
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / "sheet_simulated.csv"
        with path.open("w", encoding="utf-8", newline="") as sink:
            writer = csv.writer(sink)
            writer.writerow(["item_id", "rater_acceptable", "rater_semantic", "comment"])
            attention = set(key["attention_ids"])
            for item_id, item in items.items():
                clinical = item.get("ai_clinical")
                semantic = item.get("ai_semantic")
                if item_id in attention:
                    # a careful rater accepts the gold that was copied into the candidate slot
                    writer.writerow([item_id, 1, 1.0, "simulated"])
                    continue
                writer.writerow([item_id,
                                 "" if clinical is None else int(clinical >= 0.5),
                                 "" if semantic is None else (1.0 if semantic >= 0.75 else 0.5 if semantic >= 0.25 else 0.0),
                                 "simulated"])
        args.sheets = [str(path)]
        print(f"[simulate] wrote {path} -- code-path check only, not human evidence")

    if not args.sheets:
        parser.error("no sheets given (pass --sheets ... or --simulate)")

    sheets = {Path(p).stem: read_sheet(p) for p in args.sheets}
    report = {"key_digest": key["digest"], "counts": key["counts"], "raters": {}, "attention": {}}

    ai_accept = {}
    ai_semantic_bin = {}
    for item_id, item in items.items():
        clinical = item.get("ai_clinical")
        ai_accept[item_id] = None if clinical is None else int(clinical >= 0.5)
        semantic = item.get("ai_semantic")
        ai_semantic_bin[item_id] = None if semantic is None else (1 if semantic >= 0.5 else 0)

    for name, ratings in sheets.items():
        pairs = [(r["acceptable"], ai_accept.get(item_id)) for item_id, r in ratings.items()]
        kappa, observed, n = cohen_kappa(pairs)
        sem_pairs = [(None if r["semantic"] is None else int(r["semantic"] >= 0.5),
                      ai_semantic_bin.get(item_id)) for item_id, r in ratings.items()]
        sem_kappa, sem_observed, sem_n = cohen_kappa(sem_pairs)
        report["raters"][name] = {
            "rated": len(ratings),
            "vs_panel_acceptable": {"kappa": kappa, "observed_agreement": observed, "n": n},
            "vs_panel_semantic_binarised": {"kappa": sem_kappa, "observed_agreement": sem_observed, "n": sem_n},
            "acceptance_rate": round(sum(r["acceptable"] for r in ratings.values()
                                         if r["acceptable"] is not None) /
                                     max(1, sum(1 for r in ratings.values() if r["acceptable"] is not None)), 4),
        }
        attention = key["attention_ids"]
        hits = sum(1 for item_id in attention
                   if item_id in ratings and ratings[item_id]["acceptable"] == 1)
        report["attention"][name] = {"checks": len(attention), "passed": hits,
                                     "pass_rate": round(hits / len(attention), 4) if attention else None}

    shared = sorted(set.intersection(*[set(r) for r in sheets.values()])) if len(sheets) > 1 else []
    if shared:
        matrix = [[r[item_id]["acceptable"] for item_id in shared] for r in sheets.values()]
        complete = [idx for idx in range(len(shared)) if all(m[idx] is not None for m in matrix)]
        units = [[m[idx] for m in matrix] for idx in complete]
        report["inter_rater"] = {
            "raters": len(sheets),
            "items_shared": len(shared),
            "items_scored_by_all": len(complete),
            "fleiss_kappa_acceptable": fleiss_kappa(units),
            "krippendorff_alpha_acceptable": krippendorff_alpha(units),
        }

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)   # --out is a directory; create it if absent
    (out_dir / "reader_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n{'rater':>22} {'rated':>6} {'kappa_acc':>10} {'obs_acc':>8} {'kappa_sem':>10} {'attn':>6}")
    for name, stats in report["raters"].items():
        attn = report["attention"][name]
        print(f"{name:>22} {stats['rated']:>6} {str(stats['vs_panel_acceptable']['kappa']):>10} "
              f"{str(stats['vs_panel_acceptable']['observed_agreement']):>8} "
              f"{str(stats['vs_panel_semantic_binarised']['kappa']):>10} "
              f"{str(attn['passed']) + '/' + str(attn['checks']):>6}")
    if "inter_rater" in report:
        print(f"\ninter-rater: Fleiss kappa {report['inter_rater']['fleiss_kappa_acceptable']}, "
              f"Krippendorff alpha {report['inter_rater']['krippendorff_alpha_acceptable']} "
              f"over {report['inter_rater']['items_scored_by_all']} items")
    print(f"\nwrote {out_dir}/reader_report.json")


if __name__ == "__main__":
    main()
