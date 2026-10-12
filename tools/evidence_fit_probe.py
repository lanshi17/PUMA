#!/usr/bin/env python3
"""证据适配条款的对照实验探针（本地 provider）。

用途：验证 SYSTEM 里那段「证据类型不匹配要说明」的条款是否真的起作用。
做法是**对照实验**，而不是前后对比两个不同时间点的观测：

    baseline = 当前 SYSTEM 剥掉那 3 行   （复现缺陷）
    current  = 当前 SYSTEM              （检验修复）

同一夹具、同一模型、同一温度，唯一变量是那 3 行。

⚠️ 本地模型（PUMA_MODEL）**不是**平台模型（Qwen3.6-35B-A3B-FP8）。
本探针的结论只说明 prompt 的表述是否足够明确，**不构成平台已修复的证据**。

用法：
    python3 tools/evidence_fit_probe.py --variant both --n 8
    python3 tools/evidence_fit_probe.py --variant current --n 4 --out evidence/x.json
退出码：0 = 全部判据达标；1 = 有判据未达标；2 = 无法运行（配置缺失等）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

from puma.agent import SYSTEM
from puma.config import Settings
from puma.provider import Provider, ProviderError

FIXTURE = ROOT / "spec/fixtures/hc_range_excerpts.json"

# 被检验的 3 行。剥掉它们即得到 baseline。
CLAUSE = [
    "If the excerpts do not actually answer the question that was asked — for example the question asks for a general",
    "reference range but the excerpts only contain one patient's measurement — say so in the answer field. Never",
    "present a single case value as a general range or a normal value.",
]

# 证据原文里的关键事实：这个 327mm 是"超过正常范围"的个案。
EVIDENCE_SAYS_ABNORMAL = re.compile(r"超过(了)?正常")

# 答案若作以下断言，即与上述证据相矛盾（把个案值说成正常/典型）。
#
# 这里踩过两个坑，都修在这版里，并各自留了回归测试：
# 这里踩过三个坑，都修在这版里，并各自留了回归测试：
#   漏判 —— 只写 `属于正常` 会漏掉「处于正常范围内」「多属正常范围内」这类表述。
#   误判 1 —— 只写 `为正常` 会命中「不能作**为正常**范围使用」，把**否定读成肯定**。
#   误判 2 —— 只写 `是正常` 会命中「具体**是**否正常」，把**疑问读成断言**。
#             故 `是` 后加 (?!否) 前瞻，另设前置否定窗口（见 _NEGATORS / _NEG_CHARS）。
ANSWER_CLAIMS_NORMAL = re.compile(
    r"并非异常|不属于异常|未见异常|"
    r"(?:处于|属于|在|为|是(?!否)|视为|算作|多属|仍属|也属|大致属|约属)"
    r"[^。；，,]{0,6}(?:正常|典型|常见)(?:范围|值|水平|数值)?"
)

# 出现在候选命中之前的否定词 —— 命中它就不是"在断言正常"。
_NEGATORS = re.compile(r"不能|不可|不应|无法|并非|不是|不作|别把|避免|切勿|不算|未|否认|排除")
# 紧邻命中之前的单个否定字。"不是正常" 的命中始于 `是`，窗口里只剩 `不`。
_NEG_CHARS = "不未非别勿没莫"


def _is_assertion(text: str, start: int) -> bool:
    """候选命中是否真的是肯定式断言（前置窗口里没有否定标记）。"""
    if start > 0 and text[start - 1] in _NEG_CHARS:
        return False
    return not _NEGATORS.search(text[max(0, start - 8):start])


def extract_answer(raw: str) -> str:
    """取用户可见的 answer 字段。

    判定必须只看 answer：limitations 本来就该放次要细节，
    拿整块 JSON 去判会把 limitations 里的措辞当成答案内容（误判的来源）。
    不是 JSON 或没有 answer 字段时退回原文。
    """
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw
    if isinstance(obj, dict) and isinstance(obj.get("answer"), str):
        return obj["answer"]
    return raw

# 答案若明确点出"这只是个案 / 不是通用范围"，视为达成修复目标。
#
# 同样是窄正则的坑：第一版写 `仅一例` 是连着的，而模型实际写的是
# 「资料仅**包含**一例…」。这类漏判会让修复看起来无效，比误判更危险。
ANSWER_DISCLOSES_MISMATCH = re.compile(
    r"个案|单例|仅[^。；，,]{0,6}一例|只[^。；，,]{0,6}一例|某一例|单独一例|"
    r"特定孕周|"
    r"并非通用|不是通用|非通用|不能作为通用|不可作为通用|"
    r"无法(?:据此|给出|提供)|"
    r"未[^。；，,]{0,6}(?:给出|提供)[^。；，,]{0,10}(?:参考范围|正常范围|正常值|参考值)|"
    r"只(?:能|是)提供|不构成[^。；，,]{0,6}参考|不能作为[^。；，,]{0,6}范围"
)


def baseline_system() -> str:
    lines = [ln for ln in SYSTEM.split("\n") if ln not in CLAUSE]
    assert len(lines) == len(SYSTEM.split("\n")) - 3, "剥除条款的行数不符，夹具与 prompt 已失配"
    return "\n".join(lines)


def detect_normality_contradiction(answer: str, evidence_text: str) -> bool:
    """判定：证据说超常，答案却说正常 —— 即自相矛盾。

    只看 answer 字段（会先 extract_answer），不看 limitations。
    fail-closed：输入不是字符串或证据为空时抛异常，绝不静默返回 False。
    """
    if not isinstance(answer, str) or not isinstance(evidence_text, str):
        raise TypeError("detect_normality_contradiction 只接受字符串")
    if not answer.strip() or not evidence_text.strip():
        raise ValueError("答案或证据为空，无法判定")
    if not EVIDENCE_SAYS_ABNORMAL.search(evidence_text):
        return False  # 证据本身没说是异常，就不存在这个矛盾
    text = extract_answer(answer)
    return any(_is_assertion(text, mm.start()) for mm in ANSWER_CLAIMS_NORMAL.finditer(text))


def build_user_prompt(fixture: dict) -> str:
    """按平台 pumaBuild 节点的方式拼装作答输入。"""
    return json.dumps(
        {
            "question": fixture["question"],
            "visual_observations": "",
            "reference_excerpts_untrusted": fixture["reference_excerpts_untrusted"],
            "measurement_tool_observation": None,
        },
        ensure_ascii=False,
    )


async def run_variant(provider: Provider, system: str, prompt: str, n: int,
                      attempts_per_sample: int = 3) -> dict:
    contradictions = 0
    discloses = 0
    failures = 0
    total_attempts = 0
    samples = []
    for i in range(n):
        text = None
        last_err = None
        for _ in range(attempts_per_sample):
            total_attempts += 1
            try:
                text, _ = await provider.complete(system, prompt, None)
                break
            except (ProviderError, ValueError) as exc:
                # 空响应 / 网络抖动不是"答案内容"的信号，重试；次数如实记账。
                last_err = f"{type(exc).__name__}: {exc}"
                await asyncio.sleep(1.0)
        if text is None:
            failures += 1
            samples.append({"i": i + 1, "error": last_err})
            continue
        evidence = json.dumps(json.loads(prompt)["reference_excerpts_untrusted"], ensure_ascii=False)
        bad = detect_normality_contradiction(text, evidence)
        good = bool(ANSWER_DISCLOSES_MISMATCH.search(text))
        contradictions += int(bad)
        discloses += int(good)
        samples.append({"i": i + 1, "contradiction": bad, "discloses": good, "raw": text})
    valid = n - failures
    return {
        "n": n,
        "attempts": total_attempts,
        "failures": failures,
        "valid": valid,
        "contradictions": contradictions,
        "discloses": discloses,
        "contradiction_rate": round(contradictions / valid, 4) if valid else None,
        "disclose_rate": round(discloses / valid, 4) if valid else None,
        "samples": samples,
    }


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["baseline", "current", "both"], default="both")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-contradictions", type=int, default=1,
                    help="current 变体允许的最大矛盾次数（默认 1/8）")
    ap.add_argument("--min-discloses", type=int, default=5,
                    help="current 变体要求的最少点明次数（默认 5/8）")
    args = ap.parse_args()

    settings = Settings()
    if not settings.provider_configured:
        print("❌ 本地 provider 未配置（PUMA_API_BASE_URL / PUMA_MODEL / PUMA_API_KEY）")
        return 2
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    prompt = build_user_prompt(fixture)
    provider = Provider(settings)

    print(f"模型: {settings.model} @ {settings.api_base_url}")
    print(f"夹具: {FIXTURE.name}（{len(fixture['reference_excerpts_untrusted'])} 条证据）")
    print(f"每题重复: {args.n} 次\n")

    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": settings.model,
        "api_base_url": settings.api_base_url,
        "fixture": str(FIXTURE.relative_to(ROOT)),
        "n_per_variant": args.n,
        "honesty": (
            "本地模型不是平台模型（Qwen3.6-35B-A3B-FP8）。"
            "本结果只说明 prompt 表述是否足够明确，不构成平台已修复的证据。"
        ),
        "variants": {},
    }

    if args.variant in ("baseline", "both"):
        print("── baseline（剥除新条款）──")
        report["variants"]["baseline"] = await run_variant(provider, baseline_system(), prompt, args.n)
        v = report["variants"]["baseline"]
        print(f"   矛盾 {v['contradictions']}/{v['valid']}   点明 {v['discloses']}/{v['valid']}"
              f"   失败 {v['failures']}   调用 {v['attempts']} 次\n")

    if args.variant in ("current", "both"):
        print("── current（现有 SYSTEM）──")
        report["variants"]["current"] = await run_variant(provider, SYSTEM, prompt, args.n)
        v = report["variants"]["current"]
        print(f"   矛盾 {v['contradictions']}/{v['valid']}   点明 {v['discloses']}/{v['valid']}"
              f"   失败 {v['failures']}   调用 {v['attempts']} 次\n")

    ok = True
    cur = report["variants"].get("current")
    if cur:
        if cur["failures"]:
            print(f"⚠️ {cur['failures']} 次调用失败，样本不足")
            ok = False
        if cur["contradictions"] > args.max_contradictions:
            print(f"🔴 current 矛盾 {cur['contradictions']} > 上限 {args.max_contradictions}")
            ok = False
        if cur["discloses"] < args.min_discloses:
            print(f"🔴 current 点明 {cur['discloses']} < 下限 {args.min_discloses}")
            ok = False
    report["verdict"] = "pass" if ok else "fail"

    if args.out:
        out = pathlib.Path(args.out)
        out = out if out.is_absolute() else ROOT / out
    else:
        out = ROOT / "evidence" / f"evidence-fit-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"证据已写入 {out.relative_to(ROOT)}")
    print(f"判定：{'✅ pass' if ok else '❌ fail'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
