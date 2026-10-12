# 独立验证报告 — PUMA「仅后端」交付物

- 验证者：独立验证 agent（未读 `evidence/EVIDENCE-backend-only-api-sdk.md`，未读 `spec/...md` 的 `## Revisions`）
- 日期：2026-09-29
- 交付物：`backend/`（Spring Boot 4.1.1 / Java 25 运行、release 21）、`sdk/java/`（`org.puma.sdk`）、`pipeline/puma/app.py`、`docs/openapi/puma-v1.json`
- 方法：**读源码推导 + 亲手写探针打真机/真桩**。所有结论来自下面列出的命令与原始输出，没有一条来自"测试名字"。
- 只读纪律：未修改任何被跟踪的源码/测试；未执行 `tools/gauntlet-api-sdk.sh`、`tools/mutants_api_sdk.py`、`tools/source_state.py`。全部一次性探针写在 `evidence/independent-verifier/`。

## 环境与基线（我自己跑的）

| 命令 | 结果 |
|---|---|
| `mvn -o -B -f backend/pom.xml test` | `Tests run: 47, Failures: 0, Errors: 0, Skipped: 0` / BUILD SUCCESS |
| `mvn -o -B -f sdk/java/pom.xml test` | `Tests run: 16, Failures: 0, Errors: 0, Skipped: 0` / BUILD SUCCESS |
| `mvn -o -B -f backend/pom.xml -DskipTests package` | 重新打包出 `backend/target/puma-backend-0.1.0.jar`（确保 jar 与当前源码一致） |
| 后端上线 | `PUMA_AUTH_SECRET=… PUMA_AUTH_REQUIRED=true PUMA_DB_URL=jdbc:h2:mem:probe PUMA_PIPELINE_URL=http://127.0.0.1:8099 PUMA_BACKEND_PORT=18080 java -jar …jar` + `evidence/independent-verifier/stub_pipeline.py` 作为上游替身 |
| Python | `pipeline/.venv/bin/python`（fastapi 0.141.1 / starlette 1.6.0 / httpx 0.28.1），直接 `TestClient` 跑**真** `create_app` + **真** `DataStore` |

**路由清单是我从代码推导的**（`grep -rn "@\(Get\|Post\|Delete\|Request\)Mapping" backend/src/main/java`，再读三个 controller），与 `docs/openapi/puma-v1.json` 的 paths 完全一致：共 16 条 = 3 条匿名（`GET /health`、`POST /auth/token`、`GET /auth/policy`）+ 13 条私有（`GET /auth/me`；`GET /strategies|/datasets|/datasets/records|/datasets/image|/experiments`；`POST /experiments`；`GET /experiments/{id}`；`POST /experiments/{id}/select`；`POST|GET /questions`；`GET|DELETE /questions/{id}`）。

## 结论表（7 条）

| # | 判据 | 结论 | 关键证据（一行） |
|---|---|---|---|
| 1 | 路由与鉴权 | **推翻** | 字面 `/api/v1/...` 下 13/13 私有路由均 401、3 条公开路由非 401；但 `curl -i http://127.0.0.1:18080/%61pi/v1/questions` → **200 无 Authorization**（`/%61pi` 绕过 AuthFilter，全部 13 条私有路由均可无令牌到达，含无令牌写） |
| 2 | 邮箱策略 | **证实** | 47 个候选地址（另加 7 个控制字符专项）全部符合策略预期：`zhang@stu.pku.edu.cn`/`a.smith@stu.ucl.ac.uk` 200，`zhang@pku.edu.cn`/`a@stu.example.com` 403，unicode 同形字/多 `@`/尾点/IP/超长 400；未找到"非学生通过"或"合法学生被拒"的反例（附策略偏宽观察，见缺陷 D4） |
| 3 | JWT 校验 | **证实** | 用真密钥手签 34 种令牌：改签名/改载荷/过期/未来签发/换 pol/`alg=none`/畸形输入**全部 401 code=unauthorized**；未跑出"应拒而通过"的签名绕过（另见缺陷 D3 的类型宽松） |
| 4 | 逐邮箱隔离 | **证实** | A 2 条 / B 3 条记录，B 以 limit=2 全量遍历 4 页 → `total` 恒为 3、id 集合恰为本人 3 条、0 重复；B 对 A 的两条 id `GET`/`DELETE` 均 404 且响应体不含 A 的提问文本；B 删后 A 记录完好 |
| 5 | Python records 分页 | **证实** | 132 项检查 0 失败：受控 8 条数据 + **真仓数据**（train 52834 / validation 10883 / test 16340 / quarantine 18215 / official_test_unlabeled 335）上 `len(records)==min(limit,max(0,total-offset))`、`total` 与 limit/offset 无关；未知/大小写/空白 split → 422 `{"detail":"未知数据分区"}`；limit/offset 越界 → 422 `{"detail":"请求字段不合法：limit"}` |
| 6 | Java SDK | **证实** | 自写桩 + 自写 Java 探针 44 项检查 0 失败：(a) POST 500/502/503/504 各**恰好 1 次**请求（GET 503 对照重试 3 次）；(b) 非 JSON / 合法 JSON 结构不符 → 顶层抛 `org.puma.sdk.PumaTransportException`（cause 才是 Jackson 异常）；(c) 持续 401 总计 4 次请求、10ms 内抛 `PumaApiException(401)`；(d) 文件名带 `"`+CRLF → 结构化解析仍**恰好 3 个 part**、part 名 `question/strategy/image`、0 个注入 header 行 |
| 7 | 密钥卫生 | **推翻**（限定范围） | 被跟踪文件与全部 git 历史**干净**（`git grep` 无 `sk-`/私钥/长 hex；`git log -S` 三个候选密钥均无命中）；但交付工作树内有**两处疑似真实凭据**：`.env:7` 的 `sk-83f562…2959`（被 gitignore、未跟踪）与 `tools/capture_parse_inputs.py:19` 的 `openapi-jvMlwDe…cbK7DOKp`（Bearer，硬编码在源码里） |

## 新发现的缺陷

### D1（严重）鉴权绕过：`AuthFilter` 用未解码 URI 判断前缀，Spring 用解码路径路由

- **现象**：把 `/api` 的任意一个字母做百分号编码，例如 `/%61pi`（`%61`=a）、`/%61%70%69`，请求就**完全跳过 `AuthFilter`**，但 Spring 仍然正常路由到私有 handler。没有任何 `Authorization` 也会 200/201/202/204。
- **最小复现**（后端按上面的环境上线后）：
  ```bash
  curl -si http://127.0.0.1:18080/api/v1/questions          # -> 401 unauthorized  （正确）
  curl -si 'http://127.0.0.1:18080/%61pi/v1/questions'      # -> 200 {"items":[],...}  （无令牌！）
  curl -si 'http://127.0.0.1:18080/%61pi/v1/auth/me'        # -> 200 {"email":null,"authenticated":false,...}
  # 无令牌写入（会落库并真的调用上游流水线）：
  curl -si -X POST 'http://127.0.0.1:18080/%61pi/v1/questions' -F question=hi -F strategy=staged_agent \
       -F image=@/tmp/one.png                                  # -> 201，记录归属 anonymous@local
  curl -si -X POST 'http://127.0.0.1:18080/%61pi/v1/experiments' -H 'Content-Type: application/json' \
       -d '{"split":"validation","strategies":["direct_vqa"],"limit":1}'   # -> 202（触发上游评测）
  curl -si -H 'Authorization: Bearer garbage' 'http://127.0.0.1:18080/%61pi/v1/auth/me'  # -> 200，坏令牌被无视
  ```
- **实测覆盖**（`evidence/independent-verifier/probe_bypass.json`）：**13/13 条私有路由**全部可用该手法无令牌到达（状态码 200/201/202/404/405，共同点是**都不是 401**，即 AuthFilter 被整段跳过）；`POST /questions` 201 且写入成功（随后 `GET /%61pi/v1/questions` 能读回，`DELETE /%61pi/v1/questions/{id}` 204）；`POST /experiments` 202。
- **根因**：`AuthFilter.shouldNotFilter()`（`backend/src/main/java/org/puma/auth/AuthFilter.java:44-51`）用 `request.getRequestURI()` 这个**原始未解码**串做 `path.startsWith("/api/")` 与 `ANONYMOUS_PATHS.contains(path)` 判断；Spring MVC 按**解码后**的路径匹配 handler。二者不一致 → 判断放行、路由命中。
- **影响**：
  1. 全部私有读接口无令牌可达（`datasets`/`strategies`/`experiments` 是共享资源，`/auth/me` 退化为匿名身份）——直接违反 F1 与 S1。
  2. **无令牌写**：`POST /questions` 落库并调用上游回答流水线；`POST /experiments` 触发评测运行 → 配额/成本/资源耗尽面。
  3. `AuthFilter` 类注释"A token, when presented, is always verified"在绕过路径上不成立：坏令牌被静默忽略而不是 401（也与 S5 后半句冲突）。
  4. **不**构成跨邮箱读取：调用者身份退化为共享的 `anonymous@local`，所以 A/B 之间的机密性仍然成立（这也是判据 4 仍为"证实"的原因）。
- **为什么作者的 47 条后端测试没抓到**：`AuthBoundaryAdversarialTest` 虽然从 `RequestMappingHandlerMapping` 取路由，但请求路径用的是**字面量**（`mvc.perform(request(HttpMethod.valueOf(split[0]), split[1]))`），从不构造需要解码的路径，因此该失效模式在断言之外。
- **修复方向**：用解码并规范化后的路径做鉴权判断（如 `ServletRequestPathUtils.parseAndCache(request).pathWithinApplication().value()` / `UrlPathHelper`），或对 `getRequestURI()` 里出现 `%` 的请求 fail-closed 直接 401，或改为"默认全部拦截、按**已匹配的 handler** 精确豁免"。

### D2（中）错误信封契约破口：Tomcat 层 400 返回 HTML 而非 `{detail,code,status}`

- **现象**：路径里出现 `%2f` 或 `%00` 这类 Tomcat 拒绝的编码时，响应是 Tomcat 的 HTML 错误页，不是 `ApiExceptionHandler` 的信封。
- **最小复现**：
  ```bash
  curl -s -o - -w '\n%{http_code}\n' 'http://127.0.0.1:18080/api/v1/questions/%2e%2e%2f%2e%2e%2fetc'
  # -> HTTP 400 + <!doctype html> ... HTTP Status 400 – Bad Request
  ```
- **影响**：`ApiExceptionHandler` 的 javadoc 与 OpenAPI 的 `Error` 方案（三字段）在此不成立；把错误体无条件当 JSON 解析的客户端会炸。严重度低（认证仍通过、无数据泄漏），但是"每个失败都是三字段信封"这条声明的反例。

### D3（低）JWT 声明解析过宽：`exp`/`iat` 接受 JSON 字符串；`sub:""` 被当成匿名身份

- **现象**（探针 `probe_backend.json`，均需持有签名密钥，故非远程可利用）：
  - `{"exp":"<未来时间戳>","iat":"<现在>"}` 手签令牌 → `GET /api/v1/auth/me` **200**（`claims.path("exp").asLong(0)` 会把文本节点强转成数字）。RFC 7519 要求 NumericDate，这类令牌本应拒绝。
  - `sub` 为**空字符串** → `verify()` 返回 `""`，`Caller.of()` 因 `email.isBlank()` 判定为 `anonymous@local` → 200 且身份变成匿名桶。
- **影响**：仅"能签发者"可达，属于硬化问题而非绕过；但它说明 `verify()` 的重校验是"类型宽松 + 身份可退化"的。

### D4（低，注意判断）邮箱策略是**前缀匹配**，因此"非学生子域"可通过

- **现象**：`a@students.pku.edu.cn`、`a@studentaffairs.pku.edu.cn`、`a@stupa.pku.edu.cn` 都拿到令牌（200）；判定逻辑是 `label::startsWith(prefix)`（`EmailPolicy.isEligible` + `AuthProperties.studentPrefixes()`，默认 `stu,student`），不是"标签等于"。
- **最小复现**：`curl -s -X POST -H 'Content-Type: application/json' -d '{"email":"a@stupa.pku.edu.cn"}' http://127.0.0.1:18080/api/v1/auth/token` → 200。
- **影响**：`pku.edu.cn` 下任何以 `stu`/`student` 开头的**非学生**子域（如 `studentaffairs`）都能自助取令牌，这比"学生邮箱"字面含义宽。是否算缺陷取决于运维意图；但 `AuthProperties.studentPrefixes()` 的注释自称"Exact student-label prefixes"，文档与实现不一致。`a@xstu.pku.edu.cn` 正确 403。

### D5（信息）`split=`（空串）语义与"未知 split"不一致

- `?split=` → 200 且返回**全部**记录（`not split` 为真，等于不加过滤）；`?split=unknown` → 422。同一参数"空"与"未知"给出相反语义。Java 后端对 `split=""` 是 400，所以差异不会从公开入口泄漏，但 `/v1/datasets/records` 作为内部契约存在歧义。复现：`curl -s 'http://127.0.0.1:18080/api/v1/datasets/records?split='`（经由 Java 侧则被 400 拦下，需直连 Python 侧）。

### D6（信息）SDK 对 POST 429 仍然重试，写入路径存在重复提交风险

- `HttpTransport`：`retryable = status == 429 || (idempotent && status >= 500)`。实测桩返回 429 时 `maxAttempts=3` 的 `ask()` 发了 **3 次 POST**（`probe_sdk.log`）。判据 6(a) 只要求 5xx 不重试（已满足），但若网关在**已接收**请求后返回 429，问题会被重复落库 —— 与 F6 的目标（客户端重试导致重复写入）同源，建议把 POST 的 429 也排除或要求 `Retry-After` + 幂等键。

### D7（信息）`OPTIONS` 无令牌通过（按字面读判据 1 也算反例）

- `AuthFilter.shouldNotFilter()` 对 `OPTIONS` 直接放行，实测 `OPTIONS /api/v1/questions` → 200 + `Allow: POST,GET,HEAD,OPTIONS`，无 Authorization。这是有意的 CORS 预检豁免，不泄漏数据（无 body），但它意味着"除公开路由外每一条业务路由在不带 Authorization 时都必须 401"对 OPTIONS 不成立。

### D8（信息）multipart 的字段**值**不转义（框架安全靠不可猜的 boundary）

- `MultipartBody.of()` 对字段名与文件名调用 `escape()`，但字段**值**（`question`）原样写盘。实测把 `line1\r\nContent-Disposition: form-data; name="pwned2"\r\n\r\nINJECTED2` 放进 question，线上确实出现原始 CRLF 与伪 header（`probe_sdk.log` 6(d) 第二段）。当前**不可利用**：boundary 是每次请求新生成的 `puma-<UUID>`，调用者无法预知，因此无法构造真正的 part 分隔行；且实测服务端把它当作 question 数据。列为纵深防御建议。

## 我没能核验的部分

1. **`tools/capture_parse_inputs.py` 与 `.env` 里那两串凭据是否仍然有效**：环境离线（`https://fastgpt.sangfor.com.cn:18443`、`https://api.lanshi.dev/v1` 不可达），我没有做任何真实调用去验证——刻意不做，避免用他人凭据发起请求。所以"疑似真实密钥"按形态判断，不按可用性判断。
2. **真实模型/供应商质量**：`pipeline/puma/agent.py` 的答案质量、策略优劣、评分口径本轮零证据（全部用我自己的桩上游）。
3. **覆盖率/mutation**：环境无 jacoco/pitest/coverage.py/hypothesis（我确认了离线仓库里没有，且未安装任何东西），所以"改动行覆盖"与"变异杀伤率"我无法测量。
4. **生产侧令牌吊销、邮箱归属验证（SMTP/SSO）**：代码里不存在，属已知产品限制；我无法核验不存在的机制。
5. **并发**下的隔离/令牌竞态：我只做了单线程隔离与 SDK 的 401 有界性；`TokenManager` 的 16 线程"只取一次令牌"我**没有**独立重跑（只跑了官方套件看到它绿），这一点仅"读了测试名 + 看了套件结果"。
6. **H2 文件库持久态**（`storage/puma.mv.db`）里的历史数据是否含他人的真实数据：我没有打开该文件（避免触碰交付态数据）。

## 独立性自述

- **我读了什么**：`spec/SPEC-backend-only-api-sdk.md` 第 1–206 行（需求/场景，`## Revisions` 未读）；**未读** `evidence/EVIDENCE-backend-only-api-sdk.md`。源码：`AuthFilter`、`AuthProperties`、`EmailPolicy`、`TokenService`、`AuthController`、三个 controller、`ApiExceptionHandler`、`ApiErrorCode`、`JsonRequestLimitFilter`、`QuestionService`、`QuestionRepository`、`OffsetPageable`、`PipelineClient`、`application.yml`、`docs/openapi/puma-v1.json`；SDK 全部 main 源码；`pipeline/puma/app.py`、`data.py`、`config.py`。
- **我跑了什么**：`mvn -o test` ×2（后端 47、SDK 16，均绿）；重新 `package` 后端 jar；自建桩上游 + 真机后端；4 个自写探针：`probe_backend.py`（判据 1/2/3/4，含用**真密钥手签** 33 种令牌）、`probe_bypass.py`（D1）、`probe_paging.py`（判据 5，含真仓 98,607 条记录）、`SdkProbe.java`（判据 6，自写 `com.sun.net.httpserver` 桩，44 项检查）；失败关闭启动检查（空/31 字符密钥 → `APPLICATION FAILED TO START`）。
- **哪些结论我只是"读了测试名字/套件结果"**：仅两点，且都已在上面标注——(a) SDK `TokenManager` 的 16 线程并发取令牌只 1 次（我只跑绿了套件，没自己写竞态探针）；(b) 后端原有的 47 条测试内容我只有选择地读过（`AuthBoundaryAdversarialTest` 与几个 auth 测试），其余靠套件绿灯。**本文档结论表里的 7 条，没有一条来自测试名字**：1/2/3/4/6 来自我自己的探针，5 来自我自己的真数据集不变量扫描，7 来自我自己的全文/全历史扫描。
- **我刻意没做的事**：没跑 `tools/gauntlet-api-sdk.sh`、`tools/mutants_api_sdk.py`、`tools/source_state.py --write`；没改任何被跟踪文件；没读 EVIDENCE。

## 原始证据文件

| 文件 | 内容 |
|---|---|
| `evidence/independent-verifier/probe_backend.json` | 判据 1/2/3/4 的逐条状态码与响应体 |
| `evidence/independent-verifier/probe_bypass.json` | D1 鉴权绕过的逐条状态码与响应体 |
| `evidence/independent-verifier/probe_paging.json` | 判据 5 的 132 项检查明细 |
| `evidence/independent-verifier/probe_sdk.log` | 判据 6 的完整探针输出（44 ok / 0 FAIL） |
| `evidence/independent-verifier/stub_pipeline.py` | 我用的上游替身（保证结论不依赖交付物自带替身） |
| `evidence/independent-verifier/SdkProbe.java` | 判据 6 的探针源码 |
