#!/usr/bin/env bash
# R6C ② 主验：默认配置（mode=code + delivery=sink）下，日志里到底还有没有明文码；
# 并用"从库里把码暴力还原出来再兑换"证明功能没被打哑（不靠读日志拿码）。
set -u
cd /home/lanshi/Projects/Applications/Web/PUMA || exit 1
IV=evidence/independent-verifier
W=$IV/r6c_work
H2=$(find ~/.m2/repository/com/h2database -name 'h2-*.jar' | head -1)
PY=pipeline/.venv/bin/python
OUT=$IV/r6c_sink_log_results.log
: > "$OUT"

note() { echo "$@" | tee -a "$OUT"; }
start_server() { # port mode logfile dbdir sinklogcode
  mkdir -p "$4"
  if [ "$5" = "UNSET" ]; then
    bash "$IV/r6b_serve.sh" "$1" "$2" true true "$3" "jdbc:h2:file:$PWD/$4/puma" sink &
  else
    PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE="$5" \
      bash "$IV/r6b_serve.sh" "$1" "$2" true true "$3" "jdbc:h2:file:$PWD/$4/puma" sink &
  fi
  SRVPID=$!
}
wait_health() {
  for i in $(seq 1 60); do
    curl -sf "http://127.0.0.1:$1/api/v1/health" >/dev/null && return 0
    sleep 0.5
  done
  return 1
}

# ---------------------------------------------------------------- A：默认（不开日志开关）
note "################ A：mode=code + delivery=sink，SINK_LOG_CODE 未设置（=默认 false）################"
LOG=$IV/r6c_srv_default.log
DBDIR=$W/db_default
rm -rf "$DBDIR"
start_server 18130 code "$LOG" "$DBDIR" UNSET
wait_health 18130 || { note "服务没起来"; kill $SRVPID; exit 1; }
CH=$(curl -s -X POST "http://127.0.0.1:18130/api/v1/auth/challenge" -H 'Content-Type: application/json' \
     -d '{"email":"stu1@stu.pku.edu.cn"}')
note "challenge 响应: $CH"
note "日志行数: $(wc -l < "$LOG")  ；其中含 'mailbox-ownership' 的行数: $(grep -c 'mailbox-ownership' "$LOG")"
note "日志里 6 位数字形状的出现次数（先看有没有可疑数字）: $(grep -oE '\b[0-9]{6}\b' "$LOG" | wc -l)"
note "日志里 'mailbox-ownership code' 的出现次数: $(grep -c 'mailbox-ownership code' "$LOG")"
kill $SRVPID; wait $SRVPID 2>/dev/null

note "--- 停服后直接读 H2 文件库，暴力还原这枚码（10^6 次 sha256） ---"
ROWS=$(java -cp "$H2" org.h2.tools.Shell -url "jdbc:h2:file:$PWD/$DBDIR/puma" -user sa -password "" \
   -sql "select email,salt,code_hash from auth_challenges" 2>&1 | grep '@')
note "$ROWS"
CODE=$($PY - "$ROWS" <<'PY'
import sys,hashlib,itertools
rows=[l for l in sys.argv[1].splitlines() if '@' in l]
# H2 Shell 输出形如: stu1@stu.pku.edu.cn | <salt> | <hash>
line=rows[0]
email,salt,h=line.split('|')[0].strip(),line.split('|')[1].strip(),line.split('|')[2].strip()
salt=salt.strip("'"); h=h.strip("'")
for n in range(1000000):
    c=f"{n:06d}"
    if hashlib.sha256((salt+":"+c).encode()).hexdigest()==h:
        print(c); break
PY
)
note "从库里还原出的码: [$CODE]"
if [ -n "$CODE" ]; then
  note "这个码在 A 的日志里出现次数: $(grep -c "$CODE" "$LOG")"
fi
note "日志里出现过的非协议行样例（证明日志确实在写）:"
grep -vE '^\s*$' "$LOG" | grep -E 'INFO|WARN|Started|Tomcat' | head -5 | sed 's/^/    /' | tee -a "$OUT"

# 重启同一 DB，用刚还原出来的码兑换令牌 → 证明功能没哑
start_server 18131 code "$IV/r6c_srv_default2.log" "$DBDIR" UNSET
wait_health 18131 || { note "重启失败"; kill $SRVPID; exit 1; }
TOK=$(curl -s -X POST "http://127.0.0.1:18131/api/v1/auth/token" -H 'Content-Type: application/json' \
      -d "{\"email\":\"stu1@stu.pku.edu.cn\",\"code\":\"$CODE\"}")
note "用还原出的码换令牌: $(echo "$TOK" | head -c 120)..."
case "$TOK" in *'"token"'*) note "=> 200 且拿到令牌 ✅ 功能没被打哑";; *) note "=> 兑换失败 ❌";; esac
kill $SRVPID; wait $SRVPID 2>/dev/null

# ---------------------------------------------------------------- B：打开开关（阳性对照）
note
note "################ B：SINK_LOG_CODE=true（阳性对照，日志里必须出现明文码）################"
LOG=$IV/r6c_srv_logcode.log
DBDIR=$W/db_logcode
rm -rf "$DBDIR"
start_server 18132 code "$LOG" "$DBDIR" true
wait_health 18132 || { note "服务没起来"; kill $SRVPID; exit 1; }
curl -s -X POST "http://127.0.0.1:18132/api/v1/auth/challenge" -H 'Content-Type: application/json' \
  -d '{"email":"stu2@stu.pku.edu.cn"}' >/dev/null
note "'mailbox-ownership code' 出现次数: $(grep -c 'mailbox-ownership code' "$LOG")"
CODE2=$(grep -oE 'mailbox-ownership code for [^ ]+ \(delivery=sink[^)]*\): [0-9]{6}' "$LOG" | grep -oE '[0-9]{6}$' | head -1)
note "从日志里读到的码: [$CODE2]"
TOK2=$(curl -s -X POST "http://127.0.0.1:18132/api/v1/auth/token" -H 'Content-Type: application/json' \
       -d "{\"email\":\"stu2@stu.pku.edu.cn\",\"code\":\"$CODE2\"}")
case "$TOK2" in *'"token"'*) note "=> 用日志里的码成功换到令牌 ✅（阳性对照成立，断言不是空转）";; *) note "=> 失败: $TOK2";; esac
kill $SRVPID; wait $SRVPID 2>/dev/null
echo DONE
