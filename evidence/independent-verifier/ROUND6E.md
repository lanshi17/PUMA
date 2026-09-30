# 第 6 轮 E 次（R6E）窄复验报告 —— 只验 R6D 那条新保留（未知/空 `delivery` 静默回落 sink）的修复

**验证者**：独立验证者（R6B/R6C/R6D 的同一人）
**被验证修订**：**110 文件** / `tree_sha256 = 5b777acfdf18410d9eb32a9f8f24eaecbdb7359d1830cd65a4799b414bd4cbf6`
**参照修订**：我 R6D 验过的 `3ff75dea…`
**验证时间**：2026-09-29 18:40 → 19:00（+08:00）
**原始产物**：`evidence/independent-verifier/r6e_*`（清单见 §6）

---

## 0. 判词

> ## 那条缝**修好了**，而且这次是"跟着解析结果走"，不是又挪了一次字面量。6 种组合 6 次真服务，逐格符合预期。
>
> | 组合（都是真服务，数**整份启动日志**的 WARN） | `cleartext` | `never leave this process` | 全部 WARN | R6D 时 |
> |---|---|---|---|---|
> | `delivery=smtp` + `start-tls=false` | **1** | 0 | **1** | 1 ✔ |
> | `delivery=smtp` + `start-tls=true` | 0 | 0 | **0** | 0 ✔ |
> | `mode=code` + `delivery=sink` | 0 | **1** | **1** | 1 ✔ |
> | `mode=code` + `delivery=smt`（拼错） | 0 | **1** | **1** | **0 ✗ → 现在 1** ✅ |
> | `mode=code` + `delivery=`（空串） | 0 | **1** | **1** | **0 ✗ → 现在 1** ✅ |
> | `mode=off` + `delivery=sink`（默认开发） | 0 | 0 | **0** | 0 ✔ |
>
> 空串那一格我按你的要求**直连 `java -jar` 显式传值**跑，并在日志里先自证
> `env 里 PUMA_AUTH_OWNERSHIP_DELIVERY 的长度 = 0，值 = []` —— 不会再被我自己启动器的 `:-sink` 吃掉。
> 文案也如自称带上了实际取值：`delivery='smt'` / `delivery=(empty)` / `delivery='sink'`。
>
> **代码层面它是真的收敛了**：告警判据 `boolean smtpDelivery = "smtp".equalsIgnoreCase(delivery)` 与
> `mailSender()` 选 bean 的判据**现在是同一个表达式**（都是 `trim()` 后比 `"smtp"`），所以"告警的对象"与
> "实际发生的投递"不可能再错开。两条 WARN 在 `smtpDelivery` 上互斥 ⇒ **任何配置最多只会响 1 条**（实测亦然），
> 没有刷屏/叠加风险。新增用例 5/0，后端 **88/0**、SDK 24、pytest 103（都是我自己跑的）。
>
> ---
> ### 但我又找到**一条新的保留（中低）**，和刚修掉的那条是同一类缝的另一半：`mode` 写错或留空会**静默关闭邮箱归属校验**
>
> `codeRequired()` 是 `"code".equalsIgnoreCase(mode.trim())`，于是 `PUMA_AUTH_OWNERSHIP_MODE=cod`（拼错）
> 或 `MODE=`（空串）与 `off` 完全等价 —— **不做任何邮箱归属校验**，而所有告警判据都以
> `codeRequired()` 为前提，所以**一声不吭**。实测（`delivery=sink`，整份启动日志 **0 条 WARN**）：
>
> ```
> mode='cod'   → POST /auth/token {"email":"someone.else@stu.pku.edu.cn"}（无 code）→ 200 + JWT
>              → GET /auth/me 带这枚令牌 → 200 {"email":"someone.else@stu.pku.edu.cn","authenticated":true,…}
>              → POST /auth/challenge → 400（"ownership verification is disabled"）
> mode=''      → 与上面逐项相同（0 条 WARN、200 + 可用令牌）
> mode='off'   → 同上（这是**文档规定的**单步流程，属正常）
> mode='code'  → 1 条 WARN；同样不带 code 的 /auth/token → 401；/auth/challenge → 202
> ```
>
> 也就是说：**一个把 `mode` 拼错、或把 `PUMA_AUTH_OWNERSHIP_MODE` 留空的部署，会以为自己做邮箱归属校验，
> 实际是"知道学号邮箱就能拿走令牌"的老流程，而且没有任何信号。**
> 这一条比 R6D 那条更值得记：R6D 那条是 **fail-closed**（码发不出去、没人能登录），
> 这条是 **fail-open**（把一道安全闸整个跳过去）—— 方向相反。修法一模一样，一行判据：
> `if (!codeRequired() && !"off".equalsIgnoreCase(mode.trim())) LOG.warn("unrecognised mode … falls back to off")`。
>
> ### 收口判词（可以直接抄进交付报告的收口清单）
>
> > **R6E：R6B/R6C/R6D 三轮提出的全部缺陷与保留项均已修复、且被我独立复现；本轮"未知/空 `delivery` 静默回落"
> > 确认修好（6 种组合 6 次真服务逐格符合预期，判据已与实际投递判据合一）。代码侧可以收口，不需要再改。
> > 但收口清单里请**保留一条已知运维风险**：`PUMA_AUTH_OWNERSHIP_MODE` 写错或留空会静默等价于 `off`
> > （跳过邮箱归属校验、无任何启动告警；实测可用他人邮箱换取可用令牌），建议按同样方式补一行启动告警，
> > 或在部署文档写明"`mode` 只接受 `off`/`code`，其余取值等同 `off`"。**

---

## 1. 哈希与边界

```
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：110 个文件  tree_sha256 5b777acfdf18410d9eb32a9f8f24eaecbdb7359d1830cd65a4799b414bd4cbf6
$ sha256sum docs/openapi/puma-v1.json
64669c2df720b27fca69d2a3d8201e4c2acca350547b35cde6364c54fa7accdb   ← 仍与 R6B/R6C/R6D 完全相同
```

### 1.1 相对 R6D 只动了三个文件（**我自己比出来的**）

用我 R6D/R6C 记录过的哈希逐条比（15 个 auth 域文件），**恰好 3 个变了、其余未变**：

```
*变了[R6D] backend/src/main/java/org/puma/auth/MailConfig.java            b8500ea72472d13a -> 0c68e65627fea729
*变了[R6D] backend/src/test/java/org/puma/auth/MailConfigWarningsTest.java cf6199c600d5 -> b4935406fbde0f2d
*变了[R6C] backend/src/test/java/org/puma/auth/SinkMailSenderTest.java    347de4cebc31 -> 20505b638ceb40df
未变：AuthFilter / TokenService / RevocationStore / ChallengeService / SmtpMailSender / OwnershipProperties /
      SmtpMailSenderTest / SmtpMailSenderTlsTest / TokenRevocationTest / MailboxOwnershipTest / AuthBoundaryAdversarialTest
```

整棵树 diff（对着我 R6C 的副本，其中 `SinkMailSender`/`SmtpMailSender` 两处是**我自己 R6C 影子实验**留下的改动）
只多报这两个已知的自我改动与 `MailConfig` / `MailConfigWarningsTest` / `SinkMailSenderTest` —— 与上面的哈希比完全吻合。
`backend/src/main/resources/application.yml` 的 mtime 仍是 **17:35:31**（默认值与前缀未动）。
18:36–18:40 那批 mtime 变动仍是变异工具"跑-还原"的老面孔（内容哈希未变）。

### 1.2 新的判据（`MailConfig.ownershipStartupWarnings`）

```java
String delivery = properties.getDelivery() == null ? "" : properties.getDelivery().trim();
boolean smtpDelivery = "smtp".equalsIgnoreCase(delivery);      // ← 与 mailSender() 选 bean 用的是同一个表达式
if (smtpDelivery && !properties.isSmtpStartTls()) { LOG.warn("… travel in cleartext …"); }
if (properties.codeRequired() && !smtpDelivery) {             // ← 从"字符串等于 sink"改成"跟解析结果走"
    LOG.warn("… delivery={} (anything other than 'smtp' falls back to the in-process sink) …",
             delivery.isEmpty() ? "(empty)" : "'" + delivery + "'");
}
```

我逐字对照了 `mailSender()`：`if ("smtp".equalsIgnoreCase(properties.getDelivery() == null ? "" : properties.getDelivery().trim()))`
—— **两边现在是同一个判定**，所以"告警说的"和"实际做的"在结构上就不可能再错开（这正是 R6D 那条缝的根因）。
两条 WARN 在 `smtpDelivery` 上互斥 ⇒ 任何配置最多 1 条。

---

## 2. 主验：6 种组合各起一次真服务（原始输出）

```
$ SKIP_PROBES=1 bash evidence/independent-verifier/r6e_warn_run.sh    （原始：r6e_warn_run.log）
=== 先证明'空串'真的是空串（R6D 的教训） ===
  env 里 PUMA_AUTH_OWNERSHIP_DELIVERY 的长度 = 0，值 = []

################ smtp_plaintext : mode='code' delivery='smtp' smtp-start-tls=false ################
健康检查: 200   日志行数: 46
含 'travel in cleartext' 的行数: 1     含 'never leave this process' 的行数: 0     含 ' WARN ' 的行数（整份日志）: 1
    WARN org.puma.auth.MailConfig : puma.auth.ownership.delivery=smtp with smtp-start-tls=false: the SMTP password (AUTH LOGIN) and the access code travel in cleartext; enable STARTTLS or make sure the relay is only reachable over a trusted link

################ smtp_starttls : mode='code' delivery='smtp' smtp-start-tls=true ################
健康检查: 200   日志行数: 45
含 'travel in cleartext' 的行数: 0     含 'never leave this process' 的行数: 0     含 ' WARN ' 的行数（整份日志）: 0

################ code_sink : mode='code' delivery='sink' smtp-start-tls=false ################
健康检查: 200   日志行数: 46
含 'travel in cleartext' 的行数: 0     含 'never leave this process' 的行数: 1     含 ' WARN ' 的行数（整份日志）: 1
    WARN org.puma.auth.MailConfig : puma.auth.ownership.mode=code with delivery='sink' (anything other than 'smtp' falls back to the in-process sink): codes never leave this process, so nobody can read them; set delivery=smtp for a real deployment

################ typo_smt : mode='code' delivery='smt' smtp-start-tls=false ################
健康检查: 200   日志行数: 46
含 'travel in cleartext' 的行数: 0     含 'never leave this process' 的行数: 1     含 ' WARN ' 的行数（整份日志）: 1
    WARN org.puma.auth.MailConfig : puma.auth.ownership.mode=code with delivery='smt' (anything other than 'smtp' falls back to the in-process sink): …      ← R6D 时这里是 0

################ empty_delivery : mode='code' delivery='' smtp-start-tls=false ################
健康检查: 200   日志行数: 46
含 'travel in cleartext' 的行数: 0     含 'never leave this process' 的行数: 1     含 ' WARN ' 的行数（整份日志）: 1
    WARN org.puma.auth.MailConfig : puma.auth.ownership.mode=code with delivery=(empty) (anything other than 'smtp' falls back to the in-process sink): …      ← R6D 时这里是 0

################ default_dev : mode='off' delivery='sink' smtp-start-tls=false ################
健康检查: 200   日志行数: 45
含 'travel in cleartext' 的行数: 0     含 'never leave this process' 的行数: 0     含 ' WARN ' 的行数（整份日志）: 0
```

六格**全部**符合你的预期；六次健康检查全 200（行为未变）；空串那格有"长度为 0"的自证；
文案里没有主机名/账号/口令/验证码。

> **一次我自己的脚本 bug，如实交代**：我第一版把这个脚本的 `case_run` 实参顺序写成 `name mode delivery tls port`，
> 而函数签名是 `name port mode delivery tls` —— 于是端口位收到了 `code`，服务全部起不来（日志里是
> `Error processing condition on … TomcatServletManagementContextAutoConfiguration`）。
> 我改了实参顺序重跑，上表是修好后的结果。（同一版脚本里"镜像探针"那一段的参数是对的，所以它的结果有效。）

---

## 3. 主验之外：我自己加的镜像探针（发现 §0 那条新保留）

```
$ bash evidence/independent-verifier/r6e_warn_run.sh      （原始：r6e_mode_probe.log）
################ mode='cod' + delivery=sink ################
健康: 200   整份启动日志的 WARN 数: 0
POST /auth/token {email}（不带 code）→ HTTP 200
   响应: {"email":"stu1@stu.pku.edu.cn","token":"eyJhbGciOiJIUzI1NiIs…"}
POST /auth/challenge {email} → HTTP 400

################ mode='' + delivery=sink ################
健康: 200   整份启动日志的 WARN 数: 0
POST /auth/token {email}（不带 code）→ HTTP 200
POST /auth/challenge {email} → HTTP 400

################ mode='off' + delivery=sink ################
健康: 200   整份启动日志的 WARN 数: 0      （文档规定的单步流程，正常）
POST /auth/token → 200 ; POST /auth/challenge → 400

################ mode='code' + delivery=sink ################
健康: 200   整份启动日志的 WARN 数: 1      ← 只有它响
POST /auth/token {email}（不带 code）→ HTTP 401  {"detail":"A valid bearer token is required",…}
POST /auth/challenge {email} → HTTP 202
```

并用**别人的**邮箱做了加固证明（`r6e_mode_typo_proof.log`）：

```
################ 加固证明：mode='cod'（拼错）+ 用不认识别人邮箱拿到的令牌 ################
整份启动日志的 WARN 数: 0
1) POST /auth/token {"email":"someone.else@stu.pku.edu.cn"}（没说自己是这个邮箱的主人，也没收到任何码）
   → 拿到令牌: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJ…（JWT 长度 287）
2) 用这枚令牌 GET /auth/me:
{"email":"someone.else@stu.pku.edu.cn","authenticated":true,"policy":"1ce80aa35379e2ae"}
   HTTP 200
```

⇒ 不是"理论上会降级"，是**真的能拿到一枚可用令牌**（`/auth/me` 200，身份就是那个不属于你的邮箱）。
`mode=code` 时同样调用是 **401**，说明这道闸本身是好的 —— 缺的只是"取值写错时没人告诉你"。
（`mode=code` 那条 401 来自 `ChallengeService.consume` 的 `TokenService.unauthorized()`，
是刻意的"不告诉失败原因"，属既有设计。）

---

## 4. 新用例与套件

`MailConfigWarningsTest` 现在 **5 条**，新增的一条
`anUnrecognisedOrEmptyDeliveryIsCalledOutTooBecauseItAlsoFallsBackToTheSink` 同时覆盖
`"smt"` 与 `""` 两种情况，断言 `contains("never leave this process")` + 一句中文 `as(...)` 说明理由；
`capture()` 里补上了 `logger.detachAndStopAllAppenders()`（我 R6D 提的小瑕），`SinkMailSenderTest` 同样补了。
真断言、真反向对照（`theDefaultDevelopmentCombinationStaysQuiet` 仍是 `logText(captured).isEmpty()`）。

```
$ mvn -o -B -f backend/pom.xml test -Dtest='MailConfigWarningsTest,MailboxOwnershipTest,TokenRevocationTest,ApiContractTest'
[INFO] Tests run: 5, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.MailConfigWarningsTest
[INFO] Tests run: 7, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.TokenRevocationTest
[INFO] Tests run: 9, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.MailboxOwnershipTest
[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.ApiContractTest
[INFO] Tests run: 24, Failures: 0, Errors: 0, Skipped: 0        ← BUILD SUCCESS

$ rm -rf backend/target && mvn -o -B -f backend/pom.xml test
[INFO] Tests run: 88, Failures: 0, Errors: 0, Skipped: 0        ← 自称 88 属实（78+3+2+4+1）
$ mvn -o -B -f sdk/java/pom.xml test   → Tests run: 24, Failures: 0, Errors: 0
$ pipeline/.venv/bin/python -m pytest pipeline/tests -q → 103 passed
```

自称的元数据也都对上了：`mutation-table.md` 实际哈希 **`51b5e8bb…`** ✓，其表头声明的报告哈希
`85ab0821…` 与当前 `evidence/mutation-report.json` **一致** ✓，总数 `58 / 58 / [] / 0` ✓，
`gauntlet-summary.json` = **13 层 / 662 s / skipped 0 / 逐层 pass** ✓（这两项我只读数核对，未重跑）。

文档侧也核了：`CLOSURE-CHECKLIST.md` 第 36–37 行把我的 R6D 发现与"WARN 不是安全门"的定性都记上了；
`EVIDENCE` §17.6 是 R6D 的忠实记录（连我那句"最强说法"都原样照抄，没有拔高）。**这两处我没发现失真。**

---

## 5. 保留项汇总（R6E 收口时的全量账）

| # | 保留 | 级别 | 状态 |
|---|---|---|---|
| 1 | **`mode` 写错/留空静默等价 `off`**（跳过邮箱归属校验、无告警；实测可用他人邮箱换到可用令牌） | **中低·新** | **未修**，一行判据即可（§0 给了写法）；建议至少写进部署文档 |
| 2 | 两条 WARN 是"把静默变可见"，不阻断启动（启动瞬间、只看健康 200 的编排会丢） | 信息（已如实入档） | 有意取舍，接受 |
| 3 | 空值布尔环境变量导致启动绑定失败 | 低（已接受为设计取舍，`.env.example` 已写明） | 接受 |
| 4 | `scope=mailbox` 的 TOCTOU"晚一次"窗口 | 低 | 已知，未动 |
| 5 | 真实 SMTP 中转 / 供应商 / IdP 未打；Java 改动行覆盖 `UNAVAILABLE` | 信息 | 离线限制 |

**没有"会阻塞正确配置下的生产安全"的新发现**：正确配置（`mode=code` + `delivery=smtp` + `start-tls=true`）
下，R6B 的两处缺陷已修、R6C 的隐私项已修、R6D 的静默已修、R6E 的这条缝已修。第 1 条是**误配检测**的空白，
不是代码漏洞 —— 但它和刚修掉的那条是同一类，所以我不建议把它从收口清单里悄悄划掉。

---

## 6. 纪律与收工对账

```
$ diff r6e_gs_before.txt r6e_gs_after.txt     → 空（git status --porcelain 59 行逐行一致）
$ 关键文件前后对比（8 个）                     → 全部一致：
   source-state.json / openapi 64669c2d… / CLOSURE-CHECKLIST / EVIDENCE / SPEC 5b00aaa5… /
   mutation-report 85ab0821… / mutation-table 51b5e8bb… / gauntlet-summary
$ python3 tools/source_state.py --verify …    → 110 文件 / 5b777acf…（收工后仍是它）
$ pgrep -a java                               → 无 java 进程
$ ss -ltn | grep 181xx                        → 18170–18180 全部已释放
```

* 新增文件全部在 `evidence/independent-verifier/` 下（`r6e_*`）；**真源码与官方 `evidence/*.json` 一个字节未动**
  （本轮没触发官方 gauntlet，也没覆写官方报告）。
* 所有起服务的实验都用**直连 `java -jar` + 显式 env**（唯一一次 `bash r6b_serve.sh` 是 R6D 的教训来源，
  本轮没有再用它跑空串场景）。

### 6.1 签字依据

| # | 结论 | 原始产物 |
|---|---|---|
| 1 | 110 文件 / `5b777acf…`；openapi 仍 `64669c2d…` | `r6e_before.txt` / `r6e_after.txt` |
| 2 | 相对 R6D 只动 `MailConfig.java` + 2 个测试类 | §1.1 哈希比 + 整树 diff |
| 3 | 6 组合矩阵：1/0/1/**1**/**1**/0 | `r6e_warn_run.log` + 6 份 `r6e_srv_*.log` |
| 4 | 空串确为真空串（长度 0） | `r6e_warn_run.log` 开头自证行 |
| 5 | 判据与 `mailSender()` 已合一；两条 WARN 互斥 | §1.2 代码对照 |
| 6 | `mode` 拼错/留空 → 0 告警 + 可用令牌 | `r6e_mode_probe.log` / `r6e_mode_typo_proof.log` |
| 7 | 新用例 5/0；定向 24/0；后端 88/0；SDK 24；pytest 103 | `r6e_focus_tests.log` / `r6e_backend_suite.log` / `r6e_sdk_suite.log` / `r6e_pytest.log` |
| 8 | 表 `51b5e8bb…` / 报告 `85ab0821…` / 58-58-0 / gauntlet 13 层 662 s | §4（读数核对，未重跑） |
| 9 | 我没改交付物 | §6 对账块 |

---

> **后续（R6F）**：本条保留（`mode` 写错/留空静默等于 `off`，fail-open）已被修复，我做了窄复验 —— 见
> **`evidence/independent-verifier/ROUND6F.md`**（新冻结修订 111 文件 / `65819c64…`）。
> `cod` / 空串 / `Codes` **真启动一律拒启**（退出码 1、端口从未打开），那条 fail-open 路径**不可达** ⇒
> **本条可以从收口清单里划掉**；`off`/`code`/不设/`CODE`/`" off "` 都照常启动。
> 仅剩一条通用空白：环境变量**键名**写错仍静默（所有环境变量共有，非本属性特有）。
