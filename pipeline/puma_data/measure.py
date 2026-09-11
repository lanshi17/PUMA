"""HC18 头围离线测量管线：双图差分响应 + 椭圆网格搜索 + 环带圆锥拟合吸附。

背景（实测结论，见 docs/data-audit.md）：
- HC18 原始训练图没有稳定的卡尺/十字标注可依赖（不同图 ≥235 亮度连通块数量相差一个量级），
  因此不走「卡尺读取」捷径。
- 官方 gold 与标注图轮廓的 Ramanujan 椭圆周长 × pixel size 在 0.5% 内一致；pixel size
  为全分辨率图像尺度。
- 颅骨环不是全图最亮的结构（散斑/血管在 top-hat 归一化下会淹没它），但「环带亮度 −
  内区 − 外环」的三带差分在小头与大头样本上都稳定为正：早期妊娠小头 raw 差分为负时，
  top-hat 分量仍为正。估计器因此对 中心/长轴/短长比/倾角 四维参数网格批量最大化
  三带差分得分，再局部细化，并可选地把椭圆吸附到环带亮像素的圆锥拟合。
- Gold 标签只用于离线评测报告，绝不进入估计器。阈值与搜索范围仅在 train 分区 gold 上
  开发校准；validation 分区的 gold 未参与开发，只作一次性报告。
本管线是工程测量替代实验，不是临床超声设备的替代。
"""

import csv
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

PARAMS = {
    "working_width": 400,
    "blur_radius": 2,
    "tophat_radius": 12,
    "major_min": 16.0,
    "major_max_fraction": 0.62,
    "major_step": 6.0,
    "aspect_min": 0.40,
    "aspect_step": 0.10,
    "angle_steps": 6,
    "center_kernel": 20,
    "center_candidates": 20,
    "center_spacing": 28.0,
    "boundary_samples": 120,
    "inside_scale": 0.5,
    "surround_scales": (1.4, 1.8),
    "inside_lambda": 0.6,
    "surround_lambda": 0.8,
    "tophat_kappa": 0.25,
    "out_of_frame_penalty": 2.0,
    "min_minor": 6.0,
    "refine_center": 6,
    "refine_center_step": 3,
    "refine_axis_fraction": 0.045,
    "refine_axis_step_fraction": 0.0225,
    "refine_angle": 0.13,
    "min_score": 0.40,
    "refine_angle_step": 0.065,
    "snap_band": (0.7, 1.3),
    "snap_tolerance": 0.25,
    "snap_min_pixels": 24,
    "hc_mm_plausible": (25.0, 450.0),
}


def _box_blur(a: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0:
        return a.copy()
    pad = np.pad(a, radius, mode="edge")
    prefix = np.pad(np.cumsum(np.cumsum(pad, axis=0), axis=1), ((1, 0), (1, 0)))
    window = 2 * radius + 1
    summed = (
        prefix[window:, window:]
        - prefix[:-window, window:]
        - prefix[window:, :-window]
        + prefix[:-window, :-window]
    )
    return summed / window**2


def _otsu(a: np.ndarray) -> float:
    hist = np.histogram(a, bins=256, range=(0.0, 256.0))[0].astype(float)
    total = hist.sum()
    levels = np.arange(256)
    weight0 = np.cumsum(hist)
    mean0 = np.cumsum(hist * levels)
    weight1 = total - weight0
    mean1 = mean0[-1] - mean0
    variance = np.zeros(256)
    valid = (weight0 > 0) & (weight1 > 0)
    variance[valid] = (
        weight0[valid] * weight1[valid] * (mean0[valid] / weight0[valid] - mean1[valid] / weight1[valid]) ** 2
    )
    return float(np.argmax(variance))


def _contrast_maps(array: np.ndarray, p: dict) -> tuple[np.ndarray, np.ndarray]:
    """Return (raw, tophat) responses normalised to roughly [0, 1]."""
    smoothed = _box_blur(array, p["blur_radius"])
    top = smoothed - _box_blur(smoothed, p["tophat_radius"])
    floor = _otsu(top)
    peak = float(np.percentile(top, 99.5))
    v_top = np.clip((top - floor) / max(1e-6, peak - floor), 0.0, 1.0)
    lo, hi = np.percentile(smoothed, [5.0, 99.0])
    v_raw = np.clip((smoothed - lo) / max(1e-6, hi - lo), 0.0, 1.0)
    return v_raw, v_top


def _mean_on_batch(v: np.ndarray, x: np.ndarray, y: np.ndarray):
    """Row-wise mean of sampled values and in-frame fraction; x, y are (rows, samples)."""
    height, width = v.shape
    xi = np.floor(x).astype(np.int64)
    yi = np.floor(y).astype(np.int64)
    in_frame = (xi >= 0) & (yi >= 0) & (xi < width) & (yi < height)
    flat = v.reshape(-1)
    safe = np.clip(yi, 0, height - 1) * width + np.clip(xi, 0, width - 1)
    values = np.where(in_frame, flat[safe], 0.0)
    counts = in_frame.sum(axis=1)
    means = np.divide(values.sum(axis=1), counts, out=np.zeros(len(counts)), where=counts > 0)
    return means, in_frame.mean(axis=1)


def _score_batch(vr, vt, cxs, cys, majors, minors, angles, t, p):
    """Batched three-band differential score, one per candidate ellipse row."""
    ct, st = np.cos(t)[None, :], np.sin(t)[None, :]
    cos, sin = np.cos(angles)[:, None], np.sin(angles)[:, None]
    rx = majors[:, None] * ct * cos - minors[:, None] * st * sin
    ry = majors[:, None] * ct * sin + minors[:, None] * st * cos
    band_r, frame = _mean_on_batch(vr, cxs[:, None] + rx, cys[:, None] + ry)
    inside_r, _ = _mean_on_batch(vr, cxs[:, None] + p["inside_scale"] * rx, cys[:, None] + p["inside_scale"] * ry)
    sur = 0.0
    for scale in p["surround_scales"]:
        part, _ = _mean_on_batch(vr, cxs[:, None] + scale * rx, cys[:, None] + scale * ry)
        sur = sur + part / len(p["surround_scales"])
    band_t, _ = _mean_on_batch(vt, cxs[:, None] + rx, cys[:, None] + ry)
    sur_t = 0.0
    for scale in p["surround_scales"]:
        part, _ = _mean_on_batch(vt, cxs[:, None] + scale * rx, cys[:, None] + scale * ry)
        sur_t = sur_t + part / len(p["surround_scales"])
    core = band_r - p["inside_lambda"] * inside_r - p["surround_lambda"] * sur
    return (
        core
        + p["tophat_kappa"] * (band_t - sur_t)
        - p["out_of_frame_penalty"] * (1.0 - frame)
    )


def _single_score(vr, vt, cx, cy, major, minor, angle, t, p) -> float:
    return float(
        _score_batch(
            vr, vt,
            np.array([float(cx)]), np.array([float(cy)]),
            np.array([float(major)]), np.array([float(minor)]), np.array([float(angle)]),
            t, p,
        )[0]
    )


def _center_candidates(vt: np.ndarray, p: dict, height: int, width: int):
    density = _box_blur(vt, max(1, p["center_kernel"] // 2))
    order = np.argsort(density, axis=None)[::-1]
    picked = []
    for flat in order:
        y, x = divmod(int(flat), width)
        if density[y, x] <= 0:
            break
        if all((y - py) ** 2 + (x - px) ** 2 >= p["center_spacing"] ** 2 for py, px in picked):
            picked.append((y, x))
        if len(picked) >= p["center_candidates"]:
            break
    # HC18 视场以胎头为中心裁剪；把图像中心加入先验。
    picked.append((height / 2.0, width / 2.0))
    return [(float(x), float(y)) for y, x in picked]


def _conic_ellipse(coords: np.ndarray):
    """Halir–Flusser numerically stable direct least-squares ellipse fit on rim pixels (y, x rows)."""
    if len(coords) < 24:
        return None
    x, y = coords[:, 1].astype(float), coords[:, 0].astype(float)
    # 中心化/缩放到单位尺度后再拟合，数值稳定；结果最后映射回原坐标。
    offset = np.array([x.mean(), y.mean()])
    xs, ys = x - offset[0], y - offset[1]
    scale = max(float(np.sqrt(max((xs**2).mean() + (ys**2).mean(), 1e-9))), 1e-6)
    xs, ys = xs / scale, ys / scale
    d1 = np.stack([xs * xs, xs * ys, ys * ys], axis=1)
    d2 = np.stack([xs, ys, np.ones_like(xs)], axis=1)
    s1 = d1.T @ d1
    s2 = d1.T @ d2
    s3 = d2.T @ d2
    constraint = np.array([[0.0, 0.0, 2.0], [0.0, -1.0, 0.0], [2.0, 0.0, 0.0]])
    try:
        reduced = s1 - s2 @ np.linalg.solve(s3, s2.T)
        _, eigenvectors = np.linalg.eig(np.linalg.solve(constraint, reduced))
    except np.linalg.LinAlgError:
        return None
    best = None
    for index in range(eigenvectors.shape[1]):
        vector = eigenvectors[:, index].real
        condition = 4.0 * vector[0] * vector[2] - vector[1] ** 2
        if condition > 1e-9:
            normalized = vector / math.sqrt(condition)
            residual = float(normalized @ reduced @ normalized)
            if best is None or residual < best[0]:
                best = (residual, normalized)
    if best is None:
        return None
    a, b, c = best[1]
    d, e, f = -np.linalg.solve(s3, s2.T) @ best[1]
    matrix = np.array([[a, b / 2], [b / 2, c]])
    try:
        center = np.linalg.solve(-2.0 * matrix, np.array([d, e]))
    except np.linalg.LinAlgError:
        return None
    value = a * center[0] ** 2 + c * center[1] ** 2 + b * center[0] * center[1] + d * center[0] + e * center[1] + f
    axis_values, axis_vectors = np.linalg.eigh(matrix)
    ratios = -value / axis_values
    if np.any(ratios <= 0):
        return None
    semi = np.sqrt(ratios) * scale
    major, minor = (float(semi[0]), float(semi[1])) if semi[0] >= semi[1] else (float(semi[1]), float(semi[0]))
    # 主轴角取对应最长半轴（最小矩阵特征值）的特征向量。
    angle = math.atan2(axis_vectors[1, 0], axis_vectors[0, 0]) % math.pi
    return {
        "center": (float(center[0] * scale + offset[0]), float(center[1] * scale + offset[1])),
        "major": major,
        "minor": minor,
        "angle": angle,
    }


def _snap_to_rim(vt: np.ndarray, vr, cx, cy, major, minor, angle, p: dict):
    height, width = vt.shape
    ys, xs = np.mgrid[0:height, 0:width]
    cos, sin = math.cos(angle), math.sin(angle)
    dx = xs - cx
    dy = ys - cy
    rotated_x = dx * cos + dy * sin
    rotated_y = -dx * sin + dy * cos
    radius = np.hypot(rotated_x / major, rotated_y / minor)
    low, high = p["snap_band"]
    band = (radius >= low) & (radius <= high)
    coords = np.argwhere(band)
    if len(coords) < p["snap_min_pixels"]:
        return None
    band_mean = float(vt[coords[:, 0], coords[:, 1]].mean())
    ridge = band & (vt >= max(0.12, 1.6 * band_mean))
    coords = np.argwhere(ridge)
    if len(coords) < p["snap_min_pixels"]:
        return None
    fit = _conic_ellipse(coords)
    if not fit:
        return None
    tolerance = p["snap_tolerance"]
    if not (1 - tolerance) <= fit["major"] / major <= 1 + tolerance:
        return None
    if not (1 - tolerance) <= fit["minor"] / minor <= 1 + tolerance:
        return None
    major, minor, angle = fit["major"], fit["minor"], fit["angle"]
    if major < minor:
        major, minor = minor, major
        angle = (angle + math.pi / 2) % math.pi
    return {"center": fit["center"], "major": major, "minor": minor, "angle": angle}


def _ramanujan(a: float, b: float) -> float:
    return math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))


def estimate_head_circumference(path: str | Path, params: dict | None = None) -> dict | None:
    """Search for the best fetal-skull ellipse; return full-resolution geometry."""
    p = {**PARAMS, **(params or {})}
    with Image.open(path) as handle:
        width_orig, height_orig = handle.size
        scale = min(1.0, p["working_width"] / width_orig)
        size = (max(8, int(width_orig * scale)), max(8, int(height_orig * scale)))
        array = np.asarray(handle.convert("L").resize(size, Image.LANCZOS), dtype=np.float64)
    height, width = array.shape
    vr, vt = _contrast_maps(array, p)
    t = np.linspace(0.0, 2.0 * math.pi, p["boundary_samples"], endpoint=False)
    majors = np.arange(p["major_min"], width * p["major_max_fraction"], p["major_step"])
    aspects = np.arange(p["aspect_min"], 1.001, p["aspect_step"])
    angles = np.linspace(0.0, math.pi, p["angle_steps"], endpoint=False)
    major_grid = np.repeat(majors, len(aspects))
    minor_grid = major_grid * np.tile(aspects, len(majors))
    valid = minor_grid >= p["min_minor"]
    major_grid, minor_grid = major_grid[valid], minor_grid[valid]
    best = None  # (score, cx, cy, major, minor, angle)
    for cx, cy in _center_candidates(vt, p, height, width):
        for angle in angles:
            scores = _score_batch(
                vr, vt,
                np.full(len(major_grid), cx), np.full(len(major_grid), cy),
                major_grid, minor_grid, np.full(len(major_grid), angle),
                t, p,
            )
            index = int(np.argmax(scores))
            if best is None or scores[index] > best[0]:
                best = (
                    float(scores[index]), cx, cy,
                    float(major_grid[index]), float(minor_grid[index]), float(angle),
                )
    if best is None:
        return None
    # 局部细化：围绕粗搜索最优解做精细 5 维坐标网格（一次性批量打分）。
    _, cx0, cy0, major0, minor0, angle0 = best
    offsets = np.arange(-p["refine_center"], p["refine_center"] + p["refine_center_step"], p["refine_center_step"])
    axis_delta = np.arange(
        -p["refine_axis_fraction"],
        p["refine_axis_fraction"] + p["refine_axis_step_fraction"],
        p["refine_axis_step_fraction"],
    )
    angle_delta = np.arange(
        -p["refine_angle"], p["refine_angle"] + p["refine_angle_step"], p["refine_angle_step"]
    )
    dxs, dys, dms, das, dths = np.meshgrid(offsets, offsets, axis_delta, axis_delta, angle_delta, indexing="ij")
    majors_r = major0 * (1 + dms.ravel())
    minors_r = minor0 * (1 + das.ravel())
    cxs_r = np.full(len(majors_r), cx0) + dxs.ravel()
    cys_r = np.full(len(majors_r), cy0) + dys.ravel()
    angles_r = angle0 + dths.ravel()
    keep = (minors_r >= p["min_minor"]) & (majors_r >= p["major_min"]) & (minors_r <= majors_r)
    refined = best
    if keep.any():
        scores = _score_batch(vr, vt, cxs_r[keep], cys_r[keep], majors_r[keep], minors_r[keep], angles_r[keep], t, p)
        index = int(np.argmax(scores))
        if float(scores[index]) > refined[0]:
            refined = (
                float(scores[index]),
                float(cxs_r[keep][index]), float(cys_r[keep][index]),
                float(majors_r[keep][index]), float(minors_r[keep][index]),
                float(angles_r[keep][index]),
            )
    score1, cx1, cy1, major1, minor1, angle1 = refined
    method = "hough-grid-v3"
    snap = _snap_to_rim(vt, vr, cx1, cy1, major1, minor1, angle1, p)
    if snap:
        cx1, cy1 = snap["center"]
        major1, minor1, angle1 = snap["major"], snap["minor"], snap["angle"]
        method = "hough-grid-v3+conic-snap"
        score1 = _single_score(vr, vt, cx1, cy1, major1, minor1, angle1, t, p)
    if score1 < p["min_score"]:
        return None
    if major1 < p["major_min"] or minor1 < p["min_minor"] or major1 / minor1 > 1 / p["aspect_min"]:
        return None
    return {
        "method": method,
        "score": round(score1, 4),
        "center": [round(cx1 / scale, 1), round(cy1 / scale, 1)],
        "major_px": round(major1 / scale, 2),
        "minor_px": round(minor1 / scale, 2),
        "angle": round(angle1, 4),
        "perimeter_px": round(_ramanujan(major1, minor1) / scale, 2),
    }


def load_hc18_meta(data_dir: Path) -> dict[str, dict]:
    """Key per cohort directory: HC18 train/test restart filename numbering."""
    meta = {}
    training = data_dir / "raw/hc18/training_set_pixel_size_and_HC.csv"
    if training.is_file():
        with training.open(encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                meta[f"training_set:{row['filename']}"] = {
                    "pixel_size": float(row["pixel size"]),
                    "hc_mm": float(row["head circumference (mm)"]),
                }
    testing = data_dir / "raw/hc18/test_set_pixel_size.csv"
    if testing.is_file():
        with testing.open(encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                meta[f"test_set:{row['filename']}"] = {"pixel_size": float(row["pixel size"]), "hc_mm": None}
    return meta


def _meta_key(image_path: str | Path) -> str:
    parts = Path(image_path).parts
    cohort = "training_set" if "training_set" in parts else "test_set"
    return f"{cohort}:{Path(image_path).name}"


def select_images(data_dir: Path, splits: tuple[str, ...]) -> list[dict]:
    seen = set()
    selected = []
    with (data_dir / "processed/records.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if (
                record.get("source") == "hc18"
                and record.get("split") in splits
                and record.get("image_path")
                and record["image_path"] not in seen
            ):
                seen.add(record["image_path"])
                selected.append(
                    {
                        "image_path": record["image_path"],
                        "split": record["split"],
                        "examination": record.get("provenance", {}).get("examination_id"),
                        "gold_mm": record.get("provenance", {}).get("gold_head_circumference_mm"),
                    }
                )
    return selected


def measure_hc18(
    data_dir: Path,
    splits: tuple[str, ...] = ("train",),
    limit: int = 0,
    params: dict | None = None,
) -> tuple[list[dict], dict]:
    p = {**PARAMS, **(params or {})}
    meta = load_hc18_meta(data_dir)
    selected = select_images(data_dir, splits)
    if limit:
        selected = selected[:limit]
    rows = []
    for item in selected:
        info = meta.get(_meta_key(item["image_path"]), {})
        pixel_size = info.get("pixel_size")
        gold = item.get("gold_mm") or info.get("hc_mm")
        row = {
            "image": item["image_path"],
            "split": item["split"],
            "examination": item["examination"],
            "pixel_size": pixel_size,
            "gold_mm": gold,
            "estimate_mm": None,
            "absolute_error_mm": None,
            "status": "unmeasured",
        }
        geometry = estimate_head_circumference(data_dir / item["image_path"], params) if pixel_size else None
        if geometry:
            row["geometry"] = geometry
            estimate = geometry["perimeter_px"] * pixel_size
            low, high = p["hc_mm_plausible"]
            if low <= estimate <= high:
                row["estimate_mm"] = round(estimate, 2)
                row["status"] = "measured"
                if gold:
                    row["absolute_error_mm"] = round(abs(estimate - gold), 2)
            else:
                row["status"] = "implausible"
                row["raw_estimate_mm"] = round(estimate, 2)
        rows.append(row)
    return rows, _report(rows)


def _report(rows: list[dict]) -> dict:
    report = {
        "pipeline": "hc18-hough-ellipse-measure-v3",
        "params": {k: v for k, v in PARAMS.items()},
        "disclosure": [
            "阈值与搜索范围仅在 train 分区 gold 上开发；validation 未参与开发，仅一次性报告。",
            "official_test_unlabeled 无公开 gold，只报告测量覆盖率，不产生误差统计。",
            "本工具是工程测量替代实验，不是临床设备；2mm 容差为预注册工程指标。",
            "原始 HC18 图像无可依赖的卡尺标记；gold 与标注轮廓几何一致性已单独核验（<0.5%）。",
        ],
        "splits": {},
    }
    for split in sorted({row["split"] for row in rows}):
        part = [row for row in rows if row["split"] == split]
        measured = [row for row in part if row["status"] == "measured"]
        scored = [row for row in measured if row["absolute_error_mm"] is not None]
        errors = [row["absolute_error_mm"] for row in scored]
        report["splits"][split] = {
            "n": len(part),
            "measured": len(measured),
            "detection_coverage": round(len(measured) / len(part), 4) if part else None,
            "scored": len(scored),
            "mae_mm": round(sum(errors) / len(errors), 2) if errors else None,
            "median_ae_mm": round(float(np.median(errors)), 2) if errors else None,
            "within_2mm": round(sum(e <= 2 for e in errors) / len(errors), 4) if errors else None,
            "within_5mm": round(sum(e <= 5 for e in errors) / len(errors), 4) if errors else None,
            "within_10mm": round(sum(e <= 10 for e in errors) / len(errors), 4) if errors else None,
        }
    return report
