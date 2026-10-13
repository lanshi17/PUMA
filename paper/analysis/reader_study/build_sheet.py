"""Build a blinded rating sheet for a clinician reader study.

The AI panel already adjudicated these items, but it is a proxy: it never saw the images and,
on numeric items, is a deterministic restatement of a +/-2% rule. This script produces the
instrument a human rater needs, with every cue about the model, the strategy and the AI
verdict stripped out, plus the private key that lets `score_sheet.py` join the ratings back.

Items come from the audited runs in `analysis/panel/regpt-v1/`:

* all `*.blind.jsonl` rows -- non-numeric answers, the subset where no arithmetic rule applies
  and a human verdict actually carries information;
* optionally `--numeric N` rows from the measurement audit, to check whether a clinician
  accepts the same +/-2% band the panel applies.

Attention checks are inserted by copying the reference answer into the candidate slot; their
item ids are recorded in the key so careless sheets can be detected before scoring.

Run:

  code/pipeline/.venv/bin/python analysis/reader_study/build_sheet.py --numeric 20
"""

import argparse
import csv
import hashlib
import html
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER_ROOT = HERE.parent.parent
ROOT = PAPER_ROOT / "code"
PANEL = PAPER_ROOT / "analysis" / "panel" / "regpt-v1"
sys.path.insert(0, str(ROOT / "pipeline"))

from puma.data import DataStore  # noqa: E402

INSTRUCTIONS = """You are rating candidate answers produced by a prenatal ultrasound assistant.

For each item you see the question, the reference (gold) answer, and one candidate answer.
If an image path is given, open it before deciding.

Fill two columns per row:
  rater_acceptable : 1 if you would accept this answer as clinically usable, else 0
  rater_semantic   : 1 = fully equivalent, 0.5 = partially correct / missing detail, 0 = wrong
  comment          : optional, one line, only if you want to explain a 0

Do not try to guess which system produced which answer: the items are shuffled and no other
information about the answer is given. Some rows are deliberately trivial; rate them normally.
"""


def load_rows(pattern):
    rows = []
    for path in sorted(PANEL.glob(pattern)):
        for line in path.open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                row["_run"] = path.name.split(".")[0]
                rows.append(row)
    return rows


def panel_verdict(row):
    clinical = [v["clinical"] for v in row.get("votes", []) if v.get("clinical") is not None]
    semantic = [v["semantic"] for v in row.get("votes", []) if v.get("semantic") is not None]
    if not clinical:
        return None, None
    return sum(clinical) / len(clinical), (sum(semantic) / len(semantic) if semantic else None)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--numeric", type=int, default=20, help="numeric HC items to include")
    parser.add_argument("--attention", type=int, default=5, help="gold-copy attention checks")
    parser.add_argument("--seed", default="puma-reader-v1")
    parser.add_argument("--out", default=str(HERE / "sheet"))
    args = parser.parse_args()

    rng = random.Random(args.seed)
    rows = [r for r in load_rows("*.blind.jsonl") if r.get("candidate") and r.get("reference")]

    numeric = [r for r in load_rows("*.measurement.jsonl") if r.get("candidate") and r.get("reference")]
    numeric = numeric[: args.numeric] if args.numeric > 0 else []

    items = []
    for row in rows + numeric:
        clinical, semantic = panel_verdict(row)
        items.append({
            "record_id": row["record_id"],
            "run": row["_run"],
            "strategy": row.get("strategy"),
            "question": row.get("question", ""),
            "reference": row.get("reference", ""),
            "candidate": row.get("candidate", ""),
            "kind": "numeric" if row in numeric else "open",
            "ai_clinical": clinical,
            "ai_semantic": semantic,
            "attention": False,
        })

    datastore = DataStore(ROOT / "data")
    catalog = datastore.records
    by_id = catalog if isinstance(catalog, dict) else {r["id"]: r for r in catalog}
    resolved = 0
    for item in items:
        record = by_id.get(item["record_id"])
        image = record.get("image_path") if record else None
        item["image"] = image
        item["image_abs"] = str((ROOT / "data" / image).resolve()) if image else ""
        resolved += 1 if image else 0

    for index in range(args.attention):
        if not items:
            break
        source = items[rng.randrange(len(items))]
        clone = dict(source)
        clone["record_id"] = source["record_id"] + f"#attention{index}"
        clone["candidate"] = source["reference"]
        clone["attention"] = True
        items.append(clone)

    rng.shuffle(items)
    for number, item in enumerate(items, 1):
        item["item_id"] = f"R{number:03d}"

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    sheet_path = out_dir / "sheet.csv"
    with sheet_path.open("w", encoding="utf-8", newline="") as sink:
        writer = csv.writer(sink)
        writer.writerow(["item_id", "image", "question", "reference_answer", "candidate_answer",
                         "rater_acceptable", "rater_semantic", "comment"])
        for item in items:
            writer.writerow([item["item_id"], item["image"] or "", item["question"],
                             item["reference"], item["candidate"], "", "", ""])

    key = {
        "seed": args.seed,
        "items": {i["item_id"]: {k: v for k, v in i.items() if k != "item_id"} for i in items},
        "attention_ids": [i["item_id"] for i in items if i["attention"]],
        "counts": {"open": sum(1 for i in items if i["kind"] == "open"),
                   "numeric": sum(1 for i in items if i["kind"] == "numeric"),
                   "attention": sum(1 for i in items if i["attention"]),
                   "with_image": sum(1 for i in items if i.get("image"))},
    }
    key["digest"] = hashlib.sha256(
        json.dumps(key["items"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    (out_dir / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")

    body = [f"<p><b>{html.escape(INSTRUCTIONS).replace(chr(10), '<br>')}</b></p>",
            "<table border=1 cellspacing=0 cellpadding=4>",
            "<tr><th>item</th><th>image</th><th>question</th><th>reference</th>"
            "<th>candidate</th><th>acceptable</th><th>semantic</th><th>comment</th></tr>"]
    for item in items:
        image = ""
        if item["image_abs"]:
            image = f'<a href="file://{html.escape(item["image_abs"])}">open</a>'
        body.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "<td></td><td></td><td></td></tr>".format(
                item["item_id"], image, html.escape(item["question"]),
                html.escape(item["reference"]), html.escape(item["candidate"])))
    body.append("</table>")
    (out_dir / "sheet.html").write_text(
        "<html><meta charset='utf-8'><body>" + "\n".join(body) + "</body></html>", encoding="utf-8")

    print(json.dumps(key["counts"], ensure_ascii=False))
    print(f"resolved images: {resolved}/{len(items)}")
    print(f"wrote {sheet_path}, sheet.html and key.json (key digest {key['digest'][:16]})")
    print("Give the rater sheet.csv (or sheet.html) ONLY. key.json must not leave this directory.")


if __name__ == "__main__":
    main()
