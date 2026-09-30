#!/usr/bin/env bash
# R6C：用 R6B 那套**自建 CA + 假 SMTP 服务器 + Java 驱动**原样复跑三个阶段，
# 看修复后"受信 CA 但名字不对"是否还会握手成功。夹具与驱动都不重新生成（同一套字节）。
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
W=evidence/independent-verifier/r6b_work
TLS=$W/tls
CP="backend/target/classes:$(find ~/.m2/repository/org/slf4j -name 'slf4j-api-*.jar' | head -1):$W/classes"
OUT=evidence/independent-verifier/r6c_smtp_tls_results.log
: > "$OUT"

dump() { python3 - "$1" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])
if not p.exists(): print("  <no transcript>"); raise SystemExit
d=json.loads(p.read_text())
print("  tls=%s negotiated=%s connections=%s" % (d.get("tls"), d.get("negotiated"), d.get("connections")))
if d.get("handshake_error"): print("  handshake_error:", d["handshake_error"])
for k,v in d["events"]: print("  %s: %s" % (k, v))
PY
}

run() {
  local name=$1 scen=$2 port=$3 usetls=$4 tmo=$5 cert=$6 key=$7; shift 7
  local tr="$W/tr_r6c_$name.json"
  rm -f "$tr"
  python3 evidence/independent-verifier/r6b_smtp_stub.py "$scen" "$port" "$tr" "$cert" "$key" &
  local spid=$!
  sleep 1
  local res
  res=$(java "$@" -cp "$CP" R6SmtpProbe 127.0.0.1 "$port" "puma@localhost" "puma" "s3cret" "$usetls" "$tmo" "stu1@stu.pku.edu.cn" "246810" 2>&1 | tail -3)
  kill $spid 2>/dev/null; wait $spid 2>/dev/null
  {
    echo "################ $name  (scenario=$scen port=$port starttls=$usetls timeout=${tmo}s) ################"
    echo "driver: $res"
    dump "$tr"
    echo
  } >> "$OUT"
}

run tls_correct_name  tls            19108 true 10 "$TLS/local.chain.pem"     "$TLS/local.key" \
    "-Djavax.net.ssl.trustStore=$PWD/$TLS/trust.jks" -Djavax.net.ssl.trustStorePassword=changeit
run tls_wrong_name    tls_wrongname  19109 true 10 "$TLS/wrong.chain.pem"     "$TLS/wrong.key" \
    "-Djavax.net.ssl.trustStore=$PWD/$TLS/trust.jks" -Djavax.net.ssl.trustStorePassword=changeit
run tls_untrusted_ca  tls_untrusted  19110 true 10 "$TLS/untrusted.chain.pem" "$TLS/untrusted.key" \
    "-Djavax.net.ssl.trustStore=$PWD/$TLS/trust.jks" -Djavax.net.ssl.trustStorePassword=changeit
echo "ALL DONE"
