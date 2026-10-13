"""Validate the paper's claim that the conic chain is metric-neutral.

"The error bound is therefore auditable: feeding the gold contour through the same conic
chain gives median deviation 0.01% (max 0.1%), so end-to-end error is segmentation error."

That sentence had no artifact behind it until this script. It reconstructs the chain --
gold annotation mask -> 512^2 non-uniform resize (the model's own input geometry) ->
morphological closing -> rim pixels -> direct least-squares conic fit -> Ramanujan
perimeter x pixel size -- and compares the result with the challenge's gold HC.

The resize is not optional: skipping it stretches x and y by different factors and the
same code then reports ~36% deviation, which is an artifact of the probe, not a finding.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code" / "pipeline"))
from puma_data.train_hc18 import mask_to_head_golds  # noqa: E402

RAW = ROOT / "code" / "data" / "raw" / "hc18"
TRAIN = RAW / "extracted" / "training_set"
CSV = RAW / "training_set_pixel_size_and_HC.csv"


def main() -> int:
    meta = {r["filename"]: r for r in csv.DictReader(CSV.open())}
    devs = []
    for path in sorted(TRAIN.glob("*_HC_Annotation.png")):
        name = path.name.replace("_HC_Annotation.png", "_HC.png")
        if name not in meta:
            continue
        row = meta[name]
        gold, spacing = float(row["head circumference (mm)"]), float(row["pixel size"])
        mask = Image.open(path).convert("L").resize((512, 512), Image.NEAREST)
        found = mask_to_head_golds(
            (np.array(mask) > 127).astype(np.float32),
            {"image": str(TRAIN / name), "pixel_size": spacing},
        )
        if found and found[0][0]:
            devs.append(abs(found[0][0] - gold) / gold * 100.0)

    d = np.array(devs)
    report = {
        "n": int(d.size),
        "median_deviation_pct": round(float(np.median(d)), 4),
        "max_deviation_pct": round(float(d.max()), 4),
        "mean_deviation_pct": round(float(d.mean()), 4),
        "claim": "median 0.01%, max 0.1%",
    }
    out = Path(__file__).resolve().parent / "conic_roundtrip.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    for k, v in report.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
