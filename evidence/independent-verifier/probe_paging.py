#!/usr/bin/env python3
"""Independent verifier probe: /v1/datasets/records paging (pipeline/puma/app.py).

Runs the *real* FastAPI app (real DataStore, real endpoint) against (a) a controlled temp data dir
and (b) the repository's real data dir.
"""
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pipeline"))

from fastapi.testclient import TestClient  # noqa: E402

from puma.app import create_app  # noqa: E402
from puma.config import Settings  # noqa: E402

FAILS = []
CHECKS = []


def check(name, condition, detail=""):
    CHECKS.append((name, bool(condition), detail))
    if not condition:
        FAILS.append((name, detail))
    print(f"  {'ok  ' if condition else 'FAIL'} {name} {detail}")


def build_client(data_dir):
    settings = Settings(data_dir=data_dir)
    app = create_app(settings=settings, provider=object(), measurement=object())
    return TestClient(app)


def get(client, **params):
    r = client.get("/v1/datasets/records", params=params)
    try:
        body = r.json()
    except Exception:
        body = r.text
    return r.status_code, body


def synthetic_dir():
    rows = []
    for i in range(5):
        rows.append({"id": f"val-{i}", "split": "validation", "image_path": None, "n": i})
    for i in range(2):
        rows.append({"id": f"trn-{i}", "split": "train", "image_path": None, "n": i})
    rows.append({"id": "qua-0", "split": "quarantine", "image_path": None, "n": 0})
    d = Path(tempfile.mkdtemp(prefix="puma-paging-"))
    (d / "processed").mkdir()
    (d / "processed" / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (d / "processed" / "manifest.json").write_text("{}")
    return d, rows


def sweep(client, split, rows, total):
    combos = [(1, 0), (2, 0), (5, 0), (5, 1), (5, 4), (5, 5), (5, 6), (6, 0), (20, 4), (3, 2),
              (1, 4), (200, 0), (200, 100000), (7, 3)]
    totals = set()
    for limit, offset in combos:
        params = {"limit": limit, "offset": offset}
        if split is not None:
            params["split"] = split
        status, body = get(client, **params)
        if status != 200:
            check(f"combo split={split} limit={limit} offset={offset}", False, f"status={status} {body}")
            continue
        expected_len = min(limit, max(0, total - offset))
        expected_rows = rows[offset:offset + limit]
        ok = (len(body["records"]) == expected_len and body["records"] == expected_rows
              and body["limit"] == limit and body["offset"] == offset and body["total"] == total)
        check(f"split={split} limit={limit} offset={offset} len={len(body['records'])} "
              f"(expect {expected_len}) total={body['total']}", ok,
              "" if ok else json.dumps(body)[:200])
        totals.add(body["total"])
    check(f"total independent of limit/offset (split={split})", len(totals) == 1, f"totals={totals}")


def main():
    print("=" * 100)
    print("A. controlled data dir: 5 validation + 2 train + 1 quarantine")
    print("=" * 100)
    d, rows = synthetic_dir()
    client = build_client(d)
    val = [r for r in rows if r["split"] == "validation"]
    sweep(client, "validation", val, 5)
    sweep(client, None, rows, 8)
    sweep(client, "train", [r for r in rows if r["split"] == "train"], 2)
    sweep(client, "official_test_unlabeled", [], 0)
    sweep(client, "quarantine", [r for r in rows if r["split"] == "quarantine"], 1)

    print()
    print("--- split edge cases ---")
    for split, note in [("validation", "known"), ("Validation", "wrong case"), ("VALIDATION", "wrong case"),
                        (" validation", "leading space"), ("validation ", "trailing space"),
                        ("validation\n", "trailing newline"), ("unknown", "unknown"), ("official-test", "hyphen"),
                        ("", "empty string"), ("train,validation", "comma list")]:
        status, body = get(client, split=split, limit=5, offset=0)
        text = json.dumps(body) if not isinstance(body, str) else body
        n = len(body["records"]) if isinstance(body, dict) and "records" in body else None
        print(f"  [{status}] split={split!r:24} ({note:15}) records={n} body={text[:90]!r}")
        CHECKS.append((f"split={split!r}", status, text[:200]))

    print()
    print("--- limit / offset boundaries ---")
    for params in [{"limit": 0}, {"limit": -1}, {"limit": 201}, {"limit": 1000}, {"limit": "abc"},
                   {"limit": 1.5}, {"limit": ""}, {"offset": -1}, {"offset": 100001},
                   {"offset": 100000}, {"offset": "abc"}, {"limit": 200, "offset": 100000},
                   {"limit": "1"}, {"limit": 7, "offset": 3, "split": "validation"}]:
        status, body = get(client, **params)
        text = json.dumps(body) if not isinstance(body, str) else body
        print(f"  [{status}] {params} body={text[:120]!r}")
        CHECKS.append((f"boundary {params}", status, text[:200]))

    print()
    print("--- error body shape for the 422s ---")
    for params in [{"split": "unknown"}, {"limit": 0}, {"offset": -1}]:
        status, body = get(client, **params)
        print(f"  [{status}] {params} -> {json.dumps(body)}")
        check(f"error envelope fields for {params}",
              isinstance(body, dict) and set(body.keys()) == {"detail"} and isinstance(body["detail"], str),
              json.dumps(body)[:160])

    print()
    print("=" * 100)
    print("B. real repository data dir (data/processed/records.jsonl)")
    print("=" * 100)
    real = Path(__file__).resolve().parents[2] / "data"
    if not (real / "processed" / "records.jsonl").exists():
        print("  SKIP: no real data dir")
    else:
        rclient = build_client(real)
        for split in ["validation", "test", "train", "quarantine", "official_test_unlabeled"]:
            status, first = get(rclient, split=split, limit=1, offset=0)
            if status != 200:
                print(f"  [{status}] split={split} {first}")
                continue
            total = first["total"]
            print(f"  split={split:<25} total={total}")
            for limit, offset in random.Random(7).sample(
                    [(1, 0), (2, 0), (5, 1), (20, 7), (200, 199), (13, total - 3), (7, total),
                     (1, total + 5), (100, total // 2)], 6):
                limit = max(1, limit)
                offset = max(0, min(offset, 100000))
                status, body = get(rclient, split=split, limit=limit, offset=offset)
                if status != 200:
                    check(f"real {split} limit={limit} offset={offset}", False, f"{status} {body}")
                    continue
                expected_len = min(limit, max(0, total - offset))
                check(f"real {split} limit={limit} offset={offset} len={len(body['records'])} "
                      f"(expect {expected_len}) total={body['total']}",
                      len(body["records"]) == expected_len and body["total"] == total,
                      json.dumps(body)[:150])

    print()
    print("=" * 100)
    print(f"SUMMARY: {len(CHECKS)} checks, {len(FAILS)} failures")
    for name, detail in FAILS:
        print("  FAILED:", name, detail[:200])
    with open("evidence/independent-verifier/probe_paging.json", "w") as fh:
        json.dump({"checks": [{"name": n, "ok": o, "detail": d} for n, o, d in CHECKS],
                   "failures": [{"name": n, "detail": d} for n, d in FAILS]}, fh, indent=2)


if __name__ == "__main__":
    main()
