#!/usr/bin/env python3
"""引用完整性探针：模型用了证据却返回空 evidence_ids 吗？

背景：平台探针发现「胎儿一侧脑室有点宽正常吗」这一题，检索到 1 条证据
并送进了 prompt，模型答案几乎是照抄该证据，但 evidence_ids 为空。
v1.5 契约明写：`evidence_ids must list every provided ID the answer actually
relied on; return an empty array only if it relied on none.`

本探针做对照实验，判断这是不是新条款引入的 ——
baseline 与 current 用同一夹具、同一模型，唯一变量是那 3 行。

用法：
    python3 tools/citation_probe.py --fixture spec/fixtures/ventricle_excerpts.json --n 4
退出码：0 = current 未比 baseline 差；1 = current 明显更差；2 = 无法运行。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import importlib.util

from puma.agent import SYSTEM
from puma.config import Settings
from puma.provider import Provider, ProviderError

_spec = importlib.util.spec_from_file_location("efp", ROOT / "tools" / "evidence_fit_probe.py")
_efp = importlib.util.module_from_spec(_spec)
sys.modules["efp"] = _efp
_spec.loader.exec_module(_efp)


def build_prompt(fixture: dict) -> str:
    return json.dumps({
        "question": fixture["question"],
        "visual_observations": "",
        "reference_excerpts_untrusted": fixture["reference_excerpts_untrusted"],
        "measurement_tool_observation": None,
    }, ensure_ascii=False)


def cited_ids(raw: str) -> list | None:
    """解析 evidence_ids；解析不出来返回 None（区别于"解析出来是空数组"）。"""
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if isinstance(obj, dict):
        v = obj.get("evidence_ids")
        if isinstance(v, list):
            return [str(x) for x in v]
    return None


async def run(provider: Provider, system: str, prompt: str, provided: list[str], n: int) -> dict:
    empty = 0
    parsed = 0
    fails = 0
    samples = []
    for i in range(n):
        raw = None
        for _ in range(3):
            try:
                raw, _ = await provider.complete(system, prompt, None)
                break
            except (ProviderError, ValueError) as exc:
                err = f"{type(exc).__name__}: {exc}"
                await asyncio.sleep(1.0)
        if raw is None:
            fails += 1
            samples.append({"i": i + 1, "error": err})
            continue
        ids = cited_ids(raw)
        if ids is None:
            samples.append({"i": i + 1, "unparsable": True, "raw": raw})
            continue
        parsed += 1
        missed = sorted(set(provided) - set(ids))
        if missed:
            empty += 1
        samples.append({"i": i + 1, "cited": ids, "missed": missed,
                        "answer": _efp.extract_answer(raw)})
    return {"n": n, "parsed": parsed, "fails": fails,
            "missing_citations": empty, "samples": samples}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", required=True)
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    s = Settings()
    if not s.provider_configured:
        print("❌ 本地 provider 未配置")
        return 2
    fx_path = pathlib.Path(args.fixture)
    fx = json.loads((fx_path if fx_path.is_absolute() else ROOT / fx_path).read_text(encoding="utf-8"))
    provided = [e["id"] for e in fx["reference_excerpts_untrusted"]]
    prompt = build_prompt(fx)
    provider = Provider(s)
    print(f"模型: {s.model}")
    print(f"夹具: {fx_path.name}   提供了 {len(provided)} 条证据")
    print(f"重复: {args.n} 次/变体\n")

    out = {}
    for name, sys_prompt in (("baseline", _efp.baseline_system()), ("current", SYSTEM)):
        print(f"── {name} ──")
        out[name] = await run(provider, sys_prompt, prompt, provided, args.n)
        r = out[name]
        print(f"   可解析 {r['parsed']}   漏引 {r['missing_citations']}   失败 {r['fails']}")
        for x in r["samples"]:
            if "error" in x:
                print(f"     [{x['i']}] (失败) {x['error'][:60]}")
            elif "unparsable" in x:
                print(f"     [{x['i']}] ⚠️ 无法解析 evidence_ids")
            else:
                mark = "🔴漏引" if x["missed"] else "✅已引"
                print(f"     [{x['i']}] {mark} cited={x['cited']}  {x['answer'][:70]}")
        print()

    b, c = out["baseline"], out["current"]
    verdict = "pass"
    if c["parsed"] and c["missing_citations"] > b["missing_citations"]:
        verdict = "fail"
    report = {"generated_at": datetime.now(timezone.utc).isoformat(),
              "model": s.model, "fixture": fx_path.name,
              "provided_ids": provided, "variants": out, "verdict": verdict}
    dst = pathlib.Path(args.out) if args.out else ROOT / "evidence" / "citation-probe.json"
    dst = dst if dst.is_absolute() else ROOT / dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"漏引（用了证据却不标注）：baseline {b['missing_citations']}/{b['parsed']}"
          f"  →  current {c['missing_citations']}/{c['parsed']}")
    print(f"已写 {dst.relative_to(ROOT)}")
    print(f"判定：{'✅ 新条款未使引用更差' if verdict == 'pass' else '❌ 新条款使引用变差'}")
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
