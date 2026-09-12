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
HC_QUESTION = re.compile(r"head circumference|头围|head width|周长", re.IGNORECASE)

SPACING = re.compile(r"pixel spacing is ([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)", re.IGNORECASE)


def spacing_from_question(question: str) -> float | None:
    """Fallback scale for ad-hoc images without metadata: HC18 QA templates embed the pixel spacing."""
    match = SPACING.search(question)
    return float(match.group(1)) if match else None


class HeadCircumferenceTool:
    model_id = MODEL_ID
    def __init__(self, data_root: str | Path, min_coverage: float = 0.5, plausible_mm=(25.0, 450.0)):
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
        """Instances sorted by descending circumference; empty list when nothing measurable."""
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
        heads = []
        for perimeter, coverage in mask_to_head_golds(mask, entry):
            if perimeter is None or coverage < self.min_coverage:
                continue
            if not (self.plausible[0] <= perimeter <= self.plausible[1]):
                continue
            heads.append({"hc_mm": round(perimeter, 1), "coverage": round(coverage, 2), "method": MODEL_ID})
        heads.sort(key=lambda head: -head["hc_mm"])
        return heads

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
