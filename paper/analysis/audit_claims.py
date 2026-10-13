"""Audit that every reported claim has an artifact and every artifact reached the PDFs.

Two failure modes this guards against, both of which actually happened in this project:

  1. A claim in the paper with no artifact behind it (an untraceable "external flagship"
     baseline that read 108.4 mm and existed in no file anywhere).
  2. An artifact produced but never integrated (the FETAL_PLANES_DB external cohort ran
     for an hour, was written up in the hand-off notes, and appeared in none of the three
     PDFs until round 26).

Plain full-precision grep produces mostly false alarms, because papers round numbers,
convert them to differences, or change units. So a value counts as present if the text
contains it at 3, 2 or 1 significant figures -- and a "missing" verdict is a prompt to
look, not proof of absence.

Run: python3 analysis/audit_claims.py
Exit status is 1 if any required value is missing from a version that should carry it.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "paper"
ANALYSIS = ROOT / "analysis"

# version -> whether this version is expected to carry the long-form statistical material
VERSIONS = {
    "main": False,      # MICCAI, 8 pages of body: the significance paragraph does not fit
    "tmi": True,
    "journal": True,
}

# id -> (artifact path, JSON pointer-ish extractor, short description, must appear in long form only)
def _load(rel):
    path = ANALYSIS / rel
    if not path.exists():
        return None
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(path.read_text(encoding="utf-8"))


ARTIFACTS = {
    "unseen": ("unseen/unseen_behaviour_report.json", "HC18 335 unseen images"),
    "forced": ("external/gpt-6.forced.summary.json", "forced-answer condition"),
    "external": ("external/gpt-6.external.summary.json", "FETAL_PLANES_DB external cohort"),
    "paired": ("stats/paired_tests.json", "paired significance tests"),
    "gate": ("gate_frontier.json", "gate frontier over the 999 labelled images"),
    "ablation": ("../code/data/analysis/hc18-unet/train_report-v1.json", "v1 recipe"),
    "ablation_v2": ("../code/data/analysis/hc18-unet-occ-rim/train_report.json", "v2 recipe"),
    "audit": ("refreeze/tau_cost.json", "two-split frozen table, tau cost, calibration bounds"),
    "failures": ("refreeze/runs/fig_failures.json", "the two catastrophic cases"),
    "sub50": ("sub50_breakdown.json", "whole-cohort sub-50 mm defect breakdown"),
    "benchmark": ("benchmark_table.json", "benchmark table, both blocks and the offline replay"),
}

# The conic round-trip (conic_roundtrip.json) is deliberately NOT registered: the paper quotes
# it as a rounded, deliberately loose bound ("0.01%", "max 0.1%") against a measured 0.0068%/
# 0.0587%, so no text probe can see it. It is verified by running analysis/conic_roundtrip.py.
#
# Large integer counts are printed in LaTeX as 98{,}607, so a plain-text probe cannot see them;
# registering them would produce exactly the false "missing" verdicts this script exists to avoid.


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def variants(value: float):
    """Representations of a number a paper might plausibly print."""
    out = []
    for digits in (3, 2, 1):
        s = f"%.{digits}g" % value
        for cand in (s, s.replace("e-0", "e-"), s.lstrip("0") if s.startswith("0.") else s):
            if cand and cand not in out:
                out.append(cand)
    # Papers also print fixed-decimal forms: a bound of 0.0702 is written "0.070",
    # which the significant-figure forms above never generate (they stop at "0.07",
    # and the trailing digit then trips the (?![\d]) guard).
    if abs(value) != int(abs(value)):
        for decimals in (1, 2, 3):
            cand = f"%.{decimals}f" % value
            if cand not in out:
                out.append(cand)
    else:
        # Significant-figure formatting turns 1424 into "1.42e+03"; an integer count
        # is printed plainly (optionally with a thousands separator, stripped by the
        # caller), so register that form too.
        for cand in (str(int(value)), f"{int(value):,}"):
            if cand not in out:
                out.append(cand)
    return out


def _sig_digits(cand: str) -> int:
    digits = cand.lstrip("+-").replace(".", "").replace("e+0", "").lstrip("0")
    return len(digits)


def present(text: str, value: float) -> bool:
    """True if the value appears, allowing for rounding and for percent presentation.

    A rate of 0.1935 may legitimately be printed as "0.194", "19.4%" or "19%". Searching only
    the fractional form produces false "missing" verdicts -- the trap that led to this script.

    Two guards keep the opposite error out, because an audit that reports a false "ok" is worse
    than no audit at all:

    * a candidate must carry at least two significant digits. Without this, ``variants(0.0068)``
      reaches ``"0.7"`` through the percent path and silently matches the gate constant
      ``c >= 0.7`` printed elsewhere in the paper -- a false "ok" that was live until this fix.
    * the percent form must be followed by a literal ``%``, so a bare ``0.7`` cannot pass for
      ``0.68%``.
    """
    plain = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 1,424 -> 1424
    for haystack in (text, plain) if plain != text else (text,):
        for cand in variants(value):
            if _sig_digits(cand) >= 2 and re.search(
                r"(?<![\d.])" + re.escape(cand) + r"\s*\\?%?(?![\d])", haystack
            ):
                return True
    if 0.0 < value < 1.0:
        for cand in variants(value * 100.0):
            if _sig_digits(cand) >= 2 and re.search(
                r"(?<![\d.])" + re.escape(cand) + r"\s*\\?%(?![\d])", text
            ):
                return True
    return False


def collect():
    """(id, value, description, long_form_only) tuples drawn from the artifacts on disk."""
    rows = []

    unseen = _load(ARTIFACTS["unseen"][0])
    if unseen:
        for op in unseen.get("operating_points", []):
            # the 8-page MICCAI version reports only the delivered operating point (25 mm);
            # the corrected 50 mm floor is long-form material
            if op["floor_mm"] != 25.0:
                continue  # the papers print the delivered 25 mm point only
            rows.append(("unseen", op["coverage"], f"unseen coverage @{op['floor_mm']:g}mm", False))
            # the sub-50mm collapse rate was dropped from the paper when the audit
            # discussion was rewritten; it is no longer a claimed value

    forced = _load(ARTIFACTS["forced"][0])
    if forced:
        for key, desc, long_only in (
            ("mae_mm", "forced-answer MAE", False),
            ("gross_rate", "forced-answer gross-error rate", False),
        ):
            if forced.get(key) is not None:
                rows.append(("forced", forced[key], desc, long_only))

    ext = _load(ARTIFACTS["external"][0])
    if ext:
        for strategy, res in (ext.get("results") or {}).items():
            if isinstance(res, dict) and res.get("exact_match") is not None:
                rows.append(("external", res["exact_match"],
                             f"external exact match ({strategy})", True))

    gate = _load(ARTIFACTS["gate"][0])
    if gate:
        # The paper keeps only the whole-cohort defect sentence ("45 readings below
        # 50 mm ... account for 44 of 53 gross errors"); the replay rows themselves
        # were removed from the frozen-test table during the audit rewrite.
        d = gate.get("delivered_at_0.7") or {}
        if d.get("gross_ge7mm") is not None:
            rows.append(("gate", float(d["gross_ge7mm"]), "whole-cohort gross errors @25mm", False))
        # The replay rows themselves left the paper; only the defect sentence remains,
        # and the 45/44/53 breakdown it quotes is produced by analysis/sub50_breakdown.py.

    sub50 = _load(ARTIFACTS["sub50"][0])
    if sub50:
        below = sub50.get("below_50mm") or {}
        if below.get("count") is not None:
            rows.append(("sub50", float(below["count"]), "sub-50 mm readings with c>=0.7", False))
        if below.get("gross") is not None:
            rows.append(("sub50", float(below["gross"]), "gross errors among the sub-50 mm readings", False))
        if sub50.get("gross_ge7mm") is not None:
            rows.append(("sub50", float(sub50["gross_ge7mm"]), "whole-cohort gross errors @25mm", False))

    abl = _load(ARTIFACTS["ablation"][0])
    if abl:
        # tab:ablation was removed to make room for the failure figure; the text keeps
        # the v1 reference point and the v2 numbers, the latter from the v2 report.
        v = abl.get("validation_final") or {}
        if v.get("mae_mm") is not None:
            rows.append(("ablation", float(v["mae_mm"]), "v1 recipe MAE", False))
    abl2 = _load(ARTIFACTS["ablation_v2"][0])
    if abl2:
        v2 = abl2.get("validation_final") or {}
        for key, desc in (("mae_mm", "v2 recipe MAE"), ("median_ae_mm", "v2 recipe median AE")):
            if v2.get(key) is not None:
                rows.append(("ablation_v2", float(v2[key]), desc, False))

    audit = _load(ARTIFACTS["audit"][0])
    if audit:
        sweep = audit.get("l_sweep") or {}
        cost = audit.get("tau_cost") or {}
        bounds = audit.get("calibration_bounds") or {}
        for label in ("split 1", "split 2"):
            s50 = (sweep.get(label) or {}).get("L50") or {}
            s55 = (sweep.get(label) or {}).get("L55") or {}
            s70 = (sweep.get(label) or {}).get("L70") or {}
            for entry, key, desc in ((s50, "worst", "worst-case error, L=50"),
                                     (s55, "worst", "worst-case error, L=55"),
                                     (s70, "mae_mean", "MAE at L=70"),
                                     (s70, "coverage_mean", "coverage at L=70")):
                if entry.get(key) is not None:
                    value = float(entry[key]) * 100 if key == "coverage_mean" else float(entry[key])
                    rows.append(("audit", round(value, 4) if key == "coverage_mean" else value,
                                 f"{label} {desc}", False))
            if (cost.get(label) or {}).get("cost_points") is not None:
                rows.append(("audit", float(cost[label]["cost_points"]),
                             f"{label} coverage cost of suppressing via tau", False))
        l50 = [p["bound"] for part in (bounds.get("L50") or {}).values() for p in part]
        l70 = [p["bound"] for part in (bounds.get("L70") or {}).values() for p in part]
        # the paper prints these bounds to three decimals
        for value, desc in ((min(l50), "smallest L=50 calibration bound"),
                            (max(l50), "largest L=50 calibration bound"),
                            *[(p["bound"], f"L=70 split-2 calibration bound ({i + 1})")
                              for i, p in enumerate((bounds.get("L70") or {}).get("split 2", []))]):
            rows.append(("audit", round(float(value), 3), desc, False))

    bench = _load(ARTIFACTS["benchmark"][0])
    if bench:
        # Only two-decimal-or-better values are registered: single digits and zeros would
        # match any page of text and turn this audit into a rubber stamp.
        for name, a in (bench.get("block_a") or {}).items():
            for key, desc in (("hc_mae_mm", "HC MAE"), ("plane_accuracy", "plane accuracy"),
                              ("hc_answered", "HC answered"), ("tokens_k", "run tokens (k)"),
                              ("latency_s", "run latency (s)")):
                value = a.get(key)
                if value and float(value) >= 10:
                    rows.append(("benchmark", float(value), f"{name} {desc}", False))
        for name, a in (bench.get("block_b") or {}).items():
            for key, desc in (("hc_mae_mm", "HC MAE"), ("hc_median_mm", "HC median"),
                              ("plane_accuracy", "plane accuracy"), ("hc_answered", "HC answered"),
                              ("tokens_k", "run tokens (k)"), ("latency_s", "run latency (s)")):
                value = a.get(key)
                if value and float(value) >= 10:
                    rows.append(("benchmark", float(value), f"{name} {desc}", False))
        for c in bench.get("block_c") or []:
            for key, desc in (("hc_answered", "HC answered"), ("hc_mae_mm", "HC MAE"),
                              ("hc_median_mm", "HC median")):
                value = c.get(key)
                if value and float(value) >= 10:
                    rows.append(("benchmark", float(value),
                                 f"offline replay L={c['lower_mm']:.0f} {desc}", False))

    failures = _load(ARTIFACTS["failures"][0])
    if failures:
        for case in failures:
            rows.append(("failures", float(case["recovered_hc_mm"]),
                         f"accepted fit, {case['image']}", False))

    return rows


def main() -> int:
    texts = {}
    for name in VERSIONS:
        pdf = PAPER / f"{name}.pdf"
        if not pdf.exists():
            print(f"!! {pdf} missing -- build it first")
            return 1
        texts[name] = _norm(subprocess.run(["pdftotext", str(pdf), "-"],
                                           capture_output=True, text=True).stdout)

    rows = collect()
    if not rows:
        print("!! no artifacts found -- nothing to audit")
        return 1

    failures = []
    print(f"{'artifact':10s} {'value':>10s}  {'paper presence':22s} description")
    for group, value, desc, long_only in rows:
        marks = []
        for name, wants_long in VERSIONS.items():
            expected = (not long_only) or wants_long
            found = present(texts[name], value)
            if expected and not found:
                marks.append(f"{name}:MISSING")
                failures.append((group, value, desc, name))
            else:
                marks.append(f"{name}:{'ok' if found else '--'}")
        print(f"{group:10s} {value:>10.4g}  {' '.join(marks):22s} {desc}")

    print()
    if failures:
        print(f"{len(failures)} required value(s) absent -- check whether the claim was dropped or reworded:")
        for group, value, desc, name in failures:
            print(f"  - [{group}] {desc} ({value:.4g}) not found in {name}")
        return 1
    print("all registered artifact values appear in every version expected to carry them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
