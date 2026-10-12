"""HC18 颅骨轮廓分割模型训练器(部署用 CV 测量模型)。

监督信号:`training_set/*_Annotation.png` 是医师描的颅骨环轮廓——官方 gold 周长
正是同一轮廓的几何派生(一致性已核验 <0.5%),模型学到的是复现 gold 的构造过程,
而不是某个代理指标。

划分政策:沿用 `records.jsonl` 的组划分——官方 train 的 `train` 分区训练,按检查
组 SHA-256 种子留出 ~15% 做早停,`validation` 分区只评测一次用于报告。official
test 无 gold,不参与。权重与训练报告写入 `data/analysis/hc18-unet/`。
"""

import argparse
import hashlib
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset

IMAGE_SIZE = 512
BUNDLE_DIR = "analysis/hc18-unet"
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def to_tensor(image: np.ndarray) -> torch.Tensor:
    rgb = np.stack([image, image, image], axis=-1)
    normalized = (rgb - _MEAN) / _STD
    return torch.from_numpy(np.ascontiguousarray(normalized.transpose(2, 0, 1)))


def hc18_image_index(data_dir: Path) -> dict[str, dict]:
    """Image filename -> sample entry for HC18 images in the train/validation partitions."""
    from .measure import load_hc18_meta

    meta = load_hc18_meta(data_dir)
    index: dict[str, dict] = {}
    with (data_dir / "processed/records.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if record.get("source") != "hc18" or record.get("split") not in {"train", "validation"}:
                continue
            path = data_dir / record["image_path"]
            annotation = path.with_name(path.stem + "_Annotation.png")
            if not path.is_file() or not annotation.is_file():
                continue
            entry = index.setdefault(
                path.name,
                {
                    "image": path,
                    "annotation": annotation,
                    "split": record["split"],
                    "examination": record.get("provenance", {}).get("examination_id", path.name),
                    "pixel_size": meta.get(f"training_set:{path.name}", {}).get("pixel_size"),
                    "golds": [],
                },
            )
            value = record.get("provenance", {}).get("gold_head_circumference_mm")
            if value and value not in entry["golds"]:
                entry["golds"].append(value)
    return index


def group_holdout(examinations: list[str], fraction: float = 0.15) -> set[str]:
    held = set()
    for examination in sorted(set(examinations)):
        digest = int(hashlib.sha256(("holdout:" + examination).encode()).hexdigest()[:8], 16)
        if digest % 1000 < int(fraction * 1000):
            held.add(examination)
    return held


def load_pair(entry: dict) -> tuple[Image.Image, Image.Image]:
    with Image.open(entry["image"]) as handle:
        image = handle.convert("L")
    with Image.open(entry["annotation"]) as handle:
        mask = handle.convert("L").point(lambda value: 255 if value > 60 else 0)
    return image, mask


def resize_pair(image: Image.Image, mask: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    # 非等比缩放到正方形只用于网络输入;几何评测把预测轮廓映射回原图像素坐标。
    array = np.asarray(image.resize((IMAGE_SIZE, IMAGE_SIZE), Image.LANCZOS), dtype=np.float32) / 255.0
    ring = np.asarray(mask.resize((IMAGE_SIZE, IMAGE_SIZE), Image.NEAREST), dtype=np.float32)
    return array, np.where(ring > 0.5, 1.0, 0.0)


def augment(image: np.ndarray, mask: np.ndarray, rng: random.Random, occlude: bool = False) -> tuple[np.ndarray, np.ndarray]:
    if rng.random() < 0.5:
        image, mask = image[:, ::-1], mask[:, ::-1]
    if rng.random() < 0.5:
        image, mask = image[::-1, :], mask[::-1, :]
    angle = rng.uniform(-15.0, 15.0)
    scale = rng.uniform(0.88, 1.12)
    pil_image = Image.fromarray((image * 255.0).astype(np.uint8)).rotate(angle, resample=Image.BILINEAR)
    pil_mask = Image.fromarray((mask * 255.0).astype(np.uint8)).rotate(angle, resample=Image.NEAREST)
    size = max(64, int(IMAGE_SIZE * scale))
    resized = np.asarray(pil_image.resize((size, size), Image.LANCZOS), dtype=np.float32) / 255.0
    resized_mask = np.asarray(pil_mask.resize((size, size), Image.NEAREST), dtype=np.float32) / 255.0
    if size >= IMAGE_SIZE:
        start = (size - IMAGE_SIZE) // 2
        canvas = resized[start : start + IMAGE_SIZE, start : start + IMAGE_SIZE]
        canvas_mask = resized_mask[start : start + IMAGE_SIZE, start : start + IMAGE_SIZE]
    else:
        offset = (IMAGE_SIZE - size) // 2
        canvas = np.zeros((IMAGE_SIZE, IMAGE_SIZE), dtype=np.float32)
        canvas_mask = np.zeros((IMAGE_SIZE, IMAGE_SIZE), dtype=np.float32)
        canvas[offset : offset + size, offset : offset + size] = resized
        canvas_mask[offset : offset + size, offset : offset + size] = resized_mask
    image = canvas * rng.uniform(0.8, 1.2) + rng.uniform(-0.05, 0.05)
    image = np.clip(image, 0.0, 1.0)
    if rng.random() < 0.7:
        noise = np.random.default_rng(rng.randrange(1 << 32)).random((64, 64))
        noise = np.asarray(Image.fromarray((noise * 255).astype(np.uint8)).resize(
            (IMAGE_SIZE, IMAGE_SIZE)), dtype=np.float32) / 255.0 - 0.5
        image = np.clip(image + noise * rng.uniform(0.04, 0.16), 0.0, 1.0)
    if occlude and rng.random() < 0.6:
        image = occlude_ring(image, canvas_mask, rng)
    return image, np.where(canvas_mask > 0.5, 1.0, 0.0)


def occlude_ring(image: np.ndarray, mask: np.ndarray, rng: random.Random) -> np.ndarray:
    """合成声影:以暗色噪声扇区遮挡环带一角,mask 保持完整——监督模型补全断裂轮廓。"""
    from scipy import ndimage

    binary = mask > 0.5
    if int(binary.sum()) < 50:
        return image
    ys, xs = np.nonzero(binary)
    cy, cx = float(ys.mean()), float(xs.mean())
    yy, xx = np.mgrid[0 : image.shape[0], 0 : image.shape[1]]
    ang = np.arctan2(yy - cy, xx - cx)
    gap = rng.uniform(0.0, 2.0 * np.pi)
    half = np.radians(rng.uniform(25.0, 60.0))
    wedge = np.abs(np.mod(ang - gap + np.pi, 2.0 * np.pi) - np.pi) < half
    band = ndimage.binary_dilation(binary, iterations=rng.randint(6, 12)) & wedge
    if not band.any():
        return image
    out = image.copy()
    gen = np.random.default_rng(rng.randrange(1 << 32))
    out[band] = np.clip(rng.uniform(0.02, 0.15) + gen.normal(0.0, 0.03, int(band.sum())), 0.0, 0.28)
    return out


class HC18Dataset(Dataset):
    def __init__(self, entries: list[dict], train: bool, use_augment: bool = True, occlude: bool = False):
        self.entries = entries
        self.train = train
        self.use_augment = use_augment
        self.occlude = occlude
        self._pairs = [load_pair(entry) for entry in entries]

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, i):
        image, mask = resize_pair(*self._pairs[i])
        if self.train and self.use_augment:
            rng = random.Random()
            image, mask = augment(image, mask, rng, occlude=self.occlude)
        return to_tensor(image), torch.from_numpy(mask).unsqueeze(0)


def build_model(pretrained: bool = True) -> torch.nn.Module:
    from torchvision.models import segmentation

    model = segmentation.deeplabv3_resnet50(weights="DEFAULT" if pretrained else None)
    final = model.classifier[-1]
    model.classifier[-1] = torch.nn.Conv2d(final.in_channels, 1, kernel_size=1)
    model.aux_classifier = None
    return model

def dice_loss(logits: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    probs = torch.sigmoid(logits)
    intersection = (probs * target).sum()
    return 1.0 - (2.0 * intersection + 1.0) / (probs.sum() + target.sum() + 1.0)



def rim_weighted_bce(logits: torch.Tensor, target: torch.Tensor, rim_weight: float) -> torch.Tensor:
    """rim(边界带)像素加权 BCE;rim_weight=0 时退化为普通 BCE(默认路径零开销)。"""
    import torch.nn.functional as F

    if not rim_weight:
        return F.binary_cross_entropy_with_logits(logits.float(), target)
    from scipy import ndimage

    with torch.no_grad():
        weights = []
        for sample in (target[:, 0] > 0.5).cpu().numpy():
            rim = sample ^ ndimage.binary_erosion(sample, np.ones((3, 3), dtype=bool))
            weights.append(1.0 + rim_weight * rim.astype(np.float32))
        w = torch.from_numpy(np.stack(weights)).unsqueeze(1).to(logits.device)
    error = F.binary_cross_entropy_with_logits(logits.float(), target, reduction="none")
    return (error * w).sum() / w.sum()


def mask_to_head_golds(mask: np.ndarray, entry: dict) -> list[tuple[float | None, float]]:
    """Predicted HC mm per connected ring component (mapped to source pixels) + coverage."""
    from scipy import ndimage

    from .measure import _conic_ellipse, _ramanujan

    width, height = Image.open(entry["image"]).size
    binary = mask > 0.5
    binary = ndimage.binary_closing(binary, structure=np.ones((3, 3)))
    labels, count = ndimage.label(binary)
    results = []
    for label in range(1, count + 1):
        instance = labels == label
        if int(instance.sum()) < 120:
            continue
        rim = instance & ~ndimage.binary_erosion(instance)
        ys, xs = np.nonzero(rim)
        # 回到原图像素坐标后再拟合,避免正方形 resize 的长宽比畸变。
        coords = np.stack([ys * height / IMAGE_SIZE, xs * width / IMAGE_SIZE], axis=1)
        if len(coords) < 48:
            continue
        fit = _conic_ellipse(coords)
        if not fit:
            continue
        perimeter_mm = _ramanujan(fit["major"], fit["minor"]) * (entry["pixel_size"] or 0.0)
        angles = np.mod(np.arctan2(coords[:, 0] - fit["center"][1], coords[:, 1] - fit["center"][0]), 2 * np.pi)
        coverage = float(np.count_nonzero(np.histogram(angles, bins=16, range=(0, 2 * np.pi))[0] > 0) / 16.0)
        results.append((perimeter_mm if perimeter_mm > 0 else None, coverage))
    return results


@torch.no_grad()
def predict_mask(model: torch.nn.Module, entry: dict, device: str) -> np.ndarray:
    image, _ = resize_pair(*load_pair(entry))
    tensor = to_tensor(image).unsqueeze(0).to(device)
    model.eval()
    logits = model(tensor)["out"][:, 0]
    return (torch.sigmoid(logits) > 0.5).cpu().numpy()[0]


def evaluate(model: torch.nn.Module, entries: list[dict], device: str) -> dict:
    errors = []
    unmatched = 0
    started = time.time()
    for entry in entries:
        mask = predict_mask(model, entry, device)
        predictions = [value for value, _ in mask_to_head_golds(mask, entry) if value]
        for gold in entry["golds"]:
            if not predictions:
                unmatched += 1
                continue
            errors.append(min(abs(prediction - gold) for prediction in predictions))
        if not entry["golds"]:
            unmatched += 1
    errors = np.asarray(errors) if errors else np.zeros(0)
    return {
        "images": len(entries),
        "gold_rows": int(len(errors) + unmatched),
        "matched": len(errors),
        "unmatched": unmatched,
        "mae_mm": round(float(errors.mean()), 2) if len(errors) else None,
        "median_ae_mm": round(float(np.median(errors)), 2) if len(errors) else None,
        "within_2mm": round(float((errors <= 2).mean()), 4) if len(errors) else None,
        "within_5mm": round(float((errors <= 5).mean()), 4) if len(errors) else None,
        "within_10mm": round(float((errors <= 10).mean()), 4) if len(errors) else None,
        "p90_ae_mm": round(float(np.percentile(errors, 90)), 2) if len(errors) else None,
        "tail_ge7mm": int((errors >= 7).sum()) if len(errors) else None,
        "seconds": round(time.time() - started, 1),
    }


def train(args: argparse.Namespace) -> dict:
    data_dir = Path(args.data_dir)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    index = hc18_image_index(data_dir)
    train_entries = [entry for entry in index.values() if entry["split"] == "train"]
    val_entries = [entry for entry in index.values() if entry["split"] == "validation"]
    held = group_holdout([entry["examination"] for entry in train_entries])
    fit_entries = [entry for entry in train_entries if entry["examination"] not in held]
    hold_entries = [entry for entry in train_entries if entry["examination"] in held]
    torch.manual_seed(args.seed)
    model = build_model(pretrained=not args.no_pretrain).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=1e-4)
    loader = DataLoader(
        HC18Dataset(fit_entries, train=True, use_augment=not args.no_augment, occlude=args.occlude),
        batch_size=args.batch,
        shuffle=True,
        num_workers=args.workers,
        persistent_workers=args.workers > 0,
    )
    steps = max(1, args.epochs * len(loader))
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=1e-4, total_steps=steps, pct_start=0.15
    )
    history = []
    best = None
    bundle_dir = data_dir / (f"{BUNDLE_DIR}-{args.tag}" if args.tag else BUNDLE_DIR)
    bundle_dir.mkdir(parents=True, exist_ok=True)
    for epoch in range(args.epochs):
        model.train()
        epoch_loss = 0.0
        for image, mask in loader:
            image, mask = image.to(device, non_blocking=True), mask.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(device_type="cuda" if device == "cuda" else "cpu", dtype=torch.bfloat16):
                logits = model(image)["out"]
                loss = rim_weighted_bce(logits, mask, args.rim_weight) + dice_loss(logits, mask)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            epoch_loss += float(loss) / len(loader)
        report = evaluate(model, hold_entries, device)
        report.update({"epoch": epoch, "loss": round(epoch_loss, 4)})
        history.append(report)
        key = (report["mae_mm"] is None, report["mae_mm"] if report["mae_mm"] is not None else 1e9)
        if best is None or key < best[0]:
            best = (key, epoch)
            torch.save(
                {
                    "state_dict": model.state_dict(),
                    "meta": {
                        "model": "deeplabv3_resnet50",
                        "image_size": IMAGE_SIZE,
                        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "epochs": epoch + 1,
                        "holdout_examinations": len(hold_entries),
                    },
                },
                bundle_dir / "weights.pt",
            )
        print(json.dumps(report), flush=True)
        if args.quick and epoch >= 2:
            break
    model.load_state_dict(torch.load(bundle_dir / "weights.pt", map_location=device, weights_only=True)["state_dict"])
    final = evaluate(model, val_entries, device)
    bundle = {
        "model": "deeplabv3_resnet50-contour-v1",
        "variant": {
            "tag": args.tag,
            "augment": not args.no_augment,
            "pretrained": not args.no_pretrain,
            "occlude": args.occlude,
            "rim_weight": args.rim_weight,
            "seed": args.seed,
            "epochs": args.epochs,
        },
        "device": device,
        "fit_images": len(fit_entries),
        "holdout_images": len(hold_entries),
        "epochs_run": len(history),
        "best_epoch": best[1] if best else None,
        "holdout_curve": history,
        "validation_final": final,
        "disclosure": [
            "轮廓监督与 gold 构造同源;validation 分区只在最终评测时读取一次。",
            "official test 无公开 gold,不参与训练或评测。",
            "交付形态为辅助测量 + 弃权;模型输出不构成临床结论。",
        ],
    }
    (bundle_dir / "train_report.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")
    return bundle


def main() -> None:
    parser = argparse.ArgumentParser(description="train the HC18 contour segmentation model")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260909)
    parser.add_argument("--quick", action="store_true", help="3-epoch smoke run")
    parser.add_argument("--tag", default=None, help="ablation variant; writes data/analysis/hc18-unet-<tag>/")
    parser.add_argument("--no-augment", action="store_true", help="ablation: disable data augmentation")
    parser.add_argument("--no-pretrain", action="store_true", help="ablation: train from random initialization")
    parser.add_argument("--occlude", action="store_true", help="tail-targeted: synthetic acoustic-shadow occlusion on the ring band")
    parser.add_argument("--rim-weight", type=float, default=0.0, help="tail-targeted: extra BCE weight on mask rim pixels")
    args = parser.parse_args()
    bundle = train(args)
    print(json.dumps({k: bundle[k] for k in ("fit_images", "holdout_images", "best_epoch", "validation_final")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
