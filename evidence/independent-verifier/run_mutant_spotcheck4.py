#!/usr/bin/env python3
"""Round 4 — spot-check the machine-generated mutation table, by hand.

For each mutant I take the *definition text from tools/mutants_api_sdk.py verbatim*, apply it to
the scratch copy evidence/independent-verifier/revert/, run the suite the table names, and compare
the failing test methods with the "最先失败的用例" column.

  MUT-BE-9   EmailPolicy: drop the MAX_EMAIL_LENGTH guard
  MUT-BE-17  TokenService: the printable-ASCII / forbidden-character check -> if (false)
  MUT-BE-22  TokenService: !isPlausibleCallerIdentity(subject) -> subject.isBlank()
  MUT-BE-23  TokenService: the domain-label rule -> if (false)
  MUT-BE-24  TokenService: final `return true;` -> `return domain.indexOf('.') > 0;`

Also (config A) instruments the new round-trip test to print how many accepted samples each
EmailPolicy configuration contributes — a config that accepts nothing makes the test look
stronger than it is.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COPY = ROOT / "revert"
FROZEN = ROOT / "r4_frozen"
TS = COPY / "backend/src/main/java/org/puma/auth/TokenService.java"
EP = COPY / "backend/src/main/java/org/puma/auth/EmailPolicy.java"
TEST = COPY / "backend/src/test/java/org/puma/auth/TokenServicePropertyTest.java"
LOG = ROOT / "r4_spotcheck.log"

MUTANTS = [
    ("MUT-BE-9", EP, "EmailPolicyPropertyTest,TokenServicePropertyTest",
     "if (email.isEmpty() || email.length() > MAX_EMAIL_LENGTH", "if (email.isEmpty()"),
    ("MUT-BE-17", TS, "TokenServicePropertyTest",
     "if (character < 0x21 || character > 0x7E || FORBIDDEN_IN_IDENTITY.indexOf(character) >= 0) {",
     "if (false) {"),
    ("MUT-BE-22", TS, "TokenServicePropertyTest",
     "if (!isPlausibleCallerIdentity(subject)", "if (subject.isBlank()"),
    ("MUT-BE-23", TS, "TokenServicePropertyTest",
     "if (label.isEmpty() || label.startsWith(\"-\") || label.endsWith(\"-\")) {", "if (false) {"),
    ("MUT-BE-24", TS, "TokenServicePropertyTest",
     "        return true;\n    }", "        return domain.indexOf('.') > 0;\n    }"),
]

ROUNDTRIP_ANCHOR = "                checked++;\n            }\n        }\n"
ROUNDTRIP_PRINT = ("                checked++;\n            }\n"
                   "            System.out.println(\"R4-ROUNDTRIP config=\" + config.name()"
                   " + \" cumulative=\" + checked);\n        }\n")


def restore():
    TS.write_text((FROZEN / "TokenService.java").read_text())
    EP.write_text((FROZEN / "EmailPolicy.java").read_text())
    TEST.write_text((FROZEN / "TokenServicePropertyTest.java").read_text())


def mvn(tests):
    return subprocess.run(
        ["mvn", "-o", "-B", "-f", "backend/pom.xml", "test", "-Dtest=" + tests, "-DfailIfNoTests=false"],
        cwd=COPY, capture_output=True, text=True, timeout=1500).stdout


def failing_methods(out):
    names = []
    for line in out.splitlines():
        match = re.search(r"\[ERROR\]\s+(\w+Test)\.(\w+):\d+", line)
        if match and match.group(0) not in names:
            names.append(match.group(0))
    return names


def main():
    with LOG.open("w") as log:
        def emit(text=""):
            print(text)
            print(text, file=log, flush=True)

        emit("### environment: copy=" + str(COPY) + "  frozen=" + str(FROZEN))

        # A: how much does each EmailPolicy config actually contribute?
        restore()
        text = TEST.read_text()
        assert ROUNDTRIP_ANCHOR in text, "round-trip anchor missing"
        TEST.write_text(text.replace(ROUNDTRIP_ANCHOR, ROUNDTRIP_PRINT, 1))
        out = mvn("TokenServicePropertyTest")
        emit("\n### A: per-config accepted-sample counts (instrumented round-trip test, pristine sources)")
        for line in out.splitlines():
            if "R4-ROUNDTRIP" in line:
                emit("   " + line.strip())

        # hand-applied mutants
        for mid, target, tests, old, new in MUTANTS:
            restore()
            source = target.read_text()
            assert old in source, f"{mid}: anchor not found"
            target.write_text(source.replace(old, new, 1))
            out = mvn(tests)
            summary = [l.strip() for l in out.splitlines() if l.startswith("[INFO] Tests run:") and " -- in " in l]
            builds = [l.strip() for l in out.splitlines() if "BUILD" in l]
            emit("\n" + "=" * 100)
            emit(f"### {mid}  (table says: see evidence/mutation-table.md)")
            for line in summary:
                emit("   " + line.replace("[INFO] ", ""))
            emit("   " + (builds[-1].replace("[INFO] ", "") if builds else "(no BUILD line)"))
            for name in failing_methods(out):
                emit("   FAILED: " + name)
            if "everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify" in "".join(failing_methods(out)):
                emit("   -> the ROUND-TRIP test is among the killers")
            else:
                emit("   -> the round-trip test did NOT fail under this mutant")

        restore()
        emit("\n### copy restored")


if __name__ == "__main__":
    main()
