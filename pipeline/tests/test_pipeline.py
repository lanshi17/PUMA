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
