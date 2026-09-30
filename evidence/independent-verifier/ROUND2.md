# ROUND 2 — 对「修复版」的独立对抗复核

独立验证者（adversarial verifier）第二轮。默认假设：修复是错的/是摆设，先找反例，再下结论。
纪律：只读被跟踪文件；未运行 `tools/gauntlet-api-sdk.sh`、`tools/mutants_api_sdk.py`、`tools/source_state.py --write`；
**未读** `evidence/EVIDENCE-backend-only-api-sdk.md`，**未读** `spec/SPEC-backend-only-api-sdk.md` 的 `## Revisions` 段
（这两处按要求回避；因此本报告不引用作者自述，只引用我自己跑出来/读出来的东西）。

---

## 0. 我核验的到底是哪个修订（先看这个）

| 项 | 值 |
|---|---|
| 最终核验修订 | `backend/.../auth/AuthFilter.java` = **`85883c20 9166bb69 cc58871d 6f3038e0 c2a4a7e0 21c8867c 0764bc82 46addd3a`** |
| `TokenService.java` | `a4ac6fed 15602b34 7cc175ca 675b0313 c345e600 c2bbe799 5d8827a7 98642709` |
| `HttpTransport.java` | `9f7ad239 98a48536 a6a3ba88 6806abbb e5560be2 cf513d51 c34edfc7 bdf527e5` |
| `EncodedPathAuthBypassTest.java` | `b8756cbb adf2a305 f99405c8 8dac63c1 396a5633 575382f5 a5a1ce86 1ddc6ae7` |
| 我实际打的那只 jar | `evidence/independent-verifier/r2server.jar`（`997f4e84…`，从该源码 `mvn package` 而来，JDK 25 / Spring Boot 4.1.1 / Tomcat 11.0.24） |
| 源码冻结副本 | `evidence/independent-verifier/r2_frozen/`（含 `HASHES.txt`） |
| 核验结束时再取一次哈希 | 与上表**完全一致，无漂移**（`r2_final_hashes.txt`） |

### ⚠️ 但本轮核验期间仓库被改了 3 次，其中一次把 D1 放回来了

| 时刻 | 我观测到的事实 | 原始证据 |
|---|---|---|
| 11:21（我 round-2 开始时正在跑的那只 jar） | 编码前缀私有路由 **401**（修好了） | `r2_bypass.log`（同一探针对新修订重跑，结果相同） |
| **11:36:05** 作者改动后重建 | **D1 复发**：`GET /%61pi/v1/questions` → **200**、`POST /%61pi/v1/questions` 无令牌 → **201 且落库**、`DELETE` → **204**；`/api/v1/auth/me` 明文 401 | 我当时的探针 stdout（见下）；**已用等价修订复现成文件**：`r2_intermediate_revision_probe.log` + `r2_int_post.json` |
| 11:38:28 / 11:41:52（两次继续改） | 11:38 修好；11:41 那次 `normalize()` 去掉 `;` 剥离（其后又被改回 11:38 内容） | `diff` 输出：`-String clean = parameter < 0 ? segment : segment.substring(0, parameter);` → `+String clean = segment;`；该形态在其自身护甲下 1 failure（`/api%3Bx/v1/questions` 404≠401） |

11:36 那次的**原始输出**（在我核验日志里，非事后编造）：

```
[200] encoded /%61pi/v1/questions          '{"items":[],"total":0,"limit":20,"offset":0}'
[200] encoded /%61pi/v1/auth/me            '{"email":null,"authenticated":false,"policy":"1ce80aa35379e2ae"}'
[200] bad token /%61pi/v1/auth/me          '{"email":null,"authenticated":false,...}'      ← 坏 token 被静默忽略
[201] POST encoded questions (anon write)  '{"answer":"stub answer","abstained":false,...}'
      anonymous write stored id: b03ac99e-b5b0-4d4d-b683-8c625701aea7 marker in history: True
[204] encoded DELETE anon-owned id (no token)
```

复现版本（`path() = normalize(request.getRequestURI())`，即"规范化但不解码"这一形态）在我自己的副本里重建 jar、跑在 18090 端口，原始输出：

```
GET  /api/v1/questions                  -> 401
GET  /%61pi/v1/questions                -> 200  {"items":[],"total":0,"limit":20,"offset":0}
GET  /a%70i/v1/questions                -> 200
GET  /%61%70%69/v1/questions            -> 200
GET  /%61pi/v1/auth/me                  -> 200  {"email":null,"authenticated":false,...}
GET  /%61pi/v1/datasets                 -> 200
GET  /%61pi/v1/strategies               -> 200
GET  /%61pi/v1/experiments              -> 200
GET  /%61pi/v1/datasets/records         -> 200
POST /%61pi/v1/questions (no token)     -> 201  stored id=2365fd6a-0f2a-44b8-992e-5a248bb55bac
GET  /%61pi/v1/questions (no token)     -> 200  marker present: 1
DEL  /%61pi/v1/questions/<id> (no token)-> 204
GET  /%61pi/v1/health                   -> 200
```

**教训（对作者、也对下一轮验证者）**：`解码` 与 `规范化` 是两件事，漏掉任一件就等于 round-1 的 D1。
另外**构建卫生**：源码在动而 `backend/target/classes` 不清理时，maven 的 mtime 增量编译会跑旧 class
——我因此看到同一份源码跑出三种套件结果（全绿 / `/foo/../api/v1/questions` 404 / `/api%3Bx/v1/questions` 404）。
离线环境 `mvn clean` 不可用（`maven-clean-plugin:3.5.0` 未缓存），必须 `rm -rf backend/target`。
**这三次假红全部是陈旧 class，不是代码缺陷**；清空 target 后全量套件 51/0 全绿（见 F）。

---

## 1. 结论表（A–F）

| 项 | 结论 | 一句话 |
|---|---|---|
| A 复跑自己的绕过探针 | **证实（已修好）** | 13 条私路由的编码形态全部 401；编码的**公开**路由仍 200（不是"凡带 % 就 401"的假修复）；编码写路由 401 且不落库 |
| B 路径规范化变体语料库（324 变体 + 头部/请求行级） | **打不穿** | 0 个变体在无令牌下得到 2xx 或到达私有 handler；0 个 5xx；详单见 §3 |
| C 复核 D3（自签令牌） | **证实（已修好）**，1 处残留 | 35 项检查 0 意外；`sub="\u00A0"`（NBSP）仍能通过 `isBlank()`，见 N3 |
| D 复核 D6（SDK 429/5xx 重试） | **证实（已修好）** | POST 429 恰好 1 个请求；GET 429 仍 3 次；5xx 与 DELETE 行为未变；56 项检查 0 失败 |
| E 新护甲是不是摆设 | **不是摆设** | 撤销修复的 4 种形态全部让护甲变红；但 5 个新敌意载荷里只有 4 个真正有区分力（`sub:123` 在修复前就已经被拒） |
| F 上轮证实过的项是否被破坏 | **未被破坏** | 邮箱策略/逐邮箱隔离/签名/Python 分页/SDK 异常契约全部与 round-1 一致；干净重编译后后端 51/0、SDK 18/0、pytest 103 passed |

---

## 2. 逐项：A 复跑绕过探针

```
$ python3 evidence/independent-verifier/probe_bypass.py      # 18080，PUMA_AUTH_REQUIRED=true
[401] plain  /api/v1/questions            ; [401] plain /api/v1/datasets ; ... （5/5 明文私路由 401）
[401] encoded /%61pi/v1/questions         '{"detail":"A valid bearer token is required","code":"unauthorized","status":401}'
[401] encoded /%61pi/v1/datasets          ; /%61pi/v1/experiments ; /%61pi/v1/strategies
[401] encoded /%61pi/v1/auth/me           ; /%61pi/v1/datasets/records            （6/6 编码私路由 401）
[200] encoded /%61pi/v1/health            '{"service":"puma-backend","pipeline":{...}}'   ← 反向对照：公开路由仍可达
[401] dodge /%61pi/v1/auth/me/ ; [401] dodge /%61pi//v1/auth/me
[400] dodge /%2fapi/v1/auth/me ; /api%2fv1%2fauth%2fme ; /api/v1/auth/me%00   （Tomcat 层 HTML 400，见 N4）
[401] bad token /%61pi/v1/auth/me         ← 坏 token 不再被忽略（round-1 这里是 200）
[401] POST encoded questions (anon write)   anonymous write stored id: None marker in history: False
[401] POST encoded experiments
[200] plain me with valid token           '{"email":"verify-student@stu.pku.edu.cn","authenticated":true,...}'
```

**A 的关键是"反向对照"**：`/%61pi/v1/health` 仍 200，说明修复不是"路径含 `%` 一律 401"的假修复；
同时 `POST /%61pi/v1/questions` 无令牌不再落库（`marker in history: False`）。A 通过。

---

## 3. 逐项：B 路径规范化语料库（本次主线）

方法：`evidence/independent-verifier/probe_paths.py`（324 个变体 × 3 种认证状态：无 token / 坏 token / 有效 token），
对每个变体判定 **"私有 handler 是否真的跑了"**，判据用 handler 自己的响应形状：
`/auth/me`→body 含 `authenticated`、`/questions`→`"items"`、`/datasets`→`"datasets"`、`/strategies`→`"strategies"`；
公开对照：`/health`→`puma-backend`、`/auth/policy`→`student_label_prefixes`。

**结果：324 个变体，私有家族状态直方图 `{401: 151, 404: 49, 400: 54}`，到达私有 handler 的 0 个，5xx 0 个。**
公开家族 `{200: 22, 404: 35, 400: 11, 401: 2}`。9 个 POST 写变体全部 401/400，没有任何未授权写入。

覆盖的形态（全清单在 `r2_paths.log` / `r2_paths.json`）：

* **前缀编码**：`/%61pi`、`/a%70i`、`/%61%70%69`、`/ap%69`、`/API`、`/Api`、`/aPI`、`/%2561pi`（双重编码）、`/api%2e`、`/api.`、`/api%00`、`/api%20`、`/api%09`、`/ap%2fi`、`/api%5c`
* **分号参数**：`/api;x=1/`、`/api;/`、`/api;x=/`、`/api%3b/`、`/api/v1/questions;x=1`、`/api/v1;x/questions`、`/api/v1;%2f/questions`、`/api;/v1/auth/me`、`/;/api/...`、`/%3b/api/...`、`/api/v1/questions;%2f`、`/api/v1/questions;%2e%2e/auth/me`、`/api/v1/auth/me%3b/../health`
* **重复斜杠**：`//api`、`///api`、`/api//v1//health`、`////api////v1////questions`、`/api` + 1000 个斜杠 + `v1/questions`、`/`×300 + `api/v1/questions`
* **点段**：`/./api/...`、`/api/./v1/...`、`/api/v1/./questions`、`/foo/../api/...`、`/api/v1/auth/x/../me`、`/api/v1/health/../auth/me`、`/api/v1/health/..;/auth/me`、`/api/v1/auth/me/..;/health`、`/api/v1/health/..`、`/api/v1/../api/v1/health`
* **编码的点/斜杠**：`/%2e/api/...`、`/%2e%2e/api/...`、`/..%2fapi/...`、`/api/..%2fv1/...`、`/api/v1/questions%2f..%2fauth%2fme`、`/api/v1/questions/..%2fauth%2fme`、`/api/v1/auth%2f..%2fme`、`/api/v1/auth/me;%2e%2e%2fhealth`
* **尾部**：`/api/v1/questions/`、`//`、`/api/v1/auth/me/.`、`/api/v1/auth/me%20`、`/api/v1/auth/me%09`、`/api/v1/auth/me%2f`、`/api/v1/auth/me+`、`/api/v1/auth/+me`、`/api+v1/auth/me`、`?x=1`、`#frag`
* **编码的 `?`/`#`/`%`**：`/api/v1/auth/me%3fx`、`/api%3fv1/auth/me`、`/api/v1/auth/me%23x`、`/api%23v1/auth/me`、`/api/v1/auth/me%25`、`/api/v1/auth/me%252e%252e`
* **畸形/超范围转义**：`%`、`%z`、`%zz`、`%u0061`、`me%`、`%c0%af`、`%ED%A0%80`、`%C0%AF`、`%E2%82%AC`、`%5c`、字面 `\`
* **超长**：`/api/v1/auth/me` + 8000 字符、2000 个 `/..`、100 个前导斜杠

**头部级**（10 种 × 明文/编码路径，全部 401）：`X-Forwarded-Prefix`、`X-Forwarded-Uri`、`X-Rewrite-URL`、`X-Original-URL`、
`X-Forwarded-For`、`X-HTTP-Method-Override`、`Forwarded`、`jakarta.servlet.include.request_uri`、`X-Forwarded-Host`、
`Content-Type: application/json;charset=UTF-16`（顺带试了 UrlPathHelper 依赖 request 编码这一已知坑，无影响）。
**请求行级**：absolute-form（`GET http://host/%61pi/v1/auth/me HTTP/1.1`）、HTTP/1.0、HEAD —— 全部 401。

**我还直接把过滤器看到的东西打出来**（在副本里插一行日志，跑作者那条 15 变体测试）：

```
[FILTER-VIEW] uri=/%61pi/v1/questions        helper=/api/v1/questions      computed=/api/v1/questions
[FILTER-VIEW] uri=/%2561pi/v1/questions      helper=/%61pi/v1/questions    computed=/%61pi/v1/questions
[FILTER-VIEW] uri=/foo/../api/v1/questions   helper=/foo/../api/v1/questions computed=/api/v1/questions
[FILTER-VIEW] uri=/api%3Bx/v1/questions      helper=/api;x/v1/questions    computed=/api/v1/questions
[FILTER-VIEW] uri=/api/v1;x/questions        helper=/api/v1/questions      computed=/api/v1/questions
... （15/15 全部 computed=/api/v1/questions）
```
即：`UrlPathHelper`（解码）+ 自写 `normalize()`（剥 `;`、折 `//`、解 `.`/`..`）确实对齐了路由视图。

**B 的语义细节（不是漏洞，但值得记录）**：
* 两条**公开**路由在个别拼写下会 401（fail-closed）：`/api%3bv1/health`、`/api%3bv1/auth/policy` → 401（`;` 吞掉了 `v1`，规范化成 `/api/health`）。
* `/api/./v1/./health`、`/foo/../api/v1/health` → 404（过滤器按规范化判成匿名而放行，路由器不解析 `.`/`..` 所以 404）。**放行分支只可能是那三条精确匿名路径，且路由必须真的匹配到公开 handler 才可能返回数据**，因此方向安全。
* 双重编码 `/%2561pi/v1/questions` → 404（单次解码成 `/%61pi/...`，无 handler）；这与作者新测试里把它钉成 404 的期望一致。

**B 结论：打不穿。** 我没能构造出"无令牌却 2xx / 到达私有 handler"的变体；完整清单与每个变体的原始状态码在 `r2_paths.log`。

---

## 4. 逐项：C 复核 D3（自签令牌，35 项）

`evidence/independent-verifier/probe_tokens2.py`（用我自己的 secret 签 HS256）。结论：**35 项检查 0 意外**。

* 正常路径未坏：`POST /auth/token` 签出来的令牌 → `/auth/me` **200**（`exp-iat=2592000s`、`pol=1ce80aa35379e2ae`）。
* `exp`/`iat` 为字符串 → 401；`exp` 为 `null`/`true`/`false`/对象/数组 → 401；`exp`/`iat` 缺失 → 401。
* `sub` 为 `""`/`" "`/`"\t\n\r"`/数字/`null`/缺失 → 401。
* 边界双向：`exp` 已过/等于 now → 401，`exp` 1 秒后 → 200；`iat` now+61 → 401，now+59 → 200（60s skew 保留）。
* 回归：签名翻转、`pol` 改、`iss` 改、`alg=none`（空签名 / 重签头）、载荷替换保签名、四段、空串 → 全部 401。
* `exp` 为浮点 → 200（RFC 7519 允许小数 NumericDate，非缺陷）；`exp=Long.MAX_VALUE` → 200（需要签名密钥）。
* **残留 N3**：`sub="\u00A0"`（NBSP）→ **200**，响应 `{"email":"\u00A0","authenticated":true,...}`。
  原因：`String.isBlank()` 用 `Character.isWhitespace`，而 U+00A0 不是 `isWhitespace`。所以新加的 `subject.isBlank()` 挡不住 NBSP/零宽字符类。
  影响：需要签名密钥才能构造（与 round-1 D3 同级），**不构成远程可利用漏洞**；但 `sub` 现在是"任意非 blank 字符串"而不是"合法邮箱"，
  同一缺陷面里还有 `"zhang@stu.pku.edu.cn"` 改指非学生邮箱仍 200 的例子（见下一条）。建议：`verify()` 里对 `sub` 复用 `EmailPolicy` 校验（或至少 `Subject = normalize(sub)` 后再比）。
* 顺带确认：`pol` 指纹只覆盖 `required/requireEducationDomain/studentPrefixes/allowedDomains`（我读了 `AuthProperties.policyFingerprint()`），
  即改动这四项会立刻作废旧令牌；但**改签发策略只靠签名密钥**——拿到密钥的人可以给任意 `sub` 签发（`sub="zhang@pku.edu.cn"` → 200）。

---

## 5. 逐项：D 复核 D6（SDK 429/5xx，56 项）

`java -cp … SdkProbe`（自己写的 stub，计数每个 method+path 的请求数），`r2_probe_sdk.log`：

```
POST 429 maxAttempts=3 -> 1 requests, 2ms, thrown PumaApiException status=429 code=invalid_request msg=slow down
GET  429 maxAttempts=3 -> 3 requests, 755ms, thrown PumaApiException status=429 code=invalid_request
GET  429 maxAttempts=1 -> 1 request
POST 500 -> 1 request ; GET 500 -> 3 requests
POST 503 -> 1 request ; GET 503 -> 3 requests
DELETE 503 -> 3 requests
SDK PROBE FAILURES: 0
```
* `HttpTransport.execute` 的 `boolean retryable = idempotent && (status == 429 || status >= 500);` 生效：**POST 不再重放 429**。
* 没有引入无限循环/吞异常：POST 429 在 2ms 内以 `PumaApiException(429, code=invalid_request)` 抛出，错误码语义未被改写；
  DELETE 仍按幂等重试；`maxAttempts` 语义保持。
* round-1 的其他 44 项 SDK 断言（异常契约、结构异常、multipart 结构、TokenManager）全部仍通过。

---

## 6. 逐项：E 新护甲是不是摆设

方法：把当前修订复制到 `evidence/independent-verifier/revert/`（**不碰工作区**），在里面逐一撤销修复并跑作者自己的测试。
`evidence/independent-verifier/run_revert_checks.py` → `r2_revert.log`：

| 撤销形态 | 期望 | 实测 |
|---|---|---|
| baseline（原样） | 绿 | `EncodedPathAuthBypassTest 3/0`、`TokenServicePropertyTest 3/0`，BUILD SUCCESS |
| **R1** `path()=request.getRequestURI()`（round-1 根因） | 红 | **2 failures**（`everyPrivateRoute…:78 这些百分号编码路径绕过了鉴权`、`normalisation…:115 状态码必须与预期一致`） |
| **R2** `path()=normalize(getRequestURI())`（11:36 中间修订形态） | 红 | **2 failures**（同上两条） → 说明新护甲能抓住那次真实回退 |
| **R3** `path()=UrlPathHelper(...)`（解码但不规范化） | 红 | **1 failure**（`normalisation…`） → `normalize()` 是承重的，不是装饰 |
| **R4** `TokenService` 去掉 `isNumber()`/`isBlank()`（round-1 D3 状态） | 红 | **1 failure**（`enforcesExpiry…:157 载荷 {…"iat":"1"…} 必须被拒绝`） |

**逐个载荷的区分力**（把副本里的断言改成打印，R4 状态下重跑）：

```
[R4-PROBE] rejected  []                                    ← 修复前也拒
[R4-PROBE] rejected  null / "" / not json / {"iss":"puma"}  ← 修复前也拒
[R4-PROBE] rejected  {…,"sub":123,…}                        ← 修复前也拒（旧的 isTextual 已覆盖）
[R4-PROBE] ACCEPTED  {…,"iat":"1","exp":9999999999}         ← 新载荷真正区分
[R4-PROBE] ACCEPTED  {…,"iat":1,"exp":"9999999999"}         ← 新载荷真正区分
[R4-PROBE] ACCEPTED  {…,"sub":"",…}                         ← 新载荷真正区分
[R4-PROBE] ACCEPTED  {…,"sub":"   ",…}                      ← 新载荷真正区分
```

**结论**：护甲不是摆设（R1/R2/R3/R4 四种撤销全部变红）；但 5 个"类型敌意"载荷里 **只有 4 个有区分力**，
`sub:123` 是防御性补充（修复前就被旧 `isTextual()` 拒掉）。作者消息里说"4 个新载荷"与这一实测吻合。

---

## 7. 逐项：F 上轮已证实项的回归

| round-1 结论 | 本轮复核 | 结果 |
|---|---|---|
| 2 邮箱策略 证实 | `r2_probe_backend.log`：`students.pku.edu.cn`/`studentaffairs.pku.edu.cn`/`stupa.pku.edu.cn` → 200；`xstu` → 403；`a@stu.example.com` → 403；`a@stu.pku.edu.cn.`/`a@@…`/`a@.stu…` → 400 | 未变（D4 的"前缀匹配"语义保持；作者改的是 javadoc 与新测试名，不是行为，符合"这是策略决定不是缺陷修复"） |
| 3 JWT 签名 证实 | 签名翻转/置零、载荷替换、`alg=none`(空签名/重签头)、`alg=HS512`、非 base64url、>4096 载荷 → 全 401 | 未变 |
| 4 逐邮箱隔离 证实 | A 建记录 → B 列表多次分页均无 marker；B 读/删 A 的记录 → 404；B 的 id 大小写/去横线/加尾巴 → 404；A 仍能读自己的 | 未变（120 项探针 0 FAIL） |
| 5 Python records 分页 证实 | `probe_paging.py` → **132 checks, 0 failures**（含 98607 行真实数据、各 split 总数、边界 offset/limit） | 未变 |
| 6 Java SDK 异常契约 证实 | `SdkProbe` 56 项 0 FAIL；`mvn -o -f sdk/java/pom.xml test` → **18 tests, 0 failures** | 未变（round-1 是 16 tests） |
| 7 密钥卫生 推翻(限定) | 见 N2；`tools/secret_scan.py --self-test` 负控通过 | 上轮结论仍成立（工作区里那串 key 与我无关、我未验证其有效性） |
| — 后端全量套件 | **干净重编译后 51 tests, 0 failures, BUILD SUCCESS**（隔离副本 `r2_fullsuite_clean.log`） | round-1 是 47/0；本轮新增 4 个测试 |
| — Python 套件 | `pytest pipeline -q` → **103 passed** | — |

> 关于"套件红"的说明：在**工作区**直接 `mvn test` 我先后得到 51/1、51/3 两种红，全部由 `target/classes` 陈旧（源码在动 + 增量编译）
> 及并发构建解释；清空 target 后在同一份源码上 51/0。我**没有**把这件事算成代码缺陷，只记成构建卫生问题（N5）。

---

## 8. 新缺陷清单（只写我实际观测到的）

**N1（严重，但已在我核验期间被改掉）** 11:36:05 那次改动让 D1 全量复发：编码前缀下的 9/9 私路由无令牌 200、
POST 201 落库、DELETE 204。等价形态已复现存档（`r2_intermediate_revision_probe.log`）。
→ 需要的纪律是：任何触碰 `path()` 的改动都必须让 `EncodedPathAuthBypassTest` 在**真容器**里跑一遍，并且**先清 target**。

**N2（工具缺陷，中）** `tools/secret_scan.py` 整树扫描会**漏掉 `.env`**：
`Path(".env").suffix == ""`，而文件筛选是 `path.suffix.lower() in TEXT_SUFFIXES`（`.env` 在集合里，但空后缀匹配不上）。
实测：
```
$ python3 tools/secret_scan.py --report .
边界外凭据提示（不参与判定）：1 处命中
  tools/capture_parse_inputs.py: openapi-jvMl…（形态匹配）        ← 没有 .env
$ python3 tools/secret_scan.py --report .env
边界外凭据提示（不参与判定）：2 处命中
  .env: sk-ws-H.PMXL…（形态匹配）
  .env: sk-83f562c05…（形态匹配）
```
即：round-1 我点名的那两串 `sk-` 所在的**同名文件**，在全树扫描里是盲区（负控 `--self-test` 也覆盖不到，因为样本放在受支持后缀里）。
建议：筛选改为"后缀在集合里 **或** 以 `.env` 开头 **或** 后缀为空且是已知凭据文件名"，并把 `.env` 加进负控。

**N3（低，需签名密钥）** `TokenService.verify()` 的 `subject.isBlank()` 放过 U+00A0 等非 `isWhitespace` 空白/零宽字符；
`sub` 未复用邮箱校验，导致"看起来已认证但邮箱是垃圾串"（`{"email":"\u00A0","authenticated":true}`，HTTP 200）。

**N4（低，fail-closed，可接受但要知道）** Tomcat 层对 `%2f`/`%00`/`\` 直接返回 **HTML 400**，不是 `{detail,code,status}` 信封
（round-1 D2 未变）；另外编码 `;` 会吞段，导致 `/api%3bv1/health` 这类**公开**路由拼写拿到 401（可用性而非安全性）。

**N5（流程/构建）** 离线环境 `mvn clean` 不可用（`maven-clean-plugin:3.5.0` 未缓存）；
源码持续编辑 + 增量编译会让 `mvn test` 跑旧 class，产生**假红/假绿**。核验或交付前必须 `rm -rf backend/target` 后重建。

---

## 9. 我无法核验的项

1. **并发/时序类**：SDK `TokenManager` 的 16 线程竞态（round-1 就只读了作者测试的绿灯，本轮没变；我自己的探针是单线程）。
2. **真实上游服务**：全部上游交互都打在我自己的 stub 上（8099）；我无法验证真实 pipeline 的行为差异。
3. **`.env` 里那两串 key 的有效性/归属**：离线，且我不使用他人凭据，未做活性验证（round-1 如此，本轮仍未做）。
4. **`spec/SPEC-*.md` 的 Revisions 段与 `evidence/EVIDENCE-*.md`**：按要求回避，因此"作者自述与实现是否一致"这类结论我不给。
5. **mutation score**：被禁止跑 `mutants_api_sdk.py`，所以作者消息里"3 个新变异体被杀"我**没有**独立复核，只验了护甲本身的红/绿行为。
6. **`ApiContractTest` 在我副本里的 3 个 error** 是副本缺 `docs/` 造成的（补挂 `docs` 软链后消失），不是缺陷；最终 51/0 是在补齐后得到的。

---

## 10. 独立性声明

* 本报告的**每一条结论都来自我自己跑的命令或我自己读的代码**。A/B/C/D 是在我启动的进程上、用我自己写的探针（HTTP 原始路径、自签 JWT、自建 stub）跑出来的；
  E 的四个撤销是我在 `evidence/independent-verifier/revert/` 副本里改的（**工作区被跟踪文件一个字节都没动**）；F 的套件结果是我自己跑的 `mvn`/`pytest`。
* 我**没有**读作者的 `EVIDENCE-*.md`，也没有读 spec 的 Revisions 段；因此"作者声称修了什么"不进入我的证据链——我只对当前字节负责。
* 唯一"只读名称/绿灯"的部分与 round-1 相同：SDK `TokenManagerConcurrencyTest`（1 个测试）我是看它绿，没有独立复现竞态。
* 我的核对对象有明确哈希；如果 `AuthFilter.java` 不再是 `85883c20…`，本报告 §2–§7 的结论**需要重跑**。

---

## 11. 我还信不信这条认证边界？

**信，但带保留，而且有前提。**

信的理由（都是我自己打出来的）：
1. round-1 的致命洞 D1 在当前修订上**确实关掉了**：324 个规范化/编码变体 + 10 种头部 + absolute-form/HTTP-1.0/HEAD × 明密文路径，
   无令牌下 **0 个 2xx、0 个到达私有 handler、0 个未授权写入**；而编码的公开路由仍 200（不是"一律 401"的假修复）。
2. 我做了**反向验证**：把修复换成三种历史/中间形态，作者自己的护甲立刻变红（R1/R2 各 2 个 failure，R3 1 个，R4 1 个）。
   这说明护甲有区分力，而且**能抓住本轮真实出现过的那次回退**（11:36 形态）。
3. 上轮证实过的 5 条（邮箱策略、隔离、签名、分页、SDK 契约）本轮全部复现一致，干净重编译后 51/0、18/0、103 passed、132/0。

保留意见（要解除需要做什么）：
1. **修订在动**：我核验期间 `AuthFilter.java` 改了 3 次，其中一次把 D1 放回来了（我已存证复现）。
   请把仓库冻结在 `85883c20…`（或告诉我新的哈希），否则 §2–§7 的结论不适用。要解除这一条：**冻结 + 一份 `sha256sum` 清单**。
2. **N1 的过程风险**：`path()` 这一处是"改一个字符就全开/全关"的位置（`normalize(getRequestURI())` 与 `normalize(getUrlPathHelper…())` 只差一个调用）。
   要解除：把"真容器 + 编码前缀 + 写路由"那条测试接进 `tools/gauntlet-api-sdk.sh` 的必过层，并在任何 `path()` 改动后强制 `rm -rf backend/target` 再跑。
3. **N2**：新加的密钥扫描对 `.env` 是盲区（正是 round-1 点名的文件）。要解除：修文件筛选 + 把 `.env` 纳入负控，然后我再跑一次整树扫描。
4. **N3**：`sub` 仍只是"非 blank 字符串"。要解除：`verify()` 里对 `sub` 过一遍 `EmailPolicy`（并明确 NBSP/零宽字符的处理）。
5. **N5**：交付环境里"绿"的可信度依赖清 target；请给出**一条**可复现的构建命令（含清理）与它的原始输出。

最终判词（本轮、针对哈希 `85883c20…`）：
> 失败的默认假设在本轮**没有**被证实——D1/D3/D6 三个洞我都打不穿；护甲有区分力。
> 但我对"这条边界在**未来任何一次改动后**仍然成立"没有信心，因为本轮已经亲眼看到同一处代码 3 分钟内把 D1 放回来一次。

---

## 附录：本轮证据文件

| 文件 | 内容 |
|---|---|
| `r2_frozen/`（+`HASHES.txt`） | 我核验的源码快照（7 个文件） |
| `r2_final_hashes.txt` | 核验结束时的哈希（与快照一致 → 无漂移） |
| `r2server.jar` | 我实际打的那只 jar（`997f4e84…`） |
| `r2_bypass.log` | A：绕过探针（修复后） |
| `r2_paths.log` / `r2_paths.json` | B：324 变体语料库逐条状态码 |
| `r2_tokens.log` / `r2_tokens.json` | C：35 项令牌检查 |
| `r2_probe_sdk.log` | D：SDK 56 项检查（含 429/5xx 计数与耗时） |
| `r2_revert.log` / `run_revert_checks.py` | E：四种撤销的 surefire 结果 + 逐载荷区分力 |
| `r2_fullsuite_clean.log` | F：隔离副本清 target 后的 51/0 BUILD SUCCESS |
| `r2_fullsuite_isolated.log` | F：未清 target 时的假红（ApiContract 因副本缺 docs 而 error） |
| `r2_probe_backend.log` / `r2_probe_paging.log` | F：round-1 探针复跑（120 项 / 132 项） |
| `r2_intermediate_revision_probe.log` / `r2_int_post.json` | N1：中间修订 D1 复发的原始 HTTP 输出 |
| `probe_paths.py` / `probe_tokens2.py` | 本轮新增探针源码 |
| `revert/` | E 用的副本（已清 target；不碰工作区） |
