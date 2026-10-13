"""Back the whole-cohort defect sentence with an artifact.

The paper states, in the paragraph that motivates the audit:

    "among 999 labelled images, 45 readings below 50 mm with completeness
     c >= 0.7 account for 44 of 53 gross errors"

Those three figures (45 / 44 / 53) previously existed only as prose in
analysis/GATE_DEFECT.md; gate_frontier.json does not break the gross errors down
by measurement size, so no script produced them. This script does, using the same
delivered rule and the same gold convention as gate_frontier.py, and writes the
result next to it.

Run:  code/pipeline/.venv/bin/python analysis/sub50_breakdown.py
Out:  analysis/sub50_breakdown.json
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "refreeze"))

from dump_observations import PLAUSIBLE  # noqa: E402

DUMP = HERE / "hc18_observations.jsonl"
OUT = HERE / "sub50_breakdown.json"
TAU = 0.70
DELIVERED_LOWER_MM = 25.0
GROSS_MM = 7.0
SUB50_MM = 50.0


def gold(row: dict) -> float | None:
    golds = row.get("golds") or []
    return golds[0] if len(golds) == 1 else None


def pick(pool: list[dict], tau: float, lower_mm: float):
    ok = [x for x in pool if lower_mm <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= tau]
    return max(ok, key=lambda x: x["hc_mm"]) if ok else None


def select(row: dict, tau: float, lower_mm: float):
    hit = pick(row.get("single_view") or [], tau, lower_mm)
    if hit is None and row.get("views_triggered"):
        hit = pick(row.get("views") or [], tau, lower_mm)
    return hit


def main() -> None:
    rows = [json.loads(line) for line in DUMP.open(encoding="utf-8") if line.strip()]
    answered = []
    for row in rows:
        hit = select(row, TAU, DELIVERED_LOWER_MM)
        reference = gold(row)
        if hit and reference is not None:
            answered.append({"hc_mm": hit["hc_mm"], "coverage": hit["coverage"],
                             "error_mm": abs(hit["hc_mm"] - reference)})

    gross = [a for a in answered if a["error_mm"] >= GROSS_MM]
    below = [a for a in answered if a["hc_mm"] < SUB50_MM]
    below_gross = [a for a in below if a["error_mm"] >= GROSS_MM]
    report = {
        "dump": str(DUMP.relative_to(HERE.parent)),
        "rule": {"tau": TAU, "lower_mm": DELIVERED_LOWER_MM, "upper_mm": PLAUSIBLE[1]},
        "images": len(rows),
        "answered": len(answered),
        "gross_ge7mm": len(gross),
        "below_50mm": {
            "count": len(below),
            "gross": len(below_gross),
            "mae_mm": round(sum(a["error_mm"] for a in below) / len(below), 1) if below else None,
            "share_of_all_gross": f"{len(below_gross)}/{len(gross)}",
        },
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
