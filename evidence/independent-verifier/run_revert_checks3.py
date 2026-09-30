#!/usr/bin/env python3
"""Round 3 — part E: does the armour (and the new sub-shape rule) really fail when reverted?

Everything happens in the scratch copy evidence/independent-verifier/revert/ — the real tree is
only read.  Reversions of the *frozen* revision (evidence/source-state.json, tree 5778238a…):

  R1  path() = raw getRequestURI()                        (round-1 root cause)
  R2  path() = normalize(raw getRequestURI())             (the intermediate revision)
  R3  path() = UrlPathHelper.getPathWithinApplication()   (decoded, no normalisation)
  R4  TokenService: drop the isNumber()/isBlank() strictness
  R5  isPlausibleCallerIdentity -> always true            (the whole N3 fix)
  R6  drop only the printable-ASCII loop
  R7  drop only the "domain contains a dot" rule
  R8  drop only the length guard + the '@' structure checks

Then part E2: the incremental-build experiment (stale target/classes).
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COPY = ROOT / "revert"
FROZEN = ROOT / "r3_frozen"
AF = COPY / "backend/src/main/java/org/puma/auth/AuthFilter.java"
TS = COPY / "backend/src/main/java/org/puma/auth/TokenService.java"
LOG = ROOT / "r3_revert.log"

PATH_LINE = "        return normalize(UrlPathHelper.defaultInstance.getPathWithinApplication(request));"
R1_BODY = ("        String p = request.getRequestURI();\n"
           "        return p.length() > 1 && p.endsWith(\"/\") ? p.substring(0, p.length() - 1) : p;")

PLAUSIBLE_GUARD = "        if (subject.isEmpty() || subject.length() > 320) {"
ASCII_LOOP = """        for (int index = 0; index < subject.length(); index++) {
            char character = subject.charAt(index);
            if (character < 0x21 || character > 0x7E) {
                return false;
            }
        }
"""
DOMAIN_RULE = ("        return domain.indexOf('.') > 0 && !domain.startsWith(\".\") && !domain.endsWith(\".\");")
AT_BLOCK = """        int at = subject.indexOf('@');
        if (at <= 0 || at != subject.lastIndexOf('@') || at == subject.length() - 1) {
            return false;
        }
"""


def restore():
    AF.write_text((FROZEN / "AuthFilter.java").read_text())
    TS.write_text((FROZEN / "TokenService.java").read_text())


def patch(text, old, new, label):
    assert old in text, f"anchor missing for {label}"
    return text.replace(old, new, 1)


def run(label, tests, cwd=COPY):
    out = subprocess.run(
        ["mvn", "-o", "-B", "-f", "backend/pom.xml", "test", "-Dtest=" + tests, "-DfailIfNoTests=false"],
        cwd=cwd, capture_output=True, text=True, timeout=1500).stdout
    summary = [l.strip() for l in out.splitlines() if l.startswith("[INFO] Tests run:") and " -- in " in l]
    compiled = [l.strip() for l in out.splitlines() if "Compiling" in l and l.strip().startswith("[INFO]")]
    msgs = [l.strip() for l in out.splitlines()
            if l.startswith("[ERROR]") and re.search(r"expected|必须|绕过|载荷|sub=", l)]
    builds = [l.strip() for l in out.splitlines() if "BUILD" in l]
    print("=" * 100)
    print("###", label)
    if compiled:
        print("    compile:", compiled[:2])
    for line in summary:
        print("   ", line)
    print("   ", builds[-1] if builds else "(no BUILD line)")
    for line in msgs[:10]:
        print("   ", line[:260])
    return out


REVERTS = [
    ("R1 path() = raw getRequestURI()  [round-1 root cause]", "path", R1_BODY, "EncodedPathAuthBypassTest"),
    ("R2 path() = normalize(raw getRequestURI())  [intermediate]", "path",
     "        return normalize(request.getRequestURI());", "EncodedPathAuthBypassTest"),
    ("R3 path() = decoded, no normalize()", "path",
     "        return UrlPathHelper.defaultInstance.getPathWithinApplication(request);",
     "EncodedPathAuthBypassTest"),
    ("R5 isPlausibleCallerIdentity -> always true  [whole N3 fix]", "ts", "PLAUSIBLE_ALL_TRUE",
     "TokenServicePropertyTest"),
    ("R6 drop only the printable-ASCII loop", "ts", "ASCII", "TokenServicePropertyTest"),
    ("R7 drop only the domain-contains-dot rule", "ts", "DOMAIN", "TokenServicePropertyTest"),
    ("R8 drop only the length guard + '@' structure checks", "ts", "AT", "TokenServicePropertyTest"),
]


def apply_revert(kind, token, body):
    if kind == "path":
        AF.write_text(patch(AF.read_text(), PATH_LINE, body, "path"))
        return
    text = TS.read_text()
    if body == "PLAUSIBLE_ALL_TRUE":
        text = patch(text, "    private static boolean isPlausibleCallerIdentity(String subject) {",
                     "    private static boolean isPlausibleCallerIdentity(String subject) {\n        return true;", "plausible")
    elif body == "ASCII":
        text = patch(text, ASCII_LOOP, "", "ascii loop")
    elif body == "DOMAIN":
        text = patch(text, DOMAIN_RULE, "        return true;", "domain rule")
    elif body == "AT":
        text = patch(text, PLAUSIBLE_GUARD, "        if (false) {", "length guard")
        text = patch(text, AT_BLOCK, "        int at = subject.indexOf('@');\n", "at block")
    TS.write_text(text)


def main():
    with LOG.open("w") as log:
        def emit(*args):
            print(*args)
            print(*args, file=log, flush=True)

        emit("### environment")
        emit("   copy:", COPY)
        emit("   frozen:", FROZEN)
        emit("   java:", subprocess.run(["java", "-version"], capture_output=True, text=True).stderr.splitlines()[0])

        restore()
        subprocess.run(["rm", "-rf", str(COPY / "backend/target")], check=False)
        emit("\n### baseline: frozen revision, clean target")
        run("baseline (clean)", "EncodedPathAuthBypassTest,TokenServicePropertyTest")

        for label, kind, body, tests in REVERTS:
            restore()
            apply_revert(kind, None, body)
            run(label, tests)

        # E2 -----------------------------------------------------------------
        emit("\n" + "#" * 100)
        emit("### E2 incremental-build experiment (does a stale target/classes lie?)")
        restore()
        subprocess.run(["rm", "-rf", str(COPY / "backend/target")], check=False)
        run("E2.0 clean build of the frozen revision (armour)", "EncodedPathAuthBypassTest")

        emit("\n--- E2.1 break the source, but keep its mtime OLDER than the compiled class ---")
        AF.write_text(patch(AF.read_text(), PATH_LINE, R1_BODY, "path"))
        subprocess.run(["touch", "-d", "2000-01-01 00:00:00", str(AF)], check=False)
        out = run("E2.1 source broken + old mtime -> incremental mvn test", "EncodedPathAuthBypassTest")
        emit("   [interpretation] green here while the source is broken == maven did not recompile == false green")

        emit("\n--- E2.2 same broken source, mtime now (forces recompile) ---")
        subprocess.run(["touch", str(AF)], check=False)
        run("E2.2 source broken + fresh mtime -> incremental mvn test", "EncodedPathAuthBypassTest")

        emit("\n--- E2.3 restore the FIXED source but give it an OLD mtime (broken class stays in target) ---")
        AF.write_text((FROZEN / "AuthFilter.java").read_text())
        subprocess.run(["touch", "-d", "2000-01-01 00:00:00", str(AF)], check=False)
        run("E2.3 source fixed + old mtime -> incremental mvn test", "EncodedPathAuthBypassTest")
        emit("   [interpretation] red here while the source is fixed == FALSE RED (round-2 symptom)")

        emit("\n--- E2.4 identical fixed source, fresh mtime ---")
        subprocess.run(["touch", str(AF)], check=False)
        run("E2.4 source fixed + fresh mtime -> incremental mvn test", "EncodedPathAuthBypassTest")

        restore()
        emit("\n### copy restored to the frozen revision")


if __name__ == "__main__":
    main()
