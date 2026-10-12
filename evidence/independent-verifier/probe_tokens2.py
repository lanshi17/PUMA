#!/usr/bin/env python3
"""Round 2: re-verify TokenService hardening (D3) with tokens I sign myself.

Also checks the *normal* path is not broken: a token freshly issued by the service must still verify.
"""
import base64
import hashlib
import hmac
import http.client
import json
import time
import uuid

HOST, PORT = "127.0.0.1", 18080
SECRET = b"independent-verifier-secret-0123456789abcdef"
rows = []


def req(method, path, auth=None, body=None, ct=None):
    c = http.client.HTTPConnection(HOST, PORT, timeout=20)
    h = {"Accept": "application/json"}
    if ct:
        h["Content-Type"] = ct
    if auth:
        h["Authorization"] = auth
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    raw = r.read().decode("utf-8", "replace")
    c.close()
    return r.status, raw


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


HEADER = b64(b'{"alg":"HS256","typ":"JWT"}')


def mint(claims):
    payload = b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = b64(hmac.new(SECRET, f"{HEADER}.{payload}".encode(), hashlib.sha256).digest())
    return f"{HEADER}.{payload}.{sig}"


def show(label, token, expect):
    status, body = req("GET", "/api/v1/auth/me", auth="Bearer " + token)
    parsed = json.loads(body) if body.startswith("{") else {}
    ok = (status == expect)
    print(f"  {'ok  ' if ok else 'FAIL'} [{status}] expect {expect}  {label:<52} code={parsed.get('code')}")
    if status == 200:
        print(f"        body: {body[:140]}")
    rows.append({"label": label, "status": status, "expect": expect, "ok": ok, "body": body[:200]})
    return ok


def main():
    now = int(time.time())
    # normal login path first
    status, body = req("POST", "/api/v1/auth/token",
                       body=json.dumps({"email": "round2-student@stu.pku.edu.cn"}).encode(),
                       ct="application/json")
    issued = json.loads(body)["token"]
    print("== the normal path must still work ==")
    show("token issued by POST /auth/token (login path)", issued, 200)
    payload = json.loads(base64.urlsafe_b64decode(issued.split(".")[1] + "=="))
    pol = payload["pol"]
    print(f"     issued claims: iss={payload['iss']} sub={payload['sub']} "
          f"exp-iat={payload['exp'] - payload['iat']}s pol={pol} "
          f"exp_type={type(payload['exp']).__name__}")

    base = {"iss": "puma", "sub": "round2-student@stu.pku.edu.cn", "iat": now, "exp": now + 3600,
            "jti": str(uuid.uuid4()), "pol": pol}

    print()
    print("== D3: NumericDate must be a JSON number ==")
    show("exp as string", mint({**base, "exp": str(now + 3600)}), 401)
    show("iat as string", mint({**base, "iat": str(now)}), 401)
    show("both exp and iat as strings", mint({**base, "exp": str(now + 3600), "iat": str(now)}), 401)
    show("exp as null", mint({**base, "exp": None}), 401)
    show("exp as boolean true", mint({**base, "exp": True}), 401)
    show("exp as boolean false", mint({**base, "exp": False}), 401)
    show("exp as JSON object", mint({**base, "exp": {"$gt": now + 3600}}), 401)
    show("exp as array", mint({**base, "exp": [now + 3600]}), 401)
    show("exp missing", mint({k: v for k, v in base.items() if k != "exp"}), 401)
    show("iat missing", mint({k: v for k, v in base.items() if k != "iat"}), 401)
    show("exp as float (RFC-7519 allows fractional NumericDate)",
         mint({**base, "exp": float(now + 3600)}), 200)
    show("exp beyond long range (BigInteger)", mint({**base, "exp": 10 ** 30}), 401)
    show("exp = Long.MAX_VALUE", mint({**base, "exp": 2 ** 63 - 1}), 200)
    show("exp = 0", mint({**base, "exp": 0}), 401)
    show("exp = -1", mint({**base, "exp": -1}), 401)
    show("exp exactly now", mint({**base, "exp": now}), 401)
    show("exp 1s in the past", mint({**base, "exp": now - 1}), 401)
    show("iat 61s in the future", mint({**base, "iat": now + 61, "exp": now + 3600}), 401)
    show("iat 59s in the future (inside 60s skew)", mint({**base, "iat": now + 59, "exp": now + 3600}), 200)

    print()
    print("== D3: subject must be a non-blank string ==")
    show("sub empty string", mint({**base, "sub": ""}), 401)
    show("sub single space", mint({**base, "sub": " "}), 401)
    show("sub tabs/newlines", mint({**base, "sub": "\t\n\r"}), 401)
    show("sub non-breaking space (U+00A0 is not blank per String.isBlank)",
         mint({**base, "sub": "\u00a0"}), None)  # informational
    show("sub number", mint({**base, "sub": 42}), 401)
    show("sub null", mint({**base, "sub": None}), 401)
    show("sub missing", mint({k: v for k, v in base.items() if k != "sub"}), 401)
    show("sub is a valid but ineligible mailbox (signature is real)",
         mint({**base, "sub": "zhang@pku.edu.cn"}), 200)

    print()
    print("== controls that must keep failing (regression of round 1) ==")
    show("signature last char flipped", issued[:-1] + ("A" if issued[-1] != "A" else "B"), 401)
    show("policy fingerprint changed", mint({**base, "pol": "deadbeefdeadbeef"}), 401)
    show("iss not puma", mint({**base, "iss": "evil"}), 401)
    show("alg=none with empty signature",
         f"{b64(b'{\"alg\":\"none\",\"typ\":\"JWT\"}')}.{b64(json.dumps(base).encode())}.", 401)
    show("payload swapped, signature kept", issued.rsplit(".", 1)[0].rsplit(".", 1)[0] + "."
         + b64(json.dumps({**base, "sub": "attacker@stu.pku.edu.cn"}).encode()) + "." + issued.rsplit(".", 1)[1], 401)
    show("four segments", issued + ".extra", 401)
    show("empty token", "", 401)

    unexpected = [r for r in rows if r["expect"] is not None and not r["ok"]]
    print()
    print(f"SUMMARY: {len(rows)} token checks, {len(unexpected)} unexpected")
    for r in unexpected:
        print("   UNEXPECTED:", r["label"], r["status"], "expected", r["expect"], r["body"][:120])
    with open("evidence/independent-verifier/r2_tokens.json", "w") as fh:
        json.dump(rows, fh, indent=2)


if __name__ == "__main__":
    main()
