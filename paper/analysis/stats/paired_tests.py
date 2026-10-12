"""Paired significance tests and multiplicity control for the strategy benchmark.

Table 2 currently reports paired differences with group-bootstrap confidence intervals but
no significance tests and no adjustment for the number of comparisons. A journal review will
ask for both: with four strategies there are six pairs, and six unadjusted intervals is a
family-wise error problem.

This script recomputes the paired comparisons from the stored predictions and adds:

  * McNemar's exact test on exact match (the paired binary endpoint);
  * Wilcoxon signed-rank on token-F1 (the paired continuous endpoint, no normality assumed);
  * Holm--Bonferroni adjustment across the six strategy pairs;
  * the same treatment for the cross-family replication pairs.

It is pure recomputation -- no API calls, no model, no randomness beyond the fixed bootstrap
seed already used by `puma.scoring`.

Run: code/pipeline/.venv/bin/python analysis/stats/paired_tests.py
"""

import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent / "code"
sys.path.insert(0, str(ROOT / "pipeline"))

from puma.scoring import group_bootstrap  # noqa: E402

PRED = ROOT / "data/experiments/predictions"
BENCH = PRED / "89d79bf1a7ac402692c5a6c0d50c0360.jsonl"
DELIVERED = PRED / "983641605e394c9f90adc2643c04e4db.jsonl"


def load(path):
    by = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        by.setdefault(row.get("strategy"), {})[row["record_id"]] = row
    return by


def mcnemar_exact(a, b):
    """Exact McNemar: two-sided binomial test on the discordant pairs."""
    from scipy.stats import binomtest

    b01 = sum(1 for k in a if a[k]["exact_match"] and not b[k]["exact_match"])
    b10 = sum(1 for k in a if not a[k]["exact_match"] and b[k]["exact_match"])
    n = b01 + b10
    if n == 0:
        return {"a_only": b01, "b_only": b10, "n_discordant": 0, "p": 1.0}
    return {"a_only": b01, "b_only": b10, "n_discordant": n,
            "p": round(binomtest(b01, n, 0.5).pvalue, 5)}


def wilcoxon(a, b):
    from scipy.stats import wilcoxon as wz

    diffs = [a[k]["token_f1"] - b[k]["token_f1"] for k in a]
    if all(d == 0 for d in diffs):
        return {"statistic": None, "p": 1.0, "n_nonzero": 0}
    stat = wz(diffs, zero_method="wilcox")
    return {"statistic": float(stat.statistic), "p": round(float(stat.pvalue), 5),
            "n_nonzero": sum(1 for d in diffs if d != 0)}


def holm(pvals):
    """Holm--Bonferroni adjusted p-values, returned in the input order."""
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    adjusted = [0.0] * len(pvals)
    running = 0.0
    for rank, index in enumerate(order):
        value = min(1.0, (len(pvals) - rank) * pvals[index])
        running = max(running, value)
        adjusted[index] = round(running, 5)
    return adjusted


def compare(by, label):
    strategies = sorted(by)
    pairs = list(itertools.combinations(strategies, 2))
    out = []
    for a_name, b_name in pairs:
        a, b = by[a_name], by[b_name]
        common = sorted(set(a) & set(b))
        a, b = {k: a[k] for k in common}, {k: b[k] for k in common}
        rows = [{"group_id": a[k].get("group_id"), "delta": a[k]["token_f1"] - b[k]["token_f1"],
                 "token_f1": a[k]["token_f1"]} for k in common]
        bootstrap = group_bootstrap(rows, key="delta") or [float("nan"), float("nan")]
        delta = sum(r["delta"] for r in rows) / len(rows)
        out.append({
            "comparison": f"{a_name} - {b_name}",
            "n_paired": len(common),
            "delta_f1": round(delta, 4),
            "delta_f1_ci95": [round(bootstrap[0], 4), round(bootstrap[1], 4)],
            "mcnemar": mcnemar_exact(a, b),
            "wilcoxon": wilcoxon(a, b),
        })
    mc = holm([row["mcnemar"]["p"] for row in out])
    wx = holm([row["wilcoxon"]["p"] for row in out])
    for row, m, w in zip(out, mc, wx):
        row["mcnemar"]["p_holm"] = m
        row["wilcoxon"]["p_holm"] = w
    return {"family": label, "strategies": strategies, "n_comparisons": len(pairs), "comparisons": out}


def main():
    by = load(BENCH)
    result = {"benchmark": compare(by, "200-question paired strategy benchmark (4 strategies, 6 pairs)")}

    cross = {}
    delivered = load(DELIVERED)
    for path in sorted((HERE.parent / "crossfamily").glob("gpt-6.*.jsonl")):
        strategy = path.name.split(".")[1]
        rows = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if "exact_match" in row:
                    rows[row["record_id"]] = row
        if rows:
            cross[strategy] = rows
    if "tool_vqa" in cross and "direct_vqa" in cross:
        cross["delivered_tool_vqa"] = delivered["tool_vqa"]
        result["cross_family"] = compare(cross, "cross-family replication (gpt-6, 200 questions)")

    (HERE / "paired_tests.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                            encoding="utf-8")

    lines = ["% generated by analysis/stats/paired_tests.py", "\\begin{tabular}{lrrrr}", "\\toprule",
             "Comparison & $\\Delta$F1 & 95\\% CI & McNemar $p$ & Holm $p$ \\\\", "\\midrule"]
    for row in result["benchmark"]["comparisons"]:
        lines.append(f"{row['comparison'].replace('_', chr(92)+'textunderscore ')} & "
                     f"{row['delta_f1']:+.3f} & "
                     f"[{row['delta_f1_ci95'][0]:.3f}, {row['delta_f1_ci95'][1]:.3f}] & "
                     f"{row['mcnemar']['p']:.4f} & {row['mcnemar']['p_holm']:.4f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (HERE / "paired_tests.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for family in ("benchmark", "cross_family"):
        if family not in result:
            continue
        print(f"\n== {result[family]['family']} ==")
        for row in result[family]["comparisons"]:
            print(f"  {row['comparison']:34s} n={row['n_paired']:3d} "
                  f"dF1={row['delta_f1']:+.3f} [{row['delta_f1_ci95'][0]:+.3f},{row['delta_f1_ci95'][1]:+.3f}] "
                  f"McNemar p={row['mcnemar']['p']:.4f} Holm={row['mcnemar']['p_holm']:.4f} "
                  f"Wilcoxon p={row['wilcoxon']['p']:.4f} Holm={row['wilcoxon']['p_holm']:.4f}")
    print("\nwrote analysis/stats/paired_tests.json + .tex")


if __name__ == "__main__":
    main()
