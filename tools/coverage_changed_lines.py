#!/usr/bin/env python3
"""改动行覆盖（SUBSTITUTED：环境里没有 coverage.py，用 stdlib `sys.settrace` 自己数）。

为什么需要替代品：jacoco / coverage.py / pytest-cov 在本环境都**不可安装**（缓存只读、离线）。
本脚本只回答一个问题：**被验证源码集里"相对 HEAD 改动过的 Python 生产代码行"是否真的被
测试执行过**。它不产出覆盖率百分比，只看命中与否——按 SPEC 的要求，未命中必须退出非零
（`--cov-fail-under` 的等价物），否则这一层就是"只打印数字、从不失败"的摆设。

fail-closed 约定：
  * 目标文件不可读、git 取不到 diff、pytest 收集不到用例 → 退出码 2（检查器故障，不算通过）
  * 有目标行未执行 → 退出码 1（列出未命中行）
  * 全部命中 → 退出码 0
  * 相对基线**没有任何 Python 生产文件改动** → 退出码 0，并打印 `vacuous`（本层无目标行可测，
    这不是覆盖证明）。判"真的没改"要同时满足两条：`pipeline/` 下没有已跟踪改动，**且
    `pipeline/puma/` 下没有未跟踪文件** —— 后者 `git diff` 看不见，第 7 轮复验实测过：只新增一个
    未跟踪的 `pipeline/puma/*.py` 会让本层静默 vacuous（等于悄悄跳过覆盖），所以现在一律 fail-closed。
  * `--self-test`：拿一个**必然不会执行**的行当目标，断言检查器确实会失败（负控）。
    负控通过只证明"已知坏例走得到失败路径"，不证明它认得出所有违反。**负控完全不碰 git**：
    目标固定在 `pipeline/puma/app.py` 的第一条注释行，所以 `--self-test` 即使配了坏的 `--base`
    也照样能跑（第 7 轮复验抓到过反例：当时 `main()` 先算 diff，`--self-test --base deadbeef`
    会 rc=2 死在 git diff 上，负控根本没执行）。

用法：
    pipeline/.venv/bin/python tools/coverage_changed_lines.py [--self-test] [--base REV]

diff 基线取 `--base` > 环境变量 `PUMA_COVERAGE_BASE` > **上一版冻结记录的 `git_revision`**
（`git show HEAD:evidence/source-state.json` 的 `head_commit_for_context`/`git_revision`）> `HEAD`。为什么不写死 HEAD：改动一旦提交，
`git diff HEAD` 就空了，本层会以"检查器故障"收场 —— 第一次遇到就是本轮（Python 改动已提交、
本轮只有 Java 改动）。记下冻结时的 HEAD，下一版才总能算"相对上一版冻结改了什么"。
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
# 被验证源码集里本交付物的 Python 生产文件（不含另一条工作线的 agent.py）。
PRODUCTION_FILES = ("pipeline/puma/app.py",)
# 跟踪整个 pytest 套件在纯 Python settrace 下慢到不可用于 gauntlet，
# 因此只跑**直接覆盖目标文件的那些**测试文件；这个收窄在 EVIDENCE 的 SUBSTITUTED 里写明。
TRACE_TESTS = ("pipeline/tests/test_records_paging.py", "pipeline/tests/test_data.py")


def fail_closed(message: str) -> None:
    print(f"检查器故障：{message}", file=sys.stderr)
    sys.exit(2)


def resolve_base() -> str:
    """diff 基线：`--base` > `PUMA_COVERAGE_BASE` > 上一版冻结记录的 `git_revision` > `HEAD`。"""
    explicit = os.environ.get("PUMA_COVERAGE_BASE")
    if explicit:
        return explicit
    previous = subprocess.run(
        ["git", "show", "HEAD:evidence/source-state.json"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if previous.returncode == 0:
        try:
            document = json.loads(previous.stdout)
        except json.JSONDecodeError:
            document = {}
        recorded = document.get("git_revision") or document.get("head_commit_for_context")
        if isinstance(recorded, str) and recorded.strip():
            return recorded.strip()
    return "HEAD"


def changed_lines(base: str) -> dict[str, set[int]]:
    """目标行来自版本控制输入（git diff），不是手抄的行号。"""
    result = subprocess.run(
        ["git", "diff", "--unified=0", "--no-color", base, "--", *PRODUCTION_FILES],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        fail_closed(f"git diff 失败：{result.stderr.strip()}")
    targets: dict[str, set[int]] = {}
    current: str | None = None
    for line in result.stdout.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            targets.setdefault(current, set())
        elif line.startswith("@@") and current is not None:
            try:
                added = line.split("+", 1)[1].split(" ", 1)[0]
                start, _, count = added.partition(",")
                first = int(start)
                length = int(count) if count else 1
            except (IndexError, ValueError):
                fail_closed(f"无法解析 hunk 头：{line}")
            if length:
                targets[current].update(range(first, first + length))
    targets = {name: lines for name, lines in targets.items() if lines}
    if not targets:
        # 目标为空有两种可能，必须分开：本轮真的没动 Python 生产文件（合法，本层 vacuous），
        # 或者边界写错了（比如生产文件没列全）。用"pipeline/ 下相对基线有没有任何改动"来分辨。
        wider = subprocess.run(
            ["git", "diff", "--name-only", base, "--", "pipeline"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if wider.returncode != 0:
            fail_closed(f"git diff pipeline/ 失败：{wider.stderr.strip()}")
        if wider.stdout.strip():
            fail_closed("pipeline/ 下有改动（" + ", ".join(wider.stdout.split())
                        + "）但被验证的生产文件（" + ", ".join(PRODUCTION_FILES)
                        + "）里没有改动行：要么边界漏列了生产文件，要么这些改动只碰到测试/数据 —— "
                        "两种都要人来判，不做静默 vacuous")
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "--", "pipeline/puma"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if untracked.returncode != 0:
            fail_closed(f"git ls-files pipeline/puma 失败：{untracked.stderr.strip()}")
        if untracked.stdout.strip():
            fail_closed("pipeline/puma/ 下有未跟踪文件（" + ", ".join(untracked.stdout.split())
                        + "）：git diff 看不见它们，此时 vacuous 会变成静默跳过覆盖")
        return {}
    for name in targets:
        if not (ROOT / name).is_file():
            fail_closed(f"diff 里的文件不存在：{name}")
    return targets


def trace_suite(targets: dict[str, set[int]]) -> dict[str, set[int]]:
    """跑整套 pytest，只记录目标文件的行事件。"""
    by_absolute = {str((ROOT / name).resolve()): name for name in targets}

    # 每个 line 事件都会调用 canonical()，所以解析结果必须按文件名记忆，
    # 否则 pathlib.resolve() 的 stat 成本会让跟踪慢到不可用。
    resolved_names: dict[str, str | None] = {}

    def canonical(filename: str) -> str | None:
        if filename in resolved_names:
            return resolved_names[filename]
        name: str | None = None
        try:
            resolved = str(pathlib.Path(filename).resolve())
        except OSError:
            resolved = ""
        if resolved in by_absolute:
            name = by_absolute[resolved]
        else:
            for candidate in targets:
                if resolved.endswith("/" + candidate):
                    name = candidate
                    break
        resolved_names[filename] = name
        return name

    hits: dict[str, set[int]] = {}

    def tracer(frame, event, arg):
        if event == "line":
            name = canonical(frame.f_code.co_filename)
            if name is not None:
                hits.setdefault(name, set()).add(frame.f_lineno)
        return tracer

    import pytest  # 延迟导入：只有真要跑套件时才付这个成本

    # FastAPI 的 TestClient 把应用跑在 anyio 的门户线程里，`sys.settrace` 只覆盖当前线程，
    # 所以必须用 `threading.settrace` 让之后创建的工作线程也装上同一个跟踪器。
    sys.settrace(tracer)
    threading.settrace(tracer)
    try:
        code = pytest.main([*TRACE_TESTS, "-q", "--no-header", "-p", "no:cacheprovider"])
    finally:
        threading.settrace(None)
        sys.settrace(None)
    if code != 0:
        fail_closed(f"pytest 在跟踪模式下未全过（退出码 {code}），覆盖数字无意义")
    if not hits:
        fail_closed("一个目标文件都没被导入执行，说明目标路径没匹配上（不等于「全部未命中」）")
    return hits


def evaluate(targets: dict[str, set[int]], hits: dict[str, set[int]]) -> int:
    missed: list[str] = []
    total = 0
    for name in sorted(targets):
        executed = hits.get(name, set())
        for line in sorted(targets[name]):
            total += 1
            if line not in executed:
                missed.append(f"{name}:{line}")
    print(f"改动行覆盖（SUBSTITUTED, sys.settrace，测试集 {' '.join(TRACE_TESTS)}）：命中 {total - len(missed)}/{total}")
    for entry in missed:
        print(f"  未命中 {entry}")
    return 1 if missed else 0


def find_comment_line(path: pathlib.Path) -> int | None:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip().startswith("#") or not line.strip():
            return number
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true",
                        help="负控：把目标换成一个必然不执行的行，断言检查器会失败")
    parser.add_argument("--base", default=None,
                        help="diff 基线（默认：上一版冻结记录的 git_revision，否则 HEAD）")
    args = parser.parse_args()

    base = args.base or resolve_base()
    if args.self_test:
        # 负控不依赖 diff：它证明的是"未命中会走失败路径"，所以固定拿第一个生产文件的注释行。
        first = PRODUCTION_FILES[0]
        comment_line = find_comment_line(ROOT / first)
        if comment_line is None:
            fail_closed("找不到可用于负控的注释行")
        print(f"负控：把 {first}:{comment_line}（注释行）当作目标行，期望未命中")
        status = evaluate({first: {comment_line}}, trace_suite({first: {comment_line}}))
        if status == 0:
            print("负控失败：检查器把绝不会执行的行报成了命中", file=sys.stderr)
            return 2
        print("负控通过：检查器确实会失败（已知坏例走得到失败路径）")
        return 0

    targets = changed_lines(base)
    if not targets:
        print(f"改动行覆盖（SUBSTITUTED，基线 {base}）：相对基线没有 {', '.join(PRODUCTION_FILES)} "
              "的改动 → 无目标行，本层 vacuous（不构成覆盖证明）")
        return 0
    print(f"基线：{base}")
    return evaluate(targets, trace_suite(targets))


if __name__ == "__main__":
    sys.exit(main())
