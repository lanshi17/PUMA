"""CV 头围测量工具:`tool_vqa` 策略的确定性预调用观测。

工具加载 `data/analysis/hc18-unet/weights.pt`(DeepLabV3 轮廓分割,见
`puma_data.train_hc18`),对图像预测颅骨环实例并给出「周长 × 像素间距」的
头围估计。观测被注入回答 prompt,模型必须对照图像核对——工具是证据来源之一,
不是权威值。torch 或权重缺失时工具不可用,`tool_vqa` 请求在入队前即被拒绝,
绝不静默降级成无工具的直答。
"""

import re
from pathlib import Path

MODEL_ID = "deeplabv3_resnet50-contour-v2"
# 补充视图:单视图合格分量不足时启用((offset, scale));平移不改周长,缩放视图周长按 1/scale 校正
_EXTRA_VIEWS = [((-28, 0), 1.0), ((28, 0), 1.0), ((0, -28), 1.0), ((0, 28), 1.0), ((0, 0), 0.94), ((0, 0), 1.06)]
HC_QUESTION = re.compile(r"head circumference|头围|head width|周长", re.IGNORECASE)

SPACING = re.compile(r"pixel spacing is ([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)", re.IGNORECASE)


def spacing_from_question(question: str) -> float | None:
    """Fallback scale for ad-hoc images without metadata: HC18 QA templates embed the pixel spacing."""
    match = SPACING.search(question)
    return float(match.group(1)) if match else None


class HeadCircumferenceTool:
    model_id = MODEL_ID
    def __init__(self, data_root: str | Path, min_coverage: float = 0.7, plausible_mm=(25.0, 450.0)):
        self.data_root = Path(data_root)
        self.weights = self.data_root / "analysis/hc18-unet/weights.pt"
        self.min_coverage = min_coverage
        self.plausible = plausible_mm
        self._model = None
        self._device = None
        self._load_failed = False

    @property
    def available(self) -> bool:
        return self.weights.is_file()

    def _ensure_loaded(self):
        if self._model is not None or self._load_failed:
            return self._model is not None
        try:
            import torch
            from puma_data.train_hc18 import build_model

            model = build_model()
            checkpoint = torch.load(self.weights, map_location="cpu", weights_only=True)
            model.load_state_dict(checkpoint["state_dict"])
            model.eval()
            self._model = model.to("cuda" if torch.cuda.is_available() else "cpu")
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:  # noqa: BLE001 -- a broken bundle must not crash the answering path
            self._model = None
            self._load_failed = True
        return self._model is not None

    def measure(self, image_path: str | Path, pixel_size: float | None = None) -> list[dict]:
        """Instances sorted by descending circumference; empty list when nothing measurable.

        两段式视图策略:单视图合格分量不足时,补跑 6 视图(平移/缩放)独立分割,
        取 coverage 最高且过门限的分量(周长按视图缩放校正)——针对环带被声影
        遮挡导致的单视图断裂(委员会尾部诊断:14/16)。概率平均式 TTA 已被否证。
        """
        import torch
        from puma_data.measure import load_hc18_meta
        from puma_data.train_hc18 import mask_to_head_golds, predict_mask

        if not self._ensure_loaded():
            raise RuntimeError("测量模型不可用")
        path = Path(image_path)
        if not path.is_absolute():
            path = self.data_root / path
        if pixel_size is None:
            key = "training_set:" if "training_set" in path.parts else "test_set:" if "test_set" in path.parts else None
            meta = load_hc18_meta(self.data_root)
            pixel_size = meta.get(f"{key}{path.name}", {}).get("pixel_size") if key else None
        entry = {"image": path, "pixel_size": pixel_size}
        with torch.no_grad():
            mask = predict_mask(self._model, {"image": path, "annotation": path, "pixel_size": pixel_size}, self._device)

        def eligible(perimeters):
            found = []
            for perimeter, coverage in perimeters:
                if perimeter is None or coverage < self.min_coverage:
                    continue
                if not (self.plausible[0] <= perimeter <= self.plausible[1]):
                    continue
                found.append((coverage, perimeter))
            return found

        candidates = eligible(mask_to_head_golds(mask, entry))
        if not candidates:
            candidates = self._bestof_views(path, pixel_size, entry)
        heads = [
            {"hc_mm": round(perimeter, 1), "coverage": round(coverage, 2), "method": MODEL_ID}
            for coverage, perimeter in candidates
        ]
        heads.sort(key=lambda head: -head["hc_mm"])
        return heads

    def _bestof_views(self, path: Path, pixel_size: float | None, entry: dict) -> list[tuple[float, float]]:
        """补充视图独立分割,返回合格分量 [(coverage, perimeter)](空列表 = 全视图不可测)。"""
        import torch
        from puma_data.train_hc18 import load_pair, mask_to_head_golds, resize_pair, to_tensor

        image, _ = resize_pair(*load_pair({"image": path, "annotation": path}))
        best: list[tuple[float, float]] = []
        with torch.no_grad():
            for (dx, dy), scale in _EXTRA_VIEWS:
                logits = self._model(to_tensor(self._shift_crop(image, dx, dy, scale)).unsqueeze(0).to(self._device))["out"][:, 0]
                mask = (torch.sigmoid(logits) > 0.5).cpu().numpy()[0]
                for perimeter, coverage in mask_to_head_golds(mask, entry):
                    if perimeter is None or coverage < self.min_coverage:
                        continue
                    if not (self.plausible[0] <= perimeter / scale <= self.plausible[1]):
                        continue
                    candidate = (coverage, perimeter / scale)
                    if not best or candidate[0] > best[0][0]:
                        best = [candidate]
        return best

    @staticmethod
    def _shift_crop(image, dx: int, dy: int, scale: float):
        import numpy as np
        from puma_data.train_hc18 import IMAGE_SIZE

        if scale != 1.0:
            from PIL import Image as PILImage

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

    def observe(
        self,
        question: str,
        image_rel: str | Path | None = None,
        *,
        image_path: str | Path | None = None,
        pixel_size: float | None = None,
    ) -> dict | None:
        """Tool observation for the prompt; None means the tool does not apply to this question."""
        if not HC_QUESTION.search(question):
            return None
        target = Path(image_path) if image_path is not None else (Path(image_rel) if image_rel else None)
        if target is None:
            return None
        # 相对 data_root 的解析统一放在 measure();此处不得提前拼接,否则双前缀。
        if pixel_size is None:
            pixel_size = spacing_from_question(question)
        if not self.available:
            return {"status": "unavailable", "detail": "测量模型权重缺失"}
        try:
            heads = self.measure(target, pixel_size)
        except Exception:  # noqa: BLE001 -- report tool failure as an observation, never as an answer error
            return {"status": "error", "detail": "测量工具调用失败"}
        if not heads:
            return {"status": "abstained", "detail": "未检出满足完整性与量程要求的颅骨环"}
        return {"status": "measured", "heads": heads, "largest": heads[0]["hc_mm"]}
