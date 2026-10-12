#!/usr/bin/env bash
# R6D 主验：四种组合各起一次真服务，抓应用自己的日志，数 WARN 条数并留原文。
set -u
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
IV=evidence/independent-verifier
OUT=$IV/r6d_startup_warnings.log
: > "$OUT"
W=$IV/r6d_work
rm -rf "$W"; mkdir -p "$W"

# case <name> <mode> <delivery> <starttls> <port>
case_run() {
  local name=$1 mode=$2 delivery=$3 tls=$4 port=$5
  local log=$IV/r6d_srv_$name.log
  mkdir -p "$W/db_$name"
  PUMA_AUTH_OWNERSHIP_SMTP_START_TLS="$tls" \
    bash "$IV/r6b_serve.sh" "$port" "$mode" true true "$log" "jdbc:h2:file:$PWD/$W/db_$name/puma" "$delivery" &
  local pid=$!
  local ok=no
  for i in $(seq 1 60); do curl -sf "http://127.0.0.1:$port/api/v1/health" >/dev/null && { ok=yes; break; }; sleep 0.5; done
  sleep 1
  local cleartext sinkwarn allwarn
  cleartext=$(grep -c "travel in cleartext" "$log" || true)
  sinkwarn=$(grep -c "never leave this process" "$log" || true)
  allwarn=$(grep -c " WARN " "$log" || true)
  {
    echo "################ $name : mode=$mode delivery=$delivery smtp-start-tls=$tls ################"
    echo "健康检查: $ok   日志行数: $(wc -l < "$log")"
    echo "含 'travel in cleartext' 的行数: $cleartext"
    echo "含 'never leave this process' 的行数: $sinkwarn"
    echo "含 ' WARN ' 的行数: $allwarn"
    echo "--- 该日志里所有 WARN 原文 ---"
    grep " WARN " "$log" | sed 's/^/    /' || echo "    （无）"
    echo
  } >> "$OUT"
  kill $pid 2>/dev/null; wait $pid 2>/dev/null
}

case_run smtp_plaintext  code smtp false 18150
case_run smtp_starttls   code smtp true  18151
case_run code_sink       code sink false 18152
case_run default_dev     off  sink false 18153
cat "$OUT"
