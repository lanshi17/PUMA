# 第 6 轮 D 次（R6D）窄复验报告 —— 只验 R6C 保留项 1（启动告警）与 2（陈旧行）

**验证者**：独立验证者（R6B/R6C 的同一人）
**被验证修订**：**110 文件** / `tree_sha256 = 3ff75deabfbbb4f12b555ce9e97c668ed6b37427bd3b8af45e248865affb792d`
**参照修订**：我 R6C 验过的 `a094a00e…`（109 文件）
**验证时间**：2026-09-29 18:22 → 18:35（+08:00）
**原始产物**：`evidence/independent-verifier/r6d_*`（清单见 §8）

---

## 0. 判词

> ## 两条保留都**真的处置了**，而且处置有效。但这一轮**不能**读成"生产已安全"—— 新告警是"把静默变可见"，不是 fail-closed。
>
> **① 启动告警：真的，而且四条组合真的能区分。** 我自己起真服务各一次、抓应用自己的 stdout：
>
> | 组合 | `travel in cleartext` | `never leave this process` | 该次启动日志里**全部** WARN |
> |---|---|---|---|
> | `delivery=smtp` + `start-tls=false` | **1** | 0 | **1** |
> | `delivery=smtp` + `start-tls=true` | 0 | 0 | **0（整份日志一条 WARN 都没有）** |
> | `mode=code` + `delivery=sink` | 0 | **1** | **1** |
> | `mode=off` + `delivery=sink`（默认开发组合） | 0 | 0 | **0（零噪音，实测）** |
>
> 四种组合各起真服务、健康检查全 200，行为没变；告警文案**不含**主机名/账号/口令/验证码。
> 大小写与前后空格都覆盖到了（`delivery=SMTP`、`mode=CODE`、`' sink '`、`'  code  '` 都照常报警）。
> 新测试 `MailConfigWarningsTest`(4) 是真断言，两条正向 + 两条反向对照（其中一条把"默认组合必须**一条日志都没有**"钉死）。
> 后端 **87**/0（我自己跑的）、SDK 24、pytest 103。
>
> **② 陈旧行：已改成 14/4，且与全文自洽。**（注意行号变了：我 R6C 说的"第 32 行"现在被挤到第 45 行，
> 因为文件顶部插入了 R6C 四条保留的处置表；内容本身已对。）
>
> ### 但我找到一条**新的**保留（低）：告警的判据看的是"配置字符串"，而真正决定投递的是"非 smtp 一律走 sink"
>
> `MailConfig.mailSender()` 只在 `"smtp"`（忽略大小写）时造 SMTP 发送器，**其它任何值都回落到 sink**；
> 而新告警只在 `"sink"` 时才响。于是：
>
> * `PUMA_AUTH_OWNERSHIP_DELIVERY=smt`（拼错）→ challenge 返回 **202**（sink 接手）、启动日志 **0 条告警**；
> * `PUMA_AUTH_OWNERSHIP_DELIVERY=`（**空串**，.env 里很常见的写法）→ challenge 返回 **202**、启动日志 **0 条告警**。
>
> 也就是说：**"码根本没离开进程"这件事发生了，而专门为它写的那条告警一声不吭** —— 而且这两种写法比显式写 `sink`
> 更危险，因为运维以为自己配了 SMTP。修法很小：判据改成"既不等于 smtp 也不等于 sink 就告警"，
> 或直接对**解析出来的那个 bean** 判，而不是对字符串判。
>
> **"生产已安全"仍不能读**：这两条 WARN 只把风险写在日志里，**不阻断启动**；默认 `smtp-start-tls=false` 与
> `delivery=sink` 都没变（这是有意的、也在本轮授权内的取舍）。所以它是**可观测性改进，不是安全门**。

---

## 1. 哈希与边界

```
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：110 个文件  tree_sha256 3ff75deabfbbb4f12b555ce9e97c668ed6b37427bd3b8af45e248865affb792d
EXIT=0
$ sha256sum docs/openapi/puma-v1.json
64669c2df720b27fca69d2a3d8201e4c2acca350547b35cde6364c54fa7accdb   ← 与 R6C / R6B 完全相同
```

### 1.1 相对 R6C 到底只改了两件事（**我自己比出来的**）

**（a）用我记录过的 R6C 文件哈希逐条比**（14 个 auth 域文件）：

```
== 变了 ==
  * backend/src/main/java/org/puma/auth/MailConfig.java
      266cf142441038e6 -> b8500ea72472d13a
== 没变 == 13
  （AuthFilter / TokenService / RevocationStore / ChallengeService / SmtpMailSender /
    SinkMailSender / OwnershipProperties / SmtpMailSenderTest / SinkMailSenderTest /
    SmtpMailSenderTlsTest / TokenRevocationTest / MailboxOwnershipTest / AuthBoundaryAdversarialTest）
  + 新增: backend/src/test/java/org/puma/auth/MailConfigWarningsTest.java  cf6199c600d5
```

**（b）用我 R6C 留下的 backend 副本做整棵树 diff**：只报 3 处不同 + 1 个新文件。其中
`SinkMailSender.java`（我 R6C 把 `if (logCode)` 改成 `if (true)`）与 `SmtpMailSender.java`
（我 R6C 删掉了 `setEndpointIdentificationAlgorithm` 那一行）**是我自己留的影子改动**（已逐条核对确认），
所以交付者真正动的只有 **`MailConfig.java` + 1 个新测试文件**。

**（c）`backend/src/main/resources/application.yml` 的 mtime 仍是 17:35:31（R6C 之前）⇒ 默认值与配置项一个没动。**
（旁证：mtime 排在前面的 `AuthFilter`/`TokenService`/`QuestionService`/4 个 SDK 文件是 18:06–18:14 的
**变异工具跑-还原**痕迹，内容哈希与 R6C 一致 —— 见 (a) 的"没变"与 §5 的变异报告。）

---

## 2. 主验：四种组合各起一次真服务（原始输出）

```
$ bash evidence/independent-verifier/r6d_warn_run.sh
```
（完整原始输出：`evidence/independent-verifier/r6d_startup_warnings.log`；四份服务日志
`r6d_srv_smtp_plaintext.log` / `r6d_srv_smtp_starttls.log` / `r6d_srv_code_sink.log` / `r6d_srv_default_dev.log`）

```
################ smtp_plaintext : mode=code delivery=smtp smtp-start-tls=false ################
健康检查: yes   日志行数: 46
含 'travel in cleartext' 的行数: 1
含 'never leave this process' 的行数: 0
含 ' WARN ' 的行数: 1
--- 该日志里所有 WARN 原文 ---
    2026-09-29T18:23:17.578+08:00  WARN 8 --- [puma-backend] [           main] org.puma.auth.MailConfig : puma.auth.ownership.delivery=smtp with smtp-start-tls=false: the SMTP password (AUTH LOGIN) and the access code travel in cleartext; enable STARTTLS or make sure the relay is only reachable over a trusted link

################ smtp_starttls : mode=code delivery=smtp smtp-start-tls=true ################
健康检查: yes   日志行数: 45
含 'travel in cleartext' 的行数: 0
含 'never leave this process' 的行数: 0
含 ' WARN ' 的行数: 0
--- 该日志里所有 WARN 原文 ---

################ code_sink : mode=code delivery=sink smtp-start-tls=false ################
健康检查: yes   日志行数: 46
含 'travel in cleartext' 的行数: 0
含 'never leave this process' 的行数: 1
含 ' WARN ' 的行数: 1
--- 该日志里所有 WARN 原文 ---
    2026-09-29T18:23:26.648+08:00  WARN 229 --- [puma-backend] [           main] org.puma.auth.MailConfig : puma.auth.ownership.mode=code with delivery=sink: codes never leave this process, so nobody can read them; set delivery=smtp for a real deployment

################ default_dev : mode=off delivery=sink smtp-start-tls=false ################
健康检查: yes   日志行数: 45
含 'travel in cleartext' 的行数: 0
含 'never leave this process' 的行数: 0
含 ' WARN ' 的行数: 0
--- 该日志里所有 WARN 原文 ---
```

**"这四条是不是真的能区分"——是。** 我特意统计的不是"标记出现次数"而是**整份启动日志里的 WARN 总数**：
只有该报的那两种组合各有且仅有 1 条，另外两种组合整份日志 0 条 WARN。所以不存在
"反正总会响、看不出差别"的情况；也不存在"默认组合被噪音淹没"的情况（实测 0 条）。
每条 WARN 都恰好出现 **1 次**（`ApplicationRunner` 只跑一次，不会刷屏）。

### 2.1 对抗检查：大小写 / 空格 / 拼错 / 空串

```
$ bash evidence/independent-verifier/r6d_bypass_probe.sh   （原始：r6d_bypass_probe.log）
################ upper_smtp : delivery='SMTP' mode=code starttls=false ################
challenge HTTP = 503   （503=smtp 真去投递但连不上 ⇒ 确实按 SMTP 处理）
cleartext 告警: 1   sink 告警: 0   全部 WARN: 2
    … MailConfig : puma.auth.ownership.delivery=smtp with smtp-start-tls=false: … travel in cleartext …
    … SmtpMailSender : mail delivery failed: 连接被拒绝 (connect failed)      ← 这是我这次探测请求引发的

################ upper_mode : delivery='sink' mode=CODE starttls=false ################
challenge HTTP = 202   （202=sink 接手）
cleartext 告警: 0   sink 告警: 1   全部 WARN: 1

################ spaced : delivery=' sink ' mode='  code  ' starttls=false ################
challenge HTTP = 202
cleartext 告警: 0   sink 告警: 1   全部 WARN: 1

################ typo_smt : delivery='smt' mode=code starttls=false ################
challenge HTTP = 202   （202=sink 接手）
cleartext 告警: 0   sink 告警: 0   全部 WARN: 0          ← 【新发现】实际走 sink，却零告警

################ 直连 java：PUMA_AUTH_OWNERSHIP_DELIVERY= (真空串) mode=code ################
健康: 200  challenge HTTP = 202 （202=sink 接手）
cleartext 告警: 0  sink 告警: 0   全部 WARN: 0           ← 【新发现】同上，空串更常见
```

* 大小写与空格**都覆盖到了**：`delivery` 与 `mode` 两边都做了 `trim()` + `equalsIgnoreCase`，
  `codeRequired()` 也是 `"code".equalsIgnoreCase(mode.trim())`。这一层做得比必要还稳。
* **但"未知值"这条缝没堵**：见 §0 的新保留。`delivery=smt` 与 `delivery=` 都真实走到了 sink
  （challenge 202 就是证据：如果按 SMTP 处理，空 host 会 503），而告警条件要求字符串等于 `sink`，于是静默。

> **一次我自己的测试假象，如实交代**：我第一次测空串时用了自己的启动器
> `r6b_serve.sh … "$delivery"`，而它内部是 `DELIVERY="${7:-sink}"` —— `:-` 会把空串替换成 `sink`，
> 所以那一格测的根本不是空串（结果自然"报警了"）。改成**直连 `java -jar` 并显式 `PUMA_..._DELIVERY=`**
> 之后才得到上面的真结果（0 告警）。前一次的读数作废，不作为结论。

### 2.2 代码印证

```java
// MailConfig.mailSender()：只有 "smtp" 走 SMTP，其余一律回落 sink
// MailConfig.ownershipStartupWarnings()（本轮新增）：
String delivery = properties.getDelivery() == null ? "" : properties.getDelivery().trim();
if ("smtp".equalsIgnoreCase(delivery) && !properties.isSmtpStartTls()) { LOG.warn("… cleartext …"); }
if (properties.codeRequired() && "sink".equalsIgnoreCase(delivery))   { LOG.warn("… never leave this process …"); }
```

两条 WARN 的文案我都逐字读过：**只出现属性名与后果描述，没有任何主机名、账号、口令、验证码、路径** ⇒
不会把"提醒"变成新的泄漏面。`ApplicationRunner` 在容器就绪后执行一次，不做任何 IO、不改状态、不阻断启动。

---

## 3. `MailConfigWarningsTest` 读一遍

82 行，4 条用例，**都是真断言**（不是"跑起来就算过"）：

| 用例 | 断言 | 性质 |
|---|---|---|
| `plaintextSmtpIsCalledOut` | `mode=code,delivery=smtp,startTls=false` → `contains("cleartext")` | 正向 |
| `plaintextSmtpWarningIsSilentOnceStartTlsIsOn` | 同上但 `setSmtpStartTls(true)` → `doesNotContain("cleartext")` | **反向对照** |
| `theDevelopmentSinkInCodeModeIsCalledOut` | `mode=code,delivery=sink` → `contains("never leave this process")` | 正向 |
| `theDefaultDevelopmentCombinationStaysQuiet` | `mode=off,delivery=sink` → **`logText(captured).isEmpty()`** | **反向对照（最强的一条）** |

* 它直接 `new MailConfig().ownershipStartupWarnings(properties).run(null)` —— 测的是**真 bean 的那个 lambda**，
  不是复制一份判据；logback `ListAppender` 抓 `MailConfig` 这一个 logger。
* 最后一条把"默认组合必须一条日志都没有"钉死（而不是只断言"不含某个词"），这正是防"告警变噪音"的关键。
* 我看到的**唯一小瑕**：`capture()` 每次新建 appender 但不移除旧的（前一条用例的 appender 会继续挂在 logger 上）；
  因为每条用例只读自己那个 `captured`，本轮不会互相干扰，属无害。真正没被单测覆盖的是 §0 的"未知值"空格。

**我手动跑它**（与另外 3 个回归类同一批）：

```
$ mvn -o -B -f backend/pom.xml test -Dtest='MailConfigWarningsTest,MailboxOwnershipTest,TokenRevocationTest,ApiContractTest'
[INFO] Tests run: 4, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.MailConfigWarningsTest
[INFO] Tests run: 7, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.TokenRevocationTest
[INFO] Tests run: 9, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.MailboxOwnershipTest
[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.ApiContractTest
[INFO] Tests run: 23, Failures: 0, Errors: 0, Skipped: 0
BUILD SUCCESS
```

---

## 4. 全量计数

```
$ rm -rf backend/target && mvn -o -B -f backend/pom.xml test
[INFO] Tests run: 87, Failures: 0, Errors: 0, Skipped: 0      ← 我自己的运行，交付者自称 87 属实
$ mvn -o -B -f sdk/java/pom.xml test          （先 rm -rf sdk/java/target）
[INFO] Tests run: 24, Failures: 0, Errors: 0, Skipped: 0
$ pipeline/.venv/bin/python -m pytest pipeline/tests -q
103 passed, 2 warnings in 4.30s
```

78 + 3（TLS）+ 2（sink）+ 4（本轮告警）= **87** ✓。我没有跑 gauntlet（下面只是读数）。
自称数字核对：`mutation-table.md` 哈希 `cf8cc49d…` ✓；表头声明的报告哈希
`abd0c379…` 与当前 `evidence/mutation-report.json` **实际哈希一致** ✓；报告 `58 / 58 / [] / 0` ✓；
`gauntlet-summary.json`：**13 层、663 s、`skipped_requested=0`、逐层 pass**（含末层 `source-state-after`）✓
——**这些我只核到"文件自洽 + 与声明一致"，本轮没有重跑 gauntlet/全量变异。**

---

## 5. checklist 第 32 行

行号变了：文件顶部（第 28 行起）现在插入了"R6C 四条保留 → 处置"表，所以 R6C 我引的"第 32 行"这个**内容**
现在位于第 **45** 行：

```
45:| S1 私有路由无令牌必 401 | `AuthBoundaryAdversarialTest`（**14 私有 / 4 公开**，路由从 handler mapping 动态取）
     + `EncodedPathAuthBypassTest`(2) | 第 2 轮 324 变体；第 3–5 轮复跑；**第 6 轮 R6C 指出此行陈旧（原写 13/3）已修** | ✅ |
```

* 数字已改成 **14 私有 / 4 公开**，并且**与测试自己打印的当前真值一致**：

```
[auth-sweep] 私有路由 14 条: [DELETE /api/v1/questions/probe, GET /api/v1/auth/me, … POST /api/v1/auth/revoke, …]
[auth-sweep] 公开路由 4 条: [GET /api/v1/auth/policy, GET /api/v1/health, POST /api/v1/auth/challenge, POST /api/v1/auth/token]
```

* 与同文件别处自洽：第 80/81 行仍写"`AuthFilter.anonymousPaths()` 的 **4 条**"、
  "逐条列出 **4 条**匿名路由"，第 89 行写"由 3 条改为逐条列出 4 条（收紧）"—— 现在全文不再互相打架。
* 而且它把我的指出**归因写进去了**（"第 6 轮 R6C 指出此处陈旧（原写 13/3）已修"），没有悄悄改掉。

另外，第 32 行（新的那一行）是我 R6C 保留项 1 的处置，写着"**已修**：`MailConfig.ownershipStartupWarnings`
……默认开发组合不打（避免告警变噪音）……**默认值与行为未变**（改成拒绝启动属规格变更，不在本轮授权内）"。
**这段话与事实相符**，我逐句核过（行为未变：四组合健康检查全 200；默认组合 0 噪音；未 fail-closed）。

顺带核了它对 R6C 保留 3（空值布尔环境变量）的处置："**记为设计取舍，不改**：宽松解析成 `false` 会让
`PUMA_AUTH_REQUIRED=` 这类开关静默关掉鉴权 —— 现在这种'响亮失败'更安全"。这个理由**成立**，
而且 `.env.example` 第 47–52 行确实新加了说明（原文）：

```
# Two notes:
#  * Leave boolean switches UNSET or set them explicitly - an empty value (FOO=) fails startup
#    binding loudly rather than guessing (fail-closed; the message names the property).
#  * delivery=smtp with smtp-start-tls=false sends the SMTP password and the access code in
#    cleartext: hostname verification cannot help there. The app logs a startup WARNING for it.
```

⇒ 这条我**接受**（不是"修好了"，是"有理由地不改 + 文档写明"），并把它从"保留"降级为"已知取舍"。

---

## 6. 新保留（回答你问的两点 + 我找到的一条）

### 6.1 【低·新】告警对"未知 delivery 值"静默（§0 详述）

`delivery=` 空串或写错（`smt` 等）→ **实际走 sink、零告警**。这是这条新告警**唯一**没盖住的场景，
而且比显式 `sink` 更容易骗过运维。**建议**（不代改）：
`if (!"smtp".equalsIgnoreCase(delivery) && !"sink".equalsIgnoreCase(delivery)) LOG.warn("unknown delivery value … falling back to sink")`，
或对解析后的 bean 判。**严重度低**：不会泄密（fail-closed，只是码发不出去），但告警的初衷落空。

### 6.2 这两条 WARN 会不会在容器/日志采集下被淹掉？

* **层级与去向**：`WARN` 级、SLF4J → logback 控制台 → **stdout**，不需要额外配置就能被 `docker logs` /
  journald / 任何采集器拿到；启动时只打一次，不会滚掉自己。
* **"被淹"的真实形态不是级别不够，而是没人看**：它们发生在**启动瞬间**（`ApplicationRunner` 在 Web 容器
  起来之后跑），如果编排只看"端口通了/健康检查 200"就认为部署成功、启动日志只保留最近 N 行，这两条就会丢。
  要真正做到"不会丢"，得是 fail-fast（拒绝启动）、actuator health 降级、或退出码非零 —— **这三样都属行为/规格变更，
  本轮明确没做**。所以我的判断是：**降低"看不见"的风险，但不构成安全门**。
* **零噪音这点是真的**：默认组合（`mode=off`+`sink`）实测整份启动日志 **0 条 WARN**，不会逼运维练成
  "见到 WARN 就忽略"的习惯；只有真危险的两条路径会响。这点做得对。
* **文案不泄漏敏感值**：逐字读过两条 WARN，只有属性名与后果，没有主机/账号/口令/码。

### 6.3 仍然成立的旧保留

* `scope=mailbox` 的 TOCTOU（晚一次，非永久）未动。
* 真实 SMTP/供应商/IdP 仍未打（离线）；16 位之外的东西我没法验。
* `WARN` 不是 fail-closed：默认 `smtp-start-tls=false`、默认 `delivery=sink` 都没变（有意为之）。

---

## 7. 能不能读成"`mode=code` 的生产部署已安全"？

**还是不能**，但比 R6C 时**多了一层可观测性**：

| 事项 | R6C | R6D |
|---|---|---|
| STARTTLS 主机名校验 | ✅ 已修 | 未动（哈希一致） |
| 库/响应/日志不落明文码 | ✅ 已修 | 未动 |
| 明文 SMTP / 生产用 sink 的危险组合 | ❌ 静默 | ✅ **启动 WARN（实测四组合可区分）** —— 但只是提醒，不阻断 |
| "未知 delivery 值" | 静默 | **仍然静默**（§6.1） |

⇒ 正确说法是：**"`mode=code` 的两处安全缺陷已修，危险配置现在会自己喊一声"**；
而不是"生产部署已安全"（还需要运维真的打开 STARTTLS、真的把 delivery 改成 smtp、真的读启动日志）。

---

## 8. 纪律与收工对账

```
$ diff r6d_gs_before.txt r6d_gs_after.txt      → 空（git status --porcelain 59 行逐行一致）
$ 关键文件前后对比（8 个）                      → 全部一致：
    source-state.json a883fd97… / openapi 64669c2d… / CLOSURE-CHECKLIST ecd9db4a… /
    EVIDENCE 61b7f28c… / SPEC 5b00aaa5… / mutation-report abd0c379… /
    mutation-table cf8cc49d… / gauntlet-summary 49757203…
$ python3 tools/source_state.py --verify …     → 110 文件 / 3ff75dea…（收工后仍是它）
$ pgrep -a java                                → （无 java 进程）
$ ss -ltn | grep 181xx                         → （18150–18165 全部已释放）
```

* 新增文件全部在 `evidence/independent-verifier/` 下（`r6d_*`）；**真源码与官方 `evidence/*.json` 一个字节都没动**
  （本轮没触发官方 gauntlet，也没覆写官方报告 —— 我的变异/探针只读它）。
* 排障时踩到一次**自匹配假阳性**：`pgrep -f "puma-backend-0.1.0.jar"` 会匹配到我自己那条包含该字符串的
  shell 命令行，看起来像"有残留"；用 `pgrep -a java` 复核为**无残留**，端口也全释放。
* 我唯一"造过假象"的地方是 §2.1 备注里那次启动器 `:-` 把空串变成 `sink` 的测量，已作废并在报告里写明。

### 8.1 签字依据

| # | 结论 | 原始产物 |
|---|---|---|
| 1 | 110 文件 / `3ff75dea…`；openapi 仍 `64669c2d…` | `r6d_before.txt` / `r6d_after.txt` |
| 2 | 相对 R6C 只改 `MailConfig.java` + 1 个新测试，`application.yml` 未动 | §1.1 的哈希比 / 树 diff |
| 3 | 四组合告警矩阵（1 / 0 / 1 / 0） | `r6d_startup_warnings.log` + 4 份 `r6d_srv_*.log` |
| 4 | 大小写/空格覆盖、未知值静默 | `r6d_bypass_probe.log` |
| 5 | 新测试是真断言且含双向反向对照 | `MailConfigWarningsTest.java` 全文 + §3 运行输出 |
| 6 | 4 个回归类全绿；后端 87 / SDK 24 / 103 | `r6d_focus_tests.log` / `r6d_backend_suite.log` / `r6d_sdk_suite.log` / `r6d_pytest.log` |
| 7 | checklist 已改 14/4 且与全文自洽 | §5 + `[auth-sweep]` 两行 |
| 8 | 自称的表哈希 / 变异 58/58/0 / gauntlet 13 层 663 s | §4（只读数核对，未重跑） |
| 9 | 我没改交付物 | §8 对账块 |

---

> **后续（R6E）**：本条保留（未知/空 `delivery` 静默回落）已被修复，我做了窄复验 —— 见
> **`evidence/independent-verifier/ROUND6E.md`**（新冻结修订 110 文件 / `5b777acf…`）。
> 6 种组合 6 次真服务逐格符合预期，判据已与实际投递判据合一 ⇒ **这条缝确认修好**。
> 但我在同一轮里抓到**同类缝的另一半**：`PUMA_AUTH_OWNERSHIP_MODE` 写错或留空会**静默等价 `off`**
> （跳过邮箱归属校验、零告警；实测可用他人邮箱 `someone.else@stu.pku.edu.cn` 换到 `/auth/me` 200 的可用令牌）。
> 结论：**代码侧可以收口**，但收口清单请保留这一条已知运维风险。
