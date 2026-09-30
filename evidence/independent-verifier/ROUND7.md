# 第 7 轮（R7）窄复验报告 —— 启动自述两行 + coverage 基线 + 两条新变异体 + 凭据收口

**验证者**：独立验证者（R6B–R6F 的同一人）
**被验证修订**：**113 文件** / `tree_sha256 = c36918ee900ad3a3b7953a44d5c48adc385647a7299b2e84eb704ae6c43e1ac0`（另钉 13 个检查器脚本哈希）
**参照修订**：R6F 的 `65819c64…`（111 文件）
**验证时间**：2026-09-30 12:07 → 12:25（+08:00）
**产物**：`evidence/independent-verifier/r7_*`（清单见 §8）

---

## 0. 判词

> ## 你要验的四件事我都独立跑过：**两行自述确实把"配了没生效"摆到了日志里；coverage 三条分支、变异表、98/24/103、60/60、13/13 705 s 全部核到原始输出且可复现。没有"阻塞收口"的发现。**
>
> 但有 **5 处你把话说过了 / 说错了**，以及 **3 条我亲手打到的边界**，逐条如下。

### 0.1 你说过头的（按重要性）

| # | 你的说法 | 我的实测 | 严重度 |
|---|---|---|---|
| 1 | "`mode` 的凭据脱敏是按名字判的边界**已写进 §18.3**" | **§18.1 只正面写了"凭据（名字里带 secret/password/apikey）只报 (set)"，§18.3 四条里没有一条讲这个边界**。我全仓库 grep「名字里不含/名字判据/放进…键」= 0 命中 | 低（补一句话即可） |
| 2 | "`--self-test` **不再依赖 diff**" | 负控的**目标**不再来自 diff ✓，但 `main()` 仍先算 `changed_lines(base)`：`--self-test --base deadbeef…` → **rc=2 死在 git diff**，负控根本没跑 | 低（措辞） |
| 3 | "新表**前 58 行**与旧表逐字节相同" | 前 58 个**数据行**相同 ✓；前 58 **行**不同 —— 第 3 行（报告 sha `b6fb06d3…`→`d038be07…`）与第 5 行（58→60）本来就该变 | 低（措辞） |
| 4 | "vacuous 与边界写错用 `git diff --name-only <base> -- pipeline` 区分" | 判据只看得见**已跟踪**文件 ⇒ **新增一个未跟踪的 `pipeline/puma/*.py` 会被判 vacuous（rc=0，静默跳过覆盖）**；而**只改跟踪中的测试文件**反而 rc=2 点名它（其实不是边界错误） | **中**（判据两头都不准，见 §3.2） |
| 5 | "`git log --all -S` 无命中，凭据从未进 git 历史"（CREDENTIAL §4 存档段） | 我实测 `-S'sk-83f562'` = **2 个提交**、`-S'sk-ws-'` = **3 个提交**，路径全是 `evidence/**` 文档里的**遮盖提及**（无配置/源码路径）。你自己在 §2 已经更正过这句 ✓，但 §4 存档段仍留着旧输出 | 低（已在 §2 更正，只需给 §4 加一句"已被 §2 取代"） |

### 0.2 我打到的边界（都写清严重度）

| # | 边界 | 实测证据 | 严重度 |
|---|---|---|---|
| A | **脱敏按名字、不按值**：凭据形状的值放进"名字里没有 `secret/password/credential/apikey`"的键 → **原文进日志**。真实例子：`PUMA_AUTH_OWNERSHIP_SMTP_USERNAME`（2 处）、`SMTP_PASSWD`（拼错 `PASSWORD`！1 处）、`OIDC_CLIENT_TOKEN`（`token` 不在判据里）、`SMTP_HOST` 里带 `smtp://user:密钥@host` | 8 个 marker，见 §2.2 | **中**（唯一真实泄露通道；但要求运维把凭据放进不带凭据词的键） |
| B | **值里的换行会在日志里制造"新行"**（日志伪造/污染日志解析） | `FAKE-INJECTED-LOG-LINE-MARKER` 出现 3 次，且其中一次**出现在行首**，见 §2.3 | 低-中（需能改配置） |
| C | **类型不匹配时 Spring 自己会把值原文吐出来**（两行脱敏管不到）：`PUMA_AUTH_TOKEN_TTL_DAYS=sk-live-TTL-VALUE` → 失败文本里出现 2 次 | §2.4 | 低 |

### 0.3 收口建议（一句话）：**R7 可以收口**；建议顺手补三处一行的东西 —— §18.3 加"名字判据"那句、`.tmp/env-before-delete.txt` 删掉（里面是**旧密钥明文备份**）、coverage 的 vacuous 判据加一句 `git ls-files --others --exclude-standard -- pipeline/puma`。

---

## 1. 冻结自证与归因

```
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：113 个文件  tree_sha256 c36918ee900ad3a3b7953a44d5c48adc385647a7299b2e84eb704ae6c43e1ac0
EXIT=0
```

13 个工具哈希我**不靠 `--verify`、自己逐个 sha256**（`r7_tool_hashes.txt`）：

```
  ✅ tools/capture_parse_inputs.py 8ef8355eb4346170   ✅ tools/gauntlet.sh             6ca9904902b6181b
  ✅ tools/citation_probe.py       e9a2f98cc253a183   ✅ tools/manual_mutants.py       4fb3993da52724a9
  ✅ tools/coverage_changed_lines.py dec46f6596e83939 ✅ tools/mutants_api_sdk.py      205e9aaf2b37bccd
  ✅ tools/evidence_fit_probe.py   148c2d8e1b475653   ✅ tools/mutate_contract_clause.py f00cb4298f75b8ac
  ✅ tools/gauntlet-api-sdk.sh     87851ce9a7cfc1c7   ✅ tools/mutate_parse_js.py      dfab477cbba85d99
  ✅ tools/secret_scan.py          102e9972aac347ed   ✅ tools/source_state.py         018e2c3d58769436
  ✅ tools/test_parse_js.mjs       a9a865d08a338a36
13（13）个工具哈希全部一致 ✅
```

`docs/openapi/puma-v1.json` 仍 `64669c2d…` ✓（未变）。源码相对 R6F 只多了 `AuthConfigReport.java` + `AuthConfigReportTest.java`、改了 `tools/coverage_changed_lines.py` + `tools/mutants_api_sdk.py` + `.env.example` + 文档（见 §5 的哈希与 mtime 对照）。

**一个我顺手发现的结构性事实**：`evidence/source-state.json` 里 `head_commit_for_context` 随提交**漂移**，而这正是 coverage 兜底基线的来源（见 §3.3）。

| 提交 | 冻结记录 | `head_commit_for_context` | 提交时间 |
|---|---|---|---|
| `e5f7269`（交付） | 111 / `65819c64` | `79bfab4…` | 09:38:30 |
| `c79682d` | 111 / `65819c64` | `79bfab4…` | 09:38:49 |
| `6305f53`（R7 前的 HEAD） | 111 / `65819c64` | `79bfab4…` | 09:46:15 |
| `17688c0`（R7 功能） | **113 / `c36918ee`** | **`6305f534…`** | 11:17:29 |
| `HEAD = 165c5fc` | 113 / `c36918ee` | `6305f534…` | 11:28:38 |

⇒ 你那条"gauntlet 实际基线是 `79bfab4`（= 已提交冻结记录的 `head_commit_for_context`）"**在 gauntlet 跑的那一刻成立**（当时 HEAD=`6305f53`，它的记录写的是 `79bfab4`），`evidence/gauntlet-logs/coverage.log:17` 原文就是 `基线：79bfab448b00c7b18385a90d030971f3eaaee446` ✓。但**今天** HEAD 的记录已经是 `6305f53` ⇒ **同一个命令重跑会改成 vacuous**（§3.3）。

---

## 2. 主验一：启动那两行（真启动，`java -jar` 直连 + 显式 env）

被测的 jar 就是本次冻结产出的那份（我另存了副本，见 §8）：`backend/target/puma-backend-0.1.0.jar`，`bcff300b…`，57,928,534 B，内含 `AuthConfigReport.class` ✓。

### 2.1 你主张的三种情形 —— 逐格对上

| 情形（我的运行） | 生效行 | 声明行 | 明文密钥出现 |
|---|---|---|---|
| `PUMA_AUTH_OWNERSHIP_MODE=code`（A） | `ownership.mode=code` ✅ | 含 `PUMA_AUTH_OWNERSHIP_MODE=code` ✅ | **0**（`secret=(set)`） |
| `PUMA_AUTH_OWNERSHIP_MOED=code`（A，拼错） | `ownership.mode=code`（因为真名也设了） | 含 `PUMA_AUTH_OWNERSHIP_MOED=code`（**操作者的原始拼写**）✅ | **0** |
| 不设 MODE（B） | `ownership.mode=off` ✅ | 无 MODE 键 | **0** |

A 的原始两行（截段，`r7_srv_A_leakmatrix.log`）：

```
INFO … AuthConfigReport : puma.auth effective configuration: required=true, secret=(set), token-ttl-days=30,
     require-education-domain=true, student-label-prefixes=…, allowed-email-domains=…, revocation-enabled=true,
     ownership.mode=code, ownership.delivery=sink, …, ownership.smtp-password=(set), …
INFO … AuthConfigReport : puma.auth keys declared in the environment: PUMA_AUTH_ALLOWED_EMAIL_DOMAINS=…,
     … PUMA_AUTH_OWNERSHIP_MODE=code, PUMA_AUTH_OWNERSHIP_MOED=code, …, PUMA_AUTH_SECRET=(set), …,
     puma.auth.ownership.mode=code, …, puma.auth.secret=(set), … (compare the two lines: a key that shows up
     here but changes nothing above is misspelled)
```

**"配了没生效"确实一眼可辨** ✓。我的实测密钥 `r7fakeSECRET…mnop` 在 **6 次真启动里出现 0 次**（`secret=(set)`）✓ —— 你"明文密钥 0 次"的主张成立。

> 观感（不是保留）：声明行**总是**包含 `application.yml` 展开出来的 ~27 个点分键（`puma.auth.*`），所以它是一条约 2500 字符的长行，拼错的键混在里面；"两行并排对照"需要人扫一遍。若想更省眼，可把声明行里**不在生效行键集**里的项单独标出来 —— 但那要引入一份"合法键名清单"，你认为不值得（§18.3 第 2 条），我同意不作为收口条件。

### 2.2 脱敏是按名字判的 —— 泄露矩阵（你自己列的攻击 #1，我实测）

一次启动里塞 13 个 marker（`r7_srv_A_leakmatrix.log`；`sk-live-*` 全是我编的假值）：

| 键 | 名字含凭据词? | 日志里出现次数 | 结论 |
|---|---|---|---|
| `PUMA_AUTH_SECRET` | 是（secret） | **0** | 遮盖 ✅ |
| `PUMA_AUTH_OWNERSHIP_SMTP_PASSWORD` | 是 | **0** | 遮盖 ✅ |
| `PUMA_AUTH_OWNERSHIP_SMTP_TRUST_STORE_PASSWORD` | 是 | **0** | 遮盖 ✅ |
| `PUMA_AUTH_OWNERSHIP_SMTP_PASSWD`（**PASSWORD 拼错**） | **否** | **1** | **原文进日志** ⚠️ |
| `PUMA_AUTH_OWNERSHIP_SMTP_USERNAME` | 否 | **2** | **原文进日志**（生效行+声明行）⚠️ |
| `PUMA_AUTH_OWNERSHIP_SMTP_FROM` | 否 | **2** | 同上 |
| `PUMA_AUTH_OWNERSHIP_SMTP_HOST`（值 `smtp://user:密钥@host`） | 否 | **2** | **URL 里的口令也原样进日志** ⚠️ |
| `PUMA_AUTH_OWNERSHIP_SMTP_TRUST_STORE` | 否 | **2** | 同上 |
| `PUMA_AUTH_OWNERSHIP_OIDC_CLIENT_TOKEN`（`token` 不在判据里） | **否** | **1** | 原文进日志 ⚠️ |
| `PUMA_AUTH_ALLOWED_EMAIL_DOMAINS` | 否 | **2** | 同上 |
| `PUMA_AUTH_STUDENT_LABEL_PREFIXES` | 否 | **2** | 同上 |
| `PUMA_DATA_DIR`（**命名空间外**） | — | **0** | **根本没被收录** —— 你"我预期会"这条**不成立**（你自己的单测也钉了 `.doesNotContain("PUMA_DATA_DIR")`） |

**判定**：你的"我预期会"对了一半 —— 名字不含凭据词的**命名空间内**键确实会原样打印（8/8 命中，含最现实的 `SMTP_PASSWD` 拼错与 `smtp://user:pass@` 内嵌口令）；但**命名空间外**的键（`PUMA_DATA_DIR`）不会被收录，所以它反而更安全。严重度我定 **中**：它要求"凭据被放进一个名字不像凭据的键"（`SMTP_USERNAME` 在 SendGrid/SES 这类中继上**真的常常就是 access key**），一旦发生就是全文进日志；且这一层只是"日志可见性"，不改产品行为。

**代码里这是明确设计、不是疏漏**：`AuthConfigReportTest.sensitiveNamesAreDecidedByTheNameNotTheValue` 主动断言 `sensitive("ownership.smtp-username") == false`。所以问题是**文档没说这个后果**（§18.1 只正面陈述规则，§18.3 没提），不是实现跑偏。

### 2.3 值里的换行会在日志里造出新行

`PUMA_AUTH_STUDENT_LABEL_PREFIXES=$'stu\nFAKE-INJECTED-LOG-LINE-MARKER=1'`（`r7_srv_C_newline.log`）：

```
    44:FAKE-INJECTED-LOG-LINE-MARKER=1, allowed-email-domains=(empty), revocation-enabled=true, ownership.mode=off, …
    47:FAKE-INJECTED-LOG-LINE-MARKER=1, puma.auth.allowed-email-domains=(empty), puma.auth.ownership.code-ttl-minutes=5, …
    48:FAKE-INJECTED-LOG-LINE-MARKER=1, puma.auth.token-ttl-days=30 (compare the two lines: …)
```

marker 共出现 3 次，其中**有一处落在物理行首**（`grep -n` 的行首就是注入文本）⇒ 一个能改环境变量的人可以在启动日志里插入任意整行文本（经典 log forging；也能把日志解析器/告警注入打乱）。**修法一行**：`describe()`/`mask()` 里把 `\r\n\t` 换成 `?`。严重度**低-中**。

顺带：这条只对**非敏感名**生效；敏感名走 `(set)`，没有注入面 ✓（同一次运行里 `PUMA_AUTH_OWNERSHIP_SMTP_PASSWD` 带换行 → 值里 `sk-live-NEWLINE` 打出来了，因为它的名字不敏感 —— 同一类问题）。

### 2.4 类型不匹配时，Spring 自己的错误文本会吐出值原文

`PUMA_AUTH_TOKEN_TTL_DAYS=sk-live-TTL-VALUE` → 启动失败，失败文本里 `sk-live-TTL-VALUE` 出现 **2 次**（`r7_srv_E_bind.log`）。这两行脱敏管不到框架的报错；不过它只会发生在"值明显不是数字/布尔"时，且失败文本必然包含原始赋值才能排错 —— 我认为**属可接受**，只作为边界记账。

### 2.5 命名空间前缀的边角（你列的 #3）

`r7_srv_D2.log`，一次启动塞 8 种写法：

| 键 | 你的问题 | 实测 |
|---|---|---|
| `PUMA_AUTHX_FOO` | 误收录? | **未收录** ✅（`puma.authx.` 不以前缀 `puma.auth.` 开头） |
| `PUMA_AUTH`（无点） | 误收录? | **未收录** ✅ |
| `PUMA_AUTH_`（**以前缀结尾**） | 误收录? | **收录了**（`PUMA_AUTH_=marker-TRAILING-UNDERSCORE` 出现在声明行）—— 它是命名空间形状的键，属"配了没用"的正常展示，**不是有害误报** |
| `PUMA_AUTH__DOUBLE`（双减号） | — | **收录了**（同上，正常展示） |
| `PUMA_AUTX_OWNERSHIP_MODE` | 漏收录? | **未收录** ⇒ 命名空间**本身**拼错（`AUTX`/`ATH`/`AUTHX`）是**看不见的**（真正的残留） |
| `PMUA_AUTH_X` | 漏收录? | **未收录**（同上） |
| `puma.authX.foo` | 误收录? | **未收录** ✅ |
| `Puma_Auth_Ownership_Mode=marker-MIXED-CASE` | — | **被 Spring 认成 `ownership.mode` 并触发 `rejectUnknownMode()` 拒启**（我第一次 D 运行因此没有报告行，日志第 94 行原文 `got 'marker-MIXED-CASE'`）⇒ 混合大小写**不是**静默通道 |

**结论**：前缀判据在"拼错的部分位于 `puma.auth.` **之后**"时有效（这正是 R6F 那条 `MOED`）；**命名空间本身**拼错时仍静默。要让那一类也可见就得放宽到含 `auth` 的模糊匹配，会引入大量无关键（`PUMA_DB_URLL` 之类你已明确不愿卷进来），我不建议为此加码 —— 记为**已知残留**即可。

---

## 3. 主验二：coverage 基线（四条分支 + 我加的滥用演练）

### 3.1 你主张的四条分支，我逐条复现（`r7_coverage.log`）

```
C1  --base 79bfab4      → 基线：79bfab4 / 改动行覆盖…命中 3/3                         rc=0    ✅ 你的主张
C2  --base e5f7269      → 相对基线没有 pipeline/puma/app.py 的改动 → vacuous          rc=0    ✅
C3  不给 --base         → 基线：6305f5346da3079253e0d8ba87073e222111b733 → vacuous    rc=0    ⚠️ 见 §3.3
C4  --base deadbeef…    → 检查器故障：git diff 失败：fatal: bad revision 'deadbeef…'  rc=2    ✅
C5  --self-test         → 负控：pipeline/puma/app.py:6（注释行）当作目标行 → 命中 0/1
                          → 负控通过：检查器确实会失败                              rc=0    ✅
C6  --self-test --base deadbeef… → rc=2（负控根本没跑）                                ⚠️ 见 §0.1-2
C7  PUMA_COVERAGE_BASE=e5f7269 → vacuous                                              rc=0    ✅ env 优先级
```

`.tmp/cov_*.log`（交付方自己的演练日志）与我的结论逐条一致 ✓，包括 `cov_bad.log` 那句 `pipeline/ 下有改动（pipeline/tests/test_data.py）但……边界写错了？`。

### 3.2 vacuous 判据的两头不对称（你的 #5，我加到 3 种情形）

| 情形 | 命令 | 输出 | rc | 判定 |
|---|---|---|---|---|
| 只新增**未跟踪**的 `pipeline/puma/r7_untracked_probe.py`（`git status` 里是 `??`） | `--base HEAD` | `git diff --name-only HEAD -- pipeline` **为空**，工具打印 **vacuous** | **0** | ❌ **静默跳过覆盖**：一个全新的生产模块可以零覆盖通过这一层 |
| 临时改**已跟踪**的 `pipeline/tests/test_data.py`（用完已还原，sha 一致 ✓） | `--base HEAD` | `检查器故障：pipeline/ 下有改动（pipeline/tests/test_data.py）但被验证的生产文件里没有改动行 —— 边界写错了？` | **2** | 响亮但**语义是误报**：只改测试文件并不是"边界写错" |
| `git diff` 恰好为空（无任何改动） | `--base HEAD` | vacuous | 0 | ✅ 设计如此 |

根因同一个：判据只看得见**已跟踪**的 diff。建议一行补丁（不改判定强度）：vacuous 分支里再问一句 `git ls-files --others --exclude-standard -- pipeline/puma`，非空就 fail-closed。**我认为这是 R7 里唯一值得修的中等项，但它挡的是"补充证据的完整性"，不是产品安全**。

### 3.3 基线漂移：今天重跑 gauntlet，这一层不再是 3/3

```
C1  --base 79bfab4 → 3/3 命中
C3  不给 --base    → 兜底读到 HEAD 的记录 ⇒ 基线 6305f53 ⇒ vacuous（rc=0）
```

`6305f53..HEAD` 之间**没有** `pipeline/` 改动（`git log --oneline 6305f53..HEAD -- pipeline` 为空），而 `79bfab4..HEAD` 有 5 个（`e5f7269` 那次交付）。所以：

* 证据**没造假**：coverage.log 的基线 `79bfab4`、3/3 与当时的 HEAD 完全自洽 ✓，我 `--base 79bfab4` 复现了 3/3 ✓。
* 但**重放不一致**：gauntlet 不带 `--base`，`git show HEAD:evidence/source-state.json` 一旦把**本轮冻结记录**提交进去（`17688c0` 就是这样），兜底值立刻从 `79bfab4` 推进到 `6305f53` ⇒ 任何人今天重跑 `tools/gauntlet-api-sdk.sh` 得到的是 `vacuous`，与报告里的"3/3 命中"不一致。
* 建议（低优先）：gauntlet 调用处显式传 `--base "$(读上一版记录的 head_commit_for_context)"` 并把该值写进 summary；或在 `--base` 缺失且兜底解析到"包含本轮变更的提交"时明确打印警告。日志已经记了基线 ✓，所以这只是**重放保真度**问题。

---

## 4. 变异表、两条新变异体与数字

### 4.1 表格是报告的忠实渲染（我自己重算）

我第一版自写渲染器**与交付表不同**，差异在 `文件` 列 —— 我漏了交付方渲染器的路径缩写（`backend/src/main/java/org/puma/auth/` → `auth/`，`short_test` 取末两段，空则 `—`）。改用**交付方的** `.tmp/render_mutation_table.py`（只 import 它的 `render()`，不调 `main()`，**不写任何文件**）复算：

```
cmp -s <我的重渲染> evidence/mutation-table.md  → 逐字节相同 ✅
ff767a4b80bb56b33e59a7c87ee05913a3524039f5debaec0cf386d378c62a5a  两边一致
```

* 表里钉的报告 sha `d038be07…` 与我另算的 `sha256sum evidence/mutation-report.json` **一致** ✓ ⇒ 表和它声称的那份报告对得上。
* **前 58 个数据行**与旧表（`a61cf964…`，从 `git show 6305f53:…` 取出）**逐字节相同** ✓。
* 但**前 58 行**不同：第 3 行（报告 sha）与第 5 行（`总数 58` → `60`）本来就该变 ⇒ 你那句话要改成"前 58 个**数据行**"。

### 4.2 两条新变异体：影子工程独立复跑（含我自己的方法更正）

`--check` 唯一性预检（只读）：`唯一性预检通过：60 个变异体，涉及 16 个文件`，rc=0 ✓（说明 60 条替换文本在冻结源码里都**恰好出现 1 次**）。

然后我把 `backend/` + `docs/` + 工具复制成影子工程（`r7_shadow/`，512 KB），用**副本工具**单跑（避免覆写 `evidence/mutation-report.json`）：

```
唯一性预检通过：2 个变异体，涉及 1 个文件
MUT-BE-59 ✅ 杀死 [S25] 日志脱敏分支被删…  例: AuthConfigReportTest.configurationFileSpellingIsRecognisedToo, …（4 条） (12.1s)
MUT-BE-60 ✅ 杀死 [S25] 环境变量拼写不再算本命名空间…  例: AuthConfigReportTest.misspelledKeyAppearsInTheDeclaredLineWhileTheEffectiveValueStaysDefault (12.1s)
还原自证：全部目标文件 sha256 与变异前一致 ✅
还原后 backend 套件（mvn -o -B -f backend/pom.xml test）：✅ 全过
手工变异：2/2 杀死，0 存活，0 编译失败        rc=0
```

**我自己的方法更正（必须披露）**：我第一次影子跑**缺了 `docs/`**，而 `ApiContractTest` 要读 `../docs/openapi/puma-v1.json` ⇒ 套件本来就红 ⇒ 那次的"2/2 杀死"**是假杀死**；工具自己的收尾检查（"还原后套件仍绿"）把我拦下来了（rc=2）。我补上 `docs/`、先证明**影子基线本身 98/0 绿**，再重跑，才得到上面这份可信结果。这反过来说明交付方那个收尾检查**真的在防假绿**。

### 4.3 数字逐条核到出处

| 项 | 你的数字 | 我核到的 | 结论 |
|---|---|---|---|
| 后端 | 98 | 我自己 `rm -rf backend/target && mvn -o -B -f backend/pom.xml test` → `Tests run: 98, Failures: 0, Errors: 0, Skipped: 0`，`Total time: 11.543 s` | ✅ |
| SDK | 24 | `mvn -o -B -f sdk/java/pom.xml test` → `Tests run: 24, Failures: 0, Errors: 0` | ✅ |
| Python | 103 | `pytest pipeline/tests -q` → `103 passed, 2 warnings` | ✅ |
| 变异体 | 60/60/0 | 报告 JSON：`total 60 killed 60 survived [] invalid 0`，60 条 `restored:true`、`exit_code` 全非 0；`--check` 唯一性通过；**2 条新增的我自己复跑为 killed** | ✅ |
| Gauntlet | 13/13，705 s | `gauntlet-summary.json`：`duration_seconds 705`、13 层全 `pass`、`skipped_requested 0` | ✅ |
| 渲染表 | `ff767a4b…`（60 行） | 我重渲染逐字节一致、`sha256sum` 一致 | ✅ |
| 后端时长可信性 | — | Maven `Total time 11.5 s` ⇒ 变异体报告的 **12.0/12.5 s** 完全合理（我复跑 12.1/12.1 s） | ✅ |

---

## 5. 凭据收口（只看键名/遮盖形态，**没有读 `.env` 明文**）

```
$ python3 tools/secret_scan.py --self-test
负控通过：3 个凭据样本全部命中、占位符常量不误报、无后缀的 .env 既被选中也被报出      rc=0
$ python3 tools/secret_scan.py --scan <gauntlet 的那 16 个边界路径>
密钥扫描通过：16 个路径内无形态明确的凭据，也无高熵赋值常量                          rc=0
$ grep -cE 'sk-[A-Za-z0-9]' .env      → 1     （只剩当前生效的那一个）
$ wc -l .env .env.example             → 18 / 61（非注释键 10 个）
$ grep -c 'sk-83f562' .env → 0 ; grep -c 'sk-ws-' .env → 0      （旧形态已不在）
$ git ls-files | grep -c '^\.env$'    → 0     $ git log --all -- .env → 空（从未提交）
```

16 个边界路径就是 `gauntlet-api-sdk.sh:110-114` 那一串（`backend/src`、`sdk/java`、`pipeline/puma`、`pipeline/tests`、`scripts`、`docs`、`spec`、`Makefile`、两个 pov、`README.md`、5 个 tools）✓ 我数了，确实是 16。

**"从未进 git 历史"这句话的准确版**（我自己跑的 `-S`）：

```
$ git log --all --oneline --name-only -S'sk-83f562'   → 2 个提交，路径全是
    evidence/CREDENTIAL-ACTION-REQUIRED.md、evidence/CLOSURE-CHECKLIST.md、
    evidence/gauntlet-logs/secrets.log、evidence/independent-verifier/{REPORT,ROUND2,ROUND3}.md
$ git log --all --oneline --name-only -S'sk-ws-'      → 3 个提交，路径同上（多一个 EVIDENCE-…md）
```

⇒ **命中全部落在文档/证据里的遮盖提及**（`sk-83f562c05…` 这类截断形态），**没有任何 `.env`/源码/配置路径**；`CREDENTIAL-ACTION-REQUIRED.md` §2 已经自己更正过这一点（"原稿那句'历史中从未出现'太绝对"，并点出 `ROUND2.md:253` 有首 8 末 4 的片段）✓。**但同一文件 §4 的存档段仍留着旧命令输出"无输出（历史中从未出现）"** —— 建议给 §4 加一句"本段已被 §2 更正"，否则只读 §4 的人会得出相反结论。

**我另外注意到的残留（不是你的主张，是我的发现）**：`--report .` 现在报 **12 处边界外命中**，其中

```
  .tmp/env-before-delete.txt: <masked>…（形态匹配）   ×2   ← 删行前的 .env 明文备份，旧键还躺在这里
  evidence/independent-verifier/r7_startup_run.sh: …  ×8   ← 我这次的假 marker（sk-live-…），无害
  .env: <masked>…（形态匹配）                         ×1   ← 当前生效键，本该在
  evidence/independent-verifier/r6b_probe_live.py: … ×1   ← 我自造的样本
```

`.tmp/env-before-delete.txt` 是你做"只删一行"自证时留下的副本，里面是**旧密钥明文**（旧键已吊销/轮换，所以严重度**低**），但既然这一轮的结论是"已清除"，建议把它一并删掉。注意这个计数（3 → 12）**不影响判定**：这一层只对那 16 个边界路径下结论（rc=0 ✓），边界外只做提示。

---

## 6. 文档与实现的一致性

| 位置 | 原文 | 判定 |
|---|---|---|
| `.env.example` 26-29 | "A misspelled key name (say `PUMA_AUTH_OWNERSHIP_MOED`) does not fail anything… Startup logs two lines to compare… A key that shows up in the second line but changes nothing in the first one is misspelled. Credentials only ever print as (set) / (empty) / (unset)." | ✅ 与代码逐条对得上（我实测：拼错键出现、生效值不变、凭据遮盖） |
| `.env.example` 34-36（R6F 那条 mode 闭集） | "any other value - including an empty one - REFUSES STARTUP" | ✅ 与 `rejectOwnershipMode` 一致（R6F 已验） |
| `EVIDENCE` §18.1 | "凭据（名字里带 secret/password/apikey）只报 (set)/(empty)/(unset)，不报内容也不报长度" | ✅ 描述准确，但**只正面陈述规则**（缺"值放进别的键就会原文打印"这句后果） |
| `EVIDENCE` §18.2 | 三种情形的表 | ✅ 我逐格复现（§2.1）；第三行把声明行的内容缩写成"只有 `PUMA_AUTH_REQUIRED`/`PUMA_AUTH_SECRET=(set)`"，实际那条长行还含 `application.yml` 展开的 ~27 个点分键（缩写，不算错） |
| `EVIDENCE` §18.3 | 四条"没消掉的东西" | ✅ 内容诚实（含"本轮没有新的独立验证者，要按前六轮标准得再请一次复验" —— 我这次就是来做这件事）；❌ 但**没有**你声称写进去的"名字判据边界" |

**`(unset)` 形态的可达性（你 #9 问的"三种形态"）**：我 6 次真启动里 `(set)`/`(empty)` 大量出现，**`(unset)` 出现 0 次**；连我用 `SPRING_APPLICATION_JSON` 显式塞 `null` 也仍渲染成 `(empty)`（`r7_srv_unset_probe.log`）。`(unset)` 只在"属性源里存在一个值为 null 的名字"时才出现（单测用 `setSmtpTrustStore(null)` 钉住了它）。所以文档里列三种形态**不算错**（第三种由单测覆盖），但运维实际只会看到前两种 —— 一句话的精度问题，不值得改。

---

## 7. 我自报的边界（这一轮我能证明到哪一步）

1. **被测 jar 不可逐字节复现**：我测的是交付时的 `puma-backend-0.1.0.jar`（`bcff300b…`，我另存了副本）；我自己重打包得到的是 `7caf356a…`（同尺寸 57,928,534 B，行为一致）。Spring Boot 打包嵌时间戳 ⇒ 第三方只能核**行为**，核不了**制品哈希**。
2. **我没读 `.env` 明文**：只做键名清单、计数、`sk-` 形态计数与 git 历史路径统计，没有打印任何值。
3. **没跑真实 provider / SMTP / IdP**（离线纪律），也没跑整条 gauntlet；13/13 与 705 s 我是**读 `gauntlet-summary.json` + 各层日志**核的，另**独立复跑**了后端/SDK/pytest 三套件与两条新变异体。
4. **我没重跑另外 58 条变异体**（只 `--check` 唯一性 + 复跑新增两条）；`a61cf964…` 旧表与 `ff767a4b…` 新表的一致性是**字节级**证据，不等于我重跑了那 58 条。
5. 我这次的边界外命中里包含**我自己的假 marker**（`r7_startup_run.sh` 8 处），别把它们当成真凭据。
6. 我临时改过 `pipeline/tests/test_data.py` 一次（C9 演练），已 `cp` 还原并核对 sha256 一致（`647f39a6…` → `647f39a6…` ✓），`source_state --verify` 收工后仍通过。
7. 我第一轮影子变异跑因副本缺 `docs/` 得到**假杀死**，已作废并重跑（§4.2）。

---

## 8. 收工对账

```
$ git status --porcelain            （动手前只有 ?? …/r7_before.txt；收工后新增的行全在 evidence/independent-verifier/ 下）
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：113 个文件  tree_sha256 c36918ee900ad3a3b7953a44d5c48adc385647a7299b2e84eb704ae6c43e1ac0
$ sha256sum docs/openapi/puma-v1.json evidence/mutation-table.md   → 64669c2d… / ff767a4b…（未变）
$ pgrep -a java / ss -ltn | grep 1820x               → 无残留进程 / 18200-18207 端口全释放
```

我新建且留在 `evidence/independent-verifier/` 的产物：

| 文件 | 内容 |
|---|---|
| `r7_startup_run.sh` + `r7_startup.log` + `r7_srv_{A_leakmatrix,B_defaults,C_newline,D_prefix,D2,E_bind,unset_probe}.log` | 启动矩阵原始输出 |
| `r7_coverage.log` | C1–C9 九次 coverage 演练（含 rc） |
| `r7_srv_D2.log`、`r7_srv_unset_probe.log` | 前缀边角 / `(unset)` 可达性 |
| `r7_render_mutation_table.py`、`r7_mutation_table.rendered.md`、`r7_mutation_table.authoritative.md`、`r7_new58rows.txt`/`r7_old58rows.txt`/`r7_new58lines.txt`/`r7_old58lines.txt`、`r7_old_mutation_table.md` | 变异表复算与比对 |
| `r7_shadow/`（+ `r7_two_mutants.log`） | 两条新变异体的独立复跑（影子工程） |
| `r7_suites.log` | 后端 98 / SDK 24 / pytest 103（三套一次性跑完的原始输出） |
| `r7_tool_hashes.txt`、`r7_mutant_check.log`、`r7_secret_scan.log`、`r7_env_keys.txt`、`r7_before.txt`、`r7_package.log`、`r7_tested_jar.txt` + `r7_tested_jar_copy.jar` | 哈希/扫描/凭据/制品自证 |

（`r7_after.txt` 见最后一节。）

---

## 9. 最终判词（一句）

> **R7 的启动自述两行是真的、有用的，也是真的按名字脱敏 —— 但它只把"配了没生效"变可见，不阻止任何事（`PUMA_AUTH_OWNERSHIP_MOED` 之类照旧启动、照旧按默认跑）**；名字不含 `secret/password/credential/apikey` 的键（含把 `PASSWORD` 拼成 `PASSWD`）里的凭据会**原样进日志**，值里的换行能在日志里造出新行 —— 两条都是名字判据的固有边界，我实测确认、严重度中低，**不阻塞收口，但应写进 §18.3 并建议给 `describe()` 加一行控制字符替换**。coverage 基线的四条分支、变异表逐字节渲染、98/24/103、60/60/0、13/13 705 s 我都独立复现或核到原始输出；**唯一建议修的中等项是 vacuous 判据看不见未跟踪文件（新增生产模块可零覆盖静默通过）**，其次是 gauntlet 的兜底基线会随提交漂移（今天重跑会从 3/3 变 vacuous）。**结论：R7 可以收口。**
