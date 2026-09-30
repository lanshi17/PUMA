"""SPEC S14：``/v1/datasets/records`` 的 offset/limit 切片不变量。

本文件补的是一个真实空缺：SPEC 成文时该端点在 pytest 里**没有任何覆盖**
（只有 `scripts/smoke_api.py` 的一处端到端断言），而它正是本轮"被验证源码集"里
Python 侧改动的那一处（`pipeline/puma/app.py` 的 `offset` 参数与切片）。

属性测试用固定种子的 `random.Random(SEED)`：环境里没有 hypothesis，因此
"播种随机 + 小空间穷举"是可复现的替代品（SPEC 已记为 SUBSTITUTED）。
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import SecretStr

from puma.app import create_app
from puma.config import Settings

SEED = 20260928
PATH = "/v1/datasets/records"
FIXED_SPLITS = ("train", "validation", "test")


def settings_for(tmp_path: Path) -> Settings:
    """数据端点不需要 provider；显式清空以免读入环境里的真实配置。"""
    return Settings(_env_file=None, data_dir=tmp_path, api_base_url="", api_key=SecretStr(""), model="")


def record(record_id: str, split: str) -> dict:
    return {
        "id": record_id,
        "source": "fixture",
        "question": "Which structure is visible?",
        "answer": "head",
        "image_path": "image.png",
        "modality": "ultrasound",
        "domain": "prenatal_visual",
        "group_id": record_id,
        "official_split": None,
        "split": split,
        "annotation_type": "label_derived",
        "provenance": {"test_only": True},
    }


def dataset(tmp_path: Path, count: int, splits=FIXED_SPLITS) -> list[dict]:
    rows = [record(f"r{index:03d}", splits[index % len(splits)]) for index in range(count)]
    processed = tmp_path / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    (processed / "records.jsonl").write_text("".join(f"{json.dumps(r)}\n" for r in rows))
    (processed / "manifest.json").write_text('{"version": "editable-label", "sources": [], "warnings": []}')
    return rows


def fetch(client: TestClient, **params) -> dict:
    response = client.get(PATH, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_records_slice_matches_the_full_filtered_list_exhaustively(tmp_path):
    rows = dataset(tmp_path, 7)
    with TestClient(create_app(settings_for(tmp_path))) as client:
        everything = fetch(client, limit=200, offset=0)
        assert everything["total"] == 7
        full = [r["id"] for r in everything["records"]]
        assert full == [r["id"] for r in rows]

        for limit in (1, 2, 3, 5, 20, 200):
            for offset in range(9):
                page = fetch(client, limit=limit, offset=offset)
                expected = full[offset:offset + limit]
                assert page["total"] == len(full), (limit, offset)
                assert page["limit"] == limit and page["offset"] == offset
                assert [r["id"] for r in page["records"]] == expected, (limit, offset)
                assert len(page["records"]) == min(limit, max(0, len(full) - offset)), (limit, offset)


def test_records_paged_walk_reconstructs_every_record_exactly_once(tmp_path):
    rows = dataset(tmp_path, 137)
    expected = [r["id"] for r in rows]
    generator = random.Random(SEED)

    with TestClient(create_app(settings_for(tmp_path))) as client:
        for page_size in (generator.randint(1, 40) for _ in range(8)):
            seen: list[str] = []
            offset = 0
            while True:
                page = fetch(client, limit=page_size, offset=offset)
                assert page["total"] == len(expected)
                seen.extend(r["id"] for r in page["records"])
                if len(page["records"]) < page_size:
                    break
                offset += page_size
            assert seen == expected, f"页大小 {page_size} 的遍历未精确重建集合"

        for _ in range(200):
            limit = generator.randint(1, 50)
            offset = generator.randint(0, 160)
            page = fetch(client, limit=limit, offset=offset)
            assert [r["id"] for r in page["records"]] == expected[offset:offset + limit]


def test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound(tmp_path):
    dataset(tmp_path, 5)
    with TestClient(create_app(settings_for(tmp_path))) as client:
        for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"offset": 100_001}):
            assert client.get(PATH, params=params).status_code == 422, params
        boundary = fetch(client, limit=1, offset=100_000)
        assert boundary == {"records": [], "total": 5, "limit": 1, "offset": 100_000}
        assert fetch(client, limit=200, offset=0)["records"] != []


def test_records_accept_the_documented_splits_and_422_on_anything_else(tmp_path):
    """未知分区必须 422（`ValueError` handler），合法分区必须全放行，且大小写敏感。

    这条是"我原以为会 500"的纠正：`app.py` 早就注册了 `ValueError` handler，实测是 422；
    但**以前没有任何测试钉住它**，所以这个行为随时可能悄悄退化。
    """
    splits = ("train", "validation", "test", "quarantine", "official_test_unlabeled")
    rows = dataset(tmp_path, 10, splits=splits)  # 每个分区各 2 条，断言才不是空的
    with TestClient(create_app(settings_for(tmp_path))) as client:
        for split in splits:
            body = fetch(client, split=split)
            assert body["total"] == 2, body
            assert body["total"] == sum(1 for row in rows if row["split"] == split)
            assert all(record["split"] == split for record in body["records"])

        # 空串在 Python 层等于"不过滤"；公开 API 层会先拒掉它（见后端集成测试）。
        assert fetch(client, split="")["total"] == len(rows)

        for unknown in ("unknown", "TRAIN", "train ", "分区"):
            response = client.get(PATH, params={"split": unknown})
            assert response.status_code == 422, response.text
            assert response.json() == {"detail": "未知数据分区"}


def test_records_split_filter_keeps_total_and_slice_consistent(tmp_path):
    dataset(tmp_path, 10)
    with TestClient(create_app(settings_for(tmp_path))) as client:
        for split in FIXED_SPLITS:
            first = fetch(client, split=split, limit=200, offset=0)
            ids = [r["id"] for r in first["records"]]
            assert first["total"] == len(ids)
            assert all(r["split"] == split for r in first["records"])
            tail = fetch(client, split=split, limit=2, offset=max(0, len(ids) - 1))
            assert [r["id"] for r in tail["records"]] == ids[max(0, len(ids) - 1):][:2]
