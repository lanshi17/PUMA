#!/usr/bin/env python3
"""源码状态清单：给出可复现的"被验证源码集"身份，并自证变异体已还原。

本轮 SPEC（spec/SPEC-backend-only-api-sdk.md）批准的是"就地 + sha256 源码清单自证还原"，
不新建分支、不提交。因此源码状态的身份来自本文件产出的清单，而不是某个 commit SHA：

  --write <out>   写入清单（path, sha256, bytes 的排序列表 + tree_sha256）
  --verify <out>  与清单**逐文件**比对；任何新增/缺失/改动、任何不可读文件都退出非零

fail-closed 约定（gauntlet.md 的 checker note）：
  * 某个 glob 一条都没匹配到 → 硬失败（说明边界写错或文件被删，而不是"没有可验证的东西"）
  * 文件不可读 → 硬失败
  * 退出码：0 = 一致；1 = 不一致（打印差异）；2 = 检查器自身故障（绝不当成通过）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# 被验证源码集：只列**源文件**。构建产物（target/、__pycache__）、.venv、data/、artifacts/ 不在内。
INCLUDE_DIRS = (
    "backend/src/main/java",
    "backend/src/main/resources",
    "backend/src/test/java",
    "sdk/java/src/main/java",
    "sdk/java/src/test/java",
    "pipeline/puma",
    "pipeline/tests",
    "scripts",
    "docs/openapi",
)
INCLUDE_FILES = (
    "backend/pom.xml",
    "sdk/java/pom.xml",
    "Makefile",
    "compose.yaml",
    ".env.example",
    "spec/SPEC-backend-only-api-sdk.md",
)
EXCLUDE_PARTS = {"target", "__pycache__", ".venv", "node_modules", ".pytest_cache", ".ruff_cache"}


def fail_closed(message: str) -> None:
    """检查器自身故障：rc=2，绝不当成"通过"。"""
    print(f"检查器故障：{message}", file=sys.stderr)
    sys.exit(2)


def collect() -> dict[str, str]:
    files: set[pathlib.Path] = set()
    for relative in INCLUDE_DIRS:
        directory = ROOT / relative
        if not directory.is_dir():
            fail_closed(f"目录不存在 {relative}")
        for path in directory.rglob("*"):
            if not path.is_file() or EXCLUDE_PARTS & set(path.parts):
                continue
            if path.suffix in {".pyc", ".pyo", ".class", ".jar"}:
                continue
            files.add(path)
    for relative in INCLUDE_FILES:
        path = ROOT / relative
        if not path.is_file():
            fail_closed(f"文件不存在 {relative}")
        files.add(path)

    entries: dict[str, str] = {}
    for path in sorted(files):
        try:
            data = path.read_bytes()
        except OSError as error:  # 不可读 = 硬失败，绝不跳过
            fail_closed(f"无法读取 {path}: {error}")
        entries[path.relative_to(ROOT).as_posix()] = hashlib.sha256(data).hexdigest()
    if not entries:
        fail_closed("清单为空（边界配置写错了？）")
    return entries


def tree_hash(entries: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for name in sorted(entries):
        digest.update(f"{name}\0{entries[name]}\n".encode())
    return digest.hexdigest()


def tooling_hashes() -> dict[str, str]:
    """检查器自身也要钉住：入口脚本或变异器被改动后，旧证据数字的含义就变了。"""
    hashes: dict[str, str] = {}
    for path in sorted((ROOT / "tools").glob("*")):
        if path.is_file() and path.suffix in {".py", ".sh", ".mjs"}:
            hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    if not hashes:
        fail_closed("tools/ 下没有可钉住的检查器脚本")
    return hashes


def head_commit() -> str:
    head = ROOT / ".git" / "HEAD"
    try:
        ref = head.read_text(encoding="utf-8").strip()
        if ref.startswith("ref: "):
            return (ROOT / ".git" / ref[5:]).read_text(encoding="utf-8").strip()
        return ref
    except OSError:
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", metavar="OUT")
    group.add_argument("--verify", metavar="IN")
    args = parser.parse_args()

    entries = collect()

    if args.write:
        payload = {
            "note": "被验证源码集清单；本轮不提交，故以本清单作为源码状态身份",
            "head_commit_for_context": head_commit(),
            "file_count": len(entries),
            "tree_sha256": tree_hash(entries),
            "files": entries,
            "tooling": tooling_hashes(),
        }
        out = pathlib.Path(args.write)
        if not out.is_absolute():
            out = ROOT / out
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"清单已写入 {out.relative_to(ROOT)}")
        print(f"文件数 {len(entries)}  tree_sha256 {payload['tree_sha256']}")
        return 0

    manifest = pathlib.Path(args.verify)
    if not manifest.is_absolute():
        manifest = ROOT / manifest
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail_closed(f"清单不可读 {manifest}: {error}")
    expected = document.get("files")
    if not isinstance(expected, dict) or not expected:
        fail_closed("清单结构不对（files 应为非空对象）")

    changed = sorted(name for name in set(expected) & set(entries) if expected[name] != entries[name])
    missing = sorted(set(expected) - set(entries))
    added = sorted(set(entries) - set(expected))
    if changed or missing or added:
        print(f"源码状态与清单不一致：改动 {len(changed)}、缺失 {len(missing)}、新增 {len(added)}")
        for name in changed[:20]:
            print(f"  改动 {name}")
        for name in missing[:20]:
            print(f"  缺失 {name}")
        for name in added[:20]:
            print(f"  新增 {name}")
        return 1

    locked = document.get("tooling")
    current = tooling_hashes()
    if not isinstance(locked, dict) or not locked:
        fail_closed("清单缺少 tooling 段，无法钉住检查器")
    drifted = sorted(set(locked) ^ set(current)) or sorted(
        name for name, digest in current.items() if locked.get(name) != digest)
    if drifted:
        print(f"检查器自身与清单不一致（{len(drifted)} 项）：{', '.join(drifted[:10])}")
        return 1

    print(f"源码状态与清单一致：{len(entries)} 个文件  tree_sha256 {tree_hash(entries)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
