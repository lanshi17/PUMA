"""Caption-confirmed PMC fetal ultrasound selection without the 19 GB image ZIP."""

from __future__ import annotations

import csv
import html
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .download import atomic_json, download_file

PRENATAL = re.compile(
    r"\b(?:prenatal|antenatal|fetal|foetal|fetus|foetus|pregnan\w*|gestation\w*|placent\w*|obstetric\w*|amniotic|biparietal|nuchal translucency|crown.rump|umbilical)\b|产前|胎儿|胎盘|妊娠|孕周|怀孕|产检|羊水|脐带|双顶径|四维彩超|唐氏筛查",
    re.IGNORECASE,
)
ULTRASOUND = re.compile(
    r"ultrason\w*|sonogra\w*|echogra\w*|echocardiogra\w*|transabdominal|transvaginal|doppler|超声|彩超|B超",
    re.IGNORECASE,
)
EXCLUDED = re.compile(
    r"post.?mortem|autopsy|stillborn|ex.?vivo|phantom|\b(?:mice|mouse|rat|rats|ovine|bovine|sheep|porcine)\b",
    re.IGNORECASE,
)


def prenatal_candidate(question: str, answer: str) -> bool:
    """Distractor choices are intentionally not arguments to this filter."""
    return bool(PRENATAL.search(question + " " + answer))


def confirmed_caption(caption: str, article_title: str = "") -> bool:
    # Both an ultrasound caption and prenatal context are required; keywords in QA
    # alone never confirm the image. Ex vivo / postmortem / animal images are excluded.
    context = article_title + " " + caption
    return bool(ULTRASOUND.search(caption) and PRENATAL.search(context) and not EXCLUDED.search(context))


def _figure_number(value: str) -> str:
    value = re.sub(r"\.(?:jpg|png|jpeg)$", "", value, flags=re.IGNORECASE)
    match = re.search(r"(?:fig(?:ure)?|f)[_-]?0*(\d+)$", value, re.IGNORECASE)
    return str(int(match[1])) if match else value.casefold()


def _article_figures(root: Path, article: str) -> dict:
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{article}/fullTextXML"
    path = download_file(root, "pmc_vqa", f"articles/{article}.xml", url)
    text = path.read_text(encoding="utf-8")
    tree = ET.fromstring(text)
    title = " ".join(tree.findtext(".//article-title", default="").split())
    license_text = " ".join(" ".join(element.itertext()) for element in tree.findall(".//permissions"))
    license_links = [
        element.get("{http://www.w3.org/1999/xlink}href") for element in tree.findall(".//license")
    ]
    figures = {}
    for block in re.findall(r"<fig\b[^>]*>.*?</fig>", text, re.DOTALL):
        try:
            element = ET.fromstring(block)
        except ET.ParseError:
            continue
        identifier = element.attrib.get("id", "")
        captions = element.findall("caption")
        caption = " ".join(" ".join(item.itertext()) for item in captions)
        if not confirmed_caption(caption, title):
            continue
        paths = re.findall(r"<\?cloudpmc-path\s+(blobs/[^?]+\.(?:jpg|jpeg|png))\s*\?>", block, re.IGNORECASE)
        if not paths:
            continue
        figures[_figure_number(identifier)] = {
            "caption": html.unescape(caption),
            "article_title": title,
            "image_url": "https://cdn.ncbi.nlm.nih.gov/pmc/" + paths[0].strip(),
            "article_url": url,
            "article_license": license_text,
            "article_license_links": license_links,
        }
    return figures


def collect_pmc(root: Path, max_articles: int = 500) -> tuple[list[dict], dict]:
    base = root / "raw/pmc_vqa"
    all_rows = []
    for filename, official in (("train.csv", "train"), ("test.csv", "test"), ("test_clean.csv", "test")):
        path = base / filename
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row_number, row in enumerate(csv.DictReader(stream), 2):
                article = re.match(r"PMC\d+", row.get("Figure_path", ""))
                if article:
                    all_rows.append(
                        {
                            **row,
                            "article_id": article[0],
                            "official_split": official,
                            "source_file": filename,
                            "source_row": row_number,
                        }
                    )
    candidates = {
        row["article_id"]
        for row in all_rows
        if prenatal_candidate(row.get("Question", ""), row.get("Answer", ""))
    }
    order = sorted(candidates, key=lambda value: (value != "PMC8159644", value))
    selected = order[:max_articles]
    article_figures = {}
    failures = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(_article_figures, root, article): article for article in selected}
        for future in as_completed(futures):
            article = futures[future]
            try:
                article_figures[article] = future.result()
            except (RuntimeError, OSError, ValueError, ET.ParseError) as exc:
                failures[article] = str(exc)[:300]
    result, seen, image_cache = [], set(), {}
    for row in all_rows:
        article = row["article_id"]
        figure = article_figures.get(article, {}).get(_figure_number(row["Figure_path"]))
        if not figure:
            continue
        question, answer = row.get("Question", "").strip(), row.get("Answer", "").strip()
        key = (row["Figure_path"], question, answer)
        if not question or not answer or key in seen:
            continue
        # A figure from test_clean is normally also in test.csv; preserve both references.
        try:
            if row["Figure_path"] not in image_cache:
                image_cache[row["Figure_path"]] = download_file(
                    root, "pmc_vqa", f"images/{row['Figure_path']}", figure["image_url"]
                )
            image_path = image_cache[row["Figure_path"]]
        except (RuntimeError, OSError, ValueError) as exc:
            failures[row["Figure_path"]] = str(exc)[:300]
            continue
        seen.add(key)
        result.append(
            {
                "source": "pmc_vqa",
                "question": question,
                "answer": answer,
                "image_path": image_path.relative_to(root).as_posix(),
                "modality": "ultrasound",
                "domain": "prenatal_visual",
                "group_id": article,
                "official_split": row["official_split"],
                "annotation_type": "native_vqa",
                "provenance": {
                    **figure,
                    "article_id": article,
                    "source_file": row["source_file"],
                    "source_row": row["source_row"],
                    "figure_path": row["Figure_path"],
                    "prenatal_visual_confirmed": True,
                    "confirmation_method": "ultrasound figure caption plus prenatal caption/article title; not clinician validation",
                    "clinical_gold_reviewed": False,
                },
            }
        )
    audit = {
        "total_csv_rows": len(all_rows),
        "candidate_articles": len(candidates),
        "attempted_articles": len(selected),
        "pending_articles": order[max_articles:],
        "failed_articles": failures,
        "confirmed_qa": len(result),
        "confirmed_images": len(image_cache),
        "filter": "correct Question+Answer -> article caption/title -> ultrasound+prenatal context, excludes postmortem/animal/ex-vivo; all eligible image QA retained",
    }
    atomic_json(root / "processed/pmc-screening.json", audit)
    return result, audit
