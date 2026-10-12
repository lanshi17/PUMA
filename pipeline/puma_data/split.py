"""Connected-component splits: the unit of allocation is a case, never a QA row."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict


def normalized_text(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value).casefold()).strip()


def record_keys(record: dict) -> set[str]:
    provenance = record.get("provenance", {})
    keys = {f"group:{record['source']}:{record['group_id']}"}
    for name in ("patient_id", "examination_id", "article_id", "dialogue_id"):
        if provenance.get(name):
            namespace = "pmc" if name == "article_id" else record["source"]
            keys.add(f"{name}:{namespace}:{provenance[name]}")
    if record.get("image_path"):
        keys.add(f"image:{record['image_path']}")
        if provenance.get("image_sha256"):
            keys.add(f"image_content:{provenance['image_sha256']}")
        if provenance.get("pixel_sha256"):
            keys.add(f"image_pixels:{provenance['pixel_sha256']}")
    else:
        # Generic visual questions ("What modality?", "CT") do not identify a patient.
        # Text-only duplicate QA across source repositories must stay together.
        question = normalized_text(record["question"])
        answer = normalized_text(record["answer"])
        keys.add("text:" + hashlib.sha256((question + "\0" + answer).encode()).hexdigest())
    return keys


def assign_splits(records: list[dict], seed: str = "puma-v1-2026") -> list[dict]:
    parent = list(range(len(records)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left, right):
        left, right = find(left), find(right)
        if left != right:
            parent[max(left, right)] = min(left, right)

    owner = {}
    keys_by_index = []
    for index, record in enumerate(records):
        keys = record_keys(record)
        keys_by_index.append(keys)
        for key in keys:
            if key in owner:
                union(index, owner[key])
            else:
                owner[key] = index
    groups = defaultdict(list)
    for index in range(len(records)):
        groups[find(index)].append(index)
    for indexes in groups.values():
        keys = sorted({key for index in indexes for key in keys_by_index[index]})
        group_id = hashlib.sha256("\n".join(keys).encode()).hexdigest()[:24]
        score = int(hashlib.sha256(f"{seed}:{group_id}".encode()).hexdigest()[:12], 16) / 16**12
        officials = {records[index].get("official_split") for index in indexes} - {None, ""}
        priority = next(
            (name for name in ("official_test_unlabeled", "test", "validation") if name in officials), None
        )
        generated = (
            ("validation" if score < 0.15 else "train")
            if "train" in officials
            else ("train" if score < 0.70 else "validation" if score < 0.85 else "test")
        )
        for index in indexes:
            record = records[index]
            record["group_id"] = group_id
            if record.get("provenance", {}).get("quarantine_reason"):
                record["split"] = "quarantine"
            elif priority:
                if record.get("official_split") == priority:
                    record["split"] = priority
                else:
                    record["split"] = "quarantine"
                    record["provenance"]["quarantine_reason"] = (
                        f"Connected group overlaps official {priority}"
                    )
            else:
                record["split"] = generated
    return records


def validate_splits(records: list[dict]) -> None:
    groups = defaultdict(set)
    all_keys = defaultdict(set)
    ids = set()
    for record in records:
        if record["id"] in ids:
            raise ValueError(f"Duplicate record id: {record['id']}")
        ids.add(record["id"])
        if record["split"] == "quarantine":
            continue
        groups[record["group_id"]].add(record["split"])
        for key in record_keys(record):
            all_keys[key].add(record["split"])
        if record["split"] in {"train", "validation", "test"} and not record["answer"].strip():
            raise ValueError("Scorable record has no gold answer")
        if record["domain"] == "prenatal_visual" and not record["provenance"].get(
            "prenatal_visual_confirmed"
        ):
            raise ValueError("Prenatal visual record lacks domain confirmation")
    if any(len(values) > 1 for values in groups.values()) or any(
        len(values) > 1 for values in all_keys.values()
    ):
        raise ValueError("Leakage: a connected identity occurs in multiple active splits")
