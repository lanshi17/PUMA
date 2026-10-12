#!/usr/bin/env bash
# R6F 主验：mode 闭集的真启动矩阵（拒启 vs 放行），一律直连 java + 显式 env。
set -u
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
IV=evidence/independent-verifier
OUT=$IV/r6f_startup.log
W=$IV/r6f_work
: > "$OUT"; rm -rf "$W"; mkdir -p "$W"

BASE=(PUMA_BACKEND_PORT=0 PUMA_AUTH_SECRET=r6f-verifier-secret-0123456789-abcdefghijklmnop
      PUMA_AUTH_REQUIRED=true PUMA_AUTH_OWNERSHIP_DELIVERY=sink PUMA_AUTH_REVOCATION_ENABLED=true
      PUMA_PIPELINE_URL=http://127.0.0.1:9 PUMA_AUTH_OWNERSHIP_SMTP_START_TLS=false)

launch() { # name port mode  ("UNSET" = 不设该环境变量)
  local name=$1 port=$2 mode=$3
  local -a envs=("${BASE[@]/#PUMA_BACKEND_PORT=0/PUMA_BACKEND_PORT=$port}")
  envs+=("PUMA_DB_URL=jdbc:h2:file:$PWD/$W/db_$name/puma")
  mkdir -p "$W/db_$name"
  if [ "$mode" = "UNSET" ]; then
    env "${envs[@]}" java -jar backend/target/puma-backend-0.1.0.jar > "$IV/r6f_srv_$name.log" 2>&1 &
  else
    env "${envs[@]}" "PUMA_AUTH_OWNERSHIP_MODE=$mode" java -jar backend/target/puma-backend-0.1.0.jar > "$IV/r6f_srv_$name.log" 2>&1 &
  fi
  SRVPID=$!
}

# 拒启场景：期望进程自己退出且退出码非 0，且端口从未健康
refuse_case() {
  local name=$1 port=$2 mode=$3
  launch "$name" "$port" "$mode"
  local healthy=no i
  for i in $(seq 1 80); do
    curl -sf "http://127.0.0.1:$port/api/v1/health" >/dev/null && { healthy=yes; break; }
    kill -0 "$SRVPID" 2>/dev/null || break
    sleep 0.5
  done
  local rc
  if wait "$SRVPID"; then rc=0; else rc=$?; fi
  {
    echo "################ 拒启场景 mode='$mode' ################"
    echo "端口曾经健康过吗: $healthy（应为 no）    进程退出码: $rc（应非 0）"
    echo "--- 日志里与拒启有关的原文 ---"
    grep -nE "must be 'off' or 'code'|IllegalStateException|APPLICATION FAILED TO START|Error creating bean.*OwnershipProperties|Description:|Action:" "$IV/r6f_srv_$name.log" | head -12 | sed 's/^/    /'
    echo "--- 最后 4 行 ---"
    tail -4 "$IV/r6f_srv_$name.log" | sed 's/^/    /'
    echo
  } >> "$OUT"
}

# 放行场景：期望健康 200 + 行为符合文档
ok_case() {
  local name=$1 port=$2 mode=$3
  launch "$name" "$port" "$mode"
  local healthy=no i
  for i in $(seq 1 80); do
    curl -sf "http://127.0.0.1:$port/api/v1/health" >/dev/null && { healthy=yes; break; }
    kill -0 "$SRVPID" 2>/dev/null || break
    sleep 0.5
  done
  local token challenge
  token=$(curl -s -o "$W/tok_$name.json" -w '%{http_code}' -X POST "http://127.0.0.1:$port/api/v1/auth/token" \
          -H 'Content-Type: application/json' -d '{"email":"someone.else@stu.pku.edu.cn"}')
  challenge=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$port/api/v1/auth/challenge" \
          -H 'Content-Type: application/json' -d '{"email":"someone.else@stu.pku.edu.cn"}')
  sleep 1
  {
    echo "################ 放行场景 mode='$mode' ################"
    echo "健康检查: $healthy（应为 yes）    整份启动日志的 WARN 数: $(grep -c ' WARN ' "$IV/r6f_srv_$name.log" || true)"
    echo "POST /auth/token {email='someone.else@…'}（不带 code）→ HTTP $token"
    echo "POST /auth/challenge {email='someone.else@…'} → HTTP $challenge"
    echo "   响应片段: $(head -c 120 "$W/tok_$name.json")"
    echo
  } >> "$OUT"
  kill "$SRVPID" 2>/dev/null; wait "$SRVPID" 2>/dev/null
}

refuse_case cod        18190 cod
refuse_case empty_mode 18191 ""
refuse_case typo_code  18192 Codes
ok_case     off        18193 off
ok_case     code       18194 code
ok_case     unset      18195 UNSET
# 我加的规范化一致性检查（旧写法用的就是大写/带空格）
ok_case     upper_code 18196 CODE
ok_case     spaced_off 18197 " off "
cat "$OUT"
