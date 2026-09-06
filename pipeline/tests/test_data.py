import copy
import hashlib
import json
import stat
import zipfile

import httpx
import pytest
from PIL import Image
from puma_data.download import safe_extract
from puma_data.pmc import confirmed_caption, prenatal_candidate
from puma_data.prepare import hc18_records
from puma_data.split import assign_splits, validate_splits


def record(identifier, *, source="fixture", group=None, official=None, image=None, pixel=None, text=None):
    return {
        "id": identifier,
        "source": source,
        "question": text or f"Question {identifier}",
        "answer": "Answer",
        "group_id": group or identifier,
        "image_path": image,
        "official_split": official,
        "domain": "general_medical_visual" if image else "obstetric_text",
        "provenance": {"pixel_sha256": pixel} if pixel else {},
    }


def test_transitive_image_and_patient_groups_preserve_official_test():
    rows = [
        record("a", group="patient-1", official="train", image="a.png"),
        record("b", group="patient-1", official="train", image="b.png", pixel="same-pixels"),
        record("c", source="other", official="test", image="c.png", pixel="same-pixels"),
    ]
    assigned = assign_splits(rows)
    assert len({row["group_id"] for row in assigned}) == 1
    assert [row["split"] for row in assigned] == ["quarantine", "quarantine", "test"]
    validate_splits(assigned)


def test_cross_source_text_duplicates_are_grouped_and_order_independent():
    rows = [record("a", text="Pregnancy  question"), record("b", source="mirror", text="pregnancy question")]
    forward = assign_splits(copy.deepcopy(rows))
    reverse = assign_splits(copy.deepcopy(list(reversed(rows))))
    assert len({row["group_id"] for row in forward}) == 1
    assert {row["id"]: (row["group_id"], row["split"]) for row in forward} == {
        row["id"]: (row["group_id"], row["split"]) for row in reverse
    }


def test_unlabelled_test_cannot_be_promoted_to_scorable_gold():
    row = record("unlabelled", official="official_test_unlabeled")
    row["answer"] = ""
    assert assign_splits([row])[0]["split"] == "official_test_unlabeled"
    validate_splits([row])
    row["split"] = "test"
    with pytest.raises(ValueError, match="no gold"):
        validate_splits([row])


def test_generic_visual_answers_do_not_merge_unrelated_images():
    rows = [
        record("a", image="a.png", text="What modality?"),
        record("b", image="b.png", text="What modality?"),
    ]
    assigned = assign_splits(rows)
    assert len({row["group_id"] for row in assigned}) == 2


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "C:/drive", "safe/../../escape", "safe\\..\\..\\escape"]
)
def test_zip_traversal_is_rejected_before_any_extraction(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("safe.txt", "safe")
        zipped.writestr(name, "bad")
    destination = tmp_path / "extract"
    with pytest.raises(ValueError):
        safe_extract(archive, destination)
    assert not destination.exists()


def test_zip_symlink_and_size_limits(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        entry = zipfile.ZipInfo("link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        zipped.writestr(entry, "../../outside")
    with pytest.raises(ValueError, match="symlinks"):
        safe_extract(archive, tmp_path / "extracted")
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("data.txt", "a" * 100)
    with pytest.raises(ValueError, match="bounds"):
        safe_extract(archive, tmp_path / "extracted", max_bytes=10)


def test_prenatal_qa_keywords_and_distractors_are_not_visual_confirmation():
    assert not prenatal_candidate("What does this image depict?", "Computed tomography scans")
    assert not prenatal_candidate("What type of imaging does this not represent?", "ultrasound")
    assert not confirmed_caption("MRI of the fetal brain")
    assert not confirmed_caption("Ultrasound of adult liver")
    assert not confirmed_caption("Postmortem ultrasound of a stillborn fetus")
    assert confirmed_caption(
        "Transabdominal ultrasound at 18 weeks of gestation showing the posterior placenta"
    )


def test_hc18_same_filename_in_different_cohorts_maps_to_correct_image(tmp_path):
    base = tmp_path / "raw/hc18"
    for cohort, color in (("training_set", 0), ("test_set", 255)):
        target = base / "extracted" / cohort
        target.mkdir(parents=True)
        Image.new("L", (8, 8), color).save(target / "1_HC.png")
    (base / "training_set_pixel_size_and_HC.csv").write_text(
        "filename,pixel size,head circumference (mm)\n1_HC.png,0.1,44.3\n"
    )
    (base / "test_set_pixel_size.csv").write_text("filename,pixel size\n1_HC.png,0.2\n")
    rows = hc18_records(tmp_path)
    assert len(rows) == 2
    assert rows[0]["image_path"] != rows[1]["image_path"]
    assert rows[0]["id"] != rows[1]["id"]
    assert rows[0]["provenance"]["examination_id"] != rows[1]["provenance"]["examination_id"]
    assert rows[0]["answer"] == "44.30 mm"
    assert rows[1]["answer"] == ""
    assert "0.1 mm per pixel" in rows[0]["question"]
    assert rows[0]["annotation_type"] == "label_derived"


def test_validator_rejects_fake_prenatal_confirmation():
    row = record("a", image="a.png")
    row["domain"] = "prenatal_visual"
    assign_splits([row])
    with pytest.raises(ValueError, match="confirmation"):
        validate_splits([row])


def test_existing_manifest_has_no_active_split_leakage():
    """An optional integration check of the real local generated artifacts."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "data/processed/records.jsonl"
    if not path.exists():
        pytest.skip("Real data has not yet been prepared")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    validate_splits(rows)


def test_download_resumes_range_and_checks_upstream_hash(tmp_path, monkeypatch):
    from puma_data import download

    payload = b"a complete research dataset"
    destination = tmp_path / "raw/source/data.bin"
    destination.parent.mkdir(parents=True)
    destination.with_suffix(".bin.part").write_bytes(payload[:4])
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["range"] == "bytes=4-"
        return httpx.Response(
            206, headers={"content-range": f"bytes 4-{len(payload) - 1}/{len(payload)}"}, content=payload[4:]
        )

    original = httpx.Client
    monkeypatch.setattr(
        download.httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs)
    )
    path = download.download_file(
        tmp_path,
        "source",
        "data.bin",
        "https://source.invalid/data",
        len(payload),
        "sha256:" + hashlib.sha256(payload).hexdigest(),
    )
    assert path.read_bytes() == payload
    receipt = json.loads((tmp_path / "downloads.json").read_text())["raw/source/data.bin"]
    assert receipt["status"] == "complete"
    assert receipt["sha256"] == hashlib.sha256(payload).hexdigest()
    assert len(requests) == 1


def test_ignored_range_restarts_instead_of_appending(tmp_path, monkeypatch):
    from puma_data import download

    payload = b"correct content"
    destination = tmp_path / "raw/source/data.bin"
    destination.parent.mkdir(parents=True)
    destination.with_suffix(".bin.part").write_bytes(b"cor")
    original = httpx.Client
    monkeypatch.setattr(
        download.httpx,
        "Client",
        lambda **kwargs: original(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, content=payload)), **kwargs
        ),
    )
    path = download.download_file(tmp_path, "source", "data.bin", "https://source.invalid/data", len(payload))
    assert path.read_bytes() == payload


def test_corrupt_cached_file_is_preserved_and_replaced_from_source(tmp_path, monkeypatch):
    from puma_data import download

    payload = b"good"
    destination = tmp_path / "raw/source/data.bin"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"evil")
    (tmp_path / "downloads.json").write_text(
        json.dumps(
            {
                "raw/source/data.bin": {
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "url": "https://source.invalid/data",
                }
            }
        )
    )
    original = httpx.Client
    requests = []

    def handler(request):
        requests.append(request)
        assert "range" not in request.headers
        return httpx.Response(200, content=payload)

    monkeypatch.setattr(
        download.httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs)
    )
    download.download_file(tmp_path, "source", "data.bin", "https://source.invalid/data", len(payload))
    assert destination.read_bytes() == payload
    assert len(requests) == 1
    assert next(destination.parent.glob("*.invalid-*")).read_bytes() == b"evil"


def test_completed_part_is_verified_without_invalid_end_of_file_range(tmp_path, monkeypatch):
    from puma_data import download

    payload = b"already complete"
    destination = tmp_path / "raw/source/data.bin"
    destination.parent.mkdir(parents=True)
    destination.with_suffix(".bin.part").write_bytes(payload)

    def unexpected_network(**kwargs):
        raise AssertionError("A complete partial file should be validated without another request")

    monkeypatch.setattr(download.httpx, "Client", unexpected_network)
    download.download_file(
        tmp_path,
        "source",
        "data.bin",
        "https://source.invalid/data",
        len(payload),
        "sha256:" + hashlib.sha256(payload).hexdigest(),
    )
    assert destination.read_bytes() == payload
