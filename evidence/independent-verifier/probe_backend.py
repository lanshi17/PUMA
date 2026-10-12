#!/usr/bin/env python3
"""Independent verifier probe: live HTTP against the packaged backend.

Covers criteria 1 (route/auth boundary), 2 (email policy), 3 (JWT), 4 (per-mailbox isolation).
Routes are derived by reading the Spring controllers (see REPORT.md), not from any test file.
"""
import base64
import hashlib
import hmac
import http.client
import json
import secrets
import sys
import time
import uuid

HOST = "127.0.0.1"
PORT = 18080
SECRET = b"independent-verifier-secret-0123456789abcdef"

results = []


def conn():
    return http.client.HTTPConnection(HOST, PORT, timeout=30)


def request(method, path, body=None, headers=None, auth=None):
    h = {"Accept": "application/json"}
    if headers:
        h.update(headers)
    if auth is not None:
        h["Authorization"] = auth
    c = conn()
    try:
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        raw = r.read()
        return r.status, dict(r.getheaders()), raw
    finally:
        c.close()


def show(label, method, path, status, raw, note=""):
    text = raw.decode("utf-8", "replace")
    results.append({"label": label, "method": method, "path": path, "status": status,
                    "body": text[:600], "note": note})
    print(f"[{status:>3}] {label:<58} {method:<6} {path} {note}")
    return text


def json_body(raw):
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


# ---------------------------------------------------------------- route inventory
PRIVATE = [
    ("GET", "/api/v1/strategies", None, None),
    ("GET", "/api/v1/datasets", None, None),
    ("GET", "/api/v1/datasets/records", None, None),
    ("GET", "/api/v1/datasets/image?record_id=abc", None, None),
    ("GET", "/api/v1/experiments", None, None),
    ("POST", "/api/v1/experiments", b'{"split":"validation","strategies":["direct_vqa"],"limit":1}',
     {"Content-Type": "application/json"}),
    ("GET", "/api/v1/experiments/abc", None, None),
    ("POST", "/api/v1/experiments/abc/select", b'{"strategy":"direct_vqa"}',
     {"Content-Type": "application/json"}),
    ("POST", "/api/v1/questions", b"--x--\r\n", {"Content-Type": "multipart/form-data; boundary=x"}),
    ("GET", "/api/v1/questions", None, None),
    ("GET", "/api/v1/questions/abc", None, None),
    ("DELETE", "/api/v1/questions/abc", None, None),
    ("GET", "/api/v1/auth/me", None, None),
]
PUBLIC = [
    ("GET", "/api/v1/health", None, None),
    ("GET", "/api/v1/auth/policy", None, None),
]


def b64url(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


HEADER = b64url(b'{"alg":"HS256","typ":"JWT"}')


def mint(claims, header=HEADER, sig_override=None, extra_sig_byte=b"x"):
    payload = b64url(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode()
    sig = sig_override if sig_override is not None else b64url(hmac.new(SECRET, signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def token_for(email):
    body = json.dumps({"email": email}).encode()
    status, _, raw = request("POST", "/api/v1/auth/token", body, {"Content-Type": "application/json"})
    assert status == 200, (email, status, raw)
    return json.loads(raw)["token"]


def main():
    print("=" * 100)
    print("CRITERION 1 — route/auth boundary (no Authorization header)")
    print("=" * 100)
    for method, path, body, extra in PRIVATE:
        status, _, raw = request(method, path, body, extra)
        parsed = json_body(raw) or {}
        ok = status == 401 and parsed.get("code") == "unauthorized"
        show(f"private anonymous (expect 401/unauthorized) ok={ok}", method, path, status, raw)
    for method, path, body, extra in PUBLIC:
        status, _, raw = request(method, path, body, extra)
        show("public anonymous (expect not 401)", method, path, status, raw)
    # token endpoint is public but body-dependent
    status, _, raw = request("POST", "/api/v1/auth/token",
                             b'{"email":"zhang@stu.pku.edu.cn"}', {"Content-Type": "application/json"})
    show("public token endpoint (expect 200)", "POST", "/api/v1/auth/token", status, raw)

    print()
    print("--- malformed Authorization headers on a private route ---")
    for label, auth in [("scheme Basic", "Basic zhang"), ("empty bearer", "Bearer "),
                        ("bare token no scheme", "abc.def.ghi"), ("bearer lowercase ok", None),
                        ("Bearer with lowercase keyword", "bearer " + token_for("zhang@stu.pku.edu.cn"))]:
        if auth is None:
            continue
        status, _, raw = request("GET", "/api/v1/auth/me", None, None, auth)
        show(f"me with {label}", "GET", "/api/v1/auth/me", status, raw)

    print()
    print("--- OPTIONS preflight on a private route (AuthFilter.shouldNotFilter skips OPTIONS) ---")
    status, hdrs, raw = request("OPTIONS", "/api/v1/questions", None, None)
    show("OPTIONS /api/v1/questions anonymous", "OPTIONS", "/api/v1/questions", status, raw,
         note=f"Allow={hdrs.get('Allow')}")

    print()
    print("=" * 100)
    print("CRITERION 2 — email policy (POST /api/v1/auth/token)")
    print("=" * 100)
    candidates = [
        ("zhang@stu.pku.edu.cn", 200, "canonical student"),
        ("a.smith@stu.ucl.ac.uk", 200, "canonical student .ac.uk"),
        ("ZHANG@STU.PKU.EDU.CN", 200, "uppercase"),
        ("zhang+phd@stu.pku.edu.cn", 200, "plus addressing"),
        ("o'brien@stu.pku.edu.cn", 200, "apostrophe"),
        ("  zhang@stu.pku.edu.cn  ", 200, "surrounding whitespace"),
        ("x@stu.example.edu", 200, "edu at last label"),
        ("zhang@pku.edu.cn", 403, "same campus, no student label"),
        ("a@stu.example.com", 403, "student label but not education"),
        ("a@students.pku.edu.cn", None, "prefix-match subdomain 'students'"),
        ("a@studentaffairs.pku.edu.cn", None, "prefix-match subdomain 'studentaffairs'"),
        ("a@stupa.pku.edu.cn", None, "prefix-match subdomain 'stupa' (starts with stu)"),
        ("a@xstu.pku.edu.cn", None, "label 'xstu' does not start with stu"),
        ("a@stu.edu.com", None, "edu in last-2 position"),
        ("a@mail.stu.pku.edu.cn", 200, "student label deeper"),
        ("a@stu.pku.edu.cn.", 400, "trailing dot (FQDN root)"),
        ("a@@stu.pku.edu.cn", 400, "two @"),
        ("a@stu..pku.edu.cn", 400, "empty domain label"),
        ("a@stu.pku.edu.cn@evil.com", 400, "two @ with evil domain"),
        ("a@127.0.0.1", 400, "IPv4 literal"),
        ("a@[127.0.0.1]", 400, "bracketed IPv4 literal"),
        ("a@edu", 400, "single label domain"),
        ("a@.stu.pku.edu.cn", 400, "leading dot domain"),
        ("a@-stu.pku.edu.cn", 400, "label starting with hyphen"),
        ("a@stu.pku.edu.c", 400, "TLD shorter than 2"),
        ("zh\u0430ng@stu.pku.edu.cn", 400, "cyrillic a homoglyph in local part"),
        ("zhang@stu.pku.edu.cn\u0000", 400, "NUL control char"),
        ("zhang@stu.pku.edu.cn\n", 400, "LF control char"),
        ("zhang@\u0455tu.pku.edu.cn", 400, "cyrillic s homoglyph in domain"),
        ("\uff5ahang@stu.pku.edu.cn", 400, "fullwidth z"),
        ("a@" + "x" * 63 + ".edu.cn", 200, "63-char domain label (max)"),
        ("a@" + "x" * 64 + ".edu.cn", 400, "64-char domain label (too long)"),
        ("a" * 64 + "@stu.pku.edu.cn", 200, "64-char local part (max)"),
        ("a" * 65 + "@stu.pku.edu.cn", 400, "65-char local part (too long)"),
        ("a@" + "b" * 250 + ".edu.cn", 400, "very long domain"),
        ("a".ljust(240, "b") + "@stu.pku.edu.cn", 400, "very long local part"),
        ("", 400, "empty"),
        ("not-an-email", 400, "no @"),
        ("@stu.pku.edu.cn", 400, "empty local part"),
        ("zhang@", 400, "empty domain"),
        ("zhang@stu.pku.edu.cn:8080", 400, "port in domain"),
        ("zhang@stu/pku.edu.cn", 400, "slash in domain"),
    ]
    for email, expected, why in candidates:
        status, _, raw = request("POST", "/api/v1/auth/token",
                                 json.dumps({"email": email}).encode(),
                                 {"Content-Type": "application/json"})
        parsed = json_body(raw) or {}
        verdict = ""
        if expected is not None:
            verdict = "OK" if status == expected else f"*** expected {expected} ***"
        show(f"token {email!r} ({why}) {verdict}", "POST", "/api/v1/auth/token", status, raw,
             note=f"code={parsed.get('code')}")
    # weird JSON types
    for label, payload in [("email is a number", b'{"email":42}'), ("email missing", b'{}'),
                           ("email null", b'{"email":null}'), ("body is a JSON array", b'[1,2]'),
                           ("body is garbage", b'not json')]:
        status, _, raw = request("POST", "/api/v1/auth/token", payload, {"Content-Type": "application/json"})
        show(f"token {label}", "POST", "/api/v1/auth/token", status, raw)

    print()
    print("=" * 100)
    print("CRITERION 3 — JWT verification (minted with the real secret, so forgeries are real)")
    print("=" * 100)
    good = token_for("zhang@stu.pku.edu.cn")
    now = int(time.time())
    policy = json.loads(request("GET", "/api/v1/auth/policy", None, None)[2]) and \
        json.loads(request("GET", "/api/v1/auth/policy", None, None)[2])
    # policy fingerprint is not exposed directly; read it from the issued token payload
    payload = json.loads(base64.urlsafe_b64decode(good.split(".")[1] + "=="))
    pol = payload["pol"]
    print("valid token payload:", json.dumps({k: v for k, v in payload.items() if k != "jti"}))
    print("policy endpoint:", json.dumps(policy))

    good_claims = {"iss": "puma", "sub": "zhang@stu.pku.edu.cn", "iat": now, "exp": now + 3600,
                   "jti": str(uuid.uuid4()), "pol": pol}
    cases = [
        ("valid token (sanity, expect 200)", good),
        ("signature last char flipped", good[:-1] + ("A" if good[-1] != "A" else "B")),
        ("signature replaced with zeros", good.rsplit(".", 1)[0] + "." + "A" * len(good.rsplit(".", 1)[1])),
        ("payload re-signed for zhang@pku.edu.cn (ineligible)", mint({**good_claims, "sub": "zhang@pku.edu.cn"})),
        ("payload edited, original signature kept", good.rsplit(".", 1)[0].rsplit(".", 1)[0] + "."
         + b64url(json.dumps({**good_claims, "sub": "attacker@stu.pku.edu.cn"}).encode()) + "."
         + good.rsplit(".", 1)[1]),
        ("exp in the past", mint({**good_claims, "exp": now - 10})),
        ("exp exactly now", mint({**good_claims, "exp": now})),
        ("exp in the past, signature valid", mint({**good_claims, "exp": now - 86400})),
        ("iat 61s in the future", mint({**good_claims, "iat": now + 61, "exp": now + 3600})),
        ("iat 59s in the future (inside 60s skew)", mint({**good_claims, "iat": now + 59, "exp": now + 3600})),
        ("iat far in the future", mint({**good_claims, "iat": now + 100000, "exp": now + 200000})),
        ("policy fingerprint changed", mint({**good_claims, "pol": "deadbeefdeadbeef"})),
        ("policy fingerprint empty", mint({**good_claims, "pol": ""})),
        ("missing exp (=> 0)", mint({k: v for k, v in good_claims.items() if k != "exp"})),
        ("missing pol", mint({k: v for k, v in good_claims.items() if k != "pol"})),
        ("missing sub", mint({k: v for k, v in good_claims.items() if k != "sub"})),
        ("sub is a number", mint({**good_claims, "sub": 42})),
        ("sub is an empty string", mint({**good_claims, "sub": ""})),
        ("iss is not puma", mint({**good_claims, "iss": "evil"})),
        ("exp as a string", mint({**good_claims, "exp": str(now + 3600)})),
        ("alg=none header, empty signature", mint(good_claims, header=b64url(b'{"alg":"none","typ":"JWT"}'),
                                                 sig_override="")),
        ("alg=none header, HS256 signature over new header",
         mint(good_claims, header=b64url(b'{"alg":"none","typ":"JWT"}'))),
        ("alg=HS512 header", mint(good_claims, header=b64url(b'{"alg":"HS512","typ":"JWT"}'))),
        ("header with extra field", mint(good_claims, header=b64url(b'{"alg":"HS256","typ":"JWT","kid":"x"}'))),
        ("payload not JSON", f"{HEADER}.{b64url(b'not json')}.{b64url(b'x')}"),
        ("payload is a JSON array", mint([1, 2, 3])),
        ("two segments only", good.rsplit(".", 1)[0]),
        ("four segments", good + ".extra"),
        ("truncated token", good[: len(good) // 2]),
        ("empty string", ""),
        ("dots only", "..."),
        ("valid signature over 5000-byte payload (over length cap)",
         mint({**good_claims, "pad": "a" * 5000})),
        ("signature not base64url", good.rsplit(".", 1)[0] + ".!!!not base64!!!"),
        ("payload not base64url", f"{HEADER}.!!!.{good.rsplit('.', 1)[1]}"),
    ]
    for label, tok in cases:
        status, _, raw = request("GET", "/api/v1/auth/me", None, None, "Bearer " + tok)
        parsed = json_body(raw) or {}
        show(f"me [{label}]", "GET", "/api/v1/auth/me", status, raw, note=f"code={parsed.get('code')}")

    print()
    print("=" * 100)
    print("CRITERION 4 — per-mailbox isolation")
    print("=" * 100)
    a = token_for("alpha-student@stu.pku.edu.cn")
    b = token_for("beta-student@stu.pku.edu.cn")
    marker = "ALPHA-PRIVATE-QUESTION-MARKER-" + secrets.token_hex(4)
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1kAAAAASUVORK5CYII=")
    boundary = "----probe" + uuid.uuid4().hex
    parts = []
    for name, value in [("question", marker), ("strategy", "staged_agent")]:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"a.png\"\r\n"
                 f"Content-Type: image/png\r\n\r\n".encode() + png + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    status, _, raw = request("POST", "/api/v1/questions", body,
                             {"Content-Type": f"multipart/form-data; boundary={boundary}"}, "Bearer " + a)
    created = json_body(raw) or {}
    qid = created.get("id")
    show(f"A asks a question (expect 201) id={qid}", "POST", "/api/v1/questions", status, raw)

    status, _, raw = request("GET", "/api/v1/questions", None, None, "Bearer " + a)
    show("A history (expect own record)", "GET", "/api/v1/questions", status, raw)
    status, _, raw = request("GET", f"/api/v1/questions/{qid}", None, None, "Bearer " + a)
    show("A reads own record (expect 200 + marker)", "GET", f"/api/v1/questions/{qid}", status, raw,
         note=f"leak={marker in raw.decode('utf-8', 'replace')}")

    status, _, raw = request("GET", "/api/v1/questions", None, None, "Bearer " + b)
    text = raw.decode("utf-8", "replace")
    show("B history (expect empty, no marker)", "GET", "/api/v1/questions", status, raw,
         note=f"leak={marker in text} id_present={qid in text}")
    for off in (0, 1, 5, 100, 100000):
        status, _, raw = request("GET", f"/api/v1/questions?limit=100&offset={off}", None, None, "Bearer " + b)
        text = raw.decode("utf-8", "replace")
        show(f"B history offset={off} (expect empty, no marker)", "GET", "/api/v1/questions", status, raw,
             note=f"leak={marker in text} id_present={qid in text}")
    for method in ("GET", "DELETE"):
        status, _, raw = request(method, f"/api/v1/questions/{qid}", None, None, "Bearer " + b)
        text = raw.decode("utf-8", "replace")
        show(f"B {method} A's record (expect 404, no marker)", method, f"/api/v1/questions/{qid}", status, raw,
             note=f"leak={marker in text}")
    status, _, raw = request("GET", f"/api/v1/questions/{qid}", None, None, "Bearer " + a)
    show("A still reads own record after B's DELETE (expect 200)", "GET", f"/api/v1/questions/{qid}", status, raw)

    # B cannot delete A's record by guessing a similar id / case variation
    for probe in [qid.upper(), qid.replace("-", ""), qid + "x", "..", "%2e%2e"]:
        status, _, raw = request("DELETE", f"/api/v1/questions/{probe}", None, None, "Bearer " + b)
        show(f"B DELETE id={probe[:40]!r}", "DELETE", f"/api/v1/questions/{probe}", status, raw)
    status, _, raw = request("GET", "/api/v1/questions/..%2f..%2fetc%2fpasswd", None, None, "Bearer " + b)
    show("B GET path-traversal id", "GET", "/api/v1/questions/..%2f..%2fetc%2fpasswd", status, raw)

    out = "evidence/independent-verifier/probe_backend.json"
    with open(out, "w") as fh:
        json.dump(results, fh, indent=2)
    print(f"\nwrote {out} ({len(results)} probes)")


if __name__ == "__main__":
    main()
