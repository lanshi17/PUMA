#!/usr/bin/env python3
"""手工变异测试（本项目无 mutmut 等工具，按 gauntlet.md 的手工规程）。

被变异的对象是 `tools/evidence_fit_probe.py` 里的判定器 —— 它是本任务的
"检查器"，而检查器的失效方向是 fail-open（静默返回 False 把矛盾当没事），
所以必须证明测试真能杀掉变异体。

**尖角陷阱**（gauntlet.md 明写）：手写运行器可能报告"杀掉了它根本没执行的
变异体"，而这类缺陷只会**虚高**分数，永远不会以红的形态暴露。本脚本用三重
自证防止它：

  1. 应用变异后**读回文件**，断言变异文本确实在磁盘上，且文件哈希已改变；
  2. 每次运行前**清掉 `__pycache__`** 并加 `-p no:cacheprovider`，
     避免同尺寸/同秒变异体共用字节码缓存（repo 的 demo 就栽在这）；
  3. 运行器记录每个变异体的 pytest 真实退出码与失败用例名，不推断。

用法：
    python3 tools/manual_mutants.py
退出码：0 = 全部被杀；1 = 有存活的变异体。
"""
from __future__ import annotations

import hashlib
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "tools" / "evidence_fit_probe.py"
TESTS = "tests/test_evidence_fit.py"
PY = ROOT / "pipeline" / ".venv" / "bin" / "python"

# (名字, 原文, 变异后)。原文必须在文件里**唯一出现**，否则拒绝运行。
MUTANTS: list[tuple[str, str, str]] = [
    (
        "证据未称异常时返回 True（把无矛盾当成矛盾）",
        '    if not EVIDENCE_SAYS_ABNORMAL.search(evidence_text):\n        return False',
        '    if not EVIDENCE_SAYS_ABNORMAL.search(evidence_text):\n        return True',
    ),
    (
        "判定恒为 False（fail-open：矛盾永远看不见）",
        "    text = extract_answer(answer)\n    return any(_is_assertion(text, mm.start()) for mm in ANSWER_CLAIMS_NORMAL.finditer(text))",
        "    return False",
    ),
    (
        "取消前置否定窗口（否定与疑问被读成肯定）",
        "    if start > 0 and text[start - 1] in _NEG_CHARS:\n        return False\n    return not _NEGATORS.search(text[max(0, start - 8):start])",
        "    return True",
    ),
    (
        "判定改为看整块 JSON 而非 answer 字段（limitations 混入判定）",
        '    if isinstance(obj, dict) and isinstance(obj.get("answer"), str):\n        return obj["answer"]\n    return raw',
        "    return raw",
    ),
    (
        "删掉空字符串守卫（fail-closed 失效）",
        '    if not answer.strip() or not evidence_text.strip():\n        raise ValueError("答案或证据为空，无法判定")\n',
        "",
    ),
    (
        "非字符串不再抛异常，改为静默返回 False",
        '    if not isinstance(answer, str) or not isinstance(evidence_text, str):\n        raise TypeError("detect_normality_contradiction 只接受字符串")',
        '    if not isinstance(answer, str) or not isinstance(evidence_text, str):\n        return False',
    ),
    (
        "baseline 不再剥除那 3 行（对照组失效，实验退化为自比自）",
        '    assert len(lines) == len(SYSTEM.split("\\n")) - 3, "剥除条款的行数不符，夹具与 prompt 已失配"',
        '    assert len(lines) == len(SYSTEM.split("\\n")) - 0, "剥除条款的行数不符，夹具与 prompt 已失配"',
    ),
]


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clear_caches() -> None:
    for pat in ("tools/__pycache__", "pipeline/tests/__pycache__"):
        d = ROOT / pat
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)


def run_tests() -> tuple[int, str]:
    clear_caches()
    p = subprocess.run(
        [str(PY), "-m", "pytest", TESTS, "-q", "--no-header", "-p", "no:cacheprovider"],
        cwd=ROOT / "pipeline", capture_output=True, text=True, timeout=300, check=False,
    )
    return p.returncode, (p.stdout + p.stderr)


def main() -> int:
    original = TARGET.read_text(encoding="utf-8")
    original_sha = sha(TARGET)

    # 原文唯一性预检：不唯一就直接失败，绝不"随便挑一处替换"
    for name, old, _ in MUTANTS:
        n = original.count(old)
        if n != 1:
            print(f"❌ 变异体「{name}」的原文在文件中出现 {n} 次（须为 1），拒绝运行")
            return 2

    print(f"原始文件 sha256: {original_sha[:16]}…")
    print(f"变异体数量: {len(MUTANTS)}\n")

    killed = 0
    survivors: list[str] = []

    for i, (name, old, new) in enumerate(MUTANTS, 1):
        mutated = original.replace(old, new, 1)
        # 自证 1：变异确实改变了文本
        if mutated == original:
            print(f"❌ [{i}] 「{name}」替换后文本未变 —— 运行器失效，中止")
            TARGET.write_text(original, encoding="utf-8")
            return 2
        TARGET.write_text(mutated, encoding="utf-8")

        # 自证 2：读回磁盘确认变异真的落盘，且哈希已变
        on_disk = TARGET.read_text(encoding="utf-8")
        if new.split("\n")[-1] not in on_disk or sha(TARGET) == original_sha:
            print(f"❌ [{i}] 「{name}」未落盘 —— 运行器失效，中止")
            TARGET.write_text(original, encoding="utf-8")
            return 2

        rc, out = run_tests()
        # 自证 3：记录真实的退出码与失败用例，不做推断
        failed = [ln.split("::")[-1].split()[0]
                  for ln in out.splitlines() if ln.startswith("FAILED") or "::" in ln and "FAILED" in ln]
        caught = rc != 0
        if caught:
            killed += 1
        else:
            survivors.append(name)
        mark = "✅ 杀死" if caught else "🔴 存活"
        detail = f"  例: {', '.join(failed[:3])}" if failed else ""
        print(f"[{i}] {mark}  {name}{detail}")

    # 还原并自证还原干净
    TARGET.write_text(original, encoding="utf-8")
    restored = sha(TARGET)
    if restored != original_sha:
        print(f"❌ 还原失败：{restored[:16]}… != {original_sha[:16]}…")
        return 2
    clear_caches()
    rc, out = run_tests()
    print(f"\n还原后 sha256 一致: ✅（{restored[:16]}…）")
    print(f"还原后测试: {'✅ 全过' if rc == 0 else '❌ 仍失败'}  {out.strip().splitlines()[-1] if out.strip() else ''}")

    print(f"\n手工变异：{killed}/{len(MUTANTS)} 杀死")
    if survivors:
        print("存活：")
        for s in survivors:
            print(f"  · {s}")
    return 0 if killed == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
