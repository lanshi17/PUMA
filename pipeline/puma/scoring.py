import math
import random
import re
import unicodedata
from collections import Counter


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text)).lower()
    return " ".join(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?|[\u4e00-\u9fff]", text))


def score_answer(prediction: str, reference: str, abstained: bool = False):
    expected, actual = normalized(reference), normalized(prediction)
    expected_tokens, actual_tokens = Counter(expected.split()), Counter(actual.split())
    overlap = sum((expected_tokens & actual_tokens).values())
    denominator = sum(expected_tokens.values()) + sum(actual_tokens.values())
    score = {
        "exact_match": float(actual == expected and not abstained),
        "token_f1": 2 * overlap / denominator if denominator and not abstained else 0.0,
    }
    # Explicit, preregistered engineering tolerance. Not a clinical accuracy claim.
    ref_number = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米)\s*", reference.lower())
    if ref_number:
        predicted = re.findall(r"(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米)", prediction.lower())
        if len(predicted) == 1 and not abstained:
            target = float(ref_number[1]) * (10 if ref_number[2] in {"cm", "厘米"} else 1)
            value = float(predicted[0][0]) * (10 if predicted[0][1] in {"cm", "厘米"} else 1)
            error = abs(value - target)
            score.update({"numeric_absolute_error_mm": error, "numeric_within_2mm": float(error <= 2)})
        else:
            score.update({"numeric_absolute_error_mm": None, "numeric_within_2mm": 0.0})
    return score


def group_bootstrap(values: list[dict], key="token_f1", iterations=1000):
    groups = {}
    for value in values:
        groups.setdefault(value["group_id"], []).append(value[key])
    if len(groups) < 2:
        return None
    samples = list(groups.values())
    rng = random.Random(20260906)
    means = []
    for _ in range(iterations):
        selected = [sample for group in rng.choices(samples, k=len(samples)) for sample in group]
        means.append(sum(selected) / len(selected))
    means.sort()
    return [means[math.floor(iterations * 0.025)], means[min(iterations - 1, math.floor(iterations * 0.975))]]


def lockable_censoring(result: dict):
    # Selection requires infrastructure losses to stay a footnote: at most 5% of the
    # sampled items may be censored before metrics are considered unreliable.
    censored = result.get("transport_errors", 0)
    return censored <= 0.05 * (result["n"] + censored)


def aggregate(strategy: str, predictions: list[dict]):
    scored = [p for p in predictions if not p.get("censored")]
    transport_errors = len(predictions) - len(scored)
    count = len(scored)
    if not count:
        return {
            "strategy": strategy,
            "n": 0,
            "groups": 0,
            "exact_match": 0.0,
            "token_f1": 0.0,
            "coverage": 0.0,
            "mean_latency_ms": 0.0,
            "total_tokens": sum(p["metrics"]["total_tokens"] for p in predictions),
            "calls": sum(p["metrics"]["calls"] for p in predictions),
            "usage_complete": False,
            "errors": 0,
            "transport_errors": transport_errors,
            "token_f1_ci95": None,
            "by_annotation_type": {},
            "numeric_n": 0,
            "numeric_within_2mm": None,
            "numeric_mae_mm": None,
        }
    slices = {}
    for kind in sorted({p["annotation_type"] for p in scored}):
        rows = [p for p in scored if p["annotation_type"] == kind]
        slices[kind] = {
            "n": len(rows),
            "exact_match": sum(p["exact_match"] for p in rows) / len(rows),
            "token_f1": sum(p["token_f1"] for p in rows) / len(rows),
        }
    numeric = [p for p in scored if "numeric_within_2mm" in p]
    numeric_errors = [
        p["numeric_absolute_error_mm"] for p in numeric if p["numeric_absolute_error_mm"] is not None
    ]
    return {
        "strategy": strategy,
        "n": count,
        "groups": len({p["group_id"] for p in scored}),
        "exact_match": sum(p["exact_match"] for p in scored) / count,
        "token_f1": sum(p["token_f1"] for p in scored) / count,
        "coverage": sum(not p["abstained"] and not p.get("error") for p in scored) / count,
        "mean_latency_ms": sum(p["metrics"]["latency_ms"] for p in scored) / count,
        "total_tokens": sum(p["metrics"]["total_tokens"] for p in predictions),
        "calls": sum(p["metrics"]["calls"] for p in predictions),
        "usage_complete": all(p["metrics"].get("usage_complete", False) for p in scored),
        "errors": sum(bool(p.get("error") and not p.get("censored")) for p in predictions),
        "transport_errors": transport_errors,
        "token_f1_ci95": group_bootstrap(scored),
        "by_annotation_type": slices,
        "numeric_n": len(numeric),
        "numeric_within_2mm": sum(p["numeric_within_2mm"] for p in numeric) / len(numeric)
        if numeric
        else None,
        "numeric_mae_mm": sum(numeric_errors) / len(numeric_errors) if numeric_errors else None,
    }


def paired_comparisons(predictions: dict[str, list[dict]]):
    baseline = {p["record_id"]: p for p in predictions.get("direct_vqa", []) if not p.get("censored")}
    output = []
    for strategy, rows in predictions.items():
        if strategy == "direct_vqa" or not baseline:
            continue
        differences = [
            {"group_id": p["group_id"], "token_f1": p["token_f1"] - baseline[p["record_id"]]["token_f1"]}
            for p in rows
            if not p.get("censored") and p["record_id"] in baseline
        ]
        output.append(
            {
                "strategy": strategy,
                "baseline": "direct_vqa",
                "token_f1_delta": sum(p["token_f1"] for p in differences) / len(differences),
                "paired_group_ci95": group_bootstrap(differences),
            }
        )
    return output
