#!/usr/bin/env python3
"""Round 3, item 3: is there any identity the *issuer* accepts but the *verifier* now rejects?

For every candidate the token endpoint either refuses (4xx -> no token to consume) or issues a
token; an issued token must then work on a private route.  A mismatch here is the real risk of
NOT reusing EmailPolicy in TokenService.
"""
import http.client
import json

HOST, PORT = "127.0.0.1", 18080
rows = []


def req(method, path, auth=None, body=None):
    c = http.client.HTTPConnection(HOST, PORT, timeout=20)
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if auth:
        headers["Authorization"] = auth
    c.request(method, path, body=body, headers=headers)
    r = c.getresponse()
    raw = r.read().decode("utf-8", "replace")
    c.close()
    return r.status, raw


CANDIDATES = [
    "zhang@stu.pku.edu.cn",
    "  zhang@stu.pku.edu.cn  ",
    "zhang+phd@stu.pku.edu.cn",
    "o'brien@stu.pku.edu.cn",
    "A.B@STU.PKU.EDU.CN",
    "a@students.pku.edu.cn",
    "a@stupa.pku.edu.cn",
    "a@stu.edu.com",
    "a@mail.stu.pku.edu.cn",
    "x@stu.example.edu",
    "a@xn--bcher-kva.edu",
    "user_1@sub.example.edu",
    "a@b.c",
    "\u00fc@stu.pku.edu.cn",
    '"a b"@stu.pku.edu.cn',
    "a@stu.pku.edu.cn.",
    "a@-stu.pku.edu.cn",
    "a@stu..pku.edu.cn",
    "a@stu.pku.edu.cn\x00",
    "a@" + "x" * 400 + ".edu",
]


def main():
    print(f"{'candidate':<44} {'issuer':<38} {'consume':<10} verdict")
    for email in CANDIDATES:
        status, body = req("POST", "/api/v1/auth/token", body=json.dumps({"email": email}))
        label = email if len(email) <= 42 else email[:39] + "..."
        if status != 200:
            code = json.loads(body).get("code") if body.startswith("{") else body[:20]
            print(f"{label:<44} {status} {code:<34} {'-':<10} ok (no token issued)")
            rows.append({"email": email, "issuer": status, "consume": None, "ok": True})
            continue
        token = json.loads(body).get("token", "")
        me_status, me_body = req("GET", "/api/v1/auth/me", auth="Bearer " + token)
        ok = me_status == 200
        print(f"{label:<44} {status} {'token':<34} {me_status:<10} {'ok' if ok else '*** MISMATCH ***'}")
        rows.append({"email": email, "issuer": status, "consume": me_status, "ok": ok, "body": me_body[:160]})

    bad = [r for r in rows if not r["ok"]]
    print(f"\nSUMMARY: {len(rows)} candidates, {len(bad)} issuer/verifier mismatch")
    for r in bad:
        print("  mismatch:", r)
    with open("evidence/independent-verifier/r3_issue_consume.json", "w") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
