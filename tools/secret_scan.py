#!/usr/bin/env python3
"""交付边界内的密钥扫描：独立验证者第 7 条发现的自动化护甲。

背景（独立验证者报告）：被跟踪文件与 git 历史是干净的，但工作树里有两处疑似真实凭据 ——
``tools/capture_parse_inputs.py`` 里硬编码的 Bearer 凭据（**另一条工作线**的文件，本轮按
"不碰别的工作线"纪律不改，只上报）与 ``.env`` 里的两串 ``sk-``（已被 .gitignore，从未提交）。
本次把"交付物源码里不许出现凭据"变成可重复执行的检查：**边界内一次命中即失败**，
边界外只做遮罩上报（``--report``），不假装干净、也不越界去改别人的文件。

用法::

    python3 tools/secret_scan.py --scan backend/src sdk/java/src pipeline/puma scripts docs
    python3 tools/secret_scan.py --scan backend/pom.xml sdk/java/pom.xml Makefile
    python3 tools/secret_scan.py --report tools
    python3 tools/secret_scan.py --self-test

退出码：0 = 干净（或 report 模式）；1 = 边界内发现凭据；2 = 检查器自身故障（fail-closed）。
"""

from __future__ import annotations

import math
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

# 形态明确的凭据前缀（不依赖熵，直接判命中）。
HARD_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_.\-]{16,}"),
    re.compile(r"\bopenapi-[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
# 形态较弱的赋值式：必须同时满足"值够长 + 熵够高 + 不像占位符"，否则测试常量会天天误报。
ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|apikey|secret|password|passwd|token|credential)\b\s*[:=]\s*[\"']([^\"'\n]{24,})[\"']"
)
PLACEHOLDER = re.compile(r"(?i)test|example|dummy|fake|sample|placeholder|changeme|todo|xxxx|your[-_]?")
TEXT_SUFFIXES = {
    ".java", ".py", ".sh", ".md", ".json", ".yml", ".yaml", ".xml", ".toml", ".properties", ".env",
    ".example", ".cfg", ".ini", ".js", ".ts", ".txt", ".sql", ".conf", ".puml", ".html", ".css",
}


def entropy(value: str) -> float:
    counts = Counter(value)
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def mask(value: str) -> str:
    return value[:6] + "…" + value[-4:] if len(value) > 12 else "…"


ALLOW_MARKER = "secret-scan: allow"


def strip_allowed_lines(text: str) -> tuple[str, int]:
    """去掉带 allow 标记的行；返回 (可扫描文本, 被跳过的行数)。

    allow 标记是**显式且可见**的：跳过了多少行会打印出来，避免"悄悄豁免"。
    """
    kept = [line for line in text.splitlines() if ALLOW_MARKER not in line]
    return "\n".join(kept), len(text.splitlines()) - len(kept)


def scan_text(text: str) -> list[str]:
    """返回该文本里的命中描述（已遮罩，绝不回显完整凭据）。"""
    hits: list[str] = []
    for pattern in HARD_PATTERNS:
        for match in pattern.finditer(text):
            hits.append(f"{match.group(0)[:12]}…（形态匹配）")
    for match in ASSIGNMENT.finditer(text):
        value = match.group(2)
        if PLACEHOLDER.search(value):
            continue
        if entropy(value) < 3.5:
            continue
        hits.append(f"{match.group(1)}={mask(value)}（高熵赋值）")
    return hits


# 无后缀但确实是文本、且最可能装凭据的文件名（N2：`.env` 的 suffix 是空串，早先的
# `suffix in TEXT_SUFFIXES` 筛选会把它整个漏掉 —— 而这正是最该扫的文件之一）。
TEXT_NAMES = {".env", ".env.local", ".env.production", ".npmrc", ".netrc", ".pgpass", "Dockerfile", "Makefile"}
BINARY_SUFFIXES = {".jar", ".class", ".db", ".mv.db", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".gz", ".pdf", ".woff", ".ico"}


def is_text_candidate(path: Path) -> bool:
    """是否值得扫描：后缀在白名单里，或**没有后缀/是已知文本文件名**（但不能是明显的二进制）。"""
    suffix = path.suffix.lower()
    if suffix in BINARY_SUFFIXES:
        return False
    if suffix in TEXT_SUFFIXES:
        return True
    name = path.name
    return name in TEXT_NAMES or (suffix == "" and not name.startswith(".")) or name.startswith(".env")


def candidates(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and is_text_candidate(path) and path.stat().st_size < 2_000_000
    )


def scan(roots: list[str]) -> tuple[int | None, list[str]]:
    """返回 (命中数, 命中描述)；命中数为 None 表示检查器自身故障（调用方必须 fail-closed）。"""
    lines: list[str] = []
    findings = 0
    for raw in roots:
        root = Path(raw)
        if not root.exists():
            print(f"❌ 扫描路径不存在：{raw}", file=sys.stderr)
            return None, lines
        for path in candidates(root):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as error:  # pragma: no cover - 权限问题的兜底
                print(f"❌ 无法读取 {path}: {error}", file=sys.stderr)
                return None, lines
            scannable, allowed = strip_allowed_lines(text)
            if allowed:
                lines.append(f"  {path}: （{allowed} 行带 allow 标记，已跳过）")
            for hit in scan_text(scannable):
                findings += 1
                lines.append(f"  {path}: {hit}")
    return findings, lines


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    if "--report" in argv:
        roots = [a for a in argv if not a.startswith("--") and a != argv[0]]
        # report 模式只看边界外文件，退出码恒为 0（不允许"假装干净"，也不越界阻拦别人）
        findings, lines = scan(roots or ["tools"])
        if findings is None:
            return 2
        print(f"边界外凭据提示（不参与判定）：{findings} 处命中")
        for line in lines:
            print(line)
        return 0
    if "--scan" not in argv:
        print("用法：--scan <路径…> | --report <路径…> | --self-test", file=sys.stderr)
        return 2
    roots = argv[argv.index("--scan") + 1:]
    if not roots:
        print("❌ --scan 后面必须给路径", file=sys.stderr)
        return 2
    findings, lines = scan(roots)
    if findings is None:
        return 2
    if findings:
        print(f"❌ 交付边界内发现 {findings} 处疑似凭据：")
        for line in lines:
            print(line)
        return 1
    print(f"密钥扫描通过：{len(roots)} 个路径内无形态明确的凭据，也无高熵赋值常量")
    return 0


def self_test() -> int:
    """负控：故意造一份带凭据的样本，检查器必须报出来；再确认占位符不误报。"""
    good = 'public static final String SECRET = "test-only-secret-that-is-long-enough-1234";'
    # 下面三行是**负控样本**（故意伪造的形态），因此显式打上 allow 标记，否则检查器会报自己；
    # 拼接写法同时保证源码里不存在可直接复制使用的完整字面量。
    bad = [  # secret-scan: allow
        ('KEY = "openapi-' + 'jvMlwDeOIYm6rVJU7yo8NKv5ddFOePsP3AXmYRdDNaVZRWyv5cbK7DOKp"'),  # secret-scan: allow
        ("PUMA_API_KEY=sk-" + "83f562ab19cd4e77b0d1c2a3f4e5d6c7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d"),  # secret-scan: allow
        ("-----BEGIN RSA " + "PRIVATE KEY-----"),  # secret-scan: allow
    ]
    if scan_text(good):
        print(f"❌ 负控失败：占位符被误报为凭据 → {scan_text(good)}", file=sys.stderr)
        return 2
    missed = [text for text in bad if not scan_text(text)]
    if missed:
        print(f"❌ 负控失败：{len(missed)} 个已知凭据样本没被报出来", file=sys.stderr)
        return 2
    # N2 回归：**无后缀文件**（`.env` 的 suffix 是空串）必须被文件筛选认出来。
    # 这条负控是"检查器自己的盲区"的负控 —— 没有它，`.env` 被整树扫描漏掉时套件依然全绿。
    scratch = Path(__file__).resolve().parent.parent / ".secret-scan-selftest"
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        # 这一行是负控样本（故意伪造），因此同样打 allow 标记并拼接构造。
        fixture = "PUMA_API_KEY=sk-" + "83f562ab19cd4e77b0d1c2a3f4e5d6c7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d"  # secret-scan: allow
        (scratch / ".env").write_text(fixture + "\n", encoding="utf-8")
        picked = [path.name for path in candidates(scratch)]
        if picked != [".env"]:
            print(f"❌ 负控失败：无后缀的 .env 没被文件筛选选中 → {picked}", file=sys.stderr)
            return 2
        found, _ = scan([str(scratch)])
        if found != 1:
            print(f"❌ 负控失败：无后缀文件里的凭据没被报出来（命中 {found}）", file=sys.stderr)
            return 2
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    print(f"负控通过：3 个凭据样本全部命中、占位符常量不误报、无后缀的 .env 既被选中也被报出"
          f"（命中形态：{scan_text(bad[0])}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
