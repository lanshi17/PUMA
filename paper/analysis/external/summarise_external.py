"""Summarise the external-cohort rows without re-calling the API.

run_external.py crashed at the aggregation step because puma.scoring.aggregate() expects an
`annotation_type` field that plane-classification rows do not carry. The 400 inferences were
already written to jsonl, so this recomputes the summary from disk.
"""
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def summarise(rows):
    scored = [r for r in rows if "exact_match" in r]
    answered = [r for r in scored if not r.get("abstained")]
    abstained = [r for r in scored if r.get("abstained")]
    right = [r for r in answered if r["exact_match"]]
    return {
        "n_scored": len(scored),
        "errors": len(rows) - len(scored),
        "exact_match": round(sum(r["exact_match"] for r in scored) / len(scored), 4) if scored else None,
        "token_f1": round(sum(r.get("token_f1", 0.0) for r in scored) / len(scored), 4) if scored else None,
        "answered": len(answered),
        "abstained": len(abstained),
        "abstention_rate": round(len(abstained) / len(scored), 4) if scored else None,
        "exact_match_when_answered": round(len(right) / len(answered), 4) if answered else None,
        "fabrications": len(answered) - len(right),
        "mean_latency_s": round(sum(r.get("latency_ms", 0) for r in scored) / len(scored) / 1000, 1) if scored else None,
    }


def main():
    by = defaultdict(list)
    for path in sorted(HERE.glob("gpt-6.*.jsonl")):
        if "forced" in path.name:
            continue
        strategy = path.name.split(".")[1]
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                by[strategy].append(json.loads(line))
    out = {"cohort": "FETAL_PLANES_DB official test split (different site); internal split=test",
           "model": "gpt-6", "results": {s: summarise(rows) for s, rows in sorted(by.items())}}
    (HERE / "gpt-6.external.summary.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for s, v in out["results"].items():
        print(f"{s:12s} n={v['n_scored']:4d} exact={v['exact_match']} f1={v['token_f1']} "
              f"abst={v['abstained']}/{v['n_scored']} ({v['abstention_rate']}) "
              f"acc|answered={v['exact_match_when_answered']} fabrications={v['fabrications']}")
    print("wrote gpt-6.external.summary.json")


if __name__ == "__main__":
    main()
