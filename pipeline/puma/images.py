import base64
import binascii
import hashlib
import io
import warnings
from pathlib import Path

from PIL import Image, UnidentifiedImageError

MIMES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
MAX_PIXELS = 24_000_000


def prepare_image(encoded: str, claimed_mime: str, max_bytes: int) -> str:
    """Decode, verify, strip metadata and bound dimensions before sending externally."""
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("图片不是有效的 Base64 数据") from exc
    if not raw or len(raw) > max_bytes:
        raise ValueError("图片为空或超过 10 MiB 限制")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as original:
                if MIMES.get(original.format) != claimed_mime:
                    raise ValueError("图片内容与声明格式不一致，仅支持 PNG、JPEG、WebP")
                if original.width * original.height > MAX_PIXELS:
                    raise ValueError("图片像素数超过 2400 万，请缩小后上传")
                original.seek(0)
                original.load()
                clean = original.convert("RGB")
                clean.thumbnail((1600, 1600))
                output = io.BytesIO()
                clean.save(output, format="PNG")
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValueError("无法解码图片，请上传有效的 PNG、JPEG 或 WebP") from exc
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def resolve_image(root: Path, relative_path: str) -> Path:
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("图像文件不存在或路径不属于数据目录")
    return path


def image_from_record(
    root: Path, relative_path: str, max_bytes: int, expected_sha256: str | None = None
) -> str:
    path = resolve_image(root, relative_path)
    if path.stat().st_size > max_bytes:
        raise ValueError("图像超过大小限制")
    raw = path.read_bytes()
    if expected_sha256 and hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("图像内容与实验冻结版本不一致")
    with Image.open(io.BytesIO(raw)) as image:
        mime = MIMES.get(image.format)
    if mime is None:
        raise ValueError("不支持的数据集图像格式")
    return prepare_image(base64.b64encode(raw).decode(), mime, max_bytes)
