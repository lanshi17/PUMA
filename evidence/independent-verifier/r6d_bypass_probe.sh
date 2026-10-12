#!/usr/bin/env bash
# R6D 对抗检查：告警判据是"配置字符串"，而真实投递 bean 是"非 smtp 一律 sink" —— 两者会不会错开？
set -u
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
IV=evidence/independent-verifier
OUT=$IV/r6d_bypass_probe.log
: > "$OUT"
W=$IV/r6d_work2
rm -rf "$W"; mkdir -p "$W"

probe() { # name mode delivery starttls port
  local name=$1 mode=$2 delivery=$3 tls=$4 port=$5
  local log=$IV/r6d_srv_$name.log
  mkdir -p "$W/db_$name"
  PUMA_AUTH_OWNERSHIP_SMTP_START_TLS="$tls" \
    bash "$IV/r6b_serve.sh" "$port" "$mode" true true "$log" "jdbc:h2:file:$PWD/$W/db_$name/puma" "$delivery" &
  local pid=$!
  for i in $(seq 1 60); do curl -sf "http://127.0.0.1:$port/api/v1/health" >/dev/null && break; sleep 0.5; done
  local resp code
  resp=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$port/api/v1/auth/challenge" \
         -H 'Content-Type: application/json' -d '{"email":"stu1@stu.pku.edu.cn"}')
  sleep 1
  {
    echo "################ $name : delivery='$delivery' mode=$mode starttls=$tls ################"
    echo "challenge HTTP = $resp   （202=sink 接手；503=smtp 真去投递但连不上）"
    echo "cleartext 告警: $(grep -c 'travel in cleartext' "$log" || true)   sink 告警: $(grep -c 'never leave this process' "$log" || true)   全部 WARN: $(grep -c ' WARN ' "$log" || true)"
    grep " WARN " "$log" | sed 's/^/    /' || true
    echo
  } >> "$OUT"
  kill $pid 2>/dev/null; wait $pid 2>/dev/null
}

probe upper_smtp   code SMTP false 18160
probe upper_mode   CODE sink false 18161
probe spaced       "  code  " " sink " false 18162
probe typo_smt     code smt  false 18163
cat "$OUT"
