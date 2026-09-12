
from puma.measure_tool import HeadCircumferenceTool


def test_default_coverage_gate_is_07(tmp_path):
    tool = HeadCircumferenceTool(tmp_path)
    assert tool.min_coverage == 0.7


def test_measure_filters_components_below_gate(tmp_path, monkeypatch):
    from puma import measure_tool as mt

    tool = mt.HeadCircumferenceTool(tmp_path)
    monkeypatch.setattr(mt.HeadCircumferenceTool, "_ensure_loaded", lambda self: True)
    monkeypatch.setattr("puma_data.train_hc18.predict_mask", lambda model, entry, device: None)
    monkeypatch.setattr(
        "puma_data.train_hc18.mask_to_head_golds", lambda mask, entry: [(300.0, 0.6), (310.0, 0.8)]
    )
    monkeypatch.setattr("puma_data.measure.load_hc18_meta", lambda root: {})
    heads = tool.measure(tmp_path / "x.png", pixel_size=0.1)
    assert [h["hc_mm"] for h in heads] == [310.0]


def test_observe_abstains_when_gate_filters_everything(tmp_path, monkeypatch):
    from puma import measure_tool as mt
    (tmp_path / "analysis" / "hc18-unet").mkdir(parents=True)
    (tmp_path / "analysis" / "hc18-unet" / "weights.pt").write_bytes(b"stub")  # available 只查文件存在
    tool = mt.HeadCircumferenceTool(tmp_path)
    monkeypatch.setattr(mt.HeadCircumferenceTool, "_ensure_loaded", lambda self: True)
    monkeypatch.setattr(mt.HeadCircumferenceTool, "_bestof_views", lambda self, path, pixel_size, entry: [])
    monkeypatch.setattr("puma_data.train_hc18.predict_mask", lambda model, entry, device: None)
    monkeypatch.setattr("puma_data.train_hc18.mask_to_head_golds", lambda mask, entry: [(300.0, 0.55)])
    monkeypatch.setattr("puma_data.measure.load_hc18_meta", lambda root: {})
    observation = tool.observe("头围是多少 mm?", image_path=tmp_path / "x.png", pixel_size=0.1)
    assert observation["status"] == "abstained"
