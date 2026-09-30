#!/usr/bin/env python3
"""Part E: does the new armour actually fail when the fix is reverted?

Runs in the scratch copy evidence/independent-verifier/revert/backend (never the real tree) and
replays four reversions of the *current* revision (hashes in ../r2_frozen/HASHES.txt):

  R1  path() = raw getRequestURI()                     (round-1 root cause)
  R2  path() = normalize(raw getRequestURI())          (the 11:36 intermediate revision)
  R3  path() = UrlPathHelper.getPathWithinApplication  (decoded, no normalisation)
  R4  TokenService: drop the isNumber()/isBlank() checks (round-1 D3 state)

For each we record the surefire summary and the assertion messages.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COPY = ROOT / "revert"
FROZEN = ROOT / "r2_frozen"
AF = COPY / "backend/src/main/java/org/puma/auth/AuthFilter.java"
TS = COPY / "backend/src/main/java/org/puma/auth/TokenService.java"
LOG = ROOT / "r2_revert.log"

CUR_PATH_LINE = "        return normalize(UrlPathHelper.defaultInstance.getPathWithinApplication(request));"

REVERTS = [
    ("baseline (current revision, unmodified)", None, "EncodedPathAuthBypassTest,TokenServicePropertyTest"),
    ("R1 raw getRequestURI()",
     "        String p = request.getRequestURI();\n"
     "        return p.length() > 1 && p.endsWith(\"/\") ? p.substring(0, p.length() - 1) : p;",
     "EncodedPathAuthBypassTest"),
    ("R2 normalize(raw getRequestURI())  [the 11:36 intermediate revision]",
     "        return normalize(request.getRequestURI());",
     "EncodedPathAuthBypassTest"),
    ("R3 decoded, no normalize()",
     "        return UrlPathHelper.defaultInstance.getPathWithinApplication(request);",
     "EncodedPathAuthBypassTest"),
]


def restore():
    (COPY / "backend/src/main/java/org/puma/auth/AuthFilter.java").write_text((FROZEN / "AuthFilter.java").read_text())
    (COPY / "backend/src/main/java/org/puma/auth/TokenService.java").write_text((FROZEN / "TokenService.java").read_text())


def run(label, tests):
    out = subprocess.run(
        ["mvn", "-o", "-B", "-f", "backend/pom.xml", "test", "-Dtest=" + tests, "-DfailIfNoTests=false"],
        cwd=COPY, capture_output=True, text=True, timeout=1200).stdout
    summary = [l.strip() for l in out.splitlines() if l.startswith("[INFO] Tests run:") and " -- in " in l]
    errors = [l.strip() for l in out.splitlines()
              if l.startswith("[ERROR]") and ("expected" in l or "必须" in l or "绕过" in l or "Tests run" in l)]
    builds = [l.strip() for l in out.splitlines() if "BUILD" in l]
    print("=" * 100)
    print("###", label)
    for l in summary:
        print("   ", l)
    print("   ", builds[-1] if builds else "(no BUILD line)")
    for l in errors[:14]:
        print("   ", l[:300])
    return out


if __name__ == "__main__":
    with LOG.open("w") as log:
        def emit(*args):
            print(*args)
            print(*args, file=log)
        for label, body, tests in REVERTS:
            restore()
            if body is not None:
                src = AF.read_text()
                assert CUR_PATH_LINE in src, "path() anchor missing in " + label
                AF.write_text(src.replace(CUR_PATH_LINE, body))
            out = run(label, tests)
            print("=" * 100, file=log)
            print("###", label, file=log)
            print(out[-4000:], file=log)
        # R4: TokenService, drop the round-2 strictness
        restore()
        ts = TS.read_text()
        a = "                || !claims.path(\"exp\").isNumber()\n                || !claims.path(\"iat\").isNumber()) {"
        b = "                || !claims.path(\"sub\").isTextual()) {"
        assert a in ts and "        if (subject.isBlank() || expiresAt <= nowSeconds" in ts
        ts = ts.replace(a, b).replace("        if (subject.isBlank() || expiresAt <= nowSeconds",
                                     "        if (expiresAt <= nowSeconds")
        TS.write_text(ts)
        out = run("R4 TokenService without isNumber()/isBlank()  [round-1 D3 state]", "TokenServicePropertyTest")
        print("=" * 100, file=log)
        print("### R4 TokenService without isNumber()/isBlank()", file=log)
        print(out[-6000:], file=log)
        restore()
        print("\nrestored the copy to the frozen revision; full log ->", LOG)
