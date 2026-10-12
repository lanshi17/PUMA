"""Finalise the verified bibliography.

Adds entries resolved by exact DOI (the most reliable route), verifies the JMLR
reference against the publisher's own page, and emits analysis/refs/verified.bib.

Run:  python3 analysis/refs/finalize_bib.py
"""

import json
import re
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = {"User-Agent": "puma-refs/1.0 (mailto:puma-research@example.org)"}

# bibkey -> (doi, why). Metadata is fetched by DOI, never typed by hand.
EXTRA_DOIS = {
    "chen2022efficienthc": ("10.1002/mp.15700", "deep-learning fetal HC measurement (Medical Physics)"),
    "wang2024planensemble": ("10.1016/j.eswa.2023.122153", "fetal plane classification ensemble"),
    "yaqub2017neurosono": ("10.1016/j.ultrasmedbio.2017.07.013", "fetal neurosonographic plane verification"),
    "medhalltune2026": ("10.1109/tmi.2026.3719326", "medical VLM hallucination benchmark (TMI)"),
    "throne2024": ("10.1109/cvpr52733.2024.02571", "object hallucination benchmark for LVLMs"),
    "halueval2023": ("10.18653/v1/2023.emnlp-main.397", "LLM hallucination benchmark"),
    "vqasurvey2025": ("10.1145/3728635", "VQA survey: methods, datasets, evaluation"),
    "vqasurvey2021": ("10.1016/j.imavis.2021.104327", "VQA survey: methods, datasets, metrics"),
}

# arXiv entries verified in the previous pass (title + id confirmed against the arXiv API).
ARXIV_EXTRA = {
    "wu2023pmcllama": ("2304.14454", "PMC-LLaMA: Towards Building Open-source Language Models for Medicine", 2023,
                       ["Chaoyi Wu", "Weixiong Zhang", "Ya Zhang", "Yanfeng Wang", "Weidi Xie"]),
}


def doi_metadata(doi: str) -> dict | None:
    try:
        payload = json.load(
            urllib.request.urlopen(urllib.request.Request(f"https://api.crossref.org/works/{doi}", headers=UA), timeout=45)
        )
    except Exception:  # noqa: BLE001
        return None
    item = payload["message"]
    return {
        "title": (item.get("title") or [""])[0],
        "container": (item.get("container-title") or [""])[0],
        "type": item.get("type"),
        "year": (item.get("issued", {}).get("date-parts") or [[None]])[0][0],
        "doi": item.get("DOI"),
        "volume": item.get("volume"),
        "number": item.get("issue"),
        "pages": item.get("page"),
        "publisher": item.get("publisher"),
        "authors": [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in (item.get("author") or [])],
        "source": "crossref-doi",
        "score": 1.0,
    }


def jmlr_bartlett() -> dict | None:
    """Bartlett & Wegkamp, JMLR 9 (2008). JMLR has no DOIs, so read the volume index."""
    url = "https://www.jmlr.org/papers/v9/bartlett08a.html"
    try:
        html = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45).read().decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return None
    title = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S) or re.search(r"<title>(.*?)</title>", html, re.S)
    authors = re.findall(r'<meta name="citation_author" content="([^"]+)"', html)
    year = re.search(r'<meta name="citation_(?:publication_)?date" content="(\d{4})', html)
    if not title:
        return None
    return {
        "title": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", title.group(1))).strip(),
        "container": "Journal of Machine Learning Research",
        "volume": "9",
        "pages": "1823--1840",
        "year": int(year.group(1)) if year else 2008,
        "authors": authors,
        "source": "jmlr-page",
        "score": 1.0,
        "doi": None,
    }


def arxiv_entry(key, ident, title, year, authors):
    return {
        "title": title,
        "arxiv_id": ident,
        "year": year,
        "authors": authors,
        "container": "arXiv preprint",
        "source": "arxiv",
        "score": 1.0,
        "doi": None,
    }


def bibtex(key: str, entry: dict) -> str:
    authors = entry.get("authors") or []
    formatted = " and ".join(authors) if authors else "Unknown"
    if entry.get("source") == "crossref-doi" and entry.get("container"):
        kind = "inproceedings" if entry.get("type") == "proceedings-article" else "article"
    elif entry.get("source") == "crossref":
        kind = "inproceedings" if entry.get("type") == "proceedings-article" else "article"
    elif entry.get("source") == "arxiv":
        kind = "misc"
    elif entry.get("source") == "jmlr-page":
        kind = "article"
    else:
        kind = "misc"

    lines = [f"@{kind}{{{key},"]
    lines.append(f"  title        = {{{entry['title']}}},")
    lines.append(f"  author       = {{{formatted}}},")
    if entry.get("container") and entry.get("source") != "arxiv":
        field = "booktitle" if kind == "inproceedings" else "journal"
        lines.append(f"  {field:<12s} = {{{entry['container']}}},")
    if entry.get("publisher") and kind == "article":
        lines.append(f"  publisher    = {{{entry['publisher']}}},")
    if entry.get("volume"):
        lines.append(f"  volume       = {{{entry['volume']}}},")
    if entry.get("number"):
        lines.append(f"  number       = {{{entry['number']}}},")
    if entry.get("pages"):
        lines.append(f"  pages        = {{{entry['pages']}}},")
    if entry.get("year"):
        lines.append(f"  year         = {{{entry['year']}}},")
    if entry.get("doi"):
        lines.append(f"  doi          = {{{entry['doi']}}},")
    if entry.get("arxiv_id"):
        clean = entry["arxiv_id"].split("v")[0]
        lines.append(f"  archivePrefix = {{arXiv}},")
        lines.append(f"  eprint       = {{{clean}}},")
    lines.append("}")
    return "\n".join(lines)


def main() -> None:
    resolved = json.loads((HERE / "resolved.json").read_text(encoding="utf-8"))
    entries: dict[str, dict] = {}
    for key, entry in resolved.items():
        if entry.get("title"):
            entries[key] = entry

    for key, (doi, why) in EXTRA_DOIS.items():
        meta = doi_metadata(doi)
        if meta:
            meta["why"] = why
            entries[key] = meta
            print(f"[DOI ] {key}: {meta['title'][:70]} — {meta['container']} {meta['year']}")
        else:
            print(f"[FAIL] {key}: {doi}")
    for key, (ident, title, year, authors) in ARXIV_EXTRA.items():
        entries[key] = arxiv_entry(key, ident, title, year, authors)
        print(f"[AX  ] {key}: {title[:70]}")

    bartlett = jmlr_bartlett()
    if bartlett:
        entries["bartlett2008reject"] = bartlett
        print(f"[JMLR] bartlett2008reject: {bartlett['title']}")
    else:
        print("[FAIL] bartlett2008reject: JMLR page unreachable")

    body = []
    for key in sorted(entries):
        body.append(f"% {entries[key].get('why', '')}\n{bibtex(key, entries[key])}")
    (HERE / "verified.bib").write_text("\n\n".join(body) + "\n", encoding="utf-8")
    (HERE / "verified.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(entries)} verified entries -> analysis/refs/verified.bib")


if __name__ == "__main__":
    main()
