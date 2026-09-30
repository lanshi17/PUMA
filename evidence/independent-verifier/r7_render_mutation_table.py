#!/usr/bin/env python3
"""R7 验证者：按 EVIDENCE §14.9.1 的描述，从 mutation-report.json 独立重渲染表格。只读。"""
import hashlib, json, pathlib, sys
report = pathlib.Path("evidence/mutation-report.json")
data = json.loads(report.read_text(encoding="utf-8"))
out = []
out.append("<!-- 机器生成，请勿手改（渲染脚本与命令见 EVIDENCE 第 14.9.1 节）-->")
out.append("")
out.append(f"`evidence/mutation-report.json` sha256 = `{hashlib.sha256(report.read_bytes()).hexdigest()}`")
out.append("")
out.append(f"总数 **{data['total']}**，杀死 **{data['killed']}**，存活 **{data['survived']}**，编译失败 **{data['invalid']}**")
out.append("")
out.append("| 变异体 | 套件 | 场景 | 文件 | 判决 | 最先失败的用例（最多 2 个） |")
out.append("|---|---|---|---|---|---|")
for m in data["mutants"]:
    tests = "、".join(f"`{t}`" for t in (m.get("failing_tests") or [])[:2])
    out.append(f"| {m['id']} | {m['suite']} | {m['scenario']} | `{m['file']}` | {m['verdict']} | {tests} |")
sys.stdout.write("\n".join(out) + "\n")
