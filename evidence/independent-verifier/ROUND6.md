# 第 6 轮（R6B）独立验证报告 —— 令牌吊销 + 邮箱归属验证

**验证者**：独立验证者（本轮第 6 轮盲测，B 次；上一轮被中断的那次记作 R6A）
**被验证修订**：源码清单 107 文件 / `tree_sha256 = e79e40ab8643d21393607bd170d3e20f0932ca9cf379d84279d5b903903a31d0`
**验证时间**：2026-09-29 17:01 → 17:34（+08:00）
**我的全部原始日志**：`evidence/independent-verifier/r6b_*`（清单见文末"签字依据"）

---

## 0. 判词

> ## 信带保留。
>
> **一句话理由**：这份修订的核心主张我**逐条自己跑过并成立** —— 冻结清单 107 文件哈希一致；`ApiContractTest`
> 在副本上对 6 种漂移有 5 种变红（契约层不是空转）；起真服务后 C（吊销）与 D（归属）的 41 项黑盒断言全过；
> 三套件 78/24/103 与**完整 58 个变异体 58/58 全杀 0 活**均在我自己的运行里复现；交付者自报的三条"差点被
> 漏掉"的地方，我用影子工程对照实验**独立复现了它们的 RED 机理**（去掉 `noRollbackFor` → 计数用例红；
> 把"整批删台账"加回去 → 结构性回归用例红；把 D3 载荷的 `jti` 去掉后再施加 `MUT-BE-15` → 变异体**存活**）。
>
> **保留来自两处真实缺陷**（都不是交付者已承认的那些）：
> 1. `SmtpMailSender` 的 STARTTLS **不做主机名校验**（`SSLSocketFactory.getDefault().createSocket(host, port)`
>    没有 endpoint identification）。我用自建 CA 给 `wrong.example.com` 签的证书（CA 已进 JVM trustStore）
>    让客户端连 `127.0.0.1` 时 **TLSv1.3 握手成功并完整投递了邮件**。攻击者只要有一个受信 CA 签发的任意域
>    名证书 + 网络位置，就能冒充 SMTP 服务器并收割 `smtp-username/password`（AUTH LOGIN）与验证码。
> 2. 冻结 SPEC 的 **S25 明写"响应与日志不含码"**，但默认投递实现 `SinkMailSender` 用 `LOG.info` 把**明文码**
>    写进应用日志，且 `application.yml` 里 `ownership.delivery` 的默认值就是 `sink`。断言它的测试只覆盖了
>    "库"与"响应"，`EVIDENCE §16.5` 的 F18 行把判据悄悄改写成"库里只有盐+摘要；响应里……"，**删掉了"日志"**。
>
> 另有一处交付者**已如实承认**的残留（`scope=mailbox` 的 TOCTOU 窗口），我用自己的实验证明它确实是
> "晚一次、不是永久"（见 §3.4）—— 这一点**不构成保留**。

---

## 1. 冻结与自证（支持"107 文件 + tree_sha256"这条主张）

```
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：107 个文件  tree_sha256 e79e40ab8643d21393607bd170d3e20f0932ca9cf379d84279d5b903903a31d0
EXIT=0
```

清单自身的哈希：`04cd403e…`（动手前 = 收工后，见 §6）。`files` 是 107 条 path→sha256，逐文件比对，不是只对总哈希。

**关于上一轮遗留的"文档漂移"**：取证日志（`rediscovery-openapi-drift-forensics.log`）的第 [4] 条声称
"把还原后的文件再改回 `revokeX` 就得到冻结时记录的篡改版哈希"。我在**副本**上复现了：

```
$ cp docs/openapi/puma-v1.json evidence/independent-verifier/r6b_work/puma-v1.copy.json
$ # 在副本上把 "/api/v1/auth/revoke\"" 改成 "/api/v1/auth/revokeX\""
$ sha256sum puma-v1.copy.json
4f449e4d7ba683e82daf7efc2b63455e9f261488212ddda0a2760c4c0612c7f9
# 取证日志记录的篡改版 = 4f449e4d7ba683e82daf7efc2b63455e9f261488212ddda0a2760c4c0612c7f9  → 逐字节相同
```

**结论**：还原是那次篡改的精确逆操作，当前字节与文档所述一致；真文件从未被我碰过（当前
`docs/openapi/puma-v1.json` = `64669c2d…`，动手前后一致）。取证日志第 [5] 条"与更早的 `75dc0d15…` 仍不同、
原因是 JSON 往返重新格式化"我**无法证伪也无法证实**（那份旧字节不存在），但它的**语义**我另行独立复核了（§2）。
把这条记成"可接受但不可复核的残留"。

---

## 2. 契约与公开面（支持"S28 契约层不是空转 + 匿名路由恰好 4 条"）

### 2.1 文档与实际路由的静态复核

```
openapi 3.1.0  paths: 15   operations: 18   schemas: 26
PUBLIC(security:[]) = ['GET /api/v1/health', 'POST /api/v1/auth/token',
                       'POST /api/v1/auth/challenge', 'GET /api/v1/auth/policy']
```

`AuthFilter.ANONYMOUS_PATHS`（源码第 36 行）正是同样 4 条。运行期：匿名
`/auth/me`、`/questions`、`/auth/revoke` 全部 401（§3.1 原始输出）。

### 2.2 在**影子工程根**上制造漂移，看 `ApiContractTest` 会不会红

`ApiContractTest.spec()` 用 `Path.of("..","docs","openapi","puma-v1.json")`（相对 Maven basedir），
所以我搭了一个影子根：`evidence/independent-verifier/r6b_work/shadow/{backend/{pom.xml,src→真src},docs/openapi/}`，
只让文档指向副本。**从头到尾没有写过一个字节到真文件。**

| 变体 | 结果 | 原始输出 |
|---|---|---|
| v0 只做 JSON 重新格式化 | **绿**（不脆） | `Tests run: 3, Failures: 0` |
| v1 `revoke` → `revokeX` | **红** | `ApiContractTest.documentedOperationsMatchServedRoutes:68` |
| v2 把 `/auth/challenge` 的 `security:[]` 删掉 | **红** | `…documentedOperationsMatchServedRoutes:69`（公开集合） |
| v3 加一条幽灵路由 `/api/v1/ghost` | **红 ×2** | 同上 + `everyOperationPublishesTheSharedErrorEnvelope:88` |
| v4 删掉某操作的 `default` 错误信封 | **红** | `everyOperationPublishesTheSharedErrorEnvelope:85` |
| v5 给错误码 enum 加一个不存在的码 | **红** | `errorCodeEnumMatchesThePublishedList:103` |

阳性对照：影子文档换回原样后 3/3 绿。⇒ **"清单只证明自冻结以来没变过，不证明它是对的"这句话是真的，
而语义层确实抓得住漂移**（与 EVIDENCE §16.3 第五件事的结论一致，但这是我自己跑出来的，不是复读）。

---

## 3. 搭真服务打它（支持 S15–S28 的绝大多数主张）

起服务：`evidence/independent-verifier/r6b_serve.sh <port> <mode> <rev> <required> <log> <db> <delivery>`，
`java -jar backend/target/puma-backend-0.1.0.jar`（我 `rm -rf backend/target` 后自己打的包，避免陈旧 class）。

### 3.1 `mode=code` + `delivery=sink` + 吊销开 + `required=true`：**41/41 PASS**

（原始输出：`r6b_probe_code.log`；探针：`r6b_probe_live.py`）

```
[anon /api/v1/auth/me]      -> HTTP 401 {"detail":"A valid bearer token is required",...}
[challenge E1]              -> HTTP 202 {"email":"stu1@stu.pku.edu.cn","expires_at":"...","delivery":"email"}
[token E1 缺码/乱码/错码]    -> 401 / 401 / 401
[token E1 正确码]           -> HTTP 200 {..."token":"eyJ..."}
[复用同一枚码]              -> HTTP 401
[E2 的码 用在 E1]           -> HTTP 401      [E2 的码 用在 E2] -> HTTP 200
[E3 错码第1..3次]           -> 401 401 401
[E3 用正确码（预算已耗尽）] -> HTTP 401      ← 预算耗尽后**正确码也 401**
[E4 challenge #1..#3]       -> 202 202 202   [#4] -> HTTP 429
[revoke T1 scope=token]     -> 200 {"revoked":1,"scope":"token"}
[T1 after revoke]           -> 401           [T1B 同邮箱另一枚] -> 200   [T2 别的邮箱] -> 200
[revoke 未知 scope]         -> 400           [空 scope 体] -> 200 {"scope":"token"}
[revoke E1 mailbox (T1 已吊销/T1B 活)] -> 200 {"revoked":1,...}   ← 已吊销的不重复计数
[revoke E5 mailbox + body 注入 E6]     -> 200 {"revoked":3,...}   ← 计数 == 手里 3 枚
[E5 token#1/#2/#3 after]    -> 401 401 401   [E6 after] -> 200
[自签带 jti（对照）]        -> 200           [自签不带 jti] -> 401
PASS=41  FAIL=0
```

其中"自签"是我用 HS256 + 自己算出的策略指纹（`sha256("required\0edu\0stu,student\0")[:16] = 1ce80aa35379e2ae`，
与服务签发令牌里的 `pol` **独立算得一致**）手工签的令牌 —— **带 jti 的对照 200**，所以"不带 jti → 401"
可归因于 `jti` 规则本身，而不是我签错了（这条对照很多实现者不做）。

### 3.2 `mode=off`（默认）/ 吊销关闭 / 鉴权可选

```
[off challenge]      -> 400 {"detail":"mailbox ownership verification is disabled; ..."}
[off token 无 code]  -> 200     [off 令牌可用] -> 200          ← 旧单步流程等价
[带令牌 revoke（吊销已关闭）] -> 503 {"code":"upstream_unavailable"}   ← 不假装成功
[吊销关闭后令牌仍可用]        -> 200                                  ← 也没有假吊销
[匿名 revoke（PUMA_AUTH_REQUIRED=false）] -> 401    ← 交付者踩坑后补的那条，成立
[匿名 questions（关鉴权）]  -> 200  {"items":[],"total":0,...}     ← 旧行为未被破坏
```

### 3.3 明文码：库 / 响应 / 日志（**部分推翻 S25 的字面判据**）

我用了**文件版 H2**，跑完直接查表 + 扫字节：

```
$ java -cp h2-2.4.240.jar org.h2.tools.Shell ... -sql "select * from auth_challenges limit 5;"
ID | ATTEMPTS | CODE_HASH | CONSUMED_AT | CREATED_AT | EMAIL | EXPIRES_AT | SALT
4a6e113c-… | 1 | 5dcd90d3…5446 | 2026-09-29 09:03:53.995 | … | stu1@stu.pku.edu.cn | … | 72a3d24049c82182d028de6e712ccbe1
d8084687-… | 3 | 53085bec…a6f4 | null         | … | stu3@stu.pku.edu.cn | … | 9b5b7d4c0afd225233870dc847f1ec77
```

* **列只有 `salt` + `code_hash`**，我按 `sha256(salt + ":" + code)` 逐条复算，3/3 与库里的值**逐字节吻合**。
* **明文码不入库**：11 枚不同的码在 DB 字节里命中 **0**；阳性对照是 6 个邮箱地址**全部命中**（说明扫描有能力），
  另抽 220 个随机 6 位串命中 0。⇒ "库里不落明文"成立。
* **响应不落码**：`/auth/challenge` 的 202 体里只有 email/expires_at/delivery；错误体里连 6 位数字的形状都没有。
* **日志落码（见 §4.2）**：`r6b_srv_code.log` 里 `mailbox-ownership code for …: NNNNNN` 出现 **11 次**，是
  `SinkMailSender` 的 `LOG.info`。这就是我保留意见的第 2 条。

### 3.4 `scope=mailbox` 的 TOCTOU 窗口：是"晚一次"，**不是永久逃逸**（支持 16.7.5，推翻"永久"的可能）

交付者承认那个交错"进程内无法确定性复现"，所以只有结构性断言 + 手工 RED 演练。我在**影子工程**里
自己写了一个测试（`r6b_java/R6bLedgerWindowTest.java`，只存在于我的副本，不进交付物）：

```
Tests run: 2, Failures: 0, Errors: 0     ← BUILD SUCCESS
  ① 窗口令牌（第一次 revokeAll 读完台账之后才签发）在台账里可见，且**这一次**吊销不杀它（窗口真实存在）
  ② 紧接着的**下一次** revokeAll 必须杀掉它  → 断言通过 ⇒ 不是永久逃逸
  ③ 反向对照：在两个 revokeAll 之间把该邮箱的台账行整批删掉（旧 forget 的等价效果），
     再吊销 3 次，该令牌**依然活着** ⇒ 这才叫永久逃逸，且说明 ② 不是"断言写松了"
```

⇒ 交付者"永久逃逸已修、剩下的是真正的时序窗口"这个说法**成立**，且比它的描述更硬。
`grep -rn "forget|deleteBySubject" backend/src sdk/java/src pipeline/puma tools` 只剩注释里的字面提及，
`TokenLedger.forget` / `deleteBySubject` 确实已删干净。

---

## 4. 真实缺陷（最小复现 + 原始输出 + 严重度）

### 4.1 【中高】STARTTLS 不做主机名校验 —— 可被"任意受信证书"冒充 SMTP 服务器

`SmtpMailSender` 第 87-88 行：

```java
try (Socket tls = SSLSocketFactory.getDefault().createSocket(host, port)) {
    tls.setSoTimeout(timeoutMillis);
    ...
```

`createSocket` 返回的 `SSLSocket` 默认 `endpointIdentificationAlgorithm == null` ⇒ **只校验证书链，不校验
证书名字与本机要连的 host 是否一致**。对比交付者自己写的强化项（CR/LF、超时、dot-stuffing、不降级、
5xx 一律失败）都做得很到位，唯独漏了这一步，而这一步正是"能拿到任意域名证书的攻击者"唯一的门槛。

**最小复现**（我的原始命令与输出；证书与 stub 都在 `evidence/independent-verifier/`）：

```bash
# 1) 自建 CA，签发两张证书：local(SAN IP:127.0.0.1) 与 wrong(SAN DNS:wrong.example.com)，都进 JVM trustStore
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.crt -subj "/CN=R6B Test CA" -days 2
openssl x509 -req -in wrong.csr -CA ca.crt -CAkey ca.key -out wrong.crt -extfile <(echo "subjectAltName=DNS:wrong.example.com")
keytool -importcert -alias r6bca -file ca.crt -keystore trust.jks -storepass changeit -noprompt

# 2) 假 SMTP 服务器（STARTTLS 广告 + 新连接上做 TLS 握手）
python3 evidence/independent-verifier/r6b_smtp_stub.py tls_wrongname 19012 tr.json wrong.chain.pem wrong.key

# 3) 真客户端连 127.0.0.1
java -Djavax.net.ssl.trustStore=…/trust.jks -Djavax.net.ssl.trustStorePassword=changeit \
     -cp backend/target/classes:slf4j-api.jar:… R6SmtpProbe 127.0.0.1 19012 puma@localhost "" "" true 10 \
     stu1@stu.pku.edu.cn 123456
RESULT=OK                      ← 握手成功、邮件投递成功
```

转录（`r6b_smtp_tls_results.log`）：

```
############ tls_wrong_name (port=19012 starttls=true) ############
driver: RESULT=OK
  tls=True negotiated=TLSv1.3 connections=2
  C: STARTTLS
  S: 220 ready to start TLS
  N: connection #2
  N: TLS 握手成功 TLSv1.3          ← 证书名字是 wrong.example.com，我们连的是 127.0.0.1
  C: MAIL FROM:<puma@localhost>
  C: RCPT TO:<stu1@stu.pku.edu.cn>
  C: DATA ... C: Your PUMA access code is 123456. ... C: .
  S: 250 2.0.0 queued
  N: tls 后对话结束: DONE
```

**两组对照，排除"是我的装置不校验"**：

| 场景 | 结果 | 说明 |
|---|---|---|
| `tls_local_name`（受信 CA，SAN=IP:127.0.0.1） | `RESULT=OK` | 阳性对照：装置在该成功时能成功 |
| `tls_wrong_name`（受信 CA，SAN=DNS:wrong.example.com） | **`RESULT=OK`** | **缺主机名校验** |
| `tls_untrusted_ca`（不受信 CA） | `mail delivery failed; no access code was sent`，服务端 `SSLV3_ALERT_CERTIFICATE_UNKNOWN` | 链校验**是**生效的 ⇒ 缺的正是主机名校验 |

**影响**：任何能拦截到 `smtp-host:port` 流量的人（内网 ARP/DNS 劫持、恶意 Wi-Fi、配置指向被接管的 IP），
只要手上有一张**任意域名**的受信证书（免费 DV 证书即可，甚至企业内网的其它受信 CA），就能完整冒充 SMTP
服务器：不仅拿到验证码（= 直接绕过 D 邮箱归属），还会收到 `AUTH LOGIN` 送出的 `smtp-username` /
`smtp-password`（base64，不是加密）。这与 SPEC F21"传输安全不能是摆设"的意图直接冲突。

**修法（我不修，只指出）**：`SSLSocket` 上设 `SSLParameters.setEndpointIdentificationAlgorithm("HTTPS")`
后再 `startHandshake()`；或改用 `SSLSocketFactory.createSocket(Socket, host, port, true)` 并显式握手。
`SmtpMailSenderTest` 的类注释**自己就写明了**这条空白："已知未覆盖（如实记账）：真实 TLS 握手（自签证书 +
信任链）没有自动化测试，只有『请求了 STARTTLS 而服务器不支持时必须失败』这一条" —— 这点必须给它记上，
交付者没有藏。我的批评更窄：**"没测"和"测了也会通过"是两件不同的事** —— 这里不是"少一条用例"，
而是**代码里确实缺了主机名校验**；`§16.7.2` 与测试注释都只把它描述成"未自动化测试"，
读者很容易读成"补个用例就行"。

### 4.2 【中】冻结 SPEC 的 S25 说"日志不含码"，实际默认投递把明文码写进日志

* 冻结 SPEC（`spec/SPEC-token-revocation-mailbox-ownership.md`）S25 原文：
  > `Scenario: S25 码不落明文：库里是盐+哈希，`**`响应与日志不含码`**
* 实现：`SinkMailSender.sendCode` →
  `LOG.info("mailbox-ownership code for {} (delivery=sink, dev only): {}", email, code);`（INFO 级，明文）
* 默认值：`backend/src/main/resources/application.yml` →
  `delivery: ${PUMA_AUTH_OWNERSHIP_DELIVERY:sink}` ⇒ **只要有人打开 `PUMA_AUTH_OWNERSHIP_MODE=code`
  而没同时改 delivery，码就进日志**。
* 断言它的测试 `MailboxOwnershipTest.thePlaintextCodeIsNeverStoredAndNeverLeaks` 只查了
  "库里的 salt/hash 不含码" 与 "错误响应体不含码/不含 6 位数字形状"，**没有任何日志断言**。
* `EVIDENCE §16.5` 的 F18 行把它改写成 "（库里只有盐+摘要；响应里连『6 位数字的形状』都不许有）"——
  **"日志"两个字被删掉了**，于是判据与断言自洽了，但与冻结 SPEC 不自洽。

**最小复现**：我 §3.1 那次运行的日志里就有 11 处明文码：

```
mailbox-ownership code for stu1@stu.pku.edu.cn (delivery=sink, dev only): 476137
mailbox-ownership code for stu2@stu.pku.edu.cn (delivery=sink, dev only): 960573
mailbox-ownership code for stu3@stu.pku.edu.cn (delivery=sink, dev only): 512736
```

**影响**：日志通常会被采集/长期保存/给运维看。拿到日志的人可以合法完成任意邮箱的归属流程 —— 这恰恰是
D 要防的事。`delivery=smtp` 时不会发生（`SmtpMailSender` 只 `LOG.debug` 邮箱名）。
**这不是"偷偷放宽"**：交付者把 sink 写成"dev only"并在文档里提过；问题在**默认组合**和**判据措辞**。

**我建议的处置**（不代改）：要么把 S25 改成"`delivery=smtp` 时响应与日志不含码；`sink` 是开发态，
明文码会进 INFO 日志"，要么把 sink 的日志降级为**只打后 2 位/打指纹**，并加一条断言。
两种都不难，但**必须让判据与实现说同一句话**。

---

## 5. 自报三条缺陷：我独立复现的 RED 机理（**全部成立**）

方法：`r6b_work/shadow2_base` = `backend/src` 的**副本**（488 KB）+ pom + 文档副本；每个变体从 base
重新拷贝、打补丁、跑 `mvn -o -B -f <shadow>/backend/pom.xml test`。**真文件从未被改**（收工哈希为证）。

| 变体 | 我的改动（在副本上） | 结果 | 结论 |
|---|---|---|---|
| 基线 | 无 | `Tests run: 78, Failures: 0` | 影子工程自洽 |
| `rollback` | 去掉 `@Transactional(noRollbackFor = ApiException.class)` | **红 2 条**：`MailboxOwnershipTest.attemptBudgetIsChargedPerChallenge`、`….wrongCodesExhaustTheAttemptBudgetAndEvenTheRightCodeThenFails` | 自报缺陷①**机理属实**：没有 `noRollbackFor`，计数被回滚吞掉，而且**确实有一条断言计数（不只看状态码）的用例守住它** |
| `forget` | 在 `TokenLedger` 里加回 `forget(subject)`（`deleteAll(findBySubjectAndExpiresAtAfter(...))`）并在 `revokeAll` 末尾调用 | **红 1 条**：`TokenRevocationTest.mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable` | 自报缺陷②的**手工 RED 演练可复现**：那条结构性用例**不是摆设** |
| `dejti_alone` | 只把 D3 载荷里的 4 处 `jti` 删掉（源码不动） | **绿**（4/4） | 说明这些载荷此时只是"因为缺 id 被拒" |
| `dejti_mut15` | 上一行 + 手工施加 `MUT-BE-15`（`\|\| !claims.path("exp").isNumber()` → `\|\| false`） | **绿**（4/4）⇒ **变异体存活** | 自报缺陷③**机理属实**：新增的 jti 规则把 exp/iat 类型混淆用例**变成了空断言**，只有变异层能捅出来 |
| `pristine_mut15` | 只有 `MUT-BE-15`，载荷保持冻结原样 | **红**：`TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections:163` | 修复后考察**恢复真实**：同一个变异体被重新杀死 |
| `redundant delete` | 删掉 `issue()` 的 `catch` 里的 `repository.delete(challenge)` | **绿** | 印证 EVIDENCE 说的"那句话是**显式冗余**"（`issue()` 的事务回滚已保证行不落库），不是隐藏漏洞 |

---

## 6. 变异层与套件：抽样 + 全量（支持 "58/58/0" 与 "78/24/103"）

**我跑的是工具的一份副本**（`evidence/independent-verifier/r6b_mutants_local.py`），与
`tools/mutants_api_sdk.py` **只差 2 行**（把 `ROOT` 固定到真仓库根、把 `REPORT` 指向我自己的目录），
为的是**不覆盖官方 `evidence/mutation-report.json`**。`diff` 只有那 2 行（`r6b_mutants_local.py` 可复核）。
变异逻辑、`run_suite`、还原自证**完全一致**，被变异的仍是**真源码**（工具本就如此）。

```
唯一性预检通过：58 个变异体，涉及 15 个文件

（抽样 22 个，我自己选的 ID，含交付者点名的 15/16）
MUT-BE-15  ✅ 杀死 [S2]  … 例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections
MUT-BE-16  ✅ 杀死 [S2]  … 例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections
MUT-BE-27  ✅ 杀死 [S15] … 例: TokenRevocationTest.mailboxScopeRevokesEveryTokenOfThatMailboxOnly 等 4 条
MUT-BE-32  ✅ 杀死 [S21] … 例: MailboxOwnershipTest.attemptBudgetIsChargedPerChallenge 等 2 条
MUT-BE-40  ✅ 杀死 [S15] … 例: AuthDisabledModeTest.revocationStillRequiresAnIdentityWhenAuthenticationIsOptional
MUT-SDK-8/9/10 ✅ 杀死      例: PumaClientTest.challengeIsAnonymousEvenWhenTheClientHoldsCredentials 等
…（22 条全列出在 r6b_mutants_sample.log）
手工变异：22/22 杀死，0 存活，0 编译失败
还原自证：全部目标文件 sha256 与变异前一致 ✅  还原后 backend/sdk 套件 ✅ 全过
```

```
（随后跑了完整 58 个）
手工变异：58/58 杀死，0 存活，0 编译失败
报告：evidence/independent-verifier/r6b_mutation-report.json
{"total":58,"killed":58,"survived":[],"invalid":0, "all restored": true}

$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：107 个文件 …   ← 变异器跑完源码逐字节还原
```

与我之前独立跑的套件数字一致：**backend 78 / SDK 24 / pytest 103**（`r6b_backend_suite.log`、
`r6b_sdk_suite.log`、`r6b_pytest.log`）。⇒ EVIDENCE §16.6 的四个数字**全部复算成立**。

---

## 7. 手写 SMTP：8 个场景（支持 S27/S28，并给出 §4.1）

假服务器：`r6b_smtp_stub.py`（Python socket，记录每一行协议）；驱动：`R6SmtpProbe.java`（只调
`SmtpMailSender.sendCode` 并原样打印结果）。原始输出：`r6b_smtp_results.log` / `r6b_smtp_tls_results.log`。

| 场景 | 我观察到的 | 判定 |
|---|---|---|
| `normal`（多行 `250-` 问候 + `250 SIZE`） | 完整 `EHLO→MAIL FROM→RCPT TO→DATA→.→QUIT`，`RESULT=OK`，DATA 内容与模板逐行一致 | ✅ 多行响应解析正确 |
| `no_starttls`（服务器不广告 STARTTLS） | `ApiException :: mail delivery failed (SMTP reply 500)`，转录里**没有** `MAIL FROM` | ✅ **不降级**（明文升级请求失败即整体失败） |
| `mail550` / `rcpt550` / `data550` | 均 503；异常消息里**只有三位码**：`(SMTP reply 550)` / `(554)` | ✅ 5xx 一律失败；**服务端文本（我埋的 `CANARY-SMTP-TEXT`）没有回显进异常/HTTP** |
| `silent_after_ehlo`（超时 1 s） | `mail delivery failed; no access code was sent` | ✅ 超时真实生效 |
| 端口无人监听 | 同上 | ✅ 连接失败即失败 |
| CR/LF 注入（发件人/收件人） | 被 `requireClean` 在**发出任何字节之前**拒成 503 | ✅（另外 `EmailPolicy.normalize` 上游也禁 ISO 控制字符） |
| TLS 三元组 | 见 §4.1 | ⚠️ **主机名校验缺失** |

关于 dot-stuffing：`sendCode` 的 body 只有固定模板 + 6 位数字，**没有任何一行会以 `.` 开头**，所以
`dotStuff` 的 `.` 前缀分支在这条调用路径上**不可达**（我无法在不改源码的前提下触达它）。终止符
`\r\n.\r\n` 的正确性在转录里可见。⇒ 我不把它写成"已通过"，它只是**在这个调用契约下不可能被触发**。

---

## 8. 被迫修改的三处既有测试：必需，还是偷偷放宽？（支持 M2）

我找到了**历史冻结副本**（第 3/5 轮验证者留下的 `r5_frozen/`、`revert/`），因此可以**逐行 diff**，
不必只听交付者的说法：

**① `TokenServicePropertyTest`（vs `r5_frozen/TokenServicePropertyTest.java`）**

```
-        String ok = "{\"iss\":\"puma\",\"pol\":\"" + fingerprint + "\",\"sub\":\"" + STUDENT + "\",";
+        String ok = "{\"iss\":\"puma\",\"pol\":\"" + fingerprint + "\",\"sub\":\"" + STUDENT
+                + "\",\"jti\":\"crafted-claims\",";
-                "{\"iss\":\"puma\",…,\"sub\":123,\"exp\":9999999999,\"iat\":1}",
+                "{\"iss\":\"puma\",…,\"sub\":123,\"jti\":\"crafted-claims\",\"exp\":9999999999,\"iat\":1}",
（另两处 sub:"" / sub:"   " 的载荷同形同样地补了 jti；craft() helper 也补了 jti）
```

**只多了 `jti`，断言集合、载荷集合、`assertUnauthorized` 一处未动** ⇒ 不是放宽。而且我的
`dejti_mut15` 实验证明**这个补丁是必需的**（不补，`MUT-BE-15/16` 就存活）。

**② `AuthBoundaryAdversarialTest`（vs `revert/…/AuthBoundaryAdversarialTest.java`）**

```
-        assertThat(publicRoutes).hasSize(3);
+        assertThat(publicRoutes).containsExactlyInAnyOrder(
+                "GET /api/v1/health", "POST /api/v1/auth/token", "GET /api/v1/auth/policy",
+                "POST /api/v1/auth/challenge");
```

**数个数 → 点名 4 条**：严格**收紧**（"悄悄多开一个匿名入口"再也躲不过去）✅ 与交付者说法一致。

**③ `PumaClientTest`（无旧副本 ⇒ 用"类的粒度 + 方法名集合"旁证）**

```
旧（第 3 轮 r3_sdk_suite.log）: PumaClientTest 10, PumaClientAdversarialTest 7, TokenManagerConcurrencyTest 1  = 18
新（本轮 我跑的）           : PumaClientTest 16, PumaClientAdversarialTest 7, TokenManagerConcurrencyTest 1  = 24
```

`PumaClientTest` 里 10 条与吊销/归属无关的旧用例名（`obtainsATokenOnceAndReusesItForBusinessCalls`、
`refreshesTheTokenOnceAfterARejectionAndRetriesTheCall`、`retriesIdempotentGetOnServerErrorsButNeverRepeatsASubmittedQuestion`、
`mapsErrorBodiesToStableCodes`、`reportsUnreachableBackendAsTransportFailure`、`uploadsMultipartWithQuestionStrategyAndImageBytes`、
`validatesInputsLocallyWithoutTouchingTheNetwork`、`readsDatasetsAndImagesAndDeletesRecords`、
`listsStrategiesExperimentsAndAwaitsCompletion`、`awaitExperimentFailsWhenTheRunNeverFinishes`）
**一条不少**，新增的正是 6 条（challenge/exchangesAOneTimeCode/tokenManagerPresentsTheConfiguredCode/
revokeDropsTheCachedToken/revokeRejectsAnUnknownScope/mailboxRevokeForgetsTheSpentOneTimeCode），
另两个类计数与名称都没变。⇒ "只增不改、+6"**成立**。
（"既有 18 条断言一字未改"这句我**只能给到"未删未改名、计数吻合"的强度**：SDK 测试没有历史副本，
我无法逐行比对断言文本。桩里那句"任意 `token-N` 都算有效"位于**新增**用例
`revokeDropsTheCachedTokenSoTheNextCallReauthenticates` 内部，不会掩盖旧断言。）

---

## 9. 完整 gauntlet：我这轮自己跑的 13 层

```
$ bash tools/gauntlet-api-sdk.sh
source-state pass / lint pass / secrets pass / backend pass / sdk pass / python pass / coverage pass /
mutation pass / ownership-e2e pass / smtp-stub pass / smoke pass / suite-health pass / source-state-after pass
================ gauntlet 汇总（585s）================      结果：ALL LAYERS PASSED
```

我这次运行里的分层数字（原始日志抄存在 `evidence/independent-verifier/r6b_official_gauntlet/`）：

* `mutation`：`total 58 / killed 58 / survived [] / invalid 0`（495 s）
* `backend` 78 / `sdk` 24 / `pytest` 103 passed
* `coverage`：负控通过；`改动行覆盖（SUBSTITUTED, sys.settrace …）：命中 0/1`（与"Java 覆盖率 UNAVAILABLE /
  Python SUBSTITUTED"的声明一致，没有把它写成 pass）
* `smoke`：`{"status":"passed", "fixture_model_calls":22, "sdk":{… "coverage":0.0}, "scientific_result": false}`
  —— `scientific_result: false` 是诚实的（**零真实供应商调用**）
* `source-state-after`：`107 个文件 tree e79e40ab…` 一致

**流程披露（我必须说）**：官方 `tools/gauntlet-api-sdk.sh` 会写 `evidence/gauntlet-logs/*.log` 与
`evidence/gauntlet-summary.json`（本轮任务明确允许触发），**并且** `mutation` 层会写
`evidence/mutation-report.json`（任务没点名）。我先把这 4 项 + `evidence/smoke.json` 打包备份，
跑完把自己那份留档到 `r6b_official_gauntlet/`，然后**解包还原**：

```
$ diff <(跑前我的全 evidence 哈希表) <(还原后同一张表)   → 逐字节一致 ✅
（跑动期间只有 gauntlet-summary.json 与 mutation-report.json 变过，二者已原样还原）
```

⇒ 我**没有**在交付物里留下任何字节级改动（`git status` 59 行前后逐行一致，见 §10）。

---

## 10. 收工对账：我没改交付物

```
=== R6B BEFORE 2026-09-29T17:01:06+08:00 ===        === R6B AFTER 2026-09-29T17:33:32+08:00 ===
04cd403e… source-state.json                          04cd403e… source-state.json
64669c2d… docs/openapi/puma-v1.json                  64669c2d… docs/openapi/puma-v1.json
1c3fd198… CLOSURE-CHECKLIST.md                       1c3fd198… CLOSURE-CHECKLIST.md
cadd5dd3… EVIDENCE-backend-only-api-sdk.md           cadd5dd3… EVIDENCE-backend-only-api-sdk.md
5b00aaa5… SPEC-token-revocation-mailbox-…md          5b00aaa5… SPEC-token-revocation-mailbox-…md
edc7f8ce… mutation-report.json                       edc7f8ce… mutation-report.json
                                                    38583a13… mutation-table.md   ← §16.6.1 声明的凭据，复核一致
                                                    d938d1d4… gauntlet-summary.json
```

* `git status --porcelain` 动手前/收工后**逐行一致**（59 行，`r6b_git_before.txt` / `r6b_git_after.txt`；
  写完本报告后又复对一次：`r6b_git_status_before_only.txt` vs `r6b_git_status_final_only.txt`，diff 为空）
* `python3 tools/source_state.py --verify evidence/source-state.json` 收工后仍 `107 文件 / e79e40ab…`
* 无残留 java 进程、无残留监听端口（18080-18083/19001-19013 已全部停掉）
* 我新增的文件**全部**在 `evidence/independent-verifier/` 下（`r6b_*`）；`backend/target`、`sdk/java/target`
  是构建产物，不在被验证源码集内
* **唯一一次碰"副本以外"的是本次 gauntlet 的工具产物，已逐字节还原**（§9 披露）

---

## 11. 我打不穿的地方 / 交付者措辞的夸大或含糊

**打不穿的**（我不假装做到）：

1. `docs/openapi/puma-v1.json` 与更早那份 `75dc0d15…` 的关系**不可复核**（旧字节已不存在）。我只能说：
   当前字节的**语义**与实现一致（§2.1/§2.2），且它相对"篡改版"是精确逆操作（§1）。
2. `docs/openapi/` 在 git 里是**未跟踪**目录（`?? docs/openapi/`），所以没有版本库兜底 —— 这条我确认了，
   也和 §16.3 说的一致。
3. SDK 测试没有历史副本：`PumaClientTest` 我只做到"未删未改名 + 10+6=16 与旧 10 吻合"（§8③），
   **没有**逐行比对旧断言文本。
4. Java 改动行覆盖率仍然 `UNAVAILABLE`（与声明一致，我也没有 jacoco）。
5. `dotStuff` 的"以 `.` 开头的行"分支在 `sendCode` 的固定 body 下不可达，我没有触达它（§7）。
6. 真实 SMTP 服务器 / 真实 provider 我都没打（离线 + 不用别人的凭据）。**"零真实供应商调用"这条是真的。**
7. 我自己的 TLS 实验用的是 Java 默认 `SSLSocketFactory` 与 JDK 默认 truststore 语义；**生产镜像里
   truststore 若被换成只含内网 CA，攻击面会变化**，但"没有主机名校验"这个结论与 truststore 内容无关。

**措辞夸大/含糊之处**（按严重度降序）：

1. **S25 的判据被悄悄改窄**（真实缺陷，§4.2）：SPEC 写"响应**与日志**不含码"，`EVIDENCE §16.5` 的 F18 行
   只写"库里 + 响应里"。这不是撒谎，但是**判据与断言互相迁就**——读 EVIDENCE 的人不会知道日志里有码。
2. **"TLS 握手路径未测"这个说法太轻**（§4.1）：`§16.7.2` 与 `SmtpMailSenderTest` 的类注释都如实记了
   "真实 TLS 握手没有自动化测试"（值得肯定，不是隐瞒），但**都只说"没测"**，没有说
   "即使补上握手测试，用一张任意域名的受信证书也照样会通过，因为代码没有做主机名校验"。
   这两句话对读者的含义完全不同：前者像"欠一条用例"，实际是"有一扇门还没装锁"。
3. **"手工重放/演练"类证据的地位**：`rediscovery-ledger-leak-red.log` 是真的（我独立复现了那条用例会红），
   但它是**交付者自己贴的一段 `[ERROR]` 文本**，不是可复算的脚本产物。我在 §5 用可重跑的
   `r6b_shadow_experiments.py` 把它升级成了可复核的实验。
4. **"58/58 全杀 0 活"在报告里没有说"变异体的选题范围"**：读 CLOSURE-CHECKLIST 的人容易把它当成
   "代码被全面变异过"。实际是**人手挑的 58 个针对性场景**（没有 PITest/mutmut），
   不可与"变异得分 100%"混为一谈。这一点 §16.7.1 提了覆盖率，但**没提变异体是手工挑选**的采样性质。
5. **"13 层全过"容易被读成"技术上全绿"**：其中 `coverage` 层的真实输出是
   `SUBSTITUTED … 命中 0/1`（负控），`suite-health` 是"没有 pytest-randomly 的替代物"。
   清单 §2 的 M8 行其实写清楚了，但 §0 的一句话状态里只有"13 层全过"这个数字。
6. `ApiContractTest` 被描述成"契约层的价值就在这里"。它确实抓得住**路由/公开集合/错误信封/错误码枚举**
   的漂移（我 6 个变体试出 5 种红），但**抓不住**：schema 属性名/类型、状态码集合、示例体、
   `challenge` 的 202 语义是否正确。我不认为这是缺陷（手写文档 + 离线约束下的合理取舍），
   但"契约测试"这个名字的覆盖范围比它听上去小。

---

## 12. 签字依据清单（每条都指到我自己的原始产物）

| # | 主张 | 我的证据文件 | 结论 |
|---|---|---|---|
| 1 | 107 文件 / tree `e79e40ab…` | 终端输出（§1）；`r6b_hashes_after.txt` | ✅ |
| 2 | 漂移还原是精确逆操作 | `r6b_work/puma-v1.copy.json`（哈希 `4f449e4d…`） | ✅ |
| 3 | 契约层不是空转 | `r6b_contract_v*.log`、`r6b_contract_control.log` | ✅（5/6 变体红） |
| 4 | 匿名路由恰好 4 条 | §2.1 + `r6b_probe_code.log` | ✅ |
| 5 | C/D 的端到端行为（S15–S22、S26） | `r6b_probe_code.log`（41/41）、`r6b_srv_off.log`、`r6b_srv_revoff.log`、`r6b_srv_optional.log` | ✅ |
| 6 | 明文码不落库 | DB dump 摘录 + `r6b_srv_code.log`（阳性对照 6/6） | ✅ |
| 7 | 明文码**落日志**（默认 sink） | `r6b_srv_code.log` 里 11 处 `mailbox-ownership code for …` | ⚠️ **缺陷** |
| 8 | 三条自报缺陷的机理 | `r6b_shadow_experiments.log`（7 个变体） | ✅ 全部成立 |
| 9 | `scope=mailbox` 窗口是"晚一次"非永久 | `R6bLedgerWindowTest.java` + `r6b_ledger_window.log`（2/2 绿） | ✅ |
| 10 | 78 / 24 / 103 | `r6b_backend_suite.log`、`r6b_sdk_suite.log`、`r6b_pytest.log` | ✅ |
| 11 | 变异体 58/58/0 | `r6b_mutants_full.log`、`r6b_mutation-report.json`、`r6b_mutants_sample.log` | ✅ |
| 12 | 变异器不留痕 | 跑后 `source_state --verify` 通过 + 我的副本只差 2 行 | ✅ |
| 13 | SMTP 协议 6 类行为 | `r6b_smtp_results.log` | ✅ |
| 14 | **SMTP 缺主机名校验** | `r6b_smtp_tls_results.log`（三组对照） | ⚠️ **缺陷** |
| 15 | 三处被迫改动的性质 | §8 的 diff（历史冻结副本） | ✅ 必需/收紧，非放宽 |
| 16 | 13 层 gauntlet 全过（585 s） | `r6b_gauntlet_stdout.log`、`r6b_official_gauntlet/` | ✅ |
| 17 | 我没改交付物 | §10 的前后哈希 + `git status` 逐行 diff | ✅ |

**最终判词重申**：**信带保留** —— 可以把这一版当作"两个新能力已实现且有护甲"的修订来依赖；
但在修掉 §4.1（STARTTLS 主机名校验）与把 §4.2（日志明文码）的判据/默认值说清之前，
不要把它读成"`mode=code` 的生产部署已经安全"。

---

> **后续**：本报告的两处缺陷已由交付者修复，我做了焦点复验（R6C，新冻结修订 109 文件 /
> `a094a00e…`）。结论见 **`evidence/independent-verifier/ROUND6C.md`**：两处**都修好了**
> （我用同一套自建 CA 夹具 + 影子删行实验逐条证伪式验证），但"`mode=code` 的生产部署已安全"
> 这句话仍不成立 —— 另有 4 条保留（首条：默认 SMTP 是明文且无启动告警）。
