#!/usr/bin/env bash
# R6E 主验：6 种组合各起一次真服务（一律直连 java，显式传值，避免 R6D 踩过的启动器 `:-sink` 假象）。
# 另外加一组探针：mode 写错会怎样（R6E 我自己关心的镜像问题）。
set -u
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
IV=evidence/independent-verifier
OUT=$IV/r6e_warn_run.log
W=$IV/r6e_work
: > "$OUT"; rm -rf "$W"; mkdir -p "$W"

echo "=== 先证明'空串'真的是空串（R6D 的教训） ===" | tee -a "$OUT"
env PUMA_AUTH_OWNERSHIP_DELIVERY= bash -c 'echo "  env 里 PUMA_AUTH_OWNERSHIP_DELIVERY 的长度 = ${#PUMA_AUTH_OWNERSHIP_DELIVERY}，值 = [${PUMA_AUTH_OWNERSHIP_DELIVERY}]"' | tee -a "$OUT"
echo | tee -a "$OUT"

launch() { # name port mode delivery tls
  local name=$1 port=$2 mode=$3 delivery=$4 tls=$5
  mkdir -p "$W/db_$name"
  env PUMA_BACKEND_PORT="$port" \
      PUMA_AUTH_SECRET="r6e-verifier-secret-0123456789-abcdefghijklmnop" \
      PUMA_AUTH_REQUIRED=true \
      PUMA_AUTH_OWNERSHIP_MODE="$mode" \
      PUMA_AUTH_OWNERSHIP_DELIVERY="$delivery" \
      PUMA_AUTH_OWNERSHIP_SMTP_START_TLS="$tls" \
      PUMA_AUTH_REVOCATION_ENABLED=true \
      PUMA_DB_URL="jdbc:h2:file:$PWD/$W/db_$name/puma" \
      PUMA_PIPELINE_URL="http://127.0.0.1:9" \
      java -jar backend/target/puma-backend-0.1.0.jar > "$IV/r6e_srv_$name.log" 2>&1 &
  SRVPID=$!
  local i
  for i in $(seq 1 80); do
    curl -sf "http://127.0.0.1:$port/api/v1/health" >/dev/null && return 0
    sleep 0.5
  done
  return 1
}

case_run() { # name port mode delivery tls
  local name=$1 port=$2 mode=$3 delivery=$4 tls=$5
  local log=$IV/r6e_srv_$name.log
  if launch "$name" "$port" "$mode" "$delivery" "$tls"; then health=200; else health=FAIL; fi
  sleep 1
  {
    echo "################ $name : mode='$mode' delivery='$delivery' smtp-start-tls=$tls ################"
    echo "健康检查: $health   日志行数: $(wc -l < "$log")"
    echo "含 'travel in cleartext' 的行数: $(grep -c 'travel in cleartext' "$log" || true)"
    echo "含 'never leave this process' 的行数: $(grep -c 'never leave this process' "$log" || true)"
    echo "含 ' WARN ' 的行数（整份日志）: $(grep -c ' WARN ' "$log" || true)"
    echo "--- 该日志里所有 WARN 原文 ---"
    grep " WARN " "$log" | sed 's/^/    /' || echo "    （无）"
    echo
  } >> "$OUT"
  kill "$SRVPID" 2>/dev/null; wait "$SRVPID" 2>/dev/null
}

# 交付者要我验的 6 种组合
case_run smtp_plaintext 18170 code smtp false
case_run smtp_starttls  18171 code smtp true
case_run code_sink      18172 code sink false
case_run typo_smt       18173 code smt  false
case_run empty_delivery 18174 code ""   false
case_run default_dev    18175 off  sink false

# 我自己加的镜像探针：mode 写错/留空会怎样？
probe_mode() { # name port mode
  local name=$1 port=$2 mode=$3
  if launch "mode_$name" "$port" "$mode" "sink" "false"; then health=200; else health=FAIL; fi
  local token challenge
  token=$(curl -s -o "$W/tok_$name.json" -w '%{http_code}' -X POST "http://127.0.0.1:$port/api/v1/auth/token" \
          -H 'Content-Type: application/json' -d '{"email":"stu1@stu.pku.edu.cn"}')
  challenge=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$port/api/v1/auth/challenge" \
          -H 'Content-Type: application/json' -d '{"email":"stu1@stu.pku.edu.cn"}')
  sleep 1
  {
    echo "################ mode='$mode' + delivery=sink ################"
    echo "健康: $health   整份启动日志的 WARN 数: $(grep -c ' WARN ' "$IV/r6e_srv_mode_$name.log" || true)"
    echo "POST /auth/token {email}（不带 code）→ HTTP $token"
    echo "   响应: $(head -c 160 "$W/tok_$name.json")"
    echo "POST /auth/challenge {email} → HTTP $challenge"
    echo
  } >> "$OUT"
  kill "$SRVPID" 2>/dev/null; wait "$SRVPID" 2>/dev/null
}

if [ "${SKIP_PROBES:-0}" = "1" ]; then cat "$OUT"; exit 0; fi
echo "=== 镜像探针：mode 写错/留空（我自己加的） ===" >> "$OUT"
probe_mode typo_cod 18176 cod
probe_mode empty_mode 18177 ""
probe_mode off_baseline 18178 off
probe_mode code_baseline 18179 code

cat "$OUT"
