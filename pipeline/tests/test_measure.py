import math

import numpy as np
from PIL import Image
from puma_data.measure import _ramanujan, estimate_head_circumference


def synthetic_head(tmp_path, major=260.0, minor=220.0, angle=1.5, noise_seed=3):
    """Render an 800x540 crop: mid-grey interior, dark surround, bright elliptical skull ring, plus distractors."""
    height, width = 540, 800
    ys, xs = np.mgrid[0:height, 0:width]
    cx, cy = width / 2 + 5, height / 2 - 10
    cos, sin = math.cos(angle), math.sin(angle)
    rx = (xs - cx) * cos + (ys - cy) * sin
    ry = -(xs - cx) * sin + (ys - cy) * cos
    radius = np.hypot(rx / major, ry / minor)
    rng = np.random.default_rng(noise_seed)
    values = np.full((height, width), 30.0)
    values[radius < 1.0] = 45.0
    band = np.abs(radius - 1.0) < 0.045
    values[band] = 205.0
    # Distractors: a solid bright blob and a crossing vessel.
    values[40:90, 30:120] = 250.0
    vessel = (np.abs(ys - (0.4 * xs + 20)) < 2) & (xs > 500)
    values[vessel] = 160.0
    values += rng.normal(0, 6.0, size=(height, width))
    path = tmp_path / "head.png"
    Image.fromarray(np.clip(values, 0, 255).astype(np.uint8), mode="L").save(path)
    return path, major, minor


def test_estimator_recovers_synthetic_head_geometry(tmp_path):
    path, major, minor = synthetic_head(tmp_path)
    geometry = estimate_head_circumference(path)
    assert geometry is not None
    truth = _ramanujan(major, minor)
    assert abs(geometry["perimeter_px"] - truth) / truth < 0.05
    assert geometry["major_px"] > geometry["minor_px"]


def test_estimator_recovers_rotated_small_head(tmp_path):
    path, major, minor = synthetic_head(tmp_path, major=120.0, minor=90.0, angle=0.35, noise_seed=11)
    geometry = estimate_head_circumference(path)
    assert geometry is not None
    truth = _ramanujan(major, minor)
    assert abs(geometry["perimeter_px"] - truth) / truth < 0.08


def test_estimator_abstains_on_featureless_frame(tmp_path):
    path = tmp_path / "blank.png"
    rng = np.random.default_rng(5)
    Image.fromarray(rng.integers(20, 32, size=(540, 800), dtype=np.uint8), mode="L").save(path)
    assert estimate_head_circumference(path) is None
