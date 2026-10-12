"""Source adapters and immutable normalized dataset manifests."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from PIL import Image

from .download import atomic_json, digest, safe_extract, source_status, utcnow
from .pmc import PRENATAL, collect_pmc
from .split import assign_splits, validate_splits


def _record(
    source: str,
    key: str,
    question: str,
    answer: str,
    image: Path | None,
    root: Path,
    *,
    modality: str,
    domain: str,
    group: str,
    official: str | None = None,
    annotation: str = "native_vqa",
    provenance: dict | None = None,
) -> dict:
    return {
        "id": source + ":" + hashlib.sha256(str(key).encode()).hexdigest()[:20],
        "source": source,
        "question": str(question).strip(),
        "answer": str(answer).strip(),
        "image_path": image.relative_to(root).as_posix() if image else None,
        "modality": modality,
        "domain": domain,
        "group_id": str(group),
        "official_split": official,
        "split": "quarantine",
        "annotation_type": annotation,
        "provenance": provenance or {},
    }


def _extract_available(root: Path, source: str) -> Path:
    base = root / "raw" / source
    extracted = base / "extracted"
    for archive in sorted(base.glob("*.zip")):
        safe_extract(archive, extracted)
    return extracted


def hc18_records(root: Path) -> list[dict]:
    base = root / "raw/hc18"
    extracted = _extract_available(root, "hc18")
    rows = []
    for filename, official in (
        ("training_set_pixel_size_and_HC.csv", "train"),
        ("test_set_pixel_size.csv", "official_test_unlabeled"),
    ):
        path = base / filename
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row_number, row in enumerate(csv.DictReader(stream), 2):
                cohort = "training_set" if official == "train" else "test_set"
                image = extracted / cohort / row["filename"]
                if not image.is_file():
                    continue
                examination = re.match(r"\d+", image.name)
                if examination is None:
                    raise ValueError(f"Unrecognized HC18 examination identifier: {image.name}")
                spacing = float(row["pixel size"])
                if spacing <= 0:
                    raise ValueError("HC18 pixel spacing must be positive")
                value = row.get("head circumference (mm)")
                answer = f"{float(value):.2f} mm" if value else ""
                # Official test labels are not public and must never be fabricated.
                identifier = cohort + ":" + examination[0]
                rows.append(
                    _record(
                        "hc18",
                        cohort + ":" + image.name,
                        f"What is the fetal head circumference in millimetres? The pixel spacing is {spacing:.12g} mm per pixel. Answer with a number and mm.",
                        answer,
                        image,
                        root,
                        modality="ultrasound",
                        domain="prenatal_visual",
                        group=identifier,
                        official=official,
                        annotation="label_derived",
                        provenance={
                            "source_file": filename,
                            "source_row": row_number,
                            "examination_id": identifier,
                            "patient_id_available": False,
                            "examination_id_scope": "numeric filename within official cohort; train/test restart numbering and must not be conflated",
                            "pixel_spacing_mm": spacing,
                            "gold_head_circumference_mm": float(value) if value else None,
                            "prenatal_visual_confirmed": True,
                            "confirmation_method": "HC18 fetal-head ultrasound challenge labels",
                            "gold_available": bool(value),
                            "question_generation": "deterministic label-to-question template; measurement units explicitly supplied",
                        },
                    )
                )
    return rows


def fetal_plane_records(root: Path) -> list[dict]:
    extracted = _extract_available(root, "fetal_planes")
    metadata = sorted(extracted.rglob("*.csv"))
    if not metadata:
        return []
    images = {
        path.stem: path for path in extracted.rglob("*") if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
    }
    rows = []
    for path in metadata:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            sample = stream.read(4096)
            stream.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            for row_number, raw in enumerate(csv.DictReader(stream, dialect=dialect), 2):
                row = {str(key).strip(): str(value).strip() for key, value in raw.items()}
                if "Image_name" not in row or "Patient_num" not in row or "Train" not in row:
                    continue
                image = images.get(Path(row["Image_name"]).stem)
                if image is None:
                    continue
                if row["Train"] not in {"0", "1", "0.0", "1.0"}:
                    raise ValueError(f"Unknown FETAL_PLANES_DB Train value {row['Train']}")
                official = "train" if float(row["Train"]) == 1 else "test"
                patient = row["Patient_num"]
                if not patient:
                    raise ValueError("Missing fetal-plane patient ID")
                provenance = {
                    "source_file": path.relative_to(root).as_posix(),
                    "source_row": row_number,
                    "patient_id": patient,
                    "machine": row.get("US_Machine"),
                    "operator": row.get("Operator"),
                    "prenatal_visual_confirmed": True,
                    "confirmation_method": "FETAL_PLANES_DB expert-labelled maternal-fetal screening ultrasound",
                    "clinical_gold_reviewed": False,
                    "question_generation": "closed-choice template constrained to the FETAL_PLANES_DB label vocabulary; still label-derived, not native VQA",
                }
                rows.append(
                    _record(
                        "fetal_planes",
                        row["Image_name"] + ":plane",
                        "Which anatomical plane or region is shown in this prenatal ultrasound image? "
                        "Answer with exactly one of: Fetal brain, Fetal thorax, Fetal femur, Fetal abdomen, Maternal cervix, Other.",
                        row["Plane"],
                        image,
                        root,
                        modality="ultrasound",
                        domain="prenatal_visual",
                        group=patient,
                        official=official,
                        annotation="label_derived",
                        provenance=provenance.copy(),
                    )
                )
                brain = row.get("Brain_plane", "")
                if brain in {"Trans-thalamic", "Trans-cerebellum", "Trans-ventricular"}:
                    rows.append(
                        _record(
                            "fetal_planes",
                            row["Image_name"] + ":brain",
                            "Which fetal brain ultrasound plane is shown? "
                            "Answer with exactly one of: Trans-thalamic, Trans-cerebellum, Trans-ventricular, Other.",
                            brain,
                            image,
                            root,
                            modality="ultrasound",
                            domain="prenatal_visual",
                            group=patient,
                            official=official,
                            annotation="label_derived",
                            provenance=provenance.copy(),
                        )
                    )
    return rows


def slake_records(root: Path) -> list[dict]:
    path = root / "raw/slake/samples.json"
    if not path.exists():
        return []
    rows = []
    for sample in json.loads(path.read_text())["samples"]:
        image = root / "raw/slake" / sample["filepath"]
        if not image.exists():
            continue
        for key in sorted(sample):
            match = re.fullmatch(r"question_(\d+)", key)
            if not match:
                continue
            answer = sample.get(f"answer_{match[1]}", {})
            label = answer.get("label") if isinstance(answer, dict) else answer
            if not sample[key] or label is None:
                continue
            rows.append(
                _record(
                    "slake",
                    image.name + ":" + key,
                    sample[key],
                    str(label),
                    image,
                    root,
                    modality=sample["modality"]["label"],
                    domain="general_medical_visual",
                    group=image.stem,
                    provenance={
                        "source_file": "samples.json",
                        "image_id": image.stem,
                        "patient_id_available": False,
                        "original_split_available": False,
                        "language": "en",
                        "excluded_from_prenatal": "CT/MRI/X-Ray only",
                    },
                )
            )
    return rows


def vqa_rad_records(root: Path) -> list[dict]:
    extracted = _extract_available(root, "vqa_rad")
    paths = list(extracted.rglob("VQA_RAD Dataset Public.json"))
    if not paths:
        return []
    images = {path.name: path for path in extracted.rglob("*.jpg")}
    rows = []
    for index, row in enumerate(json.loads(paths[0].read_text(encoding="utf-8-sig"))):
        image = images.get(row["image_name"])
        if image is None:
            continue
        official = "test" if row["phrase_type"].startswith("test") else "train"
        rows.append(
            _record(
                "vqa_rad",
                str(row["qid"]) + ":" + str(index),
                row["question"],
                row["answer"],
                image,
                root,
                modality="radiology",
                domain="general_medical_visual",
                group=row["image_name"],
                official=official,
                provenance={
                    "source_file": paths[0].relative_to(root).as_posix(),
                    "qid": row["qid"],
                    "phrase_type": row["phrase_type"],
                    "case_url_unverified": row.get("image_case_url"),
                    "linked_question": row.get("qid_linked_id"),
                    "patient_id_available": False,
                    "excluded_from_prenatal": "Original source has CT/MRI/X-Ray only; modality-negation ultrasound QA is not ultrasound evidence",
                },
            )
        )
    return rows


def _redact(text: str) -> str:
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[email removed]", text)
    text = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "[phone removed]", text)
    text = re.sub(r"(?<!\d)\d{17}[\dXx](?!\d)", "[identifier removed]", text)
    return text


def text_records(root: Path) -> tuple[list[dict], dict]:
    rows, audit = [], {}
    huatuo = root / "raw/huatuo_26m/format_data.jsonl"
    if huatuo.exists():
        scanned = selected = 0
        with huatuo.open(encoding="utf-8") as stream:
            for index, line in enumerate(stream):
                raw = json.loads(line)
                scanned += 1
                question, answer = str(raw.get("question", "")), str(raw.get("answer", ""))
                if not PRENATAL.search(question) or not answer:
                    continue
                selected += 1
                rows.append(
                    _record(
                        "huatuo_26m",
                        str(raw.get("id", index)),
                        _redact(question),
                        _redact(answer),
                        None,
                        root,
                        modality="text",
                        domain="obstetric_text",
                        group=str(raw.get("id", index)),
                        annotation="source_text",
                        provenance={
                            "source_file": "Huatuo26M-Lite/format_data.jsonl",
                            "source_row": index + 1,
                            "subset": "Huatuo26M-Lite; not full Huatuo-26M",
                            "label": raw.get("label"),
                            "answers_rewritten": True,
                            "patient_id_available": False,
                            "clinical_gold_reviewed": False,
                            "identifier_redaction": "email, mainland-China phone, 18-character numeric identity patterns",
                        },
                    )
                )
        audit["huatuo_26m"] = {"scanned": scanned, "selected": selected}
    toyhom = root / "raw/toyhom_obgyn/obgyn.csv"
    if toyhom.exists():
        scanned = selected = 0
        # This specific upstream CSV is GB18030, not UTF-8.
        with toyhom.open(encoding="gb18030", newline="") as stream:
            for index, raw in enumerate(csv.DictReader(stream)):
                scanned += 1
                question = (raw.get("title", "") + " " + raw.get("ask", raw.get("question", ""))).strip()
                answer = raw.get("answer", "")
                if not PRENATAL.search(question) or not answer:
                    continue
                selected += 1
                rows.append(
                    _record(
                        "toyhom_obgyn",
                        str(index),
                        _redact(question),
                        _redact(answer),
                        None,
                        root,
                        modality="text",
                        domain="obstetric_text",
                        group=str(index),
                        annotation="source_text",
                        provenance={
                            "source_file": "obgyn.csv",
                            "source_row": index + 2,
                            "department": raw.get("department"),
                            "encoding": "gb18030",
                            "patient_id_available": False,
                            "clinical_gold_reviewed": False,
                            "original_dialogue_permissions_unverified": True,
                        },
                    )
                )
        audit["toyhom_obgyn"] = {"scanned": scanned, "selected": selected}
    extracted = _extract_available(root, "meddialog")
    scanned = selected = 0
    # The supplied ZIP contains English source/target lines in two overlapping
    # variants. Use the base corpus once; preserve its original splits.
    for source_path in sorted(extracted.rglob("large-english-dialog-corpus/*.source.txt")):
        target_path = source_path.with_name(source_path.name.replace(".source.txt", ".target.txt"))
        if not target_path.exists():
            continue
        official = {"val": "validation", "train": "train", "test": "test"}[source_path.name.split(".")[0]]
        with source_path.open(encoding="utf-8") as questions, target_path.open(encoding="utf-8") as answers:
            for index, (question, answer) in enumerate(zip_longest(questions, answers)):
                if question is None or answer is None:
                    raise ValueError("MedDialog source/target line counts differ")
                scanned += 1
                if not PRENATAL.search(question) or not answer.strip():
                    continue
                selected += 1
                rows.append(
                    _record(
                        "meddialog",
                        source_path.name + ":" + str(index),
                        _redact(question),
                        _redact(answer),
                        None,
                        root,
                        modality="text",
                        domain="obstetric_text",
                        group=source_path.name + ":" + str(index),
                        official=official,
                        annotation="source_text",
                        provenance={
                            "source_file": source_path.relative_to(root).as_posix(),
                            "source_row": index + 1,
                            "language": "en",
                            "patient_id_available": False,
                            "quarantine_reason": "Dataset reuse/license terms not established for supplied dialogue archive",
                            "clinical_gold_reviewed": False,
                        },
                    )
                )
    audit["meddialog"] = {
        "scanned": scanned,
        "selected": selected,
        "selected_policy": "quarantine; unresolved data license",
    }
    return rows, audit


def prepare(root: Path, max_articles: int = 500) -> dict:
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    records, warnings = [], []
    for adapter in (hc18_records, fetal_plane_records, slake_records, vqa_rad_records):
        batch = adapter(root)
        records.extend(batch)
        print(f"Normalized {adapter.__name__}: {len(batch):,} records", flush=True)
    text, text_audit = text_records(root)
    records.extend(text)
    atomic_json(root / "processed/text-screening.json", text_audit)
    pmc, pmc_audit = collect_pmc(root, max_articles)
    for row in pmc:
        row["id"] = (
            "pmc_vqa:"
            + hashlib.sha256(
                (row["provenance"]["figure_path"] + "\0" + row["question"] + "\0" + row["answer"]).encode()
            ).hexdigest()[:20]
        )
    records.extend(pmc)
    image_metadata = {}
    valid_records = []
    empty_records = 0
    for record in records:
        image_path = record.get("image_path")
        if image_path:
            if image_path not in image_metadata:
                path = (root / image_path).resolve()
                if not path.is_relative_to(root):
                    raise ValueError("Image path escapes data root")
                try:
                    with Image.open(path) as image:
                        rgb = image.convert("RGB")
                        pixels = hashlib.sha256(
                            f"{rgb.width},{rgb.height}:".encode() + rgb.tobytes()
                        ).hexdigest()
                    image_metadata[image_path] = {"image_sha256": digest(path), "pixel_sha256": pixels}
                except (OSError, ValueError) as exc:
                    warnings.append(f"Excluded unreadable image {image_path}: {type(exc).__name__}")
                    image_metadata[image_path] = None
            if image_metadata[image_path] is None:
                continue
            record["provenance"].update(image_metadata[image_path])
        if not record["question"] or (
            not record["answer"] and record["official_split"] != "official_test_unlabeled"
        ):
            empty_records += 1
            continue
        valid_records.append(record)
    records = assign_splits(valid_records)
    validate_splits(records)
    records.sort(key=lambda row: row["id"])
    split_policy = {
        "seed": "puma-v1-2026",
        "no_official_split": "deterministic connected groups: train 70%, validation 15%, test 15%",
        "official_train": "derive 15% validation by group; preserve official test",
        "conflicts": "retain highest-priority official evaluation split; quarantine all conflicting train/validation records",
        "groups": "transitive patient/examination/article/exact image bytes/decoded pixels; text-only normalized QA duplicates",
        "unknown_patient_ids": "image/article/examination proxies are explicitly recorded; do not claim patient independence",
        "near_duplicates": "exact pixels and exact normalized text only; perceptual/semantic near-duplicate audit still required",
        "hc18_official_test": "unlabelled; excluded from scoring",
        "corpus": "only training records may enter retrieval or fine-tuning; validation selects strategy; test remains locked",
    }
    processed = root / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    output = processed / "records.jsonl"
    temporary = output.with_suffix(".jsonl.tmp")
    hasher = hashlib.sha256(json.dumps(split_policy, sort_keys=True).encode())
    with temporary.open("w", encoding="utf-8") as stream:
        for record in records:
            line = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
            stream.write(line)
            hasher.update(line.encode())
    temporary.replace(output)
    split_counts = Counter(record["split"] for record in records)
    domain_counts = Counter(record["domain"] for record in records)
    if empty_records:
        warnings.append(f"Excluded {empty_records} records with an empty question or missing gold answer.")
    if pmc_audit["pending_articles"]:
        warnings.append(
            f"PMC-VQA caption budget left {len(pmc_audit['pending_articles'])} candidate articles unscreened; those candidates are excluded."
        )
    if pmc_audit["failed_articles"]:
        warnings.append(
            f"PMC-VQA has {len(pmc_audit['failed_articles'])} failed article/figure fetches; details in pmc-screening.json."
        )
    warnings.extend(
        [
            "HC18 official test has no public head-circumference gold and is not scorable.",
            "HC18/FETAL_PLANES_DB questions are label-derived, not native clinician-written VQA.",
            "SLAKE/VQA-RAD are general radiology controls, not prenatal ultrasound.",
            "Huatuo26M-Lite is an explicit subset; full Huatuo-26M is not downloaded.",
            "MedDialog rows are quarantined because the supplied archive's dataset license remains unverified.",
            "Exact duplication is checked; perceptual image and semantic text near-duplicates, patient mapping, and clinical gold still require expert audit.",
        ]
    )
    counts = {
        "total": len(records),
        "train": split_counts["train"],
        "validation": split_counts["validation"],
        "test": split_counts["test"],
        "groups": len({record["group_id"] for record in records}),
        "by_domain": dict(domain_counts),
        "official_test_unlabeled": split_counts["official_test_unlabeled"],
        "quarantine": split_counts["quarantine"],
        "by_source": dict(Counter(record["source"] for record in records)),
        "by_annotation_type": dict(Counter(record["annotation_type"] for record in records)),
    }
    manifest = {
        "version": hasher.hexdigest(),
        "created_at": utcnow(),
        "counts": counts,
        "sources": source_status(root),
        "warnings": warnings,
        "split_policy": split_policy,
    }
    atomic_json(processed / "manifest.json", manifest)
    for split in ("train", "validation", "test", "official_test_unlabeled", "quarantine"):
        with (processed / f"{split}.jsonl").open("w", encoding="utf-8") as stream:
            for record in records:
                if record["split"] == split:
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    return manifest
