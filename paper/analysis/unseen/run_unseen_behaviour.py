"""Behaviour of the delivered tool on 335 images it has provably never seen.

The whole-cohort audit in the paper re-scores the 999 labelled HC18 images, and the delivered
weights trained on 736 of them. That is the paper's main weakness and this session could not
remove it (retraining needs a GPU).

There is, however, one part of HC18 that no component has ever touched: the 335 images of the
**official test set**. They carry pixel spacing but no gold, so accuracy cannot be computed.
What *can* be computed is behaviour:

  * how often the tool produces an admissible observation at all (coverage),
  * whether the collapsed-component failure mode (a small component with high ring
    completeness, i.e. a plausible-looking blob that is not the skull) appears at the same
    rate as in the labelled cohort,
  * how the distribution of measured head circumferences compares.

Distribution of *outputs* is not accuracy, and this script never claims otherwise: there is no
gold, so nothing here is scored. It is a stability check on genuinely unseen data.

Run: code/pipeline/.venv/bin/python analysis/unseen/run_unseen_behaviour.py
"""

import csv
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
sys.path.insert(0, str(ROOT / "pipeline"))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image as PILImage  # noqa: E402

from puma.measure_tool import _EXTRA_VIEWS  # noqa: E402
from puma_data.train_hc18 import (  # noqa: E402
    IMAGE_SIZE,
    build_model,
    load_pair,
    mask_to_head_golds,
    predict_mask,
    resize_pair,
    to_tensor,
)

DATA = ROOT / "data"
PLAUSIBLE = (25.0, 450.0)      # delivered floor
FIXED_FLOOR = 50.0             # the floor the paper argues for
MIN_COVERAGE = 0.7
COLLAPSE_MM = 50.0


def shift_crop(image, dx, dy, scale):
    if scale != 1.0:
        size = max(64, int(IMAGE_SIZE * scale))
        pil = PILImage.fromarray((image * 255.0).astype(np.uint8)).resize((size, size), PILImage.LANCZOS)
        arr = np.asarray(pil, dtype=np.float32) / 255.0
        if size >= IMAGE_SIZE:
            start = (size - IMAGE_SIZE) // 2
            image = arr[start:start + IMAGE_SIZE, start:start + IMAGE_SIZE]
        else:
            off = (IMAGE_SIZE - size) // 2
            canvas = np.zeros((IMAGE_SIZE, IMAGE_SIZE), dtype=np.float32)
            canvas[off:off + size, off:off + size] = arr
            image = canvas
    if dx or dy:
        canvas = np.zeros_like(image)
        ys, ye = max(0, dy), min(IMAGE_SIZE, IMAGE_SIZE + dy)
        xs, xe = max(0, dx), min(IMAGE_SIZE, IMAGE_SIZE + dx)
        canvas[ys:ye, xs:xe] = image[max(0, -dy):max(0, -dy) + ye - ys, max(0, -dx):max(0, -dx) + xe - xs]
        image = canvas
    return image


def eligible(items, floor=PLAUSIBLE[0]):
    return [x for x in items if floor <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= MIN_COVERAGE]


def build_index():
    index = {}
    with (DATA / "raw/hc18/test_set_pixel_size.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            name = (row.get("filename") or "").strip()
            try:
                pixel_size = float(row.get("pixel size"))
            except (TypeError, ValueError):
                continue
            path = DATA / "raw/hc18/extracted/test_set" / name
            if name and path.is_file():
                index[name] = {"image": path, "annotation": path, "pixel_size": pixel_size,
                               "split": "official_test_unlabeled", "examination": f"test_set:{Path(name).stem}"}
    return index


def summarise(rows, floor, label):
    adopted = [r for r in rows if eligible(r["single_view"], floor)]
    hcs = [c["hc_mm"] for r in adopted for c in eligible(r["single_view"], floor)]
    collapsed = [h for h in hcs if h < COLLAPSE_MM]
    return {
        "operating_point": label,
        "floor_mm": floor,
        "n_images": len(rows),
        "adopted": len(adopted),
        "coverage": round(len(adopted) / len(rows), 4) if rows else None,
        "min_hc_mm": round(min(hcs), 2) if hcs else None,
        "p1_hc_mm": round(float(np.percentile(hcs, 1)), 2) if hcs else None,
        "median_hc_mm": round(float(np.median(hcs)), 2) if hcs else None,
        "p99_hc_mm": round(float(np.percentile(hcs, 99)), 2) if hcs else None,
        "max_hc_mm": round(max(hcs), 2) if hcs else None,
        "below_50mm": len(collapsed),
        "below_50mm_rate": round(len(collapsed) / len(hcs), 4) if hcs else None,
    }


def main():
    out_path = HERE / "unseen_test_observations.jsonl"
    done = set()
    if out_path.exists():
        for line in out_path.open(encoding="utf-8"):
            done.add(json.loads(line)["image"])
        print(f"resuming, {len(done)} rows already present", flush=True)

    model = build_model(pretrained=False)
    checkpoint = torch.load(DATA / "analysis/hc18-unet/weights.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    print("weights meta:", json.dumps(checkpoint.get("meta", {}))[:200], flush=True)

    index = build_index()
    keys = sorted(index)
    print(f"{len(keys)} official-test images, {len(keys) - len(done)} to do", flush=True)

    started = time.time()
    with out_path.open("a", encoding="utf-8") as sink:
        for n, key in enumerate(keys, 1):
            if key in done:
                continue
            entry = index[key]
            path = entry["image"]
            base = {"image": path, "pixel_size": entry["pixel_size"]}
            mask = predict_mask(model, {**base, "annotation": path}, "cpu")
            single = [{"hc_mm": round(p, 2), "coverage": round(c, 3)}
                      for p, c in mask_to_head_golds(mask, base) if p is not None]

            views, triggered = [], not eligible(single)
            if triggered:
                image, _ = resize_pair(*load_pair({"image": path, "annotation": path}))
                with torch.no_grad():
                    for (dx, dy), scale in _EXTRA_VIEWS:
                        logits = model(to_tensor(shift_crop(image, dx, dy, scale)).unsqueeze(0))["out"][:, 0]
                        view_mask = (torch.sigmoid(logits) > 0.5).cpu().numpy()[0]
                        for p, c in mask_to_head_golds(view_mask, base):
                            if p is not None:
                                views.append({"hc_mm": round(p / scale, 2), "coverage": round(c, 3),
                                              "view": f"{dx},{dy},{scale}"})

            sink.write(json.dumps({
                "image": key, "examination": entry["examination"], "split": entry["split"],
                "pixel_size": entry["pixel_size"], "golds": None,
                "single_view": single, "views_triggered": triggered, "views": views,
            }, ensure_ascii=False) + "\n")
            if n % 50 == 0:
                sink.flush()
                print(f"{n}/{len(keys)} elapsed {time.time() - started:.0f}s", flush=True)
    print("done in %.0fs" % (time.time() - started), flush=True)

    rows = [json.loads(line) for line in out_path.open(encoding="utf-8")]
    report = {
        "cohort": "HC18 official test set, 335 unlabelled images; never used for training, "
                  "model selection, calibration, or any reported number",
        "gold": None,
        "scored": False,
        "note": "No gold exists for this split, so nothing here is an accuracy claim. "
                "This is a behavioural stability check only.",
        "six_view_trigger_rate": round(sum(1 for r in rows if r["views_triggered"]) / len(rows), 4),
        "operating_points": [
            summarise(rows, 25.0, "delivered (25 mm floor)"),
            summarise(rows, 50.0, "corrected (50 mm floor)"),
        ],
    }

    # same two operating points on the labelled cohort, for a like-for-like rate comparison
    labelled_path = PAPER_ROOT / "analysis/hc18_observations.jsonl"
    if labelled_path.exists():
        lab = [json.loads(line) for line in labelled_path.open(encoding="utf-8")]
        report["labelled_reference"] = {
            "cohort": "HC18 999 labelled images (segmenter trained on 736 of them)",
            "operating_points": [
                summarise(lab, 25.0, "delivered (25 mm floor)"),
                summarise(lab, 50.0, "corrected (50 mm floor)"),
            ],
        }

    (HERE / "unseen_behaviour_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
