"""Evaluate the frozen tool pipeline on a pre-registered partition.

Writes one row per image with *every* ring candidate (hc_mm, coverage) from the
single view and, when the single view yields nothing eligible, from the six fallback
views. Thresholds are applied afterwards by freeze_analysis.py, so the same dump
supports both gate derivation on `calibration` and the one-shot report on `frozen_test`.

Run:
  code/pipeline/.venv/bin/python analysis/refreeze/eval_tool.py \
      --tag seed-a --partition calibration
  code/pipeline/.venv/bin/python analysis/refreeze/eval_tool.py \
      --tag seed-a --partition frozen_test
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(HERE.parent))

import torch  # noqa: E402
from PIL import Image as PILImage  # noqa: E402

from dump_observations import MIN_COVERAGE, PLAUSIBLE, eligible, shift_crop  # noqa: E402
from puma.measure_tool import _EXTRA_VIEWS  # noqa: E402
from puma_data.train_hc18 import (  # noqa: E402
    build_model,
    load_pair,
    mask_to_head_golds,
    predict_mask,
    resize_pair,
    to_tensor,
)


def observe(model, image: Path, pixel_size: float | None, device: str = "cpu") -> dict:
    base = {"image": image, "pixel_size": pixel_size}
    mask = predict_mask(model, {**base, "annotation": image}, device)
    single = [
        {"hc_mm": round(p, 2), "coverage": round(c, 3)}
        for p, c in mask_to_head_golds(mask, base)
        if p is not None
    ]
    views = []
    triggered = not eligible(single)
    if triggered:
        resized, _ = resize_pair(*load_pair({"image": image, "annotation": image}))
        with torch.no_grad():
            for (dx, dy), scale in _EXTRA_VIEWS:
                logits = model(to_tensor(shift_crop(resized, dx, dy, scale)).unsqueeze(0).to(device))["out"][:, 0]
                view_mask = (torch.sigmoid(logits) > 0.5).cpu().numpy()[0]
                for p, c in mask_to_head_golds(view_mask, base):
                    if p is None:
                        continue
                    views.append({"hc_mm": round(p / scale, 2), "coverage": round(c, 3), "view": f"{dx},{dy},{scale}"})
    return {"single_view": single, "views_triggered": triggered, "views": views}


def select(obs: dict, lower_bound: float = 50.0, min_coverage: float = None) -> dict | None:
    """The delivered rule (gate >= 0.7) with the corrected lower plausibility bound.

    The delivered bound of 25 mm admitted degenerate small blobs whose coverage is
    naturally high (45 selections with hc_mm < 50 mm, MAE 228.9 mm, 44/45 gross); raising
    it to 50 mm cuts whole-cohort MAE from 16.39 mm to 2.03 mm for 4.5 pp of coverage.
    See analysis/GATE_DEFECT.md.
    """
    tau = MIN_COVERAGE if min_coverage is None else min_coverage
    for pool in (obs["single_view"], obs["views"] if obs["views_triggered"] else []):
        ok = [x for x in pool if lower_bound <= x["hc_mm"] <= PLAUSIBLE[1] and x["coverage"] >= tau]
        if ok:
            return max(ok, key=lambda x: x["hc_mm"])
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split-json", default=str(HERE / "split.json"))
    parser.add_argument("--tag", required=True)
    parser.add_argument("--partition", required=True, choices=["fit", "model_select", "calibration", "frozen_test"])
    parser.add_argument("--weights", default=None, help="defaults to analysis/refreeze/runs/<tag>/weights.pt")
    parser.add_argument("--device", default=None, help="device to run inference on (cuda/cpu)")
    parser.add_argument("--lower-bound", type=float, default=50.0, help="plausibility floor in mm (fix: 50, delivered: 25)")
    parser.add_argument("--min-coverage", type=float, default=None, help="coverage gate; defaults to the delivered 0.7")
    args = parser.parse_args()

    split = json.loads(Path(args.split_json).read_text(encoding="utf-8"))
    weights = Path(args.weights) if args.weights else HERE / "runs" / args.tag / "weights.pt"
    out_path = HERE / "runs" / args.tag / f"obs_{args.partition}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
    model = build_model(pretrained=False).to(device)
    checkpoint = torch.load(weights, map_location=device, weights_only=True)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    print("weights meta:", json.dumps(checkpoint.get("meta", {}))[:300], flush=True)

    names = split["partitions"][args.partition]
    started = time.time()
    with out_path.open("w", encoding="utf-8") as sink:
        for i, name in enumerate(names, 1):
            entry = split["entries"][name]
            image = DATA / entry["image"]
            with PILImage.open(image) as handle:
                width, height = handle.size
            obs = observe(model, image, entry["pixel_size"], device=device)
            row = {
                "image": name,
                "examination": entry["examination"],
                "gold_mm": entry.get("gold_mm"),
                "pixel_size": entry["pixel_size"],
                "size_wh": [width, height],
                **obs,
            }
            chosen = select(obs, args.lower_bound, args.min_coverage)
            row["selected"] = chosen
            row["error_mm"] = round(abs(chosen["hc_mm"] - entry["gold_mm"]), 2) if chosen and entry.get("gold_mm") else None
            sink.write(json.dumps(row, ensure_ascii=False) + "\n")
            if i % 25 == 0:
                sink.flush()
                print(f"{i}/{len(names)} {time.time() - started:.0f}s", flush=True)

    rows = [json.loads(line) for line in out_path.open(encoding="utf-8")]
    answered = [r for r in rows if r["selected"]]
    errors = [r["error_mm"] for r in answered if r["error_mm"] is not None]
    summary = {
        "tag": args.tag,
        "partition": args.partition,
        "lower_bound_mm": args.lower_bound,
        "min_coverage": MIN_COVERAGE if args.min_coverage is None else args.min_coverage,
        "images": len(rows),
        "with_gold": sum(1 for r in rows if r["gold_mm"]),
        "answered": len(answered),
        "coverage": round(len(answered) / len(rows), 4) if rows else None,
        "mae_mm": round(sum(errors) / len(errors), 3) if errors else None,
        "median_ae_mm": round(sorted(errors)[len(errors) // 2], 3) if errors else None,
        "tail_ge7mm": sum(1 for e in errors if e >= 7),
        "within_2mm": round(sum(1 for e in errors if e <= 2) / len(errors), 4) if errors else None,
        "seconds": round(time.time() - started, 1),
    }
    (out_path.parent / f"summary_{args.partition}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
