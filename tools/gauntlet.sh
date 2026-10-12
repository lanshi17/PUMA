#!/usr/bin/env bash
# 单一入口：重跑本任务的所有层。
#
# 离线层（不发网络请求、不需要平台）——默认全跑：
#   bash tools/gauntlet.sh
# 平台层（要 appId，会调用平台真模型，慢）——显式给出 appId：
#   bash tools/gauntlet.sh <appId>
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="$ROOT/pipeline/.venv/bin/python"
APP="${1:-}"
rc=0
step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
run()  { "$@" || { echo "  ❌ 上一步失败（退出码 $?）"; rc=1; }; }

step "1/8 本地单测（含判定器 30 项）"
run "$PY" -m pytest pipeline/tests -q --no-header -p no:cacheprovider

step "2/8 部署侧 JS 测试（跑平台真实输入夹具）"
if command -v node >/dev/null 2>&1; then run node tools/test_parse_js.mjs
else echo "  ⚠️ node 不可用 —— 该层 UNAVAILABLE（不降级为通过）"; rc=1; fi

step "3/8 手工变异（Python 判定器 + JS 解包）"
run python3 tools/manual_mutants.py
run python3 tools/mutate_parse_js.py

step "4/8 本地对照实验（gpt-6：baseline vs current，矛盾率）"
if [ -f "$ROOT/../.env" ] || [ -f "$ROOT/.env" ]; then
  run python3 tools/evidence_fit_probe.py --variant both --n 8 --out evidence/gauntlet-contrast.json
else
  echo "  ⚠️ 本地 provider 未配置 —— 该层 UNAVAILABLE"; rc=1
fi

step "5/8 引用完整性对照（gpt-6：侧脑室题）"
run python3 tools/citation_probe.py --fixture spec/fixtures/ventricle_excerpts.json --n 4

if [ -z "$APP" ]; then
  step "6-8 平台层"
  echo "  ⏭ 未提供 appId —— 平台层 SKIPPED（不属于"通过"）"
  echo "     重跑：bash tools/gauntlet.sh <appId>"
else
  step "6/8 平台矛盾率（头围，8 次）"
  run python3 "$ROOT/../scripts/probe_platform_evidence_fit.py" --app "$APP" --n 8 \
      --question "胎儿头围的正常范围是多少？" --out "$ROOT/evidence/gauntlet-platform-contradiction.json"
  step "7/8 平台引用完整性（侧脑室，6 次）"
  run python3 "$ROOT/../scripts/probe_platform_evidence_fit.py" --app "$APP" --n 6 \
      --question "胎儿一侧脑室有点宽正常吗" --out "$ROOT/evidence/gauntlet-platform-citation.json"
  step "8/8 平台语言跟随（测量题，6 次）"
  run python3 "$ROOT/../scripts/probe_language.py" --app "$APP" --n 6 \
      --out "$ROOT/evidence/gauntlet-platform-language.json"
fi

printf '\n\033[1m总判定：%s\033[0m\n' "$([ $rc -eq 0 ] && echo '✅ 全层通过' || echo '❌ 有层未通过 / 未运行')"
exit $rc
