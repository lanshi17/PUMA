#!/usr/bin/env python3
"""R6B 影子工程对照实验：在**副本**上复现交付者自报的三条缺陷的 RED 机制。

绝不改真文件：所有编辑都发生在 evidence/independent-verifier/r6b_work/shadow2_run/ 下的副本里。
用法: r6b_shadow_experiments.py <case>
  case = base | rollback | forget | dejti_alone | dejti_mut15 | pristine_mut15
"""
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path("/home/lanshi/Projects/Applications/Web/PUMA")
W = ROOT / "evidence/independent-verifier/r6b_work"
BASE = W / "shadow2_base"
RUN = W / "shadow2_run"
CASE = sys.argv[1]

BACKEND_SRC = BASE / "backend/src"
MAIN = "backend/src/main/java/org/puma/auth"
TEST = "backend/src/test/java/org/puma/auth"


def fresh():
    if RUN.exists():
        shutil.rmtree(RUN)
    shutil.copytree(BASE, RUN, symlinks=True)


def edit(relative, old, new, expect=1):
    path = RUN / relative
    text = path.read_text(encoding="utf-8")
    n = text.count(old)
    assert n == expect, f"{relative}: 期望 {expect} 处，实际 {n} 处 :: {old[:60]!r}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def run(sel):
    cmd = ["mvn", "-o", "-B", "-f", str(RUN / "backend/pom.xml"), "test"]
    if sel:
        cmd += [f"-Dtest={sel}"]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out = proc.stdout
    m = re.findall(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)$", out, re.M)
    totals = m[-1] if m else ("?", "?", "?", "?")
    fails = re.findall(r"^\[ERROR\]   (\S+):\d+", out, re.M)
    print(f"  exit={proc.returncode}  totals={totals}")
    for f in fails[:6]:
        print(f"    FAILED: {f}")
    return proc.returncode, out


print(f"===== case={CASE} =====")
fresh()

if CASE == "base":
    pass
elif CASE == "rollback":
    # 自报缺陷①：去掉 noRollbackFor，失败尝试计数应被事务回滚吞掉 → 计数用例必须变红
    edit(f"{MAIN}/ChallengeService.java",
         "@Transactional(noRollbackFor = ApiException.class)", "@Transactional")
elif CASE == "forget":
    # 自报缺陷②：把"吊销后整批删台账"的旧写法加回去 → 结构性回归用例必须变红
    edit(f"{MAIN}/TokenLedger.java",
         "    /** Outstanding (unexpired) tokens of one mailbox. */",
         "    /** R6B 复现用：整批删掉某邮箱的台账行（交付者已删掉的旧写法）。 */\n"
         "    @Transactional\n"
         "    public void forget(String subject) {\n"
         "        if (!enabled()) {\n"
         "            return;\n"
         "        }\n"
         "        repository.deleteAll(repository.findBySubjectAndExpiresAtAfter(subject, Instant.EPOCH));\n"
         "    }\n\n"
         "    /** Outstanding (unexpired) tokens of one mailbox. */")
    edit(f"{MAIN}/RevocationStore.java",
         "        // Deliberately *no* \"forget every row of this mailbox\" here.",
         "        ledger.forget(subject); // R6B RED 演练：旧写法\n"
         "        // Deliberately *no* \"forget every row of this mailbox\" here.")

# 自报缺陷③：把 D3 载荷里的 jti 去掉（还原"空断言"的现场）
DEJTI = ", \\\"jti\\\":\\\"crafted-claims\\\""
if CASE in ("dejti_alone", "dejti_mut15"):
    p = RUN / f"{TEST}/TokenServicePropertyTest.java"
    text = p.read_text(encoding="utf-8")
    n = text.count(",\\\"jti\\\":\\\"crafted-claims\\\"")
    assert n == 4, f"jti 载荷出现 {n} 次（期望 4）"
    text = text.replace(",\\\"jti\\\":\\\"crafted-claims\\\"", "")
    p.write_text(text, encoding="utf-8")
    print(f"  已从 D3 载荷里删掉 {n} 处 jti")

if CASE in ("dejti_mut15", "pristine_mut15"):
    # 手工应用 MUT-BE-15：exp 类型检查失效
    edit(f"{MAIN}/TokenService.java", '|| !claims.path("exp").isNumber()', "|| false")

sel = sys.argv[2] if len(sys.argv) > 2 else "TokenServicePropertyTest,MailboxOwnershipTest,TokenRevocationTest"
code, out = run(sel)
(RUN / "last_run.log").write_text(out, encoding="utf-8")
sys.exit(0 if code != 0 else 1)  # 刻意反转：这里非零退出 = 变红 = 符合预期
