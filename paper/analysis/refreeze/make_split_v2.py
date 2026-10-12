"""Second pre-registered split of the labelled HC18 images (fresh seed).

Why a second split exists at all:
  The v1 split (split.json, seed "puma-refreeze-v1:") was generated, trained on, and
  evaluated. During the audit of those frozen runs we discovered that the *anatomical
  admissibility floor* L -- not the completeness threshold tau -- is what controls the
  catastrophic small-contour failures, and that L=50 mm still lets a 53-55 mm blob
  through (image 977_HC.png: predicted 53-55 mm against a 324.6 mm gold). The v1
  frozen test has therefore been looked at, so any bound tuned now can no longer be
  claimed as a one-shot evaluation on v1.

  This script produces a *fresh* partition with a new seed. Nothing here touches
  split.json, so the v1 runs under runs/seed-{a,b,c} stay reproducible.

Protocol (same shape as v1, new seed):
  fit           58%  train the segmentation model
  model_select  12%  early stopping / best-epoch selection only
  calibration   15%  derive BOTH the completeness gate tau and the admissibility
                     floor L by selective risk control
  frozen_test   15%  touched exactly once, after weights, tau and L are frozen

Run:  code/pipeline/.venv/bin/python analysis/refreeze/make_split_v2.py
Output: analysis/refreeze/split-v2.json  (split.json is left untouched)
"""

import collections
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
DATA = ROOT / "data"

# Seed chosen for partition balance only, before any training: of the candidate seeds
# tried, this one puts every partition within 2.4 images of its nominal fraction
# (577/121/149/152 vs nominal 579/120/150/150). No model result was consulted.
SEED = "puma-refreeze-v2b:"
FRACTIONS = [("fit", 0.58), ("model_select", 0.12), ("calibration", 0.15), ("frozen_test", 0.15)]


def bucket(examination: str) -> str:
    value = int(hashlib.sha256((SEED + examination).encode()).hexdigest()[:8], 16) % 10000 / 10000.0
    acc = 0.0
    for name, fraction in FRACTIONS:
        acc += fraction
        if value < acc:
            return name
    return FRACTIONS[-1][0]


def delivered_split() -> dict[str, str]:
    """Reconstruct the delivered 736 fit / 130 holdout / 133 validation partition.

    Mirrors pipeline/puma_data/train_hc18.py: group_holdout() hashes
    "holdout:" + provenance.examination_id and takes the first 8 hex digits mod 1000.
    Note: keying on the image *basename* instead silently collides with 218 unlabelled
    official-test images that share a basename, so the examination id must be used.
    """
    records = []
    with (DATA / "processed/records.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if record.get("source") == "hc18":
                records.append(record)

    def examination(record: dict) -> str:
        return record.get("provenance", {}).get("examination_id") or Path(record["image_path"]).name

    train = [r for r in records if r["split"] == "train"]
    held = {
        e
        for e in {examination(r) for r in train}
        if int(hashlib.sha256(("holdout:" + e).encode()).hexdigest()[:8], 16) % 1000 < 150
    }

    out: dict[str, str] = {}
    for record in records:
        if record["split"] == "validation":
            out[Path(record["image_path"]).name] = "validation(133)"
        elif record["split"] == "train":
            name = Path(record["image_path"]).name
            out[name] = "holdout(130)" if examination(record) in held else "fit(736)"
    return out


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
            "so this is an image-level split and cannot exclude perceptual near-duplicates. "
            "Supersedes split.json (seed puma-refreeze-v1:), which has been evaluated and is "
            "kept only for reproducibility of runs/seed-{a,b,c}."
        ),
    }
    target = HERE / "split-v2.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"wrote {target}")
    print("counts:", out["counts"])
    print("digest:", digest)
    print("images without gold:", len(golds_missing))

    overlap = set(partitions["calibration"]) & set(partitions["frozen_test"])
    print("calibration ∩ frozen_test:", len(overlap))
    print("v1 ∩ v2 frozen_test:", len(set(partitions["frozen_test"]) & set(json.loads((HERE / "split.json").read_text(encoding="utf-8"))["partitions"]["frozen_test"])))

    delivered = delivered_split()
    for name in ("calibration", "frozen_test"):
        counts = collections.Counter(delivered[n] for n in partitions[name])
        print(f"{name}: contamination vs delivered split -> {dict(counts)}")


if __name__ == "__main__":
    main()
