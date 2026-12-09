#!/usr/bin/env bash
# PUMA「仅后端交付」的 gauntlet 单一入口。SPEC: spec/SPEC-backend-only-api-sdk.md
#
# 设计约束（old-coder gauntlet.md 的 checker note）：
#   * **fail-closed**：每层的退出码显式处理（不用 `set -e`，也不把 `&&` 串起来当控制流）；
#     任何一层非零都让整轮失败，绝不 `|| true`。
#   * **层清单绑定执行**：每层只有**真的跑过**才被记入 STATUS；收尾审计清单里缺少任何一层
#     就退出非零——不拿标题当"跑过"的证据。
#   * **跳过即不算完整运行**：`GAUNTLET_SKIP=...` 只用于开发期，跑出来会标成 skipped 并
#     以退出码 3 结束，EVIDENCE 不得引用这种运行的数字。
#
# 用法：
#   tools/gauntlet-api-sdk.sh                     # 完整一轮（EVIDENCE 只认这个）
#   GAUNTLET_SKIP="mutation smoke" tools/gauntlet-api-sdk.sh   # 开发期快跑（非完整）
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2

PY="pipeline/.venv/bin/python"
LOG_DIR="evidence/gauntlet-logs"
SUMMARY="evidence/gauntlet-summary.json"
EXPECTED=(source-state lint secrets backend sdk python coverage mutation ownership-e2e smtp-stub smoke suite-health source-state-after)
SKIP="${GAUNTLET_SKIP:-}"
mkdir -p "$LOG_DIR"

declare -A STATUS DURATION COMMAND
ORDER=()
FAILED=0
SKIPPED=0
MISSING=0

should_skip() {
    for entry in $SKIP; do
        [ "$entry" = "$1" ] && return 0
    done
    return 1
}

layer() {
    local name="$1"
    shift
    ORDER+=("$name")
    COMMAND["$name"]="$*"
    if should_skip "$name"; then
        STATUS["$name"]="skipped"
        SKIPPED=1
        echo "[$name] SKIPPED（显式跳过，本轮不是完整运行）"
        return 0
    fi
    local log="$LOG_DIR/$name.log" start end code
    start=$(date +%s)
    "$@" >"$log" 2>&1
    code=$?
    end=$(date +%s)
    DURATION["$name"]=$((end - start))
    if [ "$code" -eq 0 ]; then
        STATUS["$name"]="pass"
        echo "[$name] pass  ${DURATION[$name]}s  log=$log"
    else
        STATUS["$name"]="FAIL(rc=$code)"
        FAILED=1
        echo "[$name] FAIL rc=$code  ${DURATION[$name]}s  log=$log"
        tail -n 5 "$log"
    fi
    return 0
}

# ---------------------------------------------------------------- 层实现

layer_source_state() {
    python3 tools/source_state.py --verify evidence/source-state.json
}

layer_source_state_after() {
    python3 tools/source_state.py --verify evidence/source-state.json
}

layer_lint() {
    # 负控先行：检查器必须真的对一个"故意写坏"的样本报 F401。若它放过、或失败原因不是 F401
    # （例如文件根本没写出来），这一层就是摆设 → rc=2。
    local control="$LOG_DIR/lint-control.py" output code
    mkdir -p "$LOG_DIR"
    printf 'import os\n\n\ndef f():\n    return 1\n' >"$control"
    if ! grep -q '^import os$' "$control"; then
        echo "lint 负控失败：坏样本没写出来（$control）"
        return 2
    fi
    output=$("$PY" -m ruff check "$control" 2>&1)
    code=$?
    rm -f "$control"
    if [ "$code" -eq 0 ]; then
        echo "lint 负控失败：ruff 放过了未使用导入（F401），检查器不可信"
        return 2
    fi
    case "$output" in
        *F401*) echo "lint 负控通过：故意坏样本被报 F401（检查器确实在看代码）" ;;
        *) echo "lint 负控失败：报错原因不是 F401，可能只是文件读不到"; echo "$output"; return 2 ;;
    esac
    # 只 lint 本交付物创建/改动的文件。其余文件里的告警是基线（见 EVIDENCE 的"边界外基线"）。
    "$PY" -m ruff check \
        pipeline/puma/app.py pipeline/tests/test_records_paging.py \
        tools/source_state.py tools/mutants_api_sdk.py tools/coverage_changed_lines.py \
        tools/secret_scan.py
}

layer_secrets() {
    # 独立验证者第 7 条：交付边界内不许出现凭据。先跑负控（检查器必须能抓到伪造样本），
    # 再扫边界；边界外只做遮罩上报（`tools/capture_parse_inputs.py` 属于另一条工作线，
    # 本轮按纪律不修改它，只上报——见 EVIDENCE 第 14.6 节）。
    python3 tools/secret_scan.py --self-test || return 2
    python3 tools/secret_scan.py --scan \
        backend/src sdk/java pipeline/puma pipeline/tests scripts docs spec Makefile \
        backend/pom.xml sdk/java/pom.xml README.md README.zh-CN.md \
        tools/source_state.py tools/coverage_changed_lines.py tools/mutants_api_sdk.py \
        tools/gauntlet-api-sdk.sh tools/secret_scan.py || return 1
    echo "---- 边界外（仅提示，不参与判定）----"
    # 整树报告：`.env` 这类无后缀文件也必须看在眼里（N2 盲区已修，负控里钉住了）
    python3 tools/secret_scan.py --report . || return 2
}

# 陈旧 class 会让结果**假红也假绿**（独立验证者 N5 实测同一份源码 51/1、51/3 与 51/0）。
# 离线环境里 `mvn clean` 不可用（clean 插件未缓存），所以直接删 target 强制全量重编译。
layer_backend() {
    rm -rf backend/target
    mvn -o -B -f backend/pom.xml test
}

layer_sdk() {
    rm -rf sdk/java/target
    mvn -o -B -f sdk/java/pom.xml test
}

layer_python() {
    "$PY" -m pytest pipeline/tests -q --no-header -p no:cacheprovider
}

layer_coverage() {
    # 先跑负控：检查器必须对"已知不会执行的行"报失败；再跑真实目标行。
    "$PY" tools/coverage_changed_lines.py --self-test || return 1
    "$PY" tools/coverage_changed_lines.py
}

layer_mutation() {
    python3 tools/mutants_api_sdk.py
}

layer_ownership_e2e() {
    # SPEC C/D 的真容器端到端层：吊销（token/mailbox、跨邮箱、幂等、有界）与邮箱归属
    # （发码→兑换→单次使用→尝试上限→限流→投递失败→关掉模式后旧流程等价）。先清 target，
    # 否则增量编译的旧 class 会让这一层假绿（N5 实测过的坑）。
    rm -rf backend/target
    mvn -o -B -f backend/pom.xml test \
        -Dtest='TokenRevocationTest,MailboxOwnershipTest,MailboxOwnershipDisabledTest,MailboxOwnershipDeliveryFailureTest' \
        -DfailIfNoSpecifiedTests=false
}

layer_smtp_stub() {
    # 手写 SMTP 客户端对假服务器的协议层：命令序列、DATA 内容、AUTH LOGIN 的 base64、
    # 5xx 视为失败、请求了 STARTTLS 而服务器不支持时绝不降级、CRLF 注入、超时与端口关闭。
    rm -rf backend/target
    mvn -o -B -f backend/pom.xml test -Dtest='SmtpMailSenderTest' -DfailIfNoSpecifiedTests=false
}

layer_smoke() {
    # 真实执行层：先打出两个 jar（不 install，~/.m2 只读），再跑端到端冒烟。
    # 打包前清 target，避免把变异层留下的旧 class 打进 jar（那样冒烟测的就不是当前源码）。
    rm -rf backend/target sdk/java/target
    mvn -o -B -q -DskipTests -f sdk/java/pom.xml package || return 1
    mvn -o -B -q -DskipTests -f backend/pom.xml package || return 1
    "$PY" scripts/smoke_api.py
}

layer_suite_health() {
    # SUBSTITUTED：没有 pytest-randomly，用重复运行 + 反转文件顺序 + 反转类顺序代替随机顺序。
    "$PY" -m pytest pipeline/tests -q --no-header -p no:cacheprovider || return 1
    "$PY" -m pytest pipeline/tests -q --no-header -p no:cacheprovider || return 1
    # shellcheck disable=SC2046
    "$PY" -m pytest $(ls pipeline/tests/test_*.py | sort -r) -q --no-header -p no:cacheprovider || return 1
    mvn -o -B -f backend/pom.xml test -Dsurefire.runOrder=reversealphabetical -DfailIfNoTests=false || return 1
    mvn -o -B -f sdk/java/pom.xml test -Dsurefire.runOrder=reversealphabetical -DfailIfNoTests=false || return 1
}

# ---------------------------------------------------------------- 执行

STARTED=$(date +%s)
layer source-state layer_source_state
layer lint layer_lint
layer secrets layer_secrets
layer backend layer_backend
layer sdk layer_sdk
layer python layer_python
layer coverage layer_coverage
layer mutation layer_mutation
layer ownership-e2e layer_ownership_e2e
layer smtp-stub layer_smtp_stub
layer smoke layer_smoke
layer suite-health layer_suite_health
layer source-state-after layer_source_state_after
FINISHED=$(date +%s)

for name in "${EXPECTED[@]}"; do
    if [ -z "${STATUS[$name]:-}" ]; then
        echo "❌ 清单审计：期望的层从未执行 —— $name"
        MISSING=1
    fi
done

{
    printf '{\n  "started_epoch": %s,\n  "finished_epoch": %s,\n  "duration_seconds": %s,\n  "skipped_requested": %s,\n  "layers": [\n' \
        "$STARTED" "$FINISHED" "$((FINISHED - STARTED))" "$SKIPPED"
    first=1
    for name in "${EXPECTED[@]}"; do
        [ $first -eq 1 ] || printf ',\n'
        first=0
        printf '    {"layer": "%s", "status": "%s", "seconds": %s, "command": %s, "log": "%s/%s.log"}' \
            "$name" "${STATUS[$name]:-MISSING}" "${DURATION[$name]:-0}" \
            "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "${COMMAND[$name]:-}")" \
            "$LOG_DIR" "$name"
    done
    printf '\n  ]\n}\n'
} >"$SUMMARY"

echo
echo "================ gauntlet 汇总（$((FINISHED - STARTED))s）================"
for name in "${EXPECTED[@]}"; do
    printf '  %-20s %s\n' "$name" "${STATUS[$name]:-MISSING}"
done
echo "  汇总：$SUMMARY"

if [ "$MISSING" -ne 0 ]; then
    echo "结果：INCOMPLETE —— 有层从未执行"
    exit 2
fi
if [ "$SKIPPED" -ne 0 ]; then
    echo "结果：PARTIAL —— 有层被显式跳过，本轮不是完整运行，EVIDENCE 不得引用"
    exit 3
fi
if [ "$FAILED" -ne 0 ]; then
    echo "结果：FAILED —— gauntlet 未通过"
    exit 1
fi
echo "结果：ALL LAYERS PASSED"
exit 0
