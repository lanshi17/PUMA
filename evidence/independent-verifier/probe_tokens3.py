#!/usr/bin/env python3
"""Round 3: the new sub-shape rule in TokenService.isPlausibleCallerIdentity.

Two directions:
  * REJECT list  — hostile / non-mailbox subjects must all be 401 (no shell identity).
  * ACCEPT list  — shape-valid identities (incl. every shape EmailPolicy can issue) must be 200,
                   so the hardening did not degenerate into "reject everything".
Plus the issuance/verification consistency check for a non-ASCII identity.
"""
import base64
import hashlib
import hmac
import http.client
import json
import time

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
FINGERPRINT = "1ce80aa35379e2ae"


def mint(subject, exp=None):
    now = int(time.time())
    claims = {"iss": "puma", "pol": FINGERPRINT, "sub": subject, "iat": now, "exp": exp or now + 3600}
    payload = b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = b64(hmac.new(SECRET, f"{HEADER}.{payload}".encode(), hashlib.sha256).digest())
    return f"{HEADER}.{payload}.{sig}"


def show(label, token, expect):
    status, body = req("GET", "/api/v1/auth/me", auth="Bearer " + token)
    parsed = json.loads(body) if body.startswith("{") else {}
    ok = (status == expect)
    print(f"  {'ok  ' if ok else 'FAIL'} [{status}] expect {expect}  {label:<58} code={parsed.get('code')} email={parsed.get('email')!r}")
    rows.append({"label": label, "status": status, "expect": expect, "ok": ok, "email": parsed.get("email")})
    return ok


REJECT = [
    ("empty", ""),
    ("space only", " "),
    ("tab only", "\t"),
    ("NBSP only (round-2 N3)", "\u00A0"),
    ("zero-width space only", "\u200B"),
    ("line separator only", "\u2028"),
    ("NBSP suffix", "s@stu.pku.edu.cn\u00A0"),
    ("zero-width inside local", "s\u200B@stu.pku.edu.cn"),
    ("no @", "no-at-sign"),
    ("missing local", "@example.com"),
    ("missing domain", "user@"),
    ("two @", "user@@example.com"),
    ("domain leading dot", "user@.example.com"),
    ("domain trailing dot", "user@example.com."),
    ("empty domain label (round-3 N8)", "a@b..c"),
    ("hyphen-leading domain label (N8)", "a@-b.c"),
    ("hyphen-trailing domain label (N8)", "a@b-.c"),
    ("empty label right after dot", "a@.b"),
    ("angle brackets (N8)", "<script>alert(1)</script>@example.com"),
    ("double quote", 'a"b@example.com'),
    ("semicolon", "a;b@example.com"),
    ("colon / ipv6 literal", "a@[::1]"),
    ("comma", "a,b@example.com"),
    ("parentheses", "a(b)@example.com"),
    ("square brackets", "a[b]@example.com"),
    ("backslash", "a\\b@example.com"),
    ("local leading dot", ".user@example.com"),
    ("local trailing dot", "user.@example.com"),
    ("local double dot", "us..er@example.com"),
    ("space inside", "user name@example.com"),
    ("space in domain", "user@exa mple.com"),
    ("non-ascii local", "\u00fc@example.com"),
    ("non-ascii domain", "user@ex\u00e4mple.com"),
    ("newline in subject", "user@exam\nple.com"),
    ("NUL in subject", "user@example.com\x00"),
    ("DEL (0x7f)", "user@example.com\x7f"),
    ("length 321", "a" * 319 + "@bcde" + "x" * 2),
]

ACCEPT = [
    ("canonical student", "zhang@stu.pku.edu.cn"),
    ("prefix-matched subdomain", "a@students.pku.edu.cn"),
    ("apostrophe local part (not in the forbidden set)", "o'brien@stu.pku.edu.cn"),
    ("plus addressing", "zhang+phd@stu.pku.edu.cn"),
    ("two-label edu domain", "x@stu.example.edu"),
    ("deeper student label", "a@mail.stu.pku.edu.cn"),
    ("uppercase", "A.B@STU.PKU.EDU.CN"),
    ("minimal a@b.c", "a@b.c"),
    ("digits/underscore", "user_1@sub.example.edu"),
    ("length exactly 320", "a" * 308 + "@example.edu"),
    ("dotless internal domain (round-4: must be ACCEPTED now)", "s@internal"),
    ("localhost (moved to reverse control)", "s@localhost"),
    ("dotless two-label", "s@intranet.local"),
    ("hyphen inside a label", "s@my-host.example.edu"),
    ("percent/slash/question in local part", "a%b/c?d@example.edu"),
]

INFO = [
    ("quoted local part with space", '"a b"@x.c'),
    ("single-label dotless", "a@b"),
]


def main():
    print("=== issuance -> consumption consistency ===")
    # a normal login must still work end to end
    status, body = req("POST", "/api/v1/auth/token", body=json.dumps({"email": "zhang@stu.pku.edu.cn"}),
                       ct="application/json")
    tok = json.loads(body).get("token", "") if status == 200 else ""
    print(f"  POST /auth/token zhang@stu.pku.edu.cn -> {status}")
    if tok:
        show("token issued by the service", tok, 200)
    # an identity the policy accepts but the verifier might reject (non-ASCII local part)
    status, body = req("POST", "/api/v1/auth/token", body=json.dumps({"email": "\u00fc@stu.pku.edu.cn"}),
                       ct="application/json")
    print(f"  POST /auth/token non-ascii local part -> {status}  {body[:120]}")
    if status == 200:
        show("service-issued token for non-ascii identity (must be usable)",
             json.loads(body).get("token", ""), 200)

    print("\n=== REJECT list (must all be 401) ===")
    for label, subject in REJECT:
        show(label, mint(subject), 401)

    print("\n=== ACCEPT list (must all be 200 — no 'reject everything') ===")
    for label, subject in ACCEPT:
        show(label, mint(subject), 200)

    print("\n=== INFO (shape-valid but policy-weird; reported, not graded) ===")
    for label, subject in INFO:
        show(label, mint(subject), 200)

    bad = [r for r in rows if not r["ok"]]
    print(f"\nSUMMARY: {len(rows)} sub-shape checks, {len(bad)} unexpected")
    for r in bad:
        print(f"  unexpected: {r['label']} -> {r['status']} (expected {r['expect']})")
    with open("evidence/independent-verifier/r3_tokens.json", "w") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
