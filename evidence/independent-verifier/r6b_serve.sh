#!/usr/bin/env bash
# R6B 探针用启动器：起真 jar。参数：$1=端口 $2=mode $3=revocation-enabled $4=required $5=日志 $6=db 路径 $7=delivery
set -u
ROOT="/home/lanshi/Projects/Applications/Web/PUMA"
PORT="$1"; MODE="${2:-off}"; REV="${3:-true}"; REQ="${4:-true}"; LOG="$5"
DBURL="${6:-jdbc:h2:mem:r6b$PORT;DB_CLOSE_DELAY=-1}"; DELIVERY="${7:-sink}"
export PUMA_BACKEND_PORT="$PORT"
export PUMA_AUTH_SECRET="r6b-verifier-secret-0123456789-abcdefghijklmnop"
export PUMA_AUTH_REQUIRED="$REQ"
export PUMA_AUTH_OWNERSHIP_MODE="$MODE"
export PUMA_AUTH_OWNERSHIP_DELIVERY="$DELIVERY"
export PUMA_AUTH_REVOCATION_ENABLED="$REV"
export PUMA_DB_URL="$DBURL"
export PUMA_PIPELINE_URL="http://127.0.0.1:9"
export PUMA_AUTH_OWNERSHIP_MAX_ATTEMPTS="3"
export PUMA_AUTH_OWNERSHIP_MAX_CHALLENGES="3"
export PUMA_AUTH_OWNERSHIP_WINDOW_MINUTES="15"
exec java -jar "$ROOT/backend/target/puma-backend-0.1.0.jar" > "$LOG" 2>&1
