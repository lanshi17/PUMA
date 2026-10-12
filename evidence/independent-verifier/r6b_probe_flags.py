#!/usr/bin/env python3
"""R6B 配置面探针：revocation-enabled=false 与 PUMA_AUTH_REQUIRED=false 下的 /auth/revoke。

用法: r6b_probe_flags.py <base_url> <case: revoff|optional> <server_log>
"""
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
CASE = sys.argv[2]
FAIL = []


def req(method, path, token=None, body=None, raw_headers=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if raw_headers:
        headers.update(raw_headers)
    r = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def show(label, st, body):
    print(f"[{label}] -> HTTP {st} :: {body[:300]}", flush=True)
    return st, body


def check(label, cond, detail=""):
    if not cond:
        FAIL.append(label)
    print(f"    {'PASS' if cond else '**FAIL**'} {label} {detail}", flush=True)


print("=" * 78)
print(f"R6B flags probe  base={BASE}  case={CASE}")
print("=" * 78)

E = "stu9@stu.pku.edu.cn"
st, b = show("token (mode=off 单步)", *req("POST", "/api/v1/auth/token", body={"email": E}))
check("拿令牌 200", st == 200, f"(got {st})")
TOK = json.loads(b)["token"] if st == 200 else None

if CASE == "revoff":
    st, b = show("带令牌 revoke（吊销已关闭）", *req("POST", "/api/v1/auth/revoke", token=TOK, body={"scope": "token"}))
    check("**revocation-enabled=false 时 /auth/revoke 必须 503（不假装成功）**", st == 503, f"(got {st})")
    st, b = show("吊销关闭后令牌仍可用", *req("GET", "/api/v1/auth/me", token=TOK))
    check("令牌未被假吊销（仍 200）", st == 200, f"(got {st})")
    st, b = show("吊销关闭时 mailbox scope", *req("POST", "/api/v1/auth/revoke", token=TOK, body={"scope": "mailbox"}))
    check("mailbox scope 同样 503", st == 503, f"(got {st})")

if CASE == "optional":
    st, b = show("匿名 revoke（PUMA_AUTH_REQUIRED=false）", *req("POST", "/api/v1/auth/revoke", body={"scope": "token"}))
    check("**关鉴权时匿名 /auth/revoke 仍必须 401**", st == 401, f"(got {st})")
    st, b = show("匿名 questions（关鉴权应放行）", *req("GET", "/api/v1/questions"))
    check("关鉴权时匿名 /questions 200（旧行为）", st == 200, f"(got {st})")
    st, b = show("带令牌 revoke", *req("POST", "/api/v1/auth/revoke", token=TOK, body={"scope": "token"}))
    check("带令牌 revoke 200", st == 200, f"(got {st})")
    st, b = show("revoke 后令牌", *req("GET", "/api/v1/auth/me", token=TOK))
    check("revoke 后 401", st == 401, f"(got {st})")

print("=" * 78)
print(f"FAIL={len(FAIL)} {FAIL}")
sys.exit(1 if FAIL else 0)
