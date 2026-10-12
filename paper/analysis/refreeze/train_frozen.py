"""Train the segmentation model on the pre-registered `fit` partition and select the
best epoch on `model_select` only. `calibration` and `frozen_test` are never read here.

The v2 delivered recipe is reproduced exactly:
  DeepLabV3-ResNet50 (COCO), 512^2 non-uniform resize, AdamW 1e-4 OneCycle,
  BCE+Dice, bf16, flip/+-15deg/0.88-1.12 zoom/gamma/Rayleigh-speckle augmentation,
  plus synthetic acoustic-shadow occlusion and 3x rim-weighted BCE.

Run (on the GPU machine):
  uv run --project pipeline --extra cv python ../puma_paper/analysis/refreeze/train_frozen.py \
      --split-json analysis/refreeze/split.json --tag seed-a --seed 20260909 --epochs 40 --occlude --rim-weight 3.0
"""

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "pipeline"))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from torch.utils.data import DataLoader  # noqa: E402

from puma_data.train_hc18 import (  # noqa: E402
    BUNDLE_DIR,
    HC18Dataset,
    build_model,
    dice_loss,
    evaluate,
    rim_weighted_bce,
)


def entries_for(split: dict, partition: str) -> list[dict]:
    rows = []
    for name in split["partitions"][partition]:
        entry = split["entries"][name]
        image = DATA / entry["image"]
        rows.append(
            {
                "image": image,
                "annotation": DATA / entry["annotation"],
                "pixel_size": entry["pixel_size"],
                "golds": [entry["gold_mm"]] if entry.get("gold_mm") else [],
                "examination": entry["examination"],
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split-json", default=str(HERE / "split.json"))
    parser.add_argument("--tag", required=True, help="run name; writes analysis/refreeze/runs/<tag>/")
    parser.add_argument("--seed", type=int, default=20260909)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--rim-weight", type=float, default=3.0)
    parser.add_argument("--occlude", action="store_true")
    parser.add_argument("--no-augment", action="store_true")
    parser.add_argument("--no-pretrain", action="store_true")
    parser.add_argument("--quick", action="store_true", help="3-epoch smoke run")
    args = parser.parse_args()

    split = json.loads(Path(args.split_json).read_text(encoding="utf-8"))
    fit = entries_for(split, "fit")
    select = entries_for(split, "model_select")
    out_dir = HERE / "runs" / args.tag
    out_dir.mkdir(parents=True, exist_ok=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device != "cuda":
        print("[warn] CUDA unavailable: this run will be very slow and is not the intended target", flush=True)

    torch.manual_seed(args.seed)
    random.seed(args.seed)
    np.random.seed(args.seed)

    model = build_model(pretrained=not args.no_pretrain).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=1e-4)
    # A trailing batch holding a single image crashes BatchNorm inside the DeepLabV3
    # ASPP head ("Expected more than 1 value per channel ... got torch.Size([1, 256, 1, 1])").
    # Whether that batch exists depends on the split: the v1 fit partition is 560 images,
    # which divides evenly by batch 8, while the v2 fit partition is 577 = 576 + 1, and 577
    # leaves a remainder of one for every batch size dividing 576. Dropping only that
    # trailing singleton keeps all full batches intact. For v1 the expression is False,
    # so the already-published runs are bit-for-bit unaffected by this change.
    drop_last = len(fit) % args.batch == 1
    loader = DataLoader(
        HC18Dataset(fit, train=True, use_augment=not args.no_augment, occlude=args.occlude),
        batch_size=args.batch,
        shuffle=True,
        num_workers=args.workers,
        persistent_workers=args.workers > 0,
        drop_last=drop_last,
    )
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=1e-4, total_steps=max(1, args.epochs * len(loader)), pct_start=0.15
    )

    history = []
    best = None
    started = time.time()
    for epoch in range(args.epochs):
        model.train()
        epoch_loss = 0.0
        for image, mask in loader:
            image, mask = image.to(device, non_blocking=True), mask.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
                logits = model(image)["out"]
                loss = rim_weighted_bce(logits, mask, args.rim_weight) + dice_loss(logits, mask)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            epoch_loss += float(loss.detach()) / len(loader)

        report = evaluate(model, select, device)
        report.update({"epoch": epoch, "loss": round(epoch_loss, 4), "elapsed_s": round(time.time() - started, 1)})
        history.append(report)
        key = (report["mae_mm"] is None, report["mae_mm"] if report["mae_mm"] is not None else 1e9)
        if best is None or key < best[0]:
            best = (key, epoch)
            torch.save(
                {
                    "state_dict": model.state_dict(),
                    "meta": {
                        "model": "deeplabv3_resnet50",
                        "recipe": "v2-occ-rim",
                        "image_size": 512,
                        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "epochs": epoch + 1,
                        "seed": args.seed,
                        "split_digest": split["digest"],
                        "fit_images": len(fit),
                        "model_select_images": len(select),
                    },
                },
                out_dir / "weights.pt",
            )
        print(json.dumps({k: report[k] for k in ("epoch", "loss", "mae_mm", "median_ae_mm", "tail_ge7mm")}), flush=True)
        if args.quick and epoch >= 2:
            break

    bundle = {
        "tag": args.tag,
        "device": device,
        "recipe": {
            "augment": not args.no_augment,
            "pretrained": not args.no_pretrain,
            "occlude": args.occlude,
            "rim_weight": args.rim_weight,
            "seed": args.seed,
            "epochs": args.epochs,
        },
        "split": {"digest": split["digest"], "counts": split["counts"]},
        "fit_images": len(fit),
        "model_select_images": len(select),
        "best_epoch": best[1] if best else None,
        "best_select_mae_mm": best[0][1] if best else None,
        "history": history,
        "disclosure": [
            "calibration 与 frozen_test 在本脚本中从未被读取。",
            "HC18 无患者标识,划分是图像级,不能排除感知近重复。",
        ],
    }
    (out_dir / "train_report.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"tag": args.tag, "best_epoch": bundle["best_epoch"], "select_mae": bundle["best_select_mae_mm"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
