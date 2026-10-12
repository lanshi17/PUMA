"""Pre-registered 4-way grouped split of the labelled HC18 images.

Why: the 999 labelled HC18 images are already fully consumed by the original
protocol (736 fit / 130 model-selection holdout / 133 strategy validation), so no
image is untouched by every decision. A scorable *frozen* test partition
therefore requires a fresh partition and a retrain, with the new partition
committed before any model is trained.

Protocol (pre-registered in analysis/refreeze/README.md):
  fit           58%  train the segmentation model
  model_select  12%  early stopping / best-epoch selection only
  calibration   15%  derive the coverage gate by selective risk control
  frozen_test   15%  touched exactly once, after weights and gate are frozen

Assignment is a deterministic SHA-256 of "puma-refreeze-v1:" + examination id,
so it can be reproduced without carrying a file around, while split.json records
the exact assignment and a digest for pre-registration.

Run:  code/pipeline/.venv/bin/python analysis/refreeze/make_split.py
"""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"

SEED = "puma-refreeze-v1:"
FRACTIONS = [("fit", 0.58), ("model_select", 0.12), ("calibration", 0.15), ("frozen_test", 0.15)]


def bucket(examination: str) -> str:
    value = int(hashlib.sha256((SEED + examination).encode()).hexdigest()[:8], 16) % 10000 / 10000.0
    acc = 0.0
    for name, fraction in FRACTIONS:
        acc += fraction
        if value < acc:
            return name
    return FRACTIONS[-1][0]


def main() -> None:
    labels: dict[str, dict] = {}
    with (DATA / "processed/records.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if record.get("source") != "hc18" or record.get("split") not in {"train", "validation"}:
                continue
            provenance = record.get("provenance", {})
            examination = provenance.get("examination_id") or record["image_path"]
            image = DATA / record["image_path"]
            annotation = image.with_name(image.stem + "_Annotation.png")
            if not image.is_file() or not annotation.is_file():
                continue
            labels[image.name] = {
                "image": str(image.relative_to(DATA)),
                "annotation": str(annotation.relative_to(DATA)),
                "examination": examination,
                "original_split": record["split"],
                "gold_mm": provenance.get("gold_head_circumference_mm"),
                "pixel_size": provenance.get("pixel_spacing_mm") or provenance.get("pixel_size"),
                "partition": bucket(examination),
            }

    partitions: dict[str, list[str]] = {name: [] for name, _ in FRACTIONS}
    for name, entry in labels.items():
        partitions[entry["partition"]].append(name)
    for value in partitions.values():
        value.sort()

    golds_missing = [n for n, e in labels.items() if not e.get("gold_mm")]
    digest = hashlib.sha256(
        json.dumps({k: v for k, v in sorted(partitions.items())}, sort_keys=True).encode()
    ).hexdigest()

    out = {
        "seed": SEED,
        "fractions": FRACTIONS,
        "source": "code/data/processed/records.jsonl (hc18, splits train+validation)",
        "n_images": len(labels),
        "counts": {k: len(v) for k, v in partitions.items()},
        "digest": digest,
        "images_without_gold": golds_missing,
        "partitions": partitions,
        "entries": labels,
        "note": (
            "HC18 carries no patient identifier; examination_id equals the image stem here, "
            "so this is an image-level split and cannot exclude perceptual near-duplicates."
        ),
    }
    target = HERE / "split.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"wrote {target}")
    print("counts:", out["counts"])
    print("digest:", digest)
    print("images without gold:", len(golds_missing))
    overlap = set(partitions["calibration"]) & set(partitions["frozen_test"])
    print("calibration ∩ frozen_test:", len(overlap))


if __name__ == "__main__":
    main()
