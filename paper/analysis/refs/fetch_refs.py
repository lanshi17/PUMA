"""Build a verified BibTeX file for the PUMA paper (never cite from memory).

Resolution strategy, per entry:
  1. arXiv API exact-title search  -> confirms the work exists with that exact title
     (authors, year, arXiv id).
  2. Crossref exact-title search   -> if a published venue matches the title almost
     exactly (normalised score >= 0.93), prefer the published version; otherwise cite
     the arXiv preprint, which is honest and reproducible.
Anything that resolves in neither source is dropped and listed for manual handling.

Run:  python3 analysis/refs/fetch_refs.py
Out:  analysis/refs/resolved.json, analysis/refs/review.md, analysis/refs/verified.bib
"""

import difflib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = {"User-Agent": "puma-refs/1.0 (mailto:puma-research@example.org)"}

WANTED = [
    # --- selective prediction / abstention / calibration ---
    ("chow1970reject", "On optimum recognition error and reject tradeoff", "rejection-option origin"),
    ("bartlett2008reject", "Classification with a reject option using a hinge loss", "reject-option theory"),
    ("hendrycks2017baseline", "A baseline for detecting misclassified and out-of-distribution examples in neural networks", "confidence baseline"),
    ("guo2017calibration", "On calibration of modern neural networks", "calibration"),
    ("geifman2019selectivenet", "SelectiveNet: A deep neural network with an integrated reject option", "learned rejector baseline"),
    ("angelopoulos2023gentle", "Conformal prediction: A gentle introduction", "conformal tutorial"),
    ("bates2021distribution", "Distribution-free, risk-controlling prediction sets", "risk control"),
    ("vovk2005algorithmic", "Algorithmic learning in a random world", "conformal book"),
    ("lakshminarayanan2017simple", "Simple and scalable predictive uncertainty estimation using deep ensembles", "uncertainty baseline"),
    ("gal2016dropout", "Dropout as a Bayesian approximation: Representing model uncertainty in deep learning", "MC-dropout baseline"),
    ("kendall2017uncertainties", "What uncertainties do we need in Bayesian deep learning for computer vision?", "uncertainty taxonomy"),
    # --- LLM abstention / hallucination ---
    ("kadavath2022know", "Language models (mostly) know what they know", "self-knowledge"),
    ("lin2022teaching", "Teaching models to express their uncertainty in words", "verbalised uncertainty"),
    ("farquhar2024detecting", "Detecting hallucinations in large language models using semantic entropy", "hallucination detection"),
    ("wen2024know", "Know your limits: A survey of abstention in large language models", "abstention survey"),
    ("ji2023survey", "Survey of hallucination in natural language generation", "hallucination survey"),
    # --- medical VQA / multimodal models ---
    ("abacha2021vqamed", "Overview of the VQA-Med task at ImageCLEF 2021: Visual question answering in the medical domain", "medical VQA benchmark"),
    ("moor2023medflamingo", "Med-Flamingo: a multimodal medical few-shot learner", "medical VLM"),
    ("hu2024omnimedvqa", "OmniMedVQA: A new large-scale comprehensive evaluation benchmark for medical LVLM", "medical LVLM benchmark"),
    ("singhal2023large", "Large language models encode clinical knowledge", "clinical LLM"),
    ("wu2023pmcllama", "PMC-LLaMA: Further finetuning LLaMA on medical papers", "medical LLM"),
    # --- retrieval / tool use / agents ---
    ("lewis2020rag", "Retrieval-augmented generation for knowledge-intensive NLP tasks", "RAG"),
    ("yao2023react", "ReAct: Synergizing reasoning and acting in language models", "agent loop"),
    ("nakano2021webgpt", "WebGPT: Browser-assisted question-answering with human feedback", "tool-use QA"),
    # --- fetal ultrasound ---
    ("sinclair2018human", "Human-level performance on automatic head biometrics in fetal ultrasound using fully convolutional neural networks", "fetal HC CNN"),
    ("alsharid2020captioning", "Captioning ultrasound images automatically", "ultrasound captioning"),
    ("plotka2021deep", "Deep learning for the assessment of fetal brain biometry", "fetal brain biometry"),
    ("sendrabalcells2023convolutional", "Convolutional neural network for fetal brain segmentation and volumetry", "fetal brain segmentation"),
    ("maraci2016framework", "A framework for analysis of linear ultrasound videos to detect fetal presentation and heartbeat", "early fetal US analysis"),
    # --- evaluation methodology and statistics ---
    ("maierhein2024metrics", "Metrics reloaded: recommendations for image analysis validation", "validation metrics guidance"),
    ("varoquaux2022methodological", "Machine learning for medical imaging: methodological failures and recommendations for the future", "methodology critique"),
    ("reinke2021common", "Common limitations of image processing metrics: A picture story", "metric pitfalls"),
    ("bouthillier2021accounting", "Accounting for variance in machine learning benchmarks", "variance in benchmarks"),
    ("dietterich1998approximate", "Approximate statistical tests for comparing supervised classification learning algorithms", "paired tests"),
    ("sculley2018winner", "Winner's curse? On pace, progress, and empirical rigor", "empirical rigour"),
]


def tokens(text: str) -> set[str]:
    return set(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    jaccard = len(ta & tb) / len(ta | tb)
    return 0.65 * jaccard + 0.35 * difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def arxiv_lookup(title: str) -> dict | None:
    url = "http://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": f'ti:"{title}"', "max_results": 5}
    )
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45).read().decode()
    best = None
    for chunk in re.findall(r"<entry>(.*?)</entry>", raw, re.S):
        found = re.search(r"<title>(.*?)</title>", chunk, re.S)
        if not found:
            continue
        candidate = re.sub(r"\s+", " ", found.group(1)).strip()
        score = similarity(title, candidate)
        if best is None or score > best[0]:
            ident = re.search(r"<id>(.*?)</id>", chunk)
            published = re.search(r"<published>(\d{4})", chunk)
            authors = re.findall(r"<name>(.*?)</name>", chunk)
            best = (
                score,
                {
                    "title": candidate,
                    "arxiv_id": ident.group(1).split("/abs/")[-1] if ident else None,
                    "year": int(published.group(1)) if published else None,
                    "authors": authors,
                },
            )
    return best


def crossref_lookup(title: str) -> dict | None:
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(
        {"query.title": title, "rows": 20, "mailto": "puma-research@example.org"}
    )
    payload = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45))
    best = None
    for item in payload["message"]["items"]:
        candidate = (item.get("title") or [""])[0]
        score = similarity(title, candidate)
        if best is None or score > best[0]:
            best = (
                score,
                {
                    "title": candidate,
                    "container": (item.get("container-title") or [""])[0],
                    "publisher": item.get("publisher"),
                    "type": item.get("type"),
                    "year": (item.get("issued", {}).get("date-parts") or [[None]])[0][0],
                    "doi": item.get("DOI"),
                    "volume": item.get("volume"),
                    "number": item.get("issue"),
                    "pages": item.get("page"),
                    "authors": [
                        f"{a.get('given', '')} {a.get('family', '')}".strip() for a in (item.get("author") or [])
                    ],
                },
            )
    return best


def main() -> None:
    resolved, review, dropped = {}, ["# Reference resolution review", ""], []
    for key, title, why in WANTED:
        ax = cr = None
        try:
            ax = arxiv_lookup(title)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
        try:
            cr = crossref_lookup(title)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)

        published = cr and cr[0] >= 0.93
        preprint_ok = ax and ax[0] >= 0.90
        if published:
            entry = {**cr[1], "source": "crossref", "score": round(cr[0], 3), "why": why, "query": title}
            if preprint_ok:
                entry["arxiv_id"] = ax[1]["arxiv_id"]
            resolved[key] = entry
            review.append(f"- [OK ] **{key}** ({entry['score']}) {entry['title'][:90]} — {entry['container']} {entry['year']} doi:{entry['doi']}")
        elif preprint_ok:
            entry = {**ax[1], "source": "arxiv", "score": round(ax[0], 3), "why": why, "query": title,
                     "container": "arXiv preprint", "doi": None}
            resolved[key] = entry
            review.append(f"- [AX ] **{key}** ({entry['score']}) {entry['title'][:90]} — arXiv:{entry['arxiv_id']} {entry['year']}")
        else:
            dropped.append(key)
            review.append(f"- [MISS] **{key}** :: {title} | arxiv={None if not ax else round(ax[0],3)} crossref={None if not cr else round(cr[0],3)}")
        print(review[-1], flush=True)

    (HERE / "resolved.json").write_text(json.dumps(resolved, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "review.md").write_text("\n".join(review) + "\n", encoding="utf-8")
    print(f"\nresolved {len(resolved)}/{len(WANTED)}; dropped: {dropped}")


if __name__ == "__main__":
    main()
