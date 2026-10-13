"""Dump per-image deterministic tool observations over all labelled HC18 images.

Output: analysis/hc18_observations.jsonl, one row per image:
  {image, examination, split, pixel_size, golds,
   single_view: [{hc_mm, coverage}],            # every ring component, all thresholds
   views_triggered: bool,                       # delivered trigger: no single-view candidate passes the gate
   views: [{hc_mm, coverage, view}]}            # all eligible view candidates when triggered

The delivered system is exactly reproducible from this file:
  eligible(x) = x.hc_mm in [25,450] and x.coverage >= 0.7
  selected = eligible(single_view) or (views_triggered ? eligible(views) : [])
Run:  code/pipeline/.venv/bin/python analysis/dump_observations.py
"""

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "pipeline"))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image as PILImage  # noqa: E402

from puma.measure_tool import _EXTRA_VIEWS  # noqa: E402
from puma_data.train_hc18 import (  # noqa: E402
    IMAGE_SIZE,
    build_model,
    hc18_image_index,
    load_pair,
    mask_to_head_golds,
    predict_mask,
    resize_pair,
    to_tensor,
)

PLAUSIBLE = (25.0, 450.0)
MIN_COVERAGE = 0.7


def shift_crop(image: np.ndarray, dx: int, dy: int, scale: float) -> np.ndarray:
    if scale != 1.0:
        size = max(64, int(IMAGE_SIZE * scale))
        pil = PILImage.fromarray((image * 255.0).astype(np.uint8)).resize((size, size), PILImage.LANCZOS)
        arr = np.asarray(pil, dtype=np.float32) / 255.0
        if size >= IMAGE_SIZE:
            start = (size - IMAGE_SIZE) // 2
            image = arr[start : start + IMAGE_SIZE, start : start + IMAGE_SIZE]
        else:
            off = (IMAGE_SIZE - size) // 2
            canvas = np.zeros((IMAGE_SIZE, IMAGE_SIZE), dtype=np.float32)
            canvas[off : off + size, off : off + size] = arr
            image = canvas
    if dx or dy:
        canvas = np.zeros_like(image)
        ys, ye = max(0, dy), min(IMAGE_SIZE, IMAGE_SIZE + dy)
        xs, xe = max(0, dx), min(IMAGE_SIZE, IMAGE_SIZE + dx)
        canvas[ys:ye, xs:xe] = image[max(0, -dy) : max(0, -dy) + ye - ys, max(0, -dx) : max(0, -dx) + xe - xs]
        image = canvas
    return image


def eligible(items):
    return [x for x in items if PLAUSIBLE[0] <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= MIN_COVERAGE]


def main() -> None:
    out_path = HERE / "hc18_observations.jsonl"
    done = set()
    if out_path.exists():
        for line in out_path.open(encoding="utf-8"):
            done.add(json.loads(line)["image"])
        print(f"resuming, {len(done)} rows already present", flush=True)

    model = build_model(pretrained=False)
    checkpoint = torch.load(DATA / "analysis/hc18-unet/weights.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    print("weights meta:", json.dumps(checkpoint.get("meta", {}))[:300], flush=True)

    index = hc18_image_index(DATA)
    keys = sorted(index)
    print(f"{len(keys)} labelled images, {len(keys) - len(done)} to do", flush=True)

    started = time.time()
    with out_path.open("a", encoding="utf-8") as sink:
        for n, key in enumerate(keys, 1):
            if key in done:
                continue
            entry = index[key]
            path = Path(entry["image"])
            pixel_size = entry.get("pixel_size")
            base = {"image": path, "pixel_size": pixel_size}

            mask = predict_mask(model, {**base, "annotation": path}, "cpu")
            single = [
                {"hc_mm": round(p, 2), "coverage": round(c, 3)}
                for p, c in mask_to_head_golds(mask, base)
                if p is not None
            ]

            views = []
            triggered = not eligible(single)
            if triggered:
                image, _ = resize_pair(*load_pair({"image": path, "annotation": path}))
                with torch.no_grad():
                    for (dx, dy), scale in _EXTRA_VIEWS:
                        logits = model(to_tensor(shift_crop(image, dx, dy, scale)).unsqueeze(0))["out"][:, 0]
                        view_mask = (torch.sigmoid(logits) > 0.5).cpu().numpy()[0]
                        for p, c in mask_to_head_golds(view_mask, base):
                            if p is None:
                                continue
                            views.append(
                                {"hc_mm": round(p / scale, 2), "coverage": round(c, 3), "view": f"{dx},{dy},{scale}"}
                            )

            row = {
                "image": key,
                "examination": entry.get("examination"),
                "split": entry.get("split"),
                "pixel_size": pixel_size,
                "golds": entry.get("golds"),
                "single_view": single,
                "views_triggered": triggered,
                "views": views,
            }
            sink.write(json.dumps(row, ensure_ascii=False) + "\n")
            if n % 50 == 0:
                sink.flush()
                rate = (time.time() - started) / max(1, n - len(done) if False else n)
                print(f"{n}/{len(keys)} elapsed {time.time() - started:.0f}s", flush=True)
    print("done in %.0fs" % (time.time() - started), flush=True)


if __name__ == "__main__":
    main()
