import base64
import io
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from puma.agent import Agent, parse_answer
from puma.app import create_app
from puma.config import Settings
from puma.data import DataStore
from puma.experiments import ExperimentManager, atomic_json
from puma.images import prepare_image, resolve_image
from puma.provider import Provider, ProviderError
from puma.schemas import ExperimentRequest
from puma.scoring import aggregate, group_bootstrap, lockable_censoring, paired_comparisons, score_answer
from pydantic import SecretStr


def png():
    stream = io.BytesIO()
    Image.new("RGB", (20, 20), "black").save(stream, format="PNG")
    return stream.getvalue()


def configured(tmp_path, **kwargs):
    return Settings(
        _env_file=None,
        data_dir=tmp_path,
        api_base_url="https://model.example/v1",
        api_key=SecretStr("test-fixture-key"),
        model="test-vision",
        api_retries=0,
        **kwargs,
    )


def write_records(root: Path, records):
    processed = root / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    (processed / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    (processed / "manifest.json").write_text(
        json.dumps({"version": "editable-label", "sources": [], "warnings": []})
    )


def visual_record(record_id, split="validation"):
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


def test_image_verification_and_fixed_root(tmp_path):
    raw = base64.b64encode(png()).decode()
    assert prepare_image(raw, "image/png", 10000).startswith("data:image/png;base64,")
    with pytest.raises(ValueError, match="格式"):
        prepare_image(raw, "image/jpeg", 10000)
    with pytest.raises(ValueError):
        prepare_image("not a base64 image", "image/png", 10000)
    with pytest.raises(ValueError):
        prepare_image(raw, "image/png", 2)
    outside = tmp_path.parent / "outside-puma-test.txt"
    outside.write_text("fixture")
    with pytest.raises(ValueError):
        resolve_image(tmp_path, "../outside-puma-test.txt")


def test_training_only_retrieval_and_content_fingerprint(tmp_path):
    records = [
        {
            "id": str(i),
            "source": "fixture",
            "question": "胎儿头围超声",
            "answer": f"条目{i}",
            "domain": "obstetric_text",
            "split": split,
            "group_id": str(i),
        }
        for i, split in enumerate(["train", "validation", "test", "quarantine"])
    ]
    write_records(tmp_path, records)
    data = DataStore(tmp_path)
    assert [r["id"] for r in data.retrieve("胎儿超声")] == ["0"]
    assert data.retrieve("胎儿超声", excluded_group="0") == []
    before = data.version
    records[0]["answer"] = "改变的数据内容"
    write_records(tmp_path, records)
    assert data.version != before  # Unchanged editable manifest label cannot hide a changed dataset.

def test_evaluation_records_stratify_sources_and_exclude_brain(tmp_path):
    records = []
    for i in range(6):
        for source, question in (
            ("big", "Which anatomical plane or region is shown?"),
            ("small", "Which anatomical plane or region is shown?"),
            ("big", "Which fetal brain ultrasound plane is shown?"),
        ):
            records.append(
                {
                    "id": f"{source}-{question[:12]}-{i}",
                    "source": source,
                    "question": question,
                    "answer": "Fetal brain",
                    "image_path": "image.png",
                    "domain": "prenatal_visual",
                    "group_id": f"{source}-group-{i}",
                    "split": "validation",
                    "annotation_type": "label_derived",
                    "provenance": {},
                }
            )
    write_records(tmp_path, records)
    data = DataStore(tmp_path)
    sampled = data.evaluation_records("validation", 6)
    sources = [r["source"] for r in sampled]
    assert sources == ["big", "small", "big", "small", "big", "small"]
    assert all("brain" not in r["question"] for r in sampled)
    assert len({r["group_id"] for r in sampled}) == 6
    assert [r["id"] for r in sampled] == [r["id"] for r in data.evaluation_records("validation", 6)]


async def test_provider_multimodal_payload_and_no_gold(tmp_path):
    requests = []

    async def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"answer":"head","abstained":false,"limitations":[],"evidence_ids":[]}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110},
            },
        )

    settings = configured(tmp_path)
    provider = Provider(settings, httpx.MockTransport(respond))
    agent = Agent(provider, DataStore(tmp_path))
    result = await agent.answer("Which structure?", "staged_agent", "data:image/png;base64,fixture")
    assert result["answer"] == "head"
    assert result["metrics"]["calls"] == 3
    assert result["metrics"]["total_tokens"] == 330
    assert len(requests) == 3
    assert sum(p["max_tokens"] for p in requests) == settings.max_output_tokens
    assert all(p["messages"][1]["content"][1]["type"] == "image_url" for p in requests)
    assert all(p["model"] == "test-vision" for p in requests)
    assert "reference_answer" not in json.dumps(requests)


def test_transient_failures_are_censored_not_error_scored():
    def row(record, group, f1, censored=False, error=False):
        base = {
            "record_id": record,
            "group_id": group,
            "annotation_type": "label_derived",
            "abstained": True,
            "token_f1": f1,
            "exact_match": 0.0,
            "metrics": {"latency_ms": 10, "total_tokens": 5, "calls": 1, "usage_complete": True},
        }
        if error:
            base["error"] = "模型服务拒绝认证"
        if censored:
            base["censored"] = True
            base["error"] = "模型服务连接超时或网络不可达"
        return base

    clean = aggregate("direct_vqa", [row("a", "g1", 1.0), row("b", "g2", 0.0)])
    assert clean["n"] == 2 and clean["errors"] == 0 and clean["transport_errors"] == 0
    mixed = aggregate("direct_vqa", [row("a", "g1", 1.0), row("b", "g2", 0.0, censored=True)])
    # The censored item is excluded from the mean and never counted as a call error.
    assert mixed["n"] == 1 and mixed["errors"] == 0 and mixed["transport_errors"] == 1
    assert mixed["token_f1"] == 1.0 and mixed["total_tokens"] == 10
    hard = aggregate("direct_vqa", [row("a", "g1", 1.0), row("b", "g2", 0.0, error=True)])
    assert hard["n"] == 2 and hard["errors"] == 1
    # Selection tolerance: 1 censored of 20 sampled is fine; 1 of 15 crosses the 5% cap.
    assert lockable_censoring(aggregate("direct_vqa", [row("a", f"g{i}", 1.0) for i in range(19)] + [row("z", "gz", 0.0, censored=True)])) is True
    assert lockable_censoring(aggregate("direct_vqa", [row("a", f"g{i}", 1.0) for i in range(14)] + [row("z", "gz", 0.0, censored=True)])) is False
    # Pairing skips censored rows on both sides so a censored baseline cannot bias deltas.
    paired = paired_comparisons(
        {
            "direct_vqa": [row("a", "g1", 1.0, censored=True), row("b", "g2", 0.0)],
            "rag_vqa": [row("a", "g1", 1.0), row("b", "g2", 1.0)],
        }
    )
    assert paired[0]["token_f1_delta"] == 1.0


async def test_provider_failure_redacts_body(tmp_path):
    async def respond(request):
        return httpx.Response(401, text="secret-from-upstream test-fixture-key")

    provider = Provider(configured(tmp_path), httpx.MockTransport(respond))
    with pytest.raises(ProviderError) as error:
        await provider.complete("system", "question", None)
    assert "认证" in str(error.value)
    assert "secret-from-upstream" not in str(error.value)
    assert "test-fixture-key" not in str(error.value)

async def test_provider_client_init_failure_is_provider_error(tmp_path, monkeypatch):
    def broken_client(*args, **kwargs):
        raise ImportError("Using SOCKS proxy, but the 'socksio' package is not installed.")

    monkeypatch.setattr(httpx, "AsyncClient", broken_client)
    provider = Provider(configured(tmp_path))
    with pytest.raises(ProviderError) as error:
        await provider.complete("system", "question", None)
    assert error.value.status_code == 502
    assert "代理" in str(error.value)
    assert error.value.metrics["calls"] == 0


def test_actual_image_replacement_changes_frozen_version(tmp_path):
    (tmp_path / "image.png").write_bytes(png())
    write_records(tmp_path, [visual_record("a")])
    data = DataStore(tmp_path)
    before = data.version
    frozen = data.image_hash("image.png")
    stream = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(stream, format="PNG")
    (tmp_path / "image.png").write_bytes(stream.getvalue())
    assert data.version != before
    from puma.images import image_from_record

    with pytest.raises(ValueError, match="冻结"):
        image_from_record(tmp_path, "image.png", 10000, expected_sha256=frozen)
    before = data.version
    manifest_path = tmp_path / "processed/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["split_policy"] = {"seed": "changed"}
    manifest_path.write_text(json.dumps(manifest))
    assert data.version != before


def test_unknown_citations_and_unstructured_answer():
    result = parse_answer('{"answer":"head","abstained":false,"evidence_ids":["invented"]}', [])
    assert result["evidence"] == []
    assert "移除" in result["limitations"][0]
    assert "未经验证" in parse_answer("head", [])["limitations"][0]
    assert parse_answer("head", [])["abstained"] is True
    assert parse_answer('{"answer":"head","abstained":"false"}', [])["abstained"] is True


async def test_malformed_model_answer_retains_incurred_usage(tmp_path):
    async def respond(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            },
        )

    agent = Agent(Provider(configured(tmp_path), httpx.MockTransport(respond)), DataStore(tmp_path))
    result = await agent.answer("Structure?", "direct_vqa", "data:image/png;base64,fixture")
    assert result["abstained"] is True
    assert result["answer"] == ""
    assert result["metrics"]["calls"] == 1
    assert result["metrics"]["total_tokens"] == 120


async def test_null_content_retains_provider_reported_usage(tmp_path):
    async def respond(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": None}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            },
        )

    agent = Agent(Provider(configured(tmp_path), httpx.MockTransport(respond)), DataStore(tmp_path))
    with pytest.raises(ProviderError) as error:
        await agent.answer("Structure?", "direct_vqa", "data:image/png;base64,fixture")
    assert error.value.metrics["calls"] == 1
    assert error.value.metrics["total_tokens"] == 120


async def test_chunked_body_is_limited_without_content_length(tmp_path):
    async def oversized():
        for _ in range(16):
            yield b" " * 1_000_000

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(configured(tmp_path))), base_url="http://test"
    ) as client:
        response = await client.post(
            "/v1/answer", content=oversized(), headers={"Content-Type": "application/json"}
        )
    assert response.status_code == 413


def test_scoring_abstention_units_and_group_ci():
    assert score_answer("Fetal head.", "fetal head")["exact_match"] == 1
    assert score_answer("头围", "头围", abstained=True)["token_f1"] == 0
    assert score_answer("The HC is 12.3 cm", "123 mm")["numeric_within_2mm"] == 1
    assert score_answer("123", "123 mm")["numeric_within_2mm"] == 0
    assert group_bootstrap([{"group_id": "a", "token_f1": 1}]) is None
    assert group_bootstrap([{"group_id": "a", "token_f1": 1}, {"group_id": "b", "token_f1": 1}]) == [1, 1]


def test_unconfigured_api_and_validation_do_not_echo_image(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, api_key=SecretStr(""), api_base_url="", model="")
    with TestClient(create_app(settings)) as client:
        health = client.get("/v1/health").json()
        assert health["provider_configured"] is False
        response = client.post(
            "/v1/answer",
            json={
                "question": "hi",
                "image_base64": base64.b64encode(png()).decode(),
                "image_mime": "image/png",
            },
        )
        assert response.status_code == 503
        response = client.post(
            "/v1/answer",
            json={
                "question": " ",
                "image_base64": "image-sensitive-fixture",
                "image_mime": "application/pdf",
            },
        )
        assert response.status_code == 422
        assert "image-sensitive-fixture" not in response.text
        assert client.post("/v1/experiments", json={"strategies": ["direct_vqa"]}).status_code == 503


async def test_evaluation_lock_real_flow_and_no_reference_in_prompt(tmp_path):
    requests = []

    async def respond(request):
        requests.append(request.content.decode())
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"answer":"head","abstained":false}'}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 5},
            },
        )

    (tmp_path / "image.png").write_bytes(png())
    records = [visual_record("val1"), visual_record("val2"), visual_record("test1", "test")]
    for row in records:
        row["answer"] = "SECRET_GOLD_REFERENCE"
    write_records(tmp_path, records)
    provider = Provider(configured(tmp_path), httpx.MockTransport(respond))
    manager = ExperimentManager(Agent(provider, DataStore(tmp_path)))
    with pytest.raises(ValueError, match="锁定"):
        await manager.start(ExperimentRequest(split="test", strategies=["direct_vqa"]))
    run = await manager.start(ExperimentRequest(strategies=["direct_vqa"], limit=2))
    import asyncio

    await asyncio.gather(*manager.tasks)
    final = manager.get(run["id"])
    assert final["status"] == "completed"
    assert final["results"][0]["n"] == 2
    assert final["results"][0]["exact_match"] == 0
    assert all("SECRET_GOLD_REFERENCE" not in r for r in requests)
    assert final["prediction_schema"] == 2
    first_row = json.loads((manager.root / "predictions" / f"{run['id']}.jsonl").read_text().splitlines()[0])
    assert first_row["limitations"] == [] and first_row["strategy"] == "direct_vqa" and "tool_observation" not in first_row
    selections = await asyncio.gather(*(manager.select(run["id"], "direct_vqa") for _ in range(4)))
    assert len({selection["selection_id"] for selection in selections}) == 1
    selection = selections[0]
    test = await manager.start(
        ExperimentRequest(split="test", strategies=["direct_vqa"], selection_id=selection["selection_id"])
    )
    await asyncio.gather(*manager.tasks)
    assert manager.get(test["id"])["status"] == "completed"
    with pytest.raises(ValueError, match="启动过"):
        await manager.start(
            ExperimentRequest(split="test", strategies=["direct_vqa"], selection_id=selection["selection_id"])
        )
    assert (await manager.select(run["id"], "direct_vqa"))["test_run_id"] == test["id"]
    records[0]["question"] = "Changed question"
    write_records(tmp_path, records)
    with pytest.raises(ValueError, match="变化"):
        await manager.select(run["id"], "direct_vqa")


def test_restart_marks_pending_jobs_interrupted(tmp_path):
    manager = ExperimentManager(Agent(Provider(configured(tmp_path)), DataStore(tmp_path)))
    run_id = "a" * 32
    atomic_json(manager.path(run_id), {"id": run_id, "status": "running"})
    manager.recover()
    assert manager.get(run_id)["status"] == "interrupted"
    with pytest.raises(ValueError):
        manager.get("../../elsewhere")


def test_error_predictions_count_against_accuracy():
    rows = [
        {
            "group_id": "a",
            "annotation_type": "native_vqa",
            "exact_match": 1,
            "token_f1": 1,
            "abstained": False,
            "metrics": {"latency_ms": 10, "total_tokens": 10, "calls": 1},
        },
        {
            "group_id": "b",
            "annotation_type": "native_vqa",
            "exact_match": 0,
            "token_f1": 0,
            "abstained": True,
            "error": "timeout",
            "metrics": {"latency_ms": 100, "total_tokens": 0, "calls": 0},
        },
    ]
    result = aggregate("direct_vqa", rows)
    assert result["exact_match"] == 0.5
    assert result["coverage"] == 0.5
    assert result["errors"] == 1


def test_scoring_v3_loose_match_signals():
    verbose = score_answer(
        "The image shows a prenatal ultrasound with a posterior placenta visible along the uterine wall.",
        "A posterior placenta.",
    )
    assert verbose["token_f1"] < 0.5
    assert verbose["contains_reference"] == 1.0
    assert verbose["reference_coverage"] == 1.0
    wrong = score_answer("An anterior placenta is noted.", "A posterior placenta.")
    assert wrong["contains_reference"] == 0.0
    assert wrong["reference_coverage"] < 1.0
    bridged = score_answer("图像显示后壁胎盘", "posterior placenta")
    assert bridged["contains_reference"] == 1.0
    refused = score_answer("posterior placenta", "posterior placenta", abstained=True)
    assert refused["contains_reference"] == 0.0
    assert refused["reference_coverage"] == 0.0
    numeric = score_answer("123 mm", "123 mm")
    assert numeric["numeric_within_2mm"] == 1.0
    assert numeric["contains_reference"] == 1.0


def test_scoring_v3_aggregate_exposes_loose_means():
    def row(record, group, kind, f1, contains, coverage):
        return {
            "record_id": record, "group_id": group, "annotation_type": kind, "exact_match": 0.0,
            "token_f1": f1, "abstained": False, "contains_reference": contains,
            "reference_coverage": coverage,
            "metrics": {"total_tokens": 10, "calls": 1, "latency_ms": 100, "usage_complete": True},
        }
    result = aggregate(
        "rag_vqa",
        [
            row("a", "g1", "native_vqa", 0.1, 1.0, 1.0),
            row("b", "g2", "label_derived", 1.0, 0.0, 0.5),
        ],
    )
    assert result["contains_match"] == 0.5
    assert result["reference_coverage"] == 0.75
    assert result["by_annotation_type"]["native_vqa"]["contains_match"] == 1.0


def test_rescore_sidecar_signals_and_blind_key(tmp_path):
    from puma.rescore import rescore_rows, summarize, write_blind_review

    predictions = [
        {
            "record_id": "r1", "group_id": "g1", "strategy": "rag_vqa", "annotation_type": "native_vqa",
            "reference": "A posterior placenta.", "answer": "There is a posterior placenta on the ultrasound image.",
            "abstained": False, "exact_match": 0.0, "token_f1": 0.15,
        },
        {
            "record_id": "r2", "group_id": "g2", "strategy": "rag_vqa", "annotation_type": "native_vqa",
            "reference": "Heart block.", "answer": "Tricuspid regurgitation is visible on Doppler.",
            "abstained": False, "exact_match": 0.0, "token_f1": 0.0,
        },
        {
            "record_id": "r3", "group_id": "g3", "strategy": "rag_vqa", "annotation_type": "label_derived",
            "reference": "axial", "answer": "", "abstained": True, "censored": True,
            "exact_match": 0.0, "token_f1": 0.0,
        },
    ]
    questions = {"r1": "Where is the placenta?", "r2": "What abnormality?", "r3": "Which plane?"}
    rows = rescore_rows(predictions, questions)
    assert rows[0]["contains_reference"] == 1.0
    assert rows[1]["contains_reference"] == 0.0
    assert rows[2]["censored"] and rows[2]["judge_label"] is None
    summary = summarize(rows, {"id": "x", "protocol": "puma-v1.2", "split": "test", "model": "m"})
    native = summary["slices"]["rag_vqa/native_vqa"]
    assert native["low_f1_rows"] == 2
    assert native["low_f1_scoring_artifacts"] == 1
    csv_path = tmp_path / "blind.csv"
    key_path = tmp_path / "blind_key.json"
    assert write_blind_review(rows, csv_path, key_path) == 2
    key = json.loads(key_path.read_text())["de_anonymisation_key"]
    import csv as csv_module
    sheet = list(csv_module.reader(csv_path.read_text(encoding="utf-8-sig").splitlines()))
    for entry in key:
        columns = sheet[entry["sample"] + 1]
        source = next(row for row in rows if row["record_id"] == entry["record_id"])
        model_cell, gold_cell = (columns[2], columns[3]) if entry["model_answer_position"] == "A" else (columns[3], columns[2])
        assert model_cell == source["answer"]
        assert gold_cell == source["reference"]


async def test_rescore_judge_calls_provider_once_per_uncleared_row(tmp_path):
    from puma.rescore import judge_rows

    requests = []

    async def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"label":"equivalent","reason":"same finding stated differently"}'}}
                ],
                "usage": {"prompt_tokens": 40, "completion_tokens": 8, "total_tokens": 48},
            },
        )

    provider = Provider(configured(tmp_path), httpx.MockTransport(respond))
    rows = [
        {
            "record_id": "cleared", "strategy": "rag_vqa", "annotation_type": "native_vqa",
            "question": "q", "reference": "posterior placenta", "answer": "a posterior placenta here",
            "censored": False, "abstained": False, "token_f1": 0.1, "contains_reference": 1.0,
            "judge_label": None, "judge_reason": None,
        },
        {
            "record_id": "uncleared", "strategy": "rag_vqa", "annotation_type": "native_vqa",
            "question": "q", "reference": "placenta previa", "answer": "前置胎盘",
            "censored": False, "abstained": False, "token_f1": 0.0, "contains_reference": 0.0,
            "judge_label": None, "judge_reason": None,
        },
        {
            "record_id": "derived", "strategy": "rag_vqa", "annotation_type": "label_derived",
            "question": "q", "reference": "axial", "answer": "transverse",
            "censored": False, "abstained": False, "token_f1": 0.0, "contains_reference": 0.0,
            "judge_label": None, "judge_reason": None,
        },
    ]
    calls = await judge_rows(provider, rows)
    assert calls == 1
    assert len(requests) == 1
    assert rows[1]["judge_label"] == "equivalent"
    assert rows[0]["judge_label"] is None and rows[2]["judge_label"] is None
    assert "image_url" not in json.dumps(requests[0])


def test_protocol_v14_short_label_contract():
    from puma.agent import PROTOCOL_VERSION, SYSTEM

    assert PROTOCOL_VERSION == "puma-v1.4"
    assert "Short-label-first format" in SYSTEM
    assert "never appended to the answer" in SYSTEM
    assert '"<number> mm"' in SYSTEM


async def test_tool_vqa_injects_observation_and_answers_once(tmp_path):
    requests = []

    async def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"answer":"HC: 450 mm","abstained":false,"limitations":[],"evidence_ids":[]}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    observed = {"status": "measured", "heads": [{"hc_mm": 450.0, "coverage": 0.9, "method": "deeplabv3"}], "largest": 450.0}
    provider = Provider(configured(tmp_path), httpx.MockTransport(respond))
    agent = Agent(provider, DataStore(tmp_path))
    result = await agent.answer(
        "What is the head circumference?",
        "tool_vqa",
        "data:image/png;base64,fixture",
        measurement_tool=lambda question: observed,
    )
    assert len(requests) == 1
    prompt_text = json.dumps(requests[0]["messages"][1]["content"], ensure_ascii=False)
    assert "measurement_tool_observation" in prompt_text
    assert "450.0" in prompt_text
    assert result["answer"] == "HC: 450 mm"
    assert [stage["name"] for stage in result["stages"]] == ["measure", "answer"]
    assert result["tool_observation"] == observed


async def test_tool_vqa_survives_measurement_failure(tmp_path):
    async def respond(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"answer":"Unable to answer.","abstained":true,"limitations":[],"evidence_ids":[]}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    def broken_tool(question):
        raise RuntimeError("weights missing")

    provider = Provider(configured(tmp_path), httpx.MockTransport(respond))
    agent = Agent(provider, DataStore(tmp_path))
    result = await agent.answer(
        "What is the head circumference?", "tool_vqa", "data:image/png;base64,fixture", measurement_tool=broken_tool
    )
    assert result["stages"][0]["name"] == "measure"
    assert result["stages"][0]["status"] == "failed"
    assert result["tool_observation"] is None
    assert result["answer"] == "Unable to answer."


def test_measure_tool_abstains_without_weights(tmp_path):
    from puma.measure_tool import HeadCircumferenceTool

    tool = HeadCircumferenceTool(tmp_path)
    assert tool.available is False
    assert tool.observe("Which structure is highlighted?", "x/1.png") is None
    observation = tool.observe("What is the head circumference?", "x/1.png")
    assert observation["status"] == "unavailable"


def test_head_circumference_regex_gating():
    from puma.measure_tool import HC_QUESTION

    assert HC_QUESTION.search("What is the head circumference of the infant?")
    assert HC_QUESTION.search("测量头围")
    assert not HC_QUESTION.search("Which structure is highlighted?")


async def test_tool_vqa_run_rejected_without_weights(tmp_path):
    provider = Provider(configured(tmp_path), httpx.MockTransport(lambda request: None))
    manager = ExperimentManager(Agent(provider, DataStore(tmp_path)))
    assert manager.measurement.available is False
    with pytest.raises(ProviderError) as raised:
        await manager.start(ExperimentRequest(split="validation", strategies=["tool_vqa"], limit=1))
    assert raised.value.status_code == 503


def _answer_client(tmp_path, prompts, observed=None):
    async def respond(request):
        prompts.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"answer":"HC: 210 mm","abstained":false,"limitations":[],"evidence_ids":[]}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
            },
        )

    settings = configured(tmp_path)
    provider = Provider(settings, httpx.MockTransport(respond))
    measurement = None
    if observed is not None:
        from types import SimpleNamespace

        measurement = SimpleNamespace(available=True, observe=lambda question, path: observed)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings, provider, measurement)), base_url="http://test"
    )


async def test_answer_endpoint_tool_vqa_plain_without_weights(tmp_path):
    prompts = []
    async with _answer_client(tmp_path, prompts) as client:
        response = await client.post(
            "/v1/answer",
            json={
                "question": "What is the fetal head circumference in millimetres? The pixel spacing is 0.151 mm per pixel.",
                "image_base64": base64.b64encode(png()).decode(),
                "image_mime": "image/png",
                "strategy": "tool_vqa",
            },
        )
    assert response.status_code == 200
    assert response.json()["answer"] == "HC: 210 mm"
    assert len(prompts) == 1
    assert '"measurement_tool_observation": null' in prompts[0]["messages"][1]["content"][0]["text"]


async def test_answer_endpoint_tool_vqa_injects_measurement(tmp_path):
    prompts = []
    observed = {"status": "measured", "heads": [{"hc_mm": 210.4, "coverage": 0.94, "method": "m"}], "largest": 210.4}
    async with _answer_client(tmp_path, prompts, observed) as client:
        response = await client.post(
            "/v1/answer",
            json={
                "question": "What is the fetal head circumference in millimetres?",
                "image_base64": base64.b64encode(png()).decode(),
                "image_mime": "image/png",
                "strategy": "tool_vqa",
            },
        )
    assert response.status_code == 200
    assert [stage["name"] for stage in response.json()["stages"]] == ["measure", "answer"]
    assert "210.4" in prompts[0]["messages"][1]["content"][0]["text"]
