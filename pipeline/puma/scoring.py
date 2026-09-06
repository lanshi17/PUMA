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


def aggregate(strategy: str, predictions: list[dict]):
    count = len(predictions)
    if not count:
        raise ValueError("无法聚合空评测")
    slices = {}
    for kind in sorted({p["annotation_type"] for p in predictions}):
        rows = [p for p in predictions if p["annotation_type"] == kind]
        slices[kind] = {
            "n": len(rows),
            "exact_match": sum(p["exact_match"] for p in rows) / len(rows),
            "token_f1": sum(p["token_f1"] for p in rows) / len(rows),
        }
    numeric = [p for p in predictions if "numeric_within_2mm" in p]
    numeric_errors = [
        p["numeric_absolute_error_mm"] for p in numeric if p["numeric_absolute_error_mm"] is not None
    ]
    return {
        "strategy": strategy,
        "n": count,
        "groups": len({p["group_id"] for p in predictions}),
        "exact_match": sum(p["exact_match"] for p in predictions) / count,
        "token_f1": sum(p["token_f1"] for p in predictions) / count,
        "coverage": sum(not p["abstained"] and not p.get("error") for p in predictions) / count,
        "mean_latency_ms": sum(p["metrics"]["latency_ms"] for p in predictions) / count,
        "total_tokens": sum(p["metrics"]["total_tokens"] for p in predictions),
        "calls": sum(p["metrics"]["calls"] for p in predictions),
        "usage_complete": all(p["metrics"].get("usage_complete", False) for p in predictions),
        "errors": sum(bool(p.get("error")) for p in predictions),
        "token_f1_ci95": group_bootstrap(predictions),
        "by_annotation_type": slices,
        "numeric_n": len(numeric),
        "numeric_within_2mm": sum(p["numeric_within_2mm"] for p in numeric) / len(numeric)
        if numeric
        else None,
        "numeric_mae_mm": sum(numeric_errors) / len(numeric_errors) if numeric_errors else None,
    }


def paired_comparisons(predictions: dict[str, list[dict]]):
    baseline = {p["record_id"]: p for p in predictions.get("direct_vqa", [])}
    output = []
    for strategy, rows in predictions.items():
        if strategy == "direct_vqa" or not baseline:
            continue
        differences = [
            {"group_id": p["group_id"], "token_f1": p["token_f1"] - baseline[p["record_id"]]["token_f1"]}
            for p in rows
            if p["record_id"] in baseline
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
