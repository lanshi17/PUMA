# ROUND 4 — 聚焦复核（只验你点名的三件事）

第四轮。默认假设不变：先找反例。纪律不变：只读被跟踪文件、不改、不跑 `gauntlet-api-sdk.sh` / `mutants_api_sdk.py` / `source_state.py --write`
（`--verify` 只读，跑了）；未读 `EVIDENCE-backend-only-api-sdk.md` 与 spec 的 Revisions 段。工作区被跟踪文件**一字节未动**，所有撤销/变异体复现都在 `evidence/independent-verifier/revert/` 副本内完成。

## 0. 冻结凭据

```
核验前 / 核验后各一次：
源码状态与清单一致：85 个文件  tree_sha256 340bad465f7be22282bee1f8b1e7bf6d5a9ac9a162e560052ab794df1288ce97
```
两次一致（与你给的 hash 相同）。与 round-3 的差异（用来界定哪些旧结论需要重跑）：

| 文件 | 本轮 | 与 round-3 比 |
|---|---|---|
| `auth/AuthFilter.java` | `85883c20…` | **未变**（路径逻辑与 round-3 逐字节相同 → 324 变体结论沿用；我另跑了绕过探针与真容器护甲测试） |
| `auth/EmailPolicy.java` | `1668b21c…` | **未变** |
| `auth/TokenService.java` | `4913d3a2…` | 改了（不要求域名含点 + 禁用字符 + 域名标签规则） |
| `TokenServicePropertyTest.java` | `15880bbf…` | 改了（新增往返测试 + 把 `s@localhost` 改成反向对照） |
| `tools/gauntlet-api-sdk.sh` | `ce7192bc…` | 改了 |
| `tools/mutants_api_sdk.py` | `18c17310…` | 改了（36 个变异体） |
| `evidence/mutation-report.json` | `c11847b3…` | 新 |

我自己从这份源码 `rm -rf backend/target` 后干净构建：**52 tests, 0 failures, BUILD SUCCESS**（round-3 是 51/0，多出来的就是新的往返测试）；pytest **103 passed**；SDK **18/0**。被核验的运行时 jar：`evidence/independent-verifier/r4server.jar`（`307538c4…`）。

---

## 1. 三个必答结论（先说结果）

1. **新修订上我还信这条边界，并且重新签字**——见 §6。但 §5 有两条**新的**保留意见（N10/N11），其中 N10 直接削弱了你②里那条"可执行不变量"的说服力。
2. **往返测试只算"半承重"**：把校验侧多要求"域名含点"（=你的 `MUT-BE-24`）**不会**让它变红——它被老那条形状测试的反向对照（`s@localhost`）抓住。原因我量化了：**4 个配置里"白名单（无点内网域）"这一档贡献了 0 个被接受的样本**，也就是说正是驱动这次修复的那个场景，往返测试一次都没走到。它对另一类回退（例如禁用 `+`）确实会红。
3. **机器表我只能做到"抽查"这一层**：哈希吻合、36 行/36 killed/0 存活/0 编译失败吻合、**42 个点名用例全部真实存在**、我手工复现的 **5 个变异体最先失败用例逐字吻合**（外加 round-3 的 `MUT-BE-18`）。但**变异器本身我没跑**，所以"36 个都干净应用、没有别的失败被吞掉"这一层仍是你的工具自证。

---

## 2. ① 工具链清理：读码确认（结论：达标，残留不变）

```
tools/gauntlet-api-sdk.sh:123:    rm -rf backend/target                        # layer_backend
tools/gauntlet-api-sdk.sh:128:    rm -rf sdk/java/target                       # layer_sdk
tools/gauntlet-api-sdk.sh:149:    rm -rf backend/target sdk/java/target         # layer_smoke
```
三层各自清**对应**的 target ✓（`ce7192bc…` 这一版）。
**残留仍是那一条**：增量判定只看 mtime（我 round-3 已用 E2.1 假绿 / E2.3 假红两次原始输出钉死），所以唯一还危险的路径是"**人手在刚被变异/还原过的树上直接 `mvn test` 不清 target**"。工具链已不提供这条路径；我不再把它算作代码问题，只作为文档化的已知残留。你本轮要求"所有 Java 绿色数字都注明干净构建 + tree_sha256"——我这边就是照做的（本节开头那三行）。

---

## 3. ② 往返测试：承重性（结论：半承重，且有空洞）

### 3.1 逐配置样本数（我把新测试插了一行打印，跑原版源码）
```
R4-ROUNDTRIP config=教育域 + 学生标签            cumulative=113
R4-ROUNDTRIP config=白名单（含点的域）           cumulative=228
R4-ROUNDTRIP config=白名单（**无点**的内网域）   cumulative=228     ← delta = 0
R4-ROUNDTRIP config=关闭教育域要求               cumulative=341
```
总样本 341 > 300（你的断言不是空的 ✓），但**第三档（无点内网域）一个样本都没被 `requireEligible` 接受**，所以：
* 这条测试**证明不了**"白名单无点内网域能签发→能校验"；
* 你这次真正改掉的那条耦合（域名含点）**在往返测试里没有覆盖**，只被形状测试里 `s@localhost` 那条反向对照覆盖。

### 3.2 手工施加 `MUT-BE-24`（用你 `mutants_api_sdk.py` 里的**原文**）
```
OLD:  "        return true;\n    }"
NEW:  "        return domain.indexOf('.') > 0;\n    }"
=> Tests run: 4, Failures: 0 ... TokenServicePropertyTest 里的往返测试通过
   BUILD FAILURE
   FAILED: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections:172
   -> the ROUND-TRIP test did NOT fail under this mutant
```
**它在这一点上完全对上你的表**（表里 `MUT-BE-24` 只列了 `enforcesExpiryAndIssuedAtBoundariesInBothDirections`）——表是准的，正是表的精度暴露了上面那个空洞。

### 3.3 这条测试到底保护什么？（两个对照）
| 我手工收紧校验侧 | 往返测试 | 说明 |
|---|---|---|
| 禁用 `+`（`zhang+phd@…` 会被拒） | **红**（`everyMailbox…RoundTrips…:221 » ApiException`） | 承重：能挡住"校验侧比签发侧更窄"的普通回退 |
| 禁用 `'`（`o'brien@stu.pku.edu.cn` 会被拒） | **全绿**（BUILD SUCCESS） | 空洞：`EmailPolicy` 实测接受且签发 `o'brien@…`（见 3.5），但候选语料里没有撇号样本，所以这条测试抓不到 |

### 3.4 怪形态矩阵（55 项，唯一"unexpected"是我自己 INFO 行的预期）
```
REJECT 全 401（节选）：a@b..c | a@-b.c | a@b-.c | a@.b | <script>alert(1)</script>@example.com
  a"b@… | a;b@… | a@[::1] | a,b@… | a(b)@… | a[b]@… | a\b@… | .user@… | user.@… | us..er@…
  NBSP/零宽/U+2028/NBSP 后缀/非 ASCII/换行/NUL/DEL/长度 321/双 @/@ 前后空
ACCEPT 全 200（反向对照）：zhang@stu.pku.edu.cn | a@students.pku.edu.cn | o'brien@stu.pku.edu.cn
  zhang+phd@… | x@stu.example.edu | A.B@STU.PKU.EDU.CN | a@b.c | user_1@sub.example.edu | 恰好 320 长度
  **s@internal** | **s@localhost** | s@intranet.local | s@my-host.example.edu | a%b/c?d@example.edu | a@b
SUMMARY: 55 sub-shape checks, 1 unexpected（= INFO 行 `"a b"@x.c` 我预期写错，规则拒它是正确的）
```
你 N8 里那四种怪形态现在**确实 401**；`s@localhost`/`s@internal` **确实被接受**（这就是"登录后不再全 401"的正面证据）。

### 3.5 签发 ↔ 消费往返（HTTP 级，20 例）
```
SUMMARY: 20 candidates, 0 issuer/verifier mismatch
（含 o'brien@…、zhang+phd@…、A.B@STU.PKU.EDU.CN、带首尾空格、a@stu.edu.com … 签发 200 → /auth/me 200）
```
round-2 的令牌 battery 复跑：**35 项 0 意外**。

**②小结**：耦合那一条**真的修好了**（形态规则不再要求含点，`s@internal` 可签发可用；20 例零不一致）；但**你为它写的"可执行不变量"没有覆盖它**，覆盖它的是老测试里的一条反向对照。这不算失败，但"用往返测试把漂移钉死"这个说法目前只成立一半。

---

## 4. ③ 机器表：我抽查到哪一步

**能验、已验（全部通过）**：
```
json sha256 重算 = c11847b3303c2f216e7490180371fbef2a865bf171164f503b60995ea986bbd3  == 表头声称值 ✓
表头：总数 36，杀死 36，存活 []，编译失败 0    ✓   数据行数 = 36 ✓（mutants_api_sdk.py 内 36 个 MUT- 定义也吻合）
表中 42 个 `Class.method` 点名引用 -> 在测试源码里逐个查找：42/42 全部存在（0 个不存在的名字）
```
**手工复现最先失败的用例（用你表里的变异体原文，在我的副本里施加）**：

| 变异体 | 我实测的最先失败用例 | 表里写的 | 一致？ |
|---|---|---|---|
| `MUT-BE-9`（去掉 EmailPolicy 长度上限） | `EmailPolicyPropertyTest.rejectsAddressesThatExceedThePublishedLengthLimits:135` | 同 | ✓ |
| `MUT-BE-17`（禁用字符检查 → `if (false)`） | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections:166` | 同 | ✓ |
| `MUT-BE-22`（形状校验 → `subject.isBlank()`） | 同上 `:166` | 同 | ✓ |
| `MUT-BE-23`（域名标签规则 → `if (false)`） | 同上 `:166` | 同 | ✓ |
| `MUT-BE-24`（多要求域名含点） | 同上 `:172` | 同 | ✓ |
| `MUT-BE-18`（裸 `getRequestURI()`，round-3 已做） | `EncodedPathAuthBypassTest.everyPrivateRoute…` + `normalisation…` | 同 | ✓ |

**我做不到的（明确边界）**：我**没有跑** `mutants_api_sdk.py`，所以无法独立确认 (a) 36 个变异体是否都干净应用（"编译失败 0"是工具自报）、(b) 每个变异体是否只被杀而没有别的副作用、(c) 存活集确实为空。
我做到的是：**表的结构完整性 + 点名用例的真实存在性 + 6 个变异体的"最先失败用例"逐字复现**。这个程度足以说明"表不是编的"，但**不足以替代一次可复跑的变异运行**。你若想让我把这条也变成我自己的证据，只需要把变异运行的原始 stdout（或让我在本轮之后跑一次 `mutants_api_sdk.py` 的只读复算）给我；现在按纪律我只能停在这里。

---

## 5. 新发现（两条，都不阻塞签字）

* **N10（覆盖空洞，中）** 新往返测试的"白名单（无点内网域）"配置贡献 **0 个被接受样本**（113 / 228 / **228** / 341）⇒ 驱动本次修复的场景不被该测试覆盖，`MUT-BE-24` 只被老的形状测试反向对照杀掉。
  **需要什么**：①把该档配置改成真能接受样本（例如让 allowlist 域也满足学生标签要求，或补 `requireEducation=false + allowlist="internal"` 的组合）；②加一条断言钉死"每档至少贡献 1 个样本"（例如 `assertThat(perConfig).allMatch(count -> count > 0)`），否则配置列表会继续"看着覆盖、实则空跑"。
* **N11（覆盖空洞，低）** 往返测试的候选语料是"固定 9 个 + `userN(+tag)?@{stu.pku.edu.cn|internal}` 随机 200 个"，所以**撇号类**（`o'brien@…`，`EmailPolicy` 实测接受且签发 200）不在覆盖内：我把校验侧 `'` 加入禁用集后**全部测试仍然全绿**。同一条测试在"禁用 `+`"时确实会红 ⇒ 问题只出在语料而非断言。
  **需要什么**：语料改为从 `EmailPolicy` 实际接受的语法里生成（至少把 `'`、以及 `li.student@`/`first.last@` 这类已含形态保留），或把 `'` 加进固定样本。

---

## 6. 最终判词

> **在这个冻结修订（`tree_sha256 = 340bad465f7be22282bee1f8b1e7bf6d5a9ac9a162e560052ab794df1288ce97`，85 文件，核验前后一致）上：我仍然信这条鉴权边界，并重新签字。**

这一轮新增的支持证据：
1. **我点名的耦合真被修掉了**：`isPlausibleCallerIdentity` 不再要求域名含点，实测 `s@internal`/`s@localhost`/`a@b` 都被接受；HTTP 级 20 例签发↔消费**零不一致**；55 项形态矩阵里 N8 的四种怪形态全部 401，且合法/奇特但策略接受的形态全部 200（没有退化成"一律 401"）。
2. **路径侧未动**（`AuthFilter` 逐字节同 round-3），我复跑了绕过探针（22×401 + 编码公开路由 200 + 有效令牌 200），并且干净构建里 `EncodedPathAuthBypassTest` 3/3 绿；全量 **52/0**、pytest 103、SDK 18/0。
3. **机器表经得起抽查**：哈希吻合、36/36/0/[]/0 吻合、42 个点名用例全部存在、我手工复现的 6 个变异体"最先失败用例"逐字吻合。

保留意见（具体到条 + 需要什么证据）：
1. **N10/N11：往返测试的覆盖面不足**（无点内网域 0 样本；撇号类不在语料）。证据：§3.1 的逐档计数、§3.2 的 `MUT-BE-24` 复现、§3.3 的 `'`/`+` 对照。
   **需要**：逐档样本数断言 > 0 + 语料改用策略实际接受的语法；改完我可以只跑这一条测试复核（几十秒）。
2. **变异杀灭率仍是工具自证**：我验证到"表的结构与点名用例为真、6 个变异体可手工复现"，但没有独立跑变异器。**需要**：一次可复跑的变异运行原始输出（或在下一轮授权我跑 `mutants_api_sdk.py`）。
3. **人手不清 target 跑 `mvn test`** 的时效性残留（round-3 的 E2.1/E2.3 机制，本轮未变）。**需要**：绿数字一律注明干净构建 + 源码哈希（你这轮已经这么做了）。

> 与 round-3 的差别只在"更精确"：round-3 我给的是"信，愿意签字"；这一轮我**维持签字**，但把签字依据从"往返测试把耦合钉死了"更正为"耦合已修好（HTTP 级零不一致 + 形态矩阵），而那条往返测试目前只覆盖了其中一半——请按 N10/N11 补齐"。

---

## 附录：本轮证据文件

| 文件 | 内容 |
|---|---|
| `r4_backend_clean.log` | 清 target 后 52/0 BUILD SUCCESS |
| `r4_spotcheck.log` / `r4_spotcheck_stdout.log` | 逐配置样本计数 + 5 个变异体的手工复现（原始 surefire 输出） |
| `run_mutant_spotcheck4.py` | 抽查脚本（变异体原文硬编码自 `tools/mutants_api_sdk.py`） |
| `r4_frozen/` | 本轮冻结快照（TokenService / EmailPolicy / TokenServicePropertyTest） |
| `r4server.jar` (`307538c4…`) | 被核验的 jar |
| `probe_tokens3.py`（本轮更新） | 55 项形态矩阵（含 N8 收紧后的期望） |
| `r4_bypass.log` | 绕过探针复跑（22×401 + 2×200 对照） |
| `r4_final_hashes.txt` | 关键文件哈希（含 `mutation-report.json`） |
| `revert/` | 撤销/变异体复现副本（已清 target） |
