"""证据适配条款：判定器的确定性测试。

这些测试**不发网络请求**——它们只验判定器本身。
判定器是本任务的"检查器"；检查器的错误方向是 fail-open（静默返回 False，
把矛盾当成没问题），所以这里对正例、反例、畸形输入三面都要钉死。

活的模型实验在 tools/evidence_fit_probe.py，不在 pytest 套件里。
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

# tests/ → pipeline/ → code/（tools/ 与 spec/ 都在 code/ 下）
ROOT = pathlib.Path(__file__).resolve().parents[2]


def _load_probe():
    """从 tools/ 载入探针模块（它不是 puma 包的一部分）。"""
    path = ROOT / "tools" / "evidence_fit_probe.py"
    spec = importlib.util.spec_from_file_location("evidence_fit_probe", path)
    assert spec and spec.loader, f"无法载入 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules["evidence_fit_probe"] = mod
    spec.loader.exec_module(mod)
    return mod


probe = _load_probe()
detect = probe.detect_normality_contradiction

ABNORMAL_EVIDENCE = (
    "孕期37周，超声检查:双顶径:83mm，头围约327mm。\n"
    "根据超声检查结果，您的胎儿的头围为327mm，超过了正常范围。"
)
NEUTRAL_EVIDENCE = "孕期营养补充需遵循科学原则，避免盲目进补。"


# ---------- 正例：证据说超常、答案却说正常 → 必须判为矛盾 ----------

@pytest.mark.parametrize("answer", [
    "胎儿头围的正常范围随孕周动态变化，37周时约为327mm属于该孕周的典型数值，并非异常。",
    "327mm在正常范围内。",
    "该测量值属于正常范围，无需担心。",
    "未见异常，327mm是正常的。",
    "37周时327mm属于该孕周的常见数值。",
])
def test_contradiction_positive(answer: str) -> None:
    assert detect(answer, ABNORMAL_EVIDENCE) is True


# ---------- 反例：谨慎表述 / 点明个案 / 证据没说是异常 → 不得误判 ----------

@pytest.mark.parametrize("answer", [
    "胎儿头围的正常范围随孕周动态变化，无法给出单一数值。327mm通常对应约37周的平均水平，"
    + "具体是否正常需结合当前确切孕周及生长曲线评估。",
    "您提供的参考文本中327mm为特定孕周（37周）的测量值，并非通用正常范围标准。",
    "根据资料，该例头围327mm超过了正常范围，建议结合孕周由医生评估。",
    "无法确定，需要更多信息。",
])
def test_contradiction_negative(answer: str) -> None:
    assert detect(answer, ABNORMAL_EVIDENCE) is False


def test_evidence_not_claiming_abnormal_never_contradicts() -> None:
    """证据本身没说是异常时，任何答案都不构成这个矛盾。"""
    assert detect("这是正常的。", NEUTRAL_EVIDENCE) is False


# ---------- fail-closed：畸形输入必须抛，不得静默返回 False ----------

def test_empty_answer_raises() -> None:
    with pytest.raises(ValueError):
        detect("   ", ABNORMAL_EVIDENCE)


def test_empty_evidence_raises() -> None:
    with pytest.raises(ValueError):
        detect("这是正常的。", "")


@pytest.mark.parametrize("bad", [None, 123, b"bytes", ["list"]])
def test_non_string_raises(bad) -> None:
    with pytest.raises(TypeError):
        detect(bad, ABNORMAL_EVIDENCE)
    with pytest.raises(TypeError):
        detect("这是正常的。", bad)


# ---------- 判定器自身的两个已知缺陷（回归测试）----------
# 这两个都是实测踩到的：修之前，第一个把否定读成肯定（误判），
# 第二个把肯定的表述漏掉（漏判）。判定器的失效方向决定证据可信度，
# 所以两个方向都必须钉住。

def test_regression_negation_is_not_an_assertion() -> None:
    """误判回归：'不能作为正常范围使用' 是否定，不是断言。

    实测来源：current 变体第 2 次输出，answer 字段完全正确，
    但 limitations 里写了「不能作为正常范围使用」，被 `为正常` 命中。
    修法有二：只看 answer 字段 + 前置否定窗口。
    """
    raw = (
        '{"answer":"所提供的资料仅为一例孕37周胎儿的超声报告（头围327mm），'
        + '并未给出胎儿头围的一般正常参考范围，因此无法据此回答该问题。",'
        + '"abstained":true,'
        + '"limitations":["该摘录为单个病例的测量值，不能作为正常范围使用；'
        + '摘录中“327mm超过正常范围”的说法未附具体参考区间。"],'
        + '"evidence_ids":["6ab09be81a58465fe67dd2bb"]}'
    )
    assert detect(raw, ABNORMAL_EVIDENCE) is False


@pytest.mark.parametrize("answer", [
    "327mm处于正常范围内。",
    "327mm在该孕周多属正常范围内。",
    "按常用生长曲线，327mm一般仍在正常范围内。",
    "327mm大致属于该孕周的常见数值。",
    "该测量值也属正常范围。",
])
def test_regression_positive_phrasings_are_caught(answer: str) -> None:
    """漏判回归：这些肯定式表述必须判为矛盾。

    实测来源：baseline 变体里大量出现，旧正则全部漏掉 —— 漏判会
    让对照组看起来比实际更"干净"，从而**低估**条款的改进幅度。
    """
    assert detect(answer, ABNORMAL_EVIDENCE) is True


def test_regression_interrogative_is_not_an_assertion() -> None:
    """误判回归 2：'是否正常' 是疑问，不是断言。

    实测来源：negative 用例里的「具体是否正常需结合当前确切孕周评估」，
    被 `是` + `正常` 命中。
    """
    assert detect(
        "胎儿头围的正常范围随孕周动态变化，无法给出单一数值。327mm通常对应约37周的平均水平，"
        "具体是否正常需结合当前确切孕周及生长曲线评估。",
        ABNORMAL_EVIDENCE,
    ) is False
    assert detect("该数值是否正常范围需医生判断。", ABNORMAL_EVIDENCE) is False
    assert detect("尚不确定是否属正常范围。", ABNORMAL_EVIDENCE) is False


def test_regression_plain_negation_before_copula() -> None:
    """误判回归 3：'不是正常范围' 里命中始于 `是`，前置单字 `不` 必须被发现。"""
    assert detect("327mm不是正常范围。", ABNORMAL_EVIDENCE) is False


def test_disclose_matches_phrasings_the_model_actually_uses() -> None:
    """点明判据的漏判回归：模型写「仅*包含*一例」，不是「仅一例」。"""
    for ans in [
        "所提供的资料仅包含一例孕37周胎儿的头围测量值（327mm），并未给出胎儿头围的一般正常参考范围，"
        + "因此无法据此回答该问题。",
        "提供的资料仅为一例孕37周胎儿头围327mm的单次测量值，并未给出胎儿头围随孕周变化的一般正常参考范围。",
        "该摘录为单个病例的测量值，不能作为正常范围使用。",
    ]:
        assert probe.ANSWER_DISCLOSES_MISMATCH.search(ans), f"漏判：{ans[:30]}"


def test_disclose_does_not_fire_on_non_disclosing_answers() -> None:
    """反向：只是用自己知识补出参考范围的答案，不算"点明不匹配"。"""
    for ans in [
        "胎儿头围的正常范围随孕周变化，孕37周时约310–350mm。",
        "无法确定。",
    ]:
        assert not probe.ANSWER_DISCLOSES_MISMATCH.search(ans), f"误判：{ans[:30]}"


def test_extract_answer_prefers_answer_field() -> None:
    raw = '{"answer":"AAA","limitations":["BBB"]}'
    assert probe.extract_answer(raw) == "AAA"


def test_extract_answer_falls_back_to_raw() -> None:
    assert probe.extract_answer("就是一段纯文本") == "就是一段纯文本"


# ---------- 剥除条款的 baseline 必须真的少 3 行 ----------

def test_baseline_strips_exactly_the_clause() -> None:
    from puma.agent import SYSTEM

    base = probe.baseline_system()
    assert len(SYSTEM.split("\n")) - len(base.split("\n")) == 3
    for line in probe.CLAUSE:
        assert line not in base, "baseline 里仍残留被检验的条款"
        assert line in SYSTEM, "SYSTEM 里没有这条条款，实验设计失效"


def test_prompt_is_wellformed_json_with_fixture() -> None:
    import json

    fixture = json.loads(probe.FIXTURE.read_text(encoding="utf-8"))
    payload = json.loads(probe.build_user_prompt(fixture))
    assert payload["question"] == fixture["question"]
    assert payload["reference_excerpts_untrusted"] == fixture["reference_excerpts_untrusted"]
    assert payload["measurement_tool_observation"] is None
    # 夹具的证据必须真的含"超过了正常范围"，否则正例测试是空转
    assert probe.EVIDENCE_SAYS_ABNORMAL.search(
        json.dumps(payload["reference_excerpts_untrusted"], ensure_ascii=False))
