# 第 6 轮 C 次（R6C）焦点复验报告 —— 只验两处修复

**验证者**：独立验证者（R6B 的同一人）
**被验证修订**：**109 文件** / `tree_sha256 = a094a00ef8ba81f4d14d18dee17d97c7e379a4d94f41734f72e9e9de72c2dbc5`
**参照修订**：R6B 的 `e79e40ab…`（107 文件）—— 我用 R6B 留下的源码副本做了**逐文件 diff**，不是靠交付者的描述
**验证时间**：2026-09-29 17:50 → 18:05（+08:00）
**原始产物**：`evidence/independent-verifier/r6c_*`（清单见 §9）

---

## 0. 判词

> ## 两处都修好了。但"`mode=code` 的生产部署已安全"这句话**仍然不能成立** —— 原因不在这两处修复。
>
> **① STARTTLS 主机名校验：修好了。** 用**我自己 R6B 那套 CA/证书夹具**（同一批字节，不是他的测试）
> 原样复跑：受信 CA + 错名证书 → 现在 TLS 握手**失败**、服务端**收不到任何 AUTH/MAIL/RCPT/DATA**、
> 客户端侧 `503`；同 CA 正确名（IP SAN）→ 完整投递（阳性对照）；不受信 CA → 仍然被拒（链校验没被绕过）。
> 在**影子副本**上把 `setEndpointIdentificationAlgorithm("HTTPS")` 那一行删掉，**攻击原样复活**
> （错名证书又握手成功、20 行协议含 AUTH/MAIL）—— 说明修复是这句话起作用，新用例也不是空转。
> 客户端日志里能看到 JDK 的原话：`mail delivery failed: (certificate_unknown) No subject alternative names matching IP address 127.0.0.1 found`。
>
> **② 默认日志里的明文码：修好了。** 起真服务（`mode=code` + `delivery=sink`，开关**不设**）：
> 45 行日志里 `mailbox-ownership` 出现 **0** 次、6 位数字形状出现 **0** 次。
> 为了证明"不是把功能打哑了"，我**不读日志**，直接把文件版 H2 里的 `salt`+`code_hash` 拿去做
> 10⁶ 次 SHA-256 **暴力还原**出真码 `396452`（该码在日志里同样出现 **0** 次），再用它走
> `POST /auth/token` → **200 拿到令牌**。阳性对照：`PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=true` 时日志里
> 出现明文码 `587040`，用它兑换 → 200。
>
> **仍然保留的 4 条**（都不是这两处修复引入的，但都影响"生产安全"这个更强的读法）：
> 1. **默认 SMTP 是明文**：`smtp-start-tls` 默认 `false`、`smtp-port` 默认 `25`，而应用**没有任何启动告警**。
>    生产上如果只设了 `delivery=smtp` 而没打开 STARTTLS，`AUTH LOGIN` 的账号口令与验证码**全程明文**——
>    这时连证书都不需要，被动嗅探就够了。R6C 的修复只保护"已经开了 STARTTLS"的部署。
> 2. `scope=mailbox` 的 TOCTOU 窗口仍在（交付者已如实承认，R6B 我验过是"晚一次、非永久逃逸"）。
> 3. **空值布尔环境变量会让应用起不来**（`PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=` 空串 → `Failed to bind ...
>    to boolean`）。这是**旧族问题**（`PUMA_AUTH_OWNERSHIP_SMTP_START_TLS=` 空串一模一样），新开关只是加入其中。
> 4. 真实 SMTP 中转/真实供应商仍未打过（离线），AUTH 只在假服务器上验过。

---

## 1. 哈希与边界

```
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：109 个文件  tree_sha256 a094a00ef8ba81f4d14d18dee17d97c7e379a4d94f41734f72e9e9de72c2dbc5
EXIT=0
$ sha256sum docs/openapi/puma-v1.json
64669c2df720b27fca69d2a3d8201e4c2acca350547b35cde6364c54fa7accdb   ← 与 R6B 完全相同，HTTP 契约未被牵动
```

### 1.1 相对 R6B 到底改了什么（**我自己比出来的**）

R6B 时我把当时的 `backend/src` 原样复制到了 `r6b_work/shadow2_base/`，先确认那份副本确实是 R6B 字节
（`SmtpMailSender` = `8b8302606a8ed991` 等 4 个取样哈希与 R6B 清单一致），然后：

```
$ diff -rq evidence/independent-verifier/r6b_work/shadow2_base/backend/src backend/src
文件 R6B/main/java/org/puma/auth/MailConfig.java 和 NOW/…/MailConfig.java 不同
文件 R6B/main/java/org/puma/auth/OwnershipProperties.java 和 NOW/…/OwnershipProperties.java 不同
文件 R6B/main/java/org/puma/auth/SinkMailSender.java 和 NOW/…/SinkMailSender.java 不同
文件 R6B/main/java/org/puma/auth/SmtpMailSender.java 和 NOW/…/SmtpMailSender.java 不同
文件 R6B/main/resources/application.yml 和 NOW/main/resources/application.yml 不同
只在 NOW/test/java/org/puma/auth 中存在：SinkMailSenderTest.java
只在 NOW/test/java/org/puma/auth 中存在：SmtpMailSenderTlsTest.java
```

**backend 侧一共 5 个文件有改动 + 2 个新测试文件，其余一字未动**（`diff -rq` 是整棵树逐文件比对）。
另外我逐条比对了 33 个 auth 域文件的哈希：`AuthFilter`、`AuthController`、`ChallengeService`、
`TokenService`、`RevocationStore`、`TokenLedger`、`IssuedTokenRepository`、`EmailPolicy`、`TokenRevocationTest`、
`MailboxOwnership*` 等 **29 个完全一致**。
还有一处旁证：变异报告里 **58 条变异体的 `id/suite/file/scenario/bug` 字段与我 R6B 备份的报告逐字段相同**
（`evidence/independent-verifier/r6b_official_gauntlet/mutation-report.r6b.json`），说明被变异的源码位置也没漂。

### 1.2 一个必须说明的时间窗（不是问题，但要说）

我 17:50:45 拍"动手前"快照时，`EVIDENCE-…md` 与 `CLOSURE-CHECKLIST.md` 分别还差 **3 秒 / 15 秒**才写完
（mtime 17:50:48 / 17:51:00），所以这两个**散文文件**的哈希在我会话内变过：

| 文件 | 17:50:45 我看到的 | 收工时的最终字节 |
|---|---|---|
| `evidence/EVIDENCE-backend-only-api-sdk.md` | `161373df…` | `773acd25…` |
| `evidence/CLOSURE-CHECKLIST.md` | `219cf304…` | `8313b296…` |

**源码冻结不受影响**（`source-state.json` mtime 17:39:04，源码 tree 在那一刻就固定了）。
我随后读的 §16.5 的 F18 行、§17 全文都是**最终字节**，所以本报告的判断对应的是最终版本。
其余关键文件收工前后逐字节一致：`source-state.json` `67c8999e…`、`openapi` `64669c2d…`、
`SPEC-token-revocation-mailbox-ownership.md` `5b00aaa5…`（**冻结 SPEC 未被修改**）、
`mutation-report.json` `9b87556f…`、`gauntlet-summary.json` `e78bc3ff…`。
（`mutation-table.md` 由 `38583a13…` 变成 `b697bb1e…`，因为交付者按新报告重新渲染了一遍 ——
它的表头声明的报告哈希 `9b87556f…` 与当前 `mutation-report.json` **一致**，是自洽的。）

---

## 2. ① 的主验：我自己的 CA/证书夹具

夹具是 R6B 那一套（自建 CA + `wrong.example.com` 的受信证书 + 正确名证书 + 另一张不受信 CA 的证书
+ `trust.jks`），驱动是 R6B 那个只调 `SmtpMailSender.sendCode` 的 `R6SmtpProbe`。**同一批字节，不重新生成。**

```
$ bash evidence/independent-verifier/r6c_tls_run.sh
（原始转录：evidence/independent-verifier/r6c_smtp_tls_results.log）
```

| 场景 | R6B（修复前） | **R6C（修复后）** |
|---|---|---|
| 受信 CA + **错名**（SAN=`dns:wrong.example.com`，连 `127.0.0.1`） | `RESULT=OK`，TLSv1.3，**邮件完整投递** | **`RESULT=ApiException :: mail delivery failed; no access code was sent`**；握手失败；连接 #2 上**一行协议都没有** |
| 受信 CA + **正确名**（SAN=`ip:127.0.0.1`） | `RESULT=OK` | `RESULT=OK`，`EHLO→AUTH LOGIN→MAIL→RCPT→DATA（含 246810）→QUIT` 全流程（**阳性对照**） |
| **不受信** CA | 握手被拒 | 握手被拒（链校验仍然生效，没被"一律拒绝"掩盖） |

修复后"错名"那一条的转录：

```
################ tls_wrong_name  (scenario=tls_wrongname port=19109 starttls=true timeout=10s) ################
driver: RESULT=org.puma.api.ApiException :: mail delivery failed; no access code was sent
  tls=False negotiated=None connections=2
  handshake_error: SSLError: [SSL: SSLV3_ALERT_CERTIFICATE_UNKNOWN] …
  C: EHLO puma.local        ← 明文腿只有这两行
  C: STARTTLS
  N: connection #2
  E: TLS 握手失败 SSLError: …
```

**"没有任何 AUTH/MAIL/RCPT/DATA 发出"** 由转录直接证明：明文腿上只有 `EHLO`/`STARTTLS`，
TLS 腿上握手就没成功，所以一行协议也没有。凭据（`puma` / `s3cret` 的 base64）**一个字节都没上过网**。

### 2.1 因果验证：删掉那一行，攻击复活（影子副本，从未改真文件）

```
$ diff -rq → 只把 r6c_work/backend/src/…/SmtpMailSender.java 里的
              parameters.setEndpointIdentificationAlgorithm("HTTPS");  这一行删掉
$ javap -c … | grep -c setEndpointIdentificationAlgorithm
  影子 0 处   真代码 1 处
```

| 影子（无主机名校验） | 结果 |
|---|---|
| 受信 CA + 错名 | **`RESULT=OK`，TLSv1.3，客户端发出 20 行协议且含 AUTH/MAIL** ← 攻击原样复活 |
| 受信 CA + 正确名 | `RESULT=OK`（本来就该过） |
| 不受信 CA | 仍然握手失败（说明链校验与这一行是两件独立的事） |

（原始输出：`evidence/independent-verifier/r6c_shadow_defix_tls.log`）

### 2.2 运维可诊断性

我另外给驱动挂上真 logback 抓了一次 WARN：

```
17:58:56.068 [main] WARN org.puma.auth.SmtpMailSender -- mail delivery failed: (certificate_unknown)
    No subject alternative names matching IP address 127.0.0.1 found
RESULT=org.puma.api.ApiException :: mail delivery failed; no access code was sent
```

⇒ 面向调用方只有一句 `503`（不带凭据、不带码，符合 F18/F21），但**面向运维的 WARN 里有 JDK 的原话**，
能直接看出是"名字对不上"。这一点做对了（只有堆栈没打，`deliveryFailed` 会把 cause 丢掉——可接受）。

---

## 3. ② 的主验：默认配置下日志里 0 处明文码，且功能没哑

```
$ bash evidence/independent-verifier/r6c_sink_run.sh
（原始输出：evidence/independent-verifier/r6c_sink_log_results.log）
```

**A：`mode=code` + `delivery=sink`，`PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE` 完全未设置（=默认 false）**

```
challenge 响应: {"email":"stu1@stu.pku.edu.cn","expires_at":"…","delivery":"email"}
日志行数: 45 ；其中含 'mailbox-ownership' 的行数: 0
日志里 6 位数字形状的出现次数: 0
日志里 'mailbox-ownership code' 的出现次数: 0
```

（R6B 同一配置下我数到 **11 处**明文码 ⇒ 0 vs 11。）

**功能没哑（不靠读日志拿码）**：停服后直接读文件版 H2，把 `salt`+`code_hash` 拿去做 10⁶ 次 SHA-256 暴力还原：

```
stu1@stu.pku.edu.cn | 66dfd4d974a31fb5ac802357952da615 | 07c9499c7e86227805e167663c99e3534f137f9f7bc069a8518692556974465b
从库里还原出的码: [396452]
这个码在 A 的日志里出现次数: 0
用还原出的码换令牌: {"email":"stu1@stu.pku.edu.cn","token":"eyJhbGciOiJIUzI1NiIs…"}
=> 200 且拿到令牌 ✅ 功能没被打哑
```

**B：阳性对照 `PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=true`**

```
'mailbox-ownership code' 出现次数: 1
从日志里读到的码: [587040]
=> 用日志里的码成功换到令牌 ✅（阳性对照成立，断言不是空转）
```

⇒ 源码里 `SinkMailSender` 的默认分支只留一条**不含码**的 DEBUG，`lastCodeFor` 的内存行为一字未改；
`MailConfig.sinkMailSender(OwnershipProperties)` 把开关接上了；`application.yml` 的默认值是 `false`。

---

## 4. 判据措辞与文档自洽

| 位置 | 现状 | 判定 |
|---|---|---|
| 冻结 SPEC S25 | `码不落明文：库里是盐+哈希，响应与日志不含码`（哈希 `5b00aaa5…`，**未改**） | 基准 |
| `EVIDENCE` §16.5 F18 行 | `\| F18 码泄漏（库 / 响应 / **日志**）\| thePlaintextCodeIsNeverStoredAndNeverLeaks（…）+ SinkMailSenderTest（默认投递的日志里不许出现明文码；反向对照：开关打开时必须真的出现）\|` | ✅ **已恢复成 SPEC 原话**，且把新用例挂上了 |
| `EVIDENCE` §16.5 F21 行 | 判据里加了 `**STARTTLS 主机名校验**`，落点写了 `SmtpMailSenderTlsTest`（3 条真握手） | ✅ |
| `EVIDENCE` §16.3/§17 | §17 单独成节，把我的 R6B 结论、两处缺陷、修复与 RED 演练都记下来了；**没有粉饰**（原话写着"不是『漏测』，是改了说法让它看起来过了"） | ✅ |
| `docs/api-contract.md` | sink "deliberately keeps the plaintext code **out** of the application log unless `…SINK_LOG_CODE=true`"；`…TRUST_STORE` "optionally pins a private CA"；"STARTTLS performs hostname verification (endpoint identification), so a certificate that chains to a trusted CA but names a different host is refused" | ✅ 与代码一致 |
| `backend/README.md` | 新增两行：`SINK_LOG_CODE` 默认 `false`（"Left off because codes must not reach logs"）、`SMTP_TRUST_STORE` 默认空 | ✅ |
| `.env.example` | `# PUMA_AUTH_OWNERSHIP_SMTP_TRUST_STORE=…`、`…_TRUST_STORE_PASSWORD=`、`# …SINK_LOG_CODE=false`（附"Off by default (S25 forbids codes in logs)"） | ✅ |
| `CLOSURE-CHECKLIST.md` | 顶部改成 109 文件 / `a094a00e…` / 83 通过 / 13 层 664 s；M2 行写明"公开路由断言由 3 条改为逐条列出 4 条（收紧）" | ✅（但见 §7.2 的陈旧数字） |

**我顺手证伪了一个可能的文档错误**：`backend/README.md` 写"`PKCS12`/`JKS` trust store"，
而代码用的是 `KeyStore.getInstance(KeyStore.getDefaultType())`（= `pkcs12`）。我实测：

```
KeyStore.getDefaultType() = pkcs12
--- 用 getDefaultType() 读 .jks ---   LOADED ok, aliases=[r6bca]      ← JDK 的 pkcs12 实现能读 JKS
--- 用 getDefaultType() 读 .p12 ---   LOADED ok, aliases=[r6bca]
```

⇒ **这句话是对的**，不是过度承诺。

---

## 5. 新测试真实性（读 + 跑 + 影子 RED）

### 5.1 两个新类我都读过：它们真的在断言

* `SmtpMailSenderTlsTest`（295 行）：`keytool` 现生成 PKCS12 证书（**不进仓库、不动 JVM 全局信任库**，
  客户端通过 `smtp-trust-store` 指向临时信任库）；假服务器**真的**做 TLS 握手（明文档 + 二段式连接，
  注释里还写明"第一版桩想原地升级所以卡死"这个坑）。
  ① 错名 → 断言 `failure.status()==503`、`code()=="upstream_unavailable"`、`noneMatch(AUTH/MAIL/RCPT/DATA)`、
  错误文案不含口令/码/凭据 base64；失败时若**没有**抛异常，`exceptionOf` 抛
  `AssertionError("发送本应失败，却成功了")`。
  ② 正确名 → `containsSubsequence(EHLO, AUTH LOGIN, <b64 用户>, MAIL FROM, RCPT TO, DATA, QUIT)` + DATA 里含码。
  ③ 不受信 → 503 且无 AUTH。**三条都有反向对照**。
  （`awaitCommands(6)` 不是竞态隐患：第 87 行的 `sendCode` 是同步跑完 `QUIT` 之后才走到断言的，
  服务端在回 `221` 之前就已经把 `QUIT` 记进列表了。）
* `SinkMailSenderTest`（57 行）：logback `ListAppender` 抓 `SinkMailSender` 这个 logger 的事件，
  默认断言 `doesNotContain(CODE)` 且 `lastCodeFor` 仍等于码；反向对照用 `new SinkMailSender(true)`
  断言 `contains(CODE)`。**不是"跑起来就算过"。**

### 5.2 我手动跑这两个类

```
[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.SmtpMailSenderTlsTest
[INFO] Tests run: 2, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.SinkMailSenderTest
```

### 5.3 影子 RED：把修复逐条拿掉，新用例真的会红

（影子副本 `r6c_work/backend`，原始输出 `r6c_shadow_red.log`）

```
############ 影子 A：删掉 setEndpointIdentificationAlgorithm 那一行 ############
[ERROR] Tests run: 3, Failures: 1, Errors: 0, Skipped: 0
[ERROR] org.puma.auth.SmtpMailSenderTlsTest.aTrustedCertificateForTheWrongNameIsRefusedBeforeAnyCredentialIsSent
java.lang.AssertionError: 发送本应失败，却成功了
	at …SmtpMailSenderTlsTest.aTrustedCertificateForTheWrongNameIsRefusedBeforeAnyCredentialIsSent(SmtpMailSenderTlsTest.java:70)

############ 影子 B：把 SinkMailSender 的 if (logCode) 改成 if (true) ############
[ERROR] Tests run: 2, Failures: 1, Errors: 0, Skipped: 0
[ERROR] org.puma.auth.SinkMailSenderTest.thePlaintextCodeStaysOutOfTheLogByDefault:29 [默认配置下日志里不许出现明文码]
```

**每条影子只红一条用例**（另外的仍绿）⇒ 两个新类都是**定点护甲**，不是靠"顺手拒掉一切"变绿。
交付者 `evidence/rediscovery-smtp-hostname-red.log` 里的 RED 记录（同一用例、同一行 70、同一句
`发送本应失败，却成功了`）与我在影子上跑出来的**逐字吻合** —— 那份演练是真的。

---

## 6. 抽查回归

```
$ rm -rf backend/target && mvn -o -B -f backend/pom.xml test
[INFO] Tests run: 83, Failures: 0, Errors: 0, Skipped: 0      ← 我自己的运行（78 + 3 TLS + 2 sink）
[INFO] Tests run: 24, Failures: 0, Errors: 0, Skipped: 0      ← SDK（rm -rf sdk/java/target 后重跑）
103 passed, 2 warnings in 4.37s                                ← pytest
```

你要的那 4 个回归类都在这次全量里、且全绿：
`MailboxOwnershipTest`(9)、`TokenRevocationTest`(7)、`AuthBoundaryAdversarialTest`(2)、`ApiContractTest`(3)。

**定向变异体我自己重跑了一遍**（用我自己的工具副本，`REPORT` 指向我的目录、`ROOT` 固定到真仓库，
与 `tools/mutants_api_sdk.py` 只差这 2 行）：

```
唯一性预检通过：2 个变异体，涉及 1 个文件
MUT-BE-37  ✅ 杀死 [S27] 请求了 STARTTLS 却静默按明文投递  ← 现在被 4 条用例同时杀死（含 TLS 类 3 条）
MUT-BE-38  ✅ 杀死 [S27] 配置了凭据却从不认证
还原自证：全部目标文件 sha256 与变异前一致 ✅
还原后 backend 套件：✅ 全过
手工变异：2/2 杀死，0 存活，0 编译失败
```

`gauntlet-summary.json` 我读了一遍：13 层、`skipped_requested=0`、664 s、逐层 `pass`（含末层
`source-state-after`）。变异报告：`total 58 / killed 58 / survived [] / invalid 0`。
**这两个数字我这次没有重跑整轮去复算**（你说了"焦点复验、不重跑全部"；R6B 我跑过一次 585 s 的完整
gauntlet 并逐字节还原了它的产物），这里只核到"文件内容自洽 + 声明与我核算的量级一致"。

---

## 7. 保留项（按严重度）

### 7.1 【中低】默认 SMTP 是明文，而且没有启动告警

`application.yml`：`smtp-port: …:25`、`smtp-start-tls: …:false`。也就是说，一个生产部署只要
`delivery=smtp` 而没显式打开 STARTTLS，`AUTH LOGIN` 的 `smtp-username`/`smtp-password` 与验证码
**全程明文上网**。这种配置下 R6B 那个攻击**连证书都不用**（被动嗅探即可），R6C 的修复对它无效。
`grep` 全 `auth` 包 + `PumaApplication`：**没有任何** `LOG.warn` 提示"`mode=code` 配了 sink"
或"`delivery=smtp` 没开 STARTTLS"。文档只写"optional STARTTLS"。
**建议**（不代改）：启动时对这两个组合各打一条 WARN；或把 `delivery=smtp` 且 `start-tls=false` 视为
需要显式确认的配置（例如必须同时设 `…_SMTP_ALLOW_PLAINTEXT=true`）。

### 7.2 【低】`CLOSURE-CHECKLIST.md` 第 32 行是陈旧数字

```
| S1 私有路由无令牌必 401 | AuthBoundaryAdversarialTest（13 私有 / 3 公开，…） | … |
```

而当前真实值是 **14 私有 / 4 公开**（我这次运行里测试自己打印的）：

```
[auth-sweep] 私有路由 14 条: [DELETE /api/v1/questions/probe, GET /api/v1/auth/me, … POST /api/v1/auth/revoke, …]
[auth-sweep] 公开路由 4 条: [GET /api/v1/auth/policy, GET /api/v1/health, POST /api/v1/auth/challenge, POST /api/v1/auth/token]
```

同一份文件第 67 行与第 76 行都写的是 **4 条**（第 76 行还专门说明断言"由 3 条改为逐条列出 4 条"），
所以这是**同一文件内部打架**：第 32 行没跟着更新（C 加了 `/auth/revoke`、D 加了 `/auth/challenge`）。

### 7.3 【低】空值布尔环境变量 → 应用起不来（旧族问题）

```
PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=""  →  Failed to bind properties under 'puma.auth.ownership.sink-log-code'
                                          to boolean: Value: "" … failed to convert String to boolean
PUMA_AUTH_OWNERSHIP_SMTP_START_TLS="" →  Failed to bind properties under 'puma.auth.ownership.smtp-start-tls' …（一模一样）
```

`${VAR:false}` 这种写法在"变量已设置但为空串"时不会回落到默认值，于是空串被绑到 `boolean` 上炸掉。
**这是本轮之前就存在的问题**（`SMTP_START_TLS`、`REVOCATION_ENABLED`、`AUTH_REQUIRED` 同一族），
新开关只是第 5 个成员；`.env.example` 里这几行都是注释掉的，照抄不会踩，但运维把
`PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=` 留空就会启动失败。修法：把属性类型改成 `Boolean`（包装类）
或 `@Value` 带默认，或干脆接受空串。

### 7.4 【信息】我这次**没有**复算的部分

* 完整 13 层 gauntlet（只读了它的 summary 与产物自洽性）；R6B 我完整跑过一次。
* 真实 SMTP 中转、真实供应商、真实 IdP —— 离线环境打不了。
* Java 改动行覆盖率仍 `UNAVAILABLE`（与声明一致，我也没有 jacoco）。

---

## 8. 能不能读成"`mode=code` 的生产部署已安全"？

**不能**，而且我要把话说清楚：**这不是因为这两处修复不彻底**（它们是真的修好了），
而是因为"生产安全"还差另外几件与它们无关的事：

1. **传输层默认是明文**（§7.1）：不打开 STARTTLS 时，前面修的"主机名校验"根本用不上；
2. **部署必须自己把 `delivery` 从 `sink` 改成 `smtp`**：否则 `mode=code` 在生产上**发不出任何码**
   （用户登不进来）。这是 fail-closed 的，不会泄密，但也没有任何启动告警提醒你配错了；
   这一条交付者在 `docs/api-contract.md` 里写明了（sink = "development only"），我认为**属于文档已披露的运维要求**。
3. `scope=mailbox` 的 TOCTOU 窗口仍在（晚一次）；
4. 这些都没被真实中转/真实供应商验证过。

**可以安全地说的是**：**R6B 找到的两处真实缺陷都被修掉了，而且修法是定点、可被影子实验证伪的**；
`mode=code` 这条路现在在"库 / 响应 / 日志"三处都不落明文码，"开了 STARTTLS 的 SMTP 传输"也不接受
名字不对的证书。要再往前一步（"生产部署已安全"），先把 §7.1 的默认值/告警处理掉。

---

## 9. 纪律与签字依据

### 9.1 我没改交付物

```
$ diff r6c_gs_before.txt r6c_gs_after.txt      → 空（git status --porcelain 59 行逐行一致）
$ python3 tools/source_state.py --verify …     → 109 文件 / a094a00e…（收工后仍然是它）
$ pgrep -af puma-backend-0.1.0.jar             → 无残留；18130-18132 / 19108-19110 / 19208-19210 / 18140-18142 端口全部已释放
```

* 我新增的文件**全部**在 `evidence/independent-verifier/` 下（`r6c_*`），包括一个完整的 backend
  影子副本 `r6c_work/backend`（**删掉修复行**的那份，用于 §2.1/§5.3 的因果实验）。真源码从未被改。
* 变异/删行/漂移实验一律在影子副本上做。
* 我**没有**覆写任何官方 `evidence/*.json`：我的变异工具副本把 `REPORT` 指向
  `evidence/independent-verifier/r6c_mutation-report.json`，与 `tools/mutants_api_sdk.py` 只差
  `ROOT`/`REPORT` 两行（`diff` 见 §6 的命令留档）。
* 我确实动过一次官方产物是在 **R6B**（那次 gauntlet 会写 `gauntlet-summary.json` 与
  `mutation-report.json`），当时已**逐字节还原**；R6C 这次**没有触发**官方 gauntlet，所以没有新的这类改动。

### 9.2 签字依据清单

| # | 结论 | 原始产物 |
|---|---|---|
| 1 | 109 文件 / `a094a00e…` | 终端输出（§1）+ `r6c_before.txt` / `r6c_after.txt` |
| 2 | R6B→R6C 只改了 5 个后端文件 + 2 个新测试 | `diff -rq r6b_work/shadow2_base/backend/src backend/src`（§1.1） |
| 3 | `docs/openapi/puma-v1.json` 未变（`64669c2d…`） | §1 |
| 4 | 错名证书现在握手失败、无 AUTH/MAIL | `r6c_smtp_tls_results.log` |
| 5 | 正确名仍完整投递、不受信仍被拒 | 同上（两组对照） |
| 6 | 删掉那一行 → 攻击复活 | `r6c_shadow_defix_tls.log` |
| 7 | 失败原因确实是主机名校验 | logback WARN 原文：`No subject alternative names matching IP address 127.0.0.1 found` |
| 8 | 默认日志 0 处明文码（45 行） | `r6c_sink_log_results.log` |
| 9 | 功能没哑（库暴力还原 `396452` → 200） | 同上 |
| 10 | 开关打开时日志出现码（阳性对照） | 同上 |
| 11 | 新用例不是空转（两条影子 RED） | `r6c_shadow_red.log` |
| 12 | backend 83 / SDK 24 / pytest 103 | `r6c_backend_suite.log` / `r6c_sdk_suite.log` / `r6c_pytest.log` |
| 13 | MUT-BE-37/38 仍被杀、源码还原 | `r6c_mutants_focus.log` |
| 14 | F18/F21/§17/文档已与 SPEC 对齐 | 终端输出（§4） |
| 15 | `PKCS12`/`JKS` 文档说法为真 | 我写的 `KsProbe` 实测（§4） |
| 16 | 空值布尔环境变量导致启动失败（旧族） | 终端输出（§7.3） |
| 17 | checklist 第 32 行陈旧（13/3 vs 实际 14/4） | `r6c_backend_suite.log` 里的 `[auth-sweep]` 两行 |
| 18 | 我没改交付物 | §9.1 |

**最终判词重申**：**两处都修好了**（R6B 提的两条真实缺陷，我用独立夹具 + 影子实验逐条证伪式验证过）；
**不建议**把它读成"`mode=code` 的生产部署已安全"—— 那还差 §7.1 的默认值/告警。

---

> **后续（R6D）**：本条保留 1（启动告警）与保留 2（陈旧行）已被处置，我做了窄复验 —— 见
> **`evidence/independent-verifier/ROUND6D.md`**（新冻结修订 110 文件 / `3ff75dea…`）。
> 结论：两条都真的处置了、四条组合实测可区分、默认组合零噪音；但**新发现一条低severity保留**：
> `delivery` 为空串或拼错时会**回落到 sink 却零告警**（正是这条告警想覆盖的场景）。
