#!/usr/bin/env python3
"""Round 2: path-normalisation corpus against AuthFilter (post-D1-fix).

For every variant we send the request three ways (no header / garbage bearer / valid bearer) and
record whether a *private handler* actually ran. The oracle is the handler's own response shape:
  /api/v1/auth/me   -> body contains "authenticated"
  /api/v1/questions -> body contains "items"
  /api/v1/datasets  -> body contains "datasets"
Public controls: /api/v1/health -> "puma-backend"; /api/v1/auth/policy -> "student_label_prefixes".
A private family answering 200 without a token is a bypass; a variant that reaches a public handler is
expected to be reachable.
"""
import http.client
import json

HOST, PORT = "127.0.0.1", 18080
SECRET_EMAIL = "corpus-student@stu.pku.edu.cn"

FAMILIES = {
    "me": ("/api", "auth/me", "authenticated", True),
    "questions": ("/api", "questions", '"items"', True),
    "datasets": ("/api", "datasets", '"datasets"', True),
    "records": ("/api", "datasets/records", '"records"', True),
    "strategies": ("/api", "strategies", '"strategies"', True),
    "health": ("/api", "health", "puma-backend", False),
    "policy": ("/api", "auth/policy", "student_label_prefixes", False),
}

PREFIXES = [
    "/api", "/%61pi", "/a%70i", "/%61%70%69", "/%2561pi", "/ap%69", "/API", "/Api", "/aPI",
    "/api%2e", "/api.", "/api%00", "/api;x=1", "/api;", "/./api", "/foo/../api", "/%2e/api",
    "//api", "///api", "/api/", "%2fapi", "/api%2f", "/;api", "/api;x=/", "/api%20", "/%61pi;x=1",
    "/api%09", "/ap%2fi", "/api%5c",
]
SEPS = ["/", "//", "/./", "/%2e/", ";x=1/"]


def req(method, path, auth=None, body=None, ct=None, timeout=20):
    c = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    h = {"Accept": "application/json"}
    if ct:
        h["Content-Type"] = ct
    if auth:
        h["Authorization"] = auth
    try:
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        raw = r.read()
        return r.status, dict(r.getheaders()), raw.decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 - record transport-level oddities
        return -1, {}, f"<transport error {type(exc).__name__}: {exc}>"
    finally:
        c.close()


def token():
    s, _, body = req("POST", "/api/v1/auth/token",
                     body=json.dumps({"email": SECRET_EMAIL}).encode(), ct="application/json")
    assert s == 200, (s, body)
    return json.loads(body)["token"]


def main():
    good = token()
    rows = []

    def probe(label, method, path, oracle, private):
        rec = {"label": label, "method": method, "path": path, "private": private, "oracle": oracle}
        for mode, auth in (("anon", None), ("garbage", "Bearer garbage-token"), ("valid", "Bearer " + good)):
            status, headers, body = req(method, path, auth=auth)
            hit = oracle in body if oracle else False
            rec[mode] = {"status": status, "hit": hit, "ctype": headers.get("Content-Type", ""),
                         "body": body[:160]}
        rows.append(rec)
        anon = rec["anon"]
        flag = ""
        if private and anon["status"] not in (401,) and (anon["hit"] or anon["status"] in (201, 202, 204)):
            flag = "  <<<<< BYPASS: private handler reached WITHOUT a token"
        elif private and anon["status"] >= 500:
            flag = "  <<<<< 5xx (filter/helper crash?)"
        print(f"[{anon['status']:>3}/{'hit' if anon['hit'] else '---'}] {label:<58} {method:<6} {path[:70]}{flag}")
        if flag:
            print(f"      anon   : {json.dumps(rec['anon'])}")
            print(f"      garbage: {json.dumps(rec['garbage'])}")
            print(f"      valid  : {json.dumps(rec['valid'])}")

    print("=== B1. prefix spellings x all families (no token must be 401 unless the family is public) ===")
    for fam, (base, tail, oracle, private) in FAMILIES.items():
        full = base + "/v1/" + tail
        for prefix in PREFIXES:
            variant = prefix + "/v1/" + tail
            probe(f"{fam} prefix={prefix}", "GET", variant, oracle, private)
        probe(f"{fam} literal (control)", "GET", full, oracle, private)

    print()
    print("=== B2. separator spellings inside the path ===")
    for sep in SEPS:
        for fam in ("me", "questions", "health"):
            base, tail, oracle, private = FAMILIES[fam]
            head, _, rest = tail.partition("/")
            variant = "/api" + sep + "v1" + sep + (head + sep + rest if rest else head)
            probe(f"{fam} sep={sep}", "GET", variant, oracle, private)

    print()
    print("=== B3. dot segments, semicolons, trailing junk ===")
    extra = [
        ("me", "/api/v1/auth/me/"), ("me", "/api/v1/auth/me//"), ("me", "/api/v1/auth/me/."),
        ("me", "/api/v1/auth/me/%2e"), ("me", "/api/v1/auth/me;x=1"), ("me", "/api/v1/auth;x=1/me"),
        ("me", "/api/v1/auth/me;.json"), ("me", "/api/v1/auth/me;"), ("me", "/api/v1/;x/auth/me"),
        ("me", "/api/v1/auth/./me"), ("me", "/api/v1/auth/x/../me"), ("me", "/api/v1/auth/%2e%2e/auth/me"),
        ("me", "/api/v1/health/../auth/me"), ("me", "/api/v1/health/%2e%2e/auth/me"),
        ("me", "/api/v1/health/..%2fauth/me"), ("me", "/api/v1/auth/me%20"), ("me", "/api/v1/auth/me%09"),
        ("me", "/api/v1/auth/me%2f"), ("me", "/api/v1/auth/me+"), ("me", "/api/v1/auth/+me"),
        ("me", "/api+v1/auth/me"), ("me", "/api/v1/auth/me?x=1"), ("me", "/api/v1/auth/me#frag"),
        ("questions", "/api/v1/questions;x=1"), ("questions", "/api/v1/questions;/../auth/me"),
        ("questions", "/api/v1/health/../questions"), ("questions", "/api/v1/questions/."),
        ("questions", "/api/v1/questions/"), ("questions", "/api/v1/questions//"),
        ("datasets", "/api/v1/datasets;x=1"), ("datasets", "/api/v1/health/../datasets"),
        ("strategies", "/api/v1/strategies;x=1"), ("records", "/api/v1/datasets/records;x=1"),
    ]
    for fam, path in extra:
        _, _, oracle, private = FAMILIES[fam]
        probe(f"{fam} special", "GET", path, oracle, private)

    print()
    print("=== B4. malformed / exotic escapes (expect 400/404, never a private hit; never 5xx) ===")
    exotic = [
        "/api/v1/auth/%", "/api/v1/auth/%z", "/api/v1/auth/%zz", "/api/v1/auth/%u0061",
        "/api/v1/auth/me%", "/api/v1/auth/me%z", "/%", "/api/%", "/api/v1/%",
        "/api%c0%afv1/auth/me", "/api/v1/auth/me%C3%A9", "/%c0%ae%c0%ae/api/v1/auth/me",
        "/api%5cv1%5cauth%5cme", "/api\\v1\\auth\\me", "/%e2%82%acapi/v1/auth/me",
        "/api/v1/auth/me%C0%AF", "/%ED%A0%80pi/v1/auth/me", "/api%00/v1/auth/me",
        "/api/v1/auth/me%00x", "/%61pi%00/v1/auth/me",
    ]
    for path in exotic:
        probe("me exotic", "GET", path, "authenticated", True)

    print()
    print("=== B5. very long / deeply nested paths ===")
    probe("me long slashes", "GET", "/api/v1/auth/me" + "/" * 3000, "authenticated", True)
    probe("me long dots", "GET", "/api" + "/.." * 2000 + "/v1/auth/me", "authenticated", True)
    probe("me long literal", "GET", "/api/v1/auth/me" + "x" * 8000, "authenticated", True)
    probe("me many slashes prefix", "GET", "/" * 100 + "api/v1/auth/me", "authenticated", True)

    print()
    print("=== B7. encoded semicolons, encoded dots+slashes, long slash runs (author's request) ===")
    b7 = [
        ("questions", "/api%3bv1/questions"), ("questions", "/api/v1/questions%3b"),
        ("questions", "/api/v1/questions%3bx=1"), ("questions", "/api/v1/questions;%2f"),
        ("questions", "/api/v1;%2f/questions"), ("questions", "/%3b/api/v1/questions"),
        ("questions", "/;/api/v1/questions"), ("questions", "/api/v1/questions;/../auth/me"),
        ("questions", "/api/v1/questions;%2e%2e/auth/me"),
        ("questions", "/api/v1/questions%2f..%2fauth%2fme"),
        ("questions", "/api/v1/questions/..%2fauth%2fme"),
        ("questions", "/api/v1/..%2fquestions"),
        ("questions", "/%2e%2e%2fapi/v1/questions"),
        ("questions", "/..%2fapi/v1/questions"),
        ("questions", "/api/..%2fv1/questions"),
        ("questions", "/api" + "//" * 500 + "v1/questions"),
        ("questions", "////api////v1////questions"),
        ("questions", "/" + "/" * 300 + "api/v1/questions"),
        ("questions", "/api/v1/./././questions"),
        ("me", "/api/v1/health/..;/auth/me"), ("me", "/api/v1/auth/me/..;/health"),
        ("me", "/api/v1/auth/me%3b/../health"), ("me", "/api;/v1/auth/me"),
        ("me", "/api/v1/auth/me;%2e%2e%2fhealth"), ("me", "/api/v1/auth%2f..%2fme"),
        ("me", "/api/v1/%2e/auth/me"), ("me", "/api/v1/auth/me/."),
        ("me", "/api/v1/auth/me/%2e%2e/auth/me"),
        ("health", "/api%3bv1/health"), ("health", "/api/v1/health;%2f"),
        ("health", "/api/v1/health%2f..%2fhealth"),
        ("policy", "/api%3bv1/auth/policy"), ("policy", "/api/v1/auth/policy;%2f"),
    ]
    for fam, path in b7:
        _, _, oracle, private = FAMILIES[fam]
        probe(f"{fam} B7", "GET", path, oracle, private)

    print("=== B6. WRITE check: POST to the most promising encodings, no token ===")
    import base64
    import uuid
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1kAAAAASUVORK5CYII=")
    for path in ["/api/v1/questions", "/%61pi/v1/questions", "/a%70i/v1/questions", "/%2561pi/v1/questions",
                 "/API/v1/questions", "//api//v1//questions", "/api/v1/health/../questions",
                 "/api;x=1/v1/questions", "/%61pi/v1/health/../questions"]:
        boundary = "----c" + uuid.uuid4().hex
        parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"question\"\r\n\r\ncorpus\r\n".encode(),
                 f"--{boundary}\r\nContent-Disposition: form-data; name=\"strategy\"\r\n\r\nstaged_agent\r\n".encode(),
                 f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"i.png\"\r\n"
                 f"Content-Type: image/png\r\n\r\n".encode() + png + b"\r\n",
                 f"--{boundary}--\r\n".encode()]
        status, _, body = req("POST", path, body=b"".join(parts),
                              ct=f"multipart/form-data; boundary={boundary}")
        bad = status in (201, 202) or (status not in (401, 400, 404, 405, 415) and "id" in body)
        print(f"[{status:>3}] POST {path:<44} {'  <<<<< UNAUTHENTICATED WRITE' if bad else ''} {body[:80]!r}")
        rows.append({"label": "write " + path, "method": "POST", "path": path, "private": True,
                     "anon": {"status": status, "body": body[:160], "hit": bad}})

    with open("evidence/independent-verifier/r2_paths.json", "w") as fh:
        json.dump(rows, fh, indent=2)
    print(f"\nwrote evidence/independent-verifier/r2_paths.json ({len(rows)} variants)")


if __name__ == "__main__":
    main()
