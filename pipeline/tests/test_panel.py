import json

import httpx
from puma.config import Settings
from puma.panel import load_panel_rows, load_prediction_rows, majority, parse_vote, vote_row
from puma.provider import Provider
from pydantic import SecretStr


def panel_settings(tmp_path, model):
    return Settings(
        _env_file=None,
        data_dir=tmp_path,
        api_base_url="https://model.example/v1",
        api_key=SecretStr("test-fixture-key"),
        model=model,
        api_retries=0,
    )


def responding(verdict):
    async def respond(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(verdict)}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
            },
        )

    return respond


def test_parse_vote_variants():
    assert parse_vote('{"semantic":1,"clinical":0,"reason":"ok"}') == {"semantic": 1.0, "clinical": 0, "reason": "ok"}
    assert parse_vote('```json\n{"semantic":"0.5","clinical":"1","reason":"x"}\n```')["semantic"] == 0.5
    assert parse_vote('{"semantic":0.7,"clinical":1}')["semantic"] is None

def test_majority_and_ties():
    assert majority([1, 1, 0], tie=0.5) == 1
    assert majority([1, 0, None], tie=0.5) == 0.5  # 两有效票 1:1 → 平局取保守
    assert majority([1, None, None], tie=0) == 1  # 仅一票有效时不算平局
    assert majority([0.5, 0, 1], tie=0.5) == 0.5  # 三权分立 → 保守 tie
    assert majority([None, None, None], tie=0) is None


async def test_vote_row_majority_ties_conservative(tmp_path):
    # 两个 judge 判语义 1/临床 0，第三个反对 → 多数生效；clinical 多数 0 → 保守
    providers = [
        Provider(panel_settings(tmp_path, "j1"), httpx.MockTransport(responding({"semantic": 1, "clinical": 0, "reason": "a"}))),
        Provider(panel_settings(tmp_path, "j2"), httpx.MockTransport(responding({"semantic": 1, "clinical": 0, "reason": "b"}))),
        Provider(panel_settings(tmp_path, "j3"), httpx.MockTransport(responding({"semantic": 0, "clinical": 0, "reason": "c"}))),
    ]
    row = {"sample": 0, "record_id": "r", "strategy": "tool_vqa", "question": "q", "reference": "150 mm", "candidate": "151 mm"}
    result = await vote_row(providers, row)
    assert result["semantic_final"] == 1
    assert result["clinical_final"] == 0
    assert [v["judge"] for v in result["votes"]] == ["j1", "j2", "j3"]


async def test_vote_row_survives_judge_outage(tmp_path):
    async def broken(request):
        return httpx.Response(500, json={"error": "boom"})

    providers = [
        Provider(panel_settings(tmp_path, "j1"), httpx.MockTransport(responding({"semantic": 1, "clinical": 1, "reason": "a"}))),
        Provider(panel_settings(tmp_path, "j2"), httpx.MockTransport(responding({"semantic": 1, "clinical": 1, "reason": "b"}))),
        Provider(panel_settings(tmp_path, "j3"), httpx.MockTransport(broken)),
    ]
    row = {"sample": 0, "record_id": "r", "strategy": "s", "question": "q", "reference": "head", "candidate": "head"}
    result = await vote_row(providers, row)
    assert result["semantic_final"] == 1
    assert result["votes"][2]["semantic"] is None


def test_load_panel_rows_restores_identity(tmp_path):
    out = tmp_path / "analysis" / "rescoring"
    out.mkdir(parents=True)
    (out / "abc.blind.csv").write_text(
        "样本,问题,参考答案A/B,模型答案A/B,同义(1)/部分(0.5)/不同(0),临床可接受(1/0),备注\n"
        '0,"HC?","150 mm","151 mm",,,\n'
        '1,"结构?","小脑","延髓",,,\n',
        encoding="utf-8",
    )
    (out / "abc.blind_key.json").write_text(
        json.dumps(
            {
                "de_anonymisation_key": [
                    {"sample": 0, "record_id": "r0", "strategy": "tool_vqa", "model_answer_position": "A"},
                    {"sample": 1, "record_id": "r1", "strategy": "direct_vqa", "model_answer_position": "B"},
                ]
            }
        ),
        encoding="utf-8",
    )
    rows = load_panel_rows("abc", tmp_path)
    # 位置 A 时 gold 在 B 列；位置 B 时候选在 B 列
    assert rows[0]["candidate"] == "150 mm" and rows[0]["reference"] == "151 mm"
    assert rows[1]["candidate"] == "延髓" and rows[1]["reference"] == "小脑"
    assert rows[0]["strategy"] == "tool_vqa"


def test_load_prediction_rows_filters_measurement(tmp_path):
    preds = tmp_path / "experiments" / "predictions"
    preds.mkdir(parents=True)
    lines = [
        {"record_id": "a", "strategy": "tool_vqa", "abstained": False, "reference": "HC: 310.5 mm", "answer": "312 mm"},
        {"record_id": "b", "strategy": "tool_vqa", "abstained": True, "reference": "HC: 300 mm", "answer": ""},
        {"record_id": "c", "strategy": "direct_vqa", "abstained": False, "reference": "Maternal cervix", "answer": "cervix"},
    ]
    (preds / "r1.jsonl").write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
    rows = load_prediction_rows("r1", tmp_path)
    assert len(rows) == 1 and rows[0]["record_id"] == "a" and rows[0]["candidate"] == "312 mm"
