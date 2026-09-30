#!/usr/bin/env bash
# R6B SMTP 场景跑批：每个场景起一个假服务器 + 一个 Java 驱动，记录原始结果与协议转录。
# 用法: bash r6b_smtp_run.sh
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
W=evidence/independent-verifier/r6b_work
CP="backend/target/classes:$(find ~/.m2/repository/org/slf4j -name 'slf4j-api-*.jar' | head -1):$W/classes"
TLS=$W/tls
OUT=evidence/independent-verifier/r6b_smtp_results.log
: > "$OUT"

dump() { python3 - "$1" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])
if not p.exists(): print("  <no transcript>"); raise SystemExit
d=json.loads(p.read_text())
print("  tls=%s negotiated=%s connections=%s" % (d.get("tls"), d.get("negotiated"), d.get("connections")))
if d.get("handshake_error"): print("  handshake_error:", d["handshake_error"])
for k,v in d["events"]: print("  %s: %s" % (k, v))
if d.get("data") is not None:
    print("  --- DATA ---")
    for ln in d["data"].split("\n"): print("  |"+ln)
    print("  --- /DATA ---")
PY
}

# run <name> <scenario> <port> <starttls> <timeout> <cert> <key> <jvm-extra...>
run() {
  local name=$1 scen=$2 port=$3 usetls=$4 tmo=$5 cert=$6 key=$7; shift 7
  local tr="$W/tr_$name.json"
  rm -f "$tr"
  python3 evidence/independent-verifier/r6b_smtp_stub.py "$scen" "$port" "$tr" "$cert" "$key" &
  local spid=$!
  sleep 1
  local start end res
  start=$(date +%s.%N)
  res=$(java "$@" -cp "$CP" R6SmtpProbe 127.0.0.1 "$port" "puma@localhost" "" "" "$usetls" "$tmo" "stu1@stu.pku.edu.cn" "123456" 2>&1 | tail -2)
  end=$(date +%s.%N)
  kill $spid 2>/dev/null; wait $spid 2>/dev/null
  {
    echo "################ $name  (scenario=$scen port=$port starttls=$usetls timeout=${tmo}s) ################"
    echo "driver: $res"
    printf "elapsed: %.2fs\n" "$(echo "$end - $start" | bc)"
    echo "transcript:"
    dump "$tr"
    echo
  } >> "$OUT"
  echo "### $name -> $res"
}

run normal            normal            19001 false 10 "" "" 
run no_starttls       no_starttls       19002 true  10 "$TLS/local.chain.pem" "$TLS/local.key"
run rcpt550           rcpt550           19003 false 10 "" ""
run mail550           mail550           19004 false 10 "" ""
run data550           data550           19005 false 10 "" ""
run silent_after_ehlo silent_after_ehlo 19006 false 1  "" ""
run port_closed       normal            19007 false 2  "" ""
run tls_correct_name  tls               19008 true  10 "$TLS/local.chain.pem"     "$TLS/local.key" \
    "-Djavax.net.ssl.trustStore=$PWD/$TLS/trust.jks" -Djavax.net.ssl.trustStorePassword=changeit
run tls_wrong_name    tls_wrongname     19009 true  10 "$TLS/wrong.chain.pem"     "$TLS/wrong.key" \
    "-Djavax.net.ssl.trustStore=$PWD/$TLS/trust.jks" -Djavax.net.ssl.trustStorePassword=changeit
run tls_untrusted_ca  tls_untrusted     19010 true  10 "$TLS/untrusted.chain.pem" "$TLS/untrusted.key" \
    "-Djavax.net.ssl.trustStore=$PWD/$TLS/trust.jks" -Djavax.net.ssl.trustStorePassword=changeit
echo "ALL DONE"
