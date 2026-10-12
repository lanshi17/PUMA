#!/usr/bin/env python3
"""Round 5 — focused checks of the N10/N11 remediation, by hand, in the scratch copy.

1. per-config accepted-sample counts of the new round-trip test (pristine sources)
2. MUT-BE-25 (verifier forbids '+')  -> which test fails first?
3. MUT-BE-26 (verifier forbids ''')  -> which test fails first?
4. EM1 realistic: EmailPolicy student-label match broken -> which assertion fires?
5. EM2 synthetic: make one config's candidate pool impossible -> does the per-config
   "must have samples" assertion (N10) actually fire?
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COPY = ROOT / "revert"
FROZEN = ROOT / "r5_frozen"
TS = COPY / "backend/src/main/java/org/puma/auth/TokenService.java"
EP = COPY / "backend/src/main/java/org/puma/auth/EmailPolicy.java"
TEST = COPY / "backend/src/test/java/org/puma/auth/TokenServicePropertyTest.java"
LOG = ROOT / "r5_spotcheck.log"

FORBIDDEN_OLD = '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\\";'
FORBIDDEN_PLUS = '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\\+";'
FORBIDDEN_APOS = '    private static final String FORBIDDEN_IN_IDENTITY = "<>\\";:,()[]\\\\\'";'

COUNT_ANCHOR = "            int accepted = 0;\n"
COUNT_PRINT = ("            int accepted = 0;\n"
               "            int before = total;\n")
AFTER_LOOP = "            assertThat(accepted)\n"
AFTER_LOOP_PATCH = ("            System.out.println(\"R5-ROUNDTRIP config=\" + config.name()"
                    " + \" accepted=\" + accepted);\n"
                    "            assertThat(accepted)\n")


def restore():
    TS.write_text((FROZEN / "TokenService.java").read_text())
    EP.write_text((FROZEN / "EmailPolicy.java").read_text())
    TEST.write_text((FROZEN / "TokenServicePropertyTest.java").read_text())


def mvn(tests):
    return subprocess.run(
        ["mvn", "-o", "-B", "-f", "backend/pom.xml", "test", "-Dtest=" + tests, "-DfailIfNoTests=false"],
        cwd=COPY, capture_output=True, text=True, timeout=1500).stdout


def failing(out):
    seen = []
    for line in out.splitlines():
        match = re.search(r"\[ERROR\]\s+(\w+Test)\.(\w+):(\d+)", line)
        if match and match.group(0) not in seen:
            seen.append(match.group(0))
    return seen


def messages(out):
    return [l.strip().replace("[ERROR] ", "") for l in out.splitlines()
            if l.startswith("[ERROR]") and "Test." in l]


def main():
    with LOG.open("w") as log:
        def emit(text=""):
            print(text)
            print(text, file=log, flush=True)

        # 1: per-config counts
        restore()
        text = TEST.read_text()
        assert AFTER_LOOP in text
        TEST.write_text(text.replace(AFTER_LOOP, AFTER_LOOP_PATCH, 1))
        out = mvn("TokenServicePropertyTest")
        emit("### 1. per-config accepted samples (instrumented, pristine sources)")
        for line in out.splitlines():
            if "R5-ROUNDTRIP" in line:
                emit("   " + line.strip())
        emit("   " + next((l.strip().replace("[INFO] ", "") for l in out.splitlines() if "Tests run:" in l and "-- in" in l), "?"))

        # 2/3: MUT-BE-25 / 26
        for mid, old, new, note in (
                ("MUT-BE-25", FORBIDDEN_OLD, FORBIDDEN_PLUS, "verifier forbids '+'"),
                ("MUT-BE-26", FORBIDDEN_OLD, FORBIDDEN_APOS, "verifier forbids apostrophe")):
            restore()
            src = TS.read_text()
            assert old in src, mid + ": anchor missing"
            TS.write_text(src.replace(old, new, 1))
            out = mvn("TokenServicePropertyTest")
            emit("\n" + "=" * 100)
            emit(f"### {mid} ({note})")
            for line in [l.strip().replace("[INFO] ", "") for l in out.splitlines()
                         if l.startswith("[INFO] Tests run:") and "-- in" in l]:
                emit("   " + line)
            emit("   " + next((l.strip().replace("[INFO] ", "") for l in out.splitlines() if "BUILD" in l), "?"))
            for name in failing(out):
                emit("   FAILED: " + name)
                if "everyMailboxThePolicyAcceptsRoundTrips" in name:
                    emit("   -> killed BY THE ROUND-TRIP TEST")

        # 4: realistic policy regression - student-label match broken
        restore()
        ep = EP.read_text()
        candidate_anchors = [l for l in ep.splitlines() if "student" in l.lower() and "return" in l]
        emit("\n" + "=" * 100)
        emit("### 4. EM1: EmailPolicy student-label match broken (realistic policy narrowing)")
        emit("   candidate return lines: " + " || ".join(a.strip() for a in candidate_anchors[:3]))
        patched = False
        for anchor in candidate_anchors:
            if "startsWith" in anchor or "anyMatch" in anchor or "prefix" in anchor.lower():
                ep2 = ep.replace(anchor, anchor.split("return")[0] + "return false;", 1)
                if ep2 != ep:
                    EP.write_text(ep2)
                    patched = True
                    emit("   patched: " + anchor.strip())
                    break
        if patched:
            out = mvn("TokenServicePropertyTest")
            for line in [l.strip().replace("[INFO] ", "") for l in out.splitlines()
                         if l.startswith("[INFO] Tests run:") and "-- in" in l]:
                emit("   " + line)
            emit("   " + next((l.strip().replace("[INFO] ", "") for l in out.splitlines() if "BUILD" in l), "?"))
            for msg in messages(out)[:4]:
                emit("   " + msg[:220])
        else:
            emit("   (no anchor found - skipped)")

        # 5: synthetic empty config
        restore()
        text = TEST.read_text()
        assert "            for (String candidate : candidates) {\n" in text
        text2 = text.replace("            for (String candidate : candidates) {\n",
                             "            java.util.List<String> effective = config.name().startsWith(\"关闭\")\n"
                             "                    ? java.util.List.of(\"a@b\") : candidates;\n"
                             "            for (String candidate : effective) {\n", 1)
        assert text2 != text
        TEST.write_text(text2)
        out = mvn("TokenServicePropertyTest")
        emit("\n" + "=" * 100)
        emit("### 5. EM2 synthetic: one config's pool made impossible (must trip the N10 per-config assertion)")
        for line in [l.strip().replace("[INFO] ", "") for l in out.splitlines()
                     if l.startswith("[INFO] Tests run:") and "-- in" in l]:
            emit("   " + line)
        emit("   " + next((l.strip().replace("[INFO] ", "") for l in out.splitlines() if "BUILD" in l), "?"))
        for msg in messages(out)[:4]:
            emit("   " + msg[:260])

        restore()
        emit("\n### copy restored")


if __name__ == "__main__":
    main()
