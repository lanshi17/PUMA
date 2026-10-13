"""Render the two catastrophic failures as a qualitative figure.

Both images passed the completeness gate with high scores and were measured two
orders of magnitude away from the physician annotation:

  977_HC.png  gold 324.6 mm, reported 53.3 mm (c = 0.75), error 271.3 mm  -- split 1, seed-c
  945_HC.png  gold 284.9 mm, reported 51.6 mm (c = 0.88), error 233.3 mm  -- split 2, v2-seed-a

The accepted ring is recovered by replaying the exact candidate extraction of
puma_data.train_hc18.mask_to_head_golds (closing, connected components, >=120 px,
rim >= 48 points, direct least-squares conic fit) and then matching the component
whose Ramanujan perimeter reproduces the reported HC. The ellipse is drawn from the
fitted parameters with the same rotation convention as measure.py:_snap_to_rim, so
the drawn curve is the curve the reported number came from.

Run:  code/pipeline/.venv/bin/python analysis/refreeze/fig_failures.py
Out:  paper/figures/fig_failures.pdf / .png
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "pipeline"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image as PILImage  # noqa: E402
from scipy import ndimage  # noqa: E402

sys.path.insert(0, str(HERE.parent))
from dump_observations import shift_crop  # noqa: E402
from puma_data.measure import _conic_ellipse, _ramanujan  # noqa: E402
from puma_data.train_hc18 import IMAGE_SIZE, build_model, load_pair, predict_mask, resize_pair, to_tensor  # noqa: E402

CASES = [
    # 977 was selected from the zoom fallback view "0,0,1.06"; 945 from the single view.
    dict(tag="seed-c", image="977_HC.png", reported=53.32, coverage=0.75, gold=324.6,
         error=271.3, split="split 1", view=(0, 0, 1.06)),
    dict(tag="v2-seed-a", image="945_HC.png", reported=51.61, coverage=0.875, gold=284.9,
         error=233.3, split="split 2", view=None),
]
GREEN, RED = "#1a7f37", "#b1243c"


def components_with_geometry(mask: np.ndarray, width: int, height: int, pixel_size: float, mapper=None) -> list[dict]:
    """mask_to_head_golds, but keeping the rim pixels and the fitted ellipse."""
    binary = ndimage.binary_closing(mask > 0.5, structure=np.ones((3, 3)))
    labels, count = ndimage.label(binary)
    out = []
    for label in range(1, count + 1):
        instance = labels == label
        if int(instance.sum()) < 120:
            continue
        rim = instance & ~ndimage.binary_erosion(instance)
        ys, xs = np.nonzero(rim)
        if mapper is not None:
            # mapper consumes raw view-frame pixels and returns source coordinates;
            # applying the 512-frame scaling first would scale them twice.
            coords = mapper(np.stack([ys.astype(float), xs.astype(float)], axis=1))
        else:
            coords = np.stack([ys * height / IMAGE_SIZE, xs * width / IMAGE_SIZE], axis=1)
        if len(coords) < 48:
            continue
        fit = _conic_ellipse(coords)
        if not fit:
            continue
        perimeter_mm = _ramanujan(fit["major"], fit["minor"]) * (pixel_size or 0.0)
        angles = np.mod(np.arctan2(coords[:, 0] - fit["center"][1], coords[:, 1] - fit["center"][0]), 2 * np.pi)
        coverage = float(np.count_nonzero(np.histogram(angles, bins=16, range=(0, 2 * np.pi))[0] > 0) / 16.0)
        out.append({**fit, "hc_mm": float(perimeter_mm), "coverage": coverage, "rim": coords})
    return out


def view_to_source(rim_yx: np.ndarray, dx: int, dy: int, scale: float, width: int, height: int) -> np.ndarray:
    """Exact inverse of dump_observations.shift_crop, then 512-frame -> source pixels.

    eval_tool fits in the view frame and only divides the perimeter by `scale`, which
    leaves the centre displaced by |size-512|/2/scale view pixels. A translation does
    not change the perimeter, so the reported HC is unaffected -- but the drawn ellipse
    would sit off the ring, so the mapping is inverted exactly here.
    """
    size = max(64, int(IMAGE_SIZE * scale))
    if scale != 1.0:
        pad = (size - IMAGE_SIZE) // 2 if size >= IMAGE_SIZE else -((IMAGE_SIZE - size) // 2)
    else:
        pad = 0
    ys = (rim_yx[:, 0] - dy + pad) / scale * height / IMAGE_SIZE
    xs = (rim_yx[:, 1] - dx + pad) / scale * width / IMAGE_SIZE
    return np.stack([ys, xs], axis=1)


def ellipse_xy(fit: dict, n: int = 720) -> tuple[np.ndarray, np.ndarray]:
    """Parametrise the fitted ellipse with measure.py's rotation convention."""
    t = np.linspace(0.0, 2 * np.pi, n)
    cx, cy = fit["center"]
    a, b, ang = fit["major"], fit["minor"], fit["angle"]
    ca, sa = np.cos(ang), np.sin(ang)
    rx, ry = a * np.cos(t), b * np.sin(t)
    return cx + rx * ca - ry * sa, cy + rx * sa + ry * ca


def main() -> None:
    split = json.loads((HERE / "split-v2.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.05))
    report = []

    for ax, case in zip(axes, CASES):
        entry = split["entries"][case["image"]] if case["image"] in split["entries"] else None
        if entry is None:
            v1 = json.loads((HERE / "split.json").read_text(encoding="utf-8"))
            entry = v1["entries"][case["image"]]
        image_path = DATA / entry["image"]
        annotation_path = image_path.with_name(image_path.stem + "_Annotation.png")

        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = build_model(pretrained=False).to(device)
        ckpt = torch.load(HERE / "runs" / case["tag"] / "weights.pt", map_location=device, weights_only=True)
        model.load_state_dict(ckpt["state_dict"])
        model.eval()

        record = {"image": image_path, "annotation": annotation_path, "pixel_size": entry["pixel_size"]}
        with PILImage.open(image_path) as handle:
            width, height = handle.size

        if case["view"] is None:
            mask = predict_mask(model, record, device)
            comps = components_with_geometry(mask, width, height, entry["pixel_size"])
        else:
            dx, dy, scale = case["view"]
            resized, _ = resize_pair(*load_pair(record))
            view = shift_crop(resized, dx, dy, scale)
            with torch.no_grad():
                logits = model(to_tensor(view).unsqueeze(0).to(device))["out"][:, 0]
            view_mask = (torch.sigmoid(logits) > 0.5).cpu().numpy()[0]
            comps = components_with_geometry(view_mask, width, height, entry["pixel_size"],
                                             mapper=lambda rim: view_to_source(rim, dx, dy, scale, width, height))
        best = min(comps, key=lambda c: abs(c["hc_mm"] - case["reported"]))

        with PILImage.open(image_path) as handle:
            gray = np.asarray(handle.convert("L"))
        with PILImage.open(annotation_path) as handle:
            gold_mask = np.asarray(handle.convert("L").point(lambda v: 255 if v > 60 else 0))

        ax.imshow(gray, cmap="gray", vmin=0, vmax=255)
        ax.contour(gold_mask, levels=[127], colors=[GREEN], linewidths=1.4)
        gx, gy = ellipse_xy(best)
        ax.plot(gx, gy, color=RED, linestyle="--", linewidth=1.6)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_color("0.6")
        ax.set_title(f"{case['image']}  ({case['split']})", fontsize=8)
        cx, cy = best["center"]
        half = 1.9 * best["major"]
        # keep the zoom window square and inside the frame, so the inset needs no padding
        x0 = min(max(cx - half, 0.0), width - 2 * half)
        y0 = min(max(cy - half, 0.0), height - 2 * half)
        x1, y1 = x0 + 2 * half, y0 + 2 * half
        ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=RED, lw=0.9))
        axin = ax.inset_axes([0.615, 0.045, 0.36, 0.36])
        axin.set_box_aspect(1)   # otherwise imshow letterboxes the crop inside a non-square box
        axin.imshow(gray, cmap="gray", vmin=0, vmax=255)
        axin.plot(gx, gy, color=RED, linestyle="--", linewidth=1.3)
        axin.set_xlim(x0, x1)
        axin.set_ylim(y1, y0)
        axin.set_xticks([]); axin.set_yticks([])
        axin.set_title("magnified", fontsize=6.2, pad=1.5)
        for sp in axin.spines.values():
            sp.set_color(RED); sp.set_linewidth(0.9)
        ax.text(0.02, 0.02,
                f"gold {case['gold']:.1f} mm\nreported {best['hc_mm']:.1f} mm  "
                f"(c={best['coverage']:.2f})\nerror {case['error']:.1f} mm",
                transform=ax.transAxes, fontsize=7.2, va="bottom", ha="left", color="black",
                bbox=dict(facecolor="white", edgecolor="0.7", boxstyle="round,pad=0.32", alpha=0.9))
        report.append({**{k: case[k] for k in ("image", "tag", "split", "gold", "reported", "error")},
                       "recovered_hc_mm": round(best["hc_mm"], 2),
                       "recovered_coverage": round(best["coverage"], 3),
                       "n_components": len(comps)})
        print("recovered", report[-1])

    handles = [plt.Line2D([], [], color=GREEN, lw=1.4, label="physician annotation"),
               plt.Line2D([], [], color=RED, lw=1.6, ls="--", label="accepted tool fit")]
    fig.legend(handles=handles, loc="lower center", ncol=2, fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, -0.015))
    fig.tight_layout(rect=(0, 0.075, 1, 1))
    out = PAPER_ROOT / "paper" / "figures" / "fig_failures"
    fig.savefig(out.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(out.with_suffix(".png"), dpi=300, bbox_inches="tight")
    (HERE / "runs" / "fig_failures.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("wrote", out.with_suffix(".pdf"))


if __name__ == "__main__":
    main()
