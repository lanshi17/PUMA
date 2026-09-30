# SPEC — 仅后端交付（/api/v1 + 学生邮箱鉴权 + Java SDK）的追认式验证

- **Tier: 3**
  理由：本交付物含**鉴权**与**跨邮箱数据隔离**，失效模式是"未授权可访问"和"读到别人的病历问答"——
  属于 skill 明列的高风险面（auth、公开 API、数据泄漏）。因此按 Tier 3 走：失效模型 + 属性测试 +
  对抗性测试 + 手工变异，通用层只是地板。

- **Spec approval: 待批准**（本文件是授权点；EVIDENCE 会如实记录批准原文）

## 本轮范围（由用户 2026-09-28 的三项选择确定）

| 问题 | 用户选择 | 对 SPEC 的影响 |
|---|---|---|
| 范围 | **A. 追认式验证现有交付物** | 不改功能：只补失效模型、属性/对抗测试与手工变异，证明现有 43 个测试（33 后端 + 10 SDK）在安全关键路径上不是空断言 |
| 隔离 | **A. 就地 + sha256 源码清单自证还原** | 不新建分支、不为本任务提交；变异还原用 `tools/source_state.py` 清单比对证明 |
| 独立验证 | **A. 不跑**（EVIDENCE 记 `not performed`） | 按 skill：Tier 3 上不必道歉，声明相应更低的置信度 |

**"追认式"的含义（诚实说明）**：代码已存在且已通过测试，因此本轮**没有真正的 RED**。
skill 对这种情况的规定是：对每个场景用一个**一次性变异体**证明其测试确实会失败，
再记录为"既有行为 + 回归护甲"。本 SPEC 的 `Scenarios` 因此同时是**变异体清单的选择依据**：
每个场景必须有至少一个变异体证明它会被杀掉（见 GAUNTLET 的 Mutation 层）。

**若新测试暴露真实缺陷**：这是 SPEC 修订（追加到 `## Revisions`）并修功能，会在 EVIDENCE 中
明写"新测试发现的缺陷 + 修法"。不会静默吸收。

## Setup plan

- **Tools to install: none（且不可安装）。** 本环境 `~/.m2/repository` 与 `~/.cache/uv` **只读**，
  离线不可拉取新构件。已核实**缺失**：Java 侧 JaCoCo、PITest（`~/.m2/repository/org/jacoco`、
  `org/pitest` 不存在）；Python 侧 coverage.py、pytest-cov、hypothesis、pytest-randomly、mypy、
  pip-audit、mutmut。这些层按 skill 要求分别记为 `UNAVAILABLE`（工具缺失、未跑任何替代）或
  `SUBSTITUTED`（跑了替代物并写明它检测不到什么），**绝不记为 pass**。
- **Git**：不新建分支、不为本任务提交（用户选 A）。原因：本机需要 `pipeline/.venv`（被 gitignore）
  与只读的 Maven/uv 缓存，fresh worktree 内套件跑不起来，绿色会是**没跑过套件的绿**。
  因此变异还原的保证从 `git diff` 改为 **sha256 源码清单**：`tools/source_state.py` 在变异前
  记录目标文件哈希，每个变异体还原后比对，不一致则硬失败。EVIDENCE 会说明这比 `git diff` 弱在哪。
- **Files the gauntlet will add, by path**：
  - `tools/source_state.py` — 源码状态清单（sha256），兼作还原自证
  - `tools/mutants_api_sdk.py` — 手工变异器（须自证每个变异体真的落盘并真的执行）
  - `tools/coverage_changed_lines.py` — Python 改动行覆盖（stdlib `sys.settrace`，含负控）
  - `tools/gauntlet-api-sdk.sh` — 单一入口，按固定层清单顺序执行、fail-closed、末尾核对清单
  - `backend/src/test/java/org/puma/AuthBoundaryAdversarialTest.java` — 新（映射驱动的 401 全覆盖等）
  - `backend/src/test/java/org/puma/AuthDisabledModeTest.java` — 新（`PUMA_AUTH_REQUIRED=false` 模式）
  - `backend/src/test/java/org/puma/auth/EmailPolicyPropertyTest.java` — 新（属性测试）
  - `backend/src/test/java/org/puma/auth/TokenServicePropertyTest.java` — 新（属性测试）
  - `sdk/java/src/test/java/org/puma/sdk/TokenManagerConcurrencyTest.java` — 新（竞态）
  - `sdk/java/src/test/java/org/puma/sdk/PumaClientAdversarialTest.java` — 新（敌意服务端/头部注入）
  - `pipeline/tests/test_records_paging.py` — 新（Python 侧 offset 切片不变量；当前**无 pytest 覆盖**）
  - `spec/SPEC-backend-only-api-sdk.md`（本文件）、`evidence/EVIDENCE-backend-only-api-sdk.md`
- **New dependencies: none。** 全部新增测试只用仓内已有能力：JUnit 5 / AssertJ / MockMvc /
  `com.sun.net.httpserver` / pytest / stdlib。

## 验收边界（assurance boundary）

**被验证的源码集**：`backend/src/main/**`（尤其 `auth/`、`api/`）、`sdk/java/src/main/**`、
`docs/openapi/puma-v1.json`、`pipeline/puma/app.py` 的 records 分页改动、`scripts/smoke_api.py`、
`sdk/java/src/test/**`、`backend/src/test/**`、`pipeline/tests/test_records_paging.py`。

**明确不在边界内**（属另一条工作线，本轮不碰、也不为其背书）：`pipeline/puma/agent.py`、
`tools/evidence_fit_probe.py`、`tools/mutate_*.py`、`spec/SPEC-evidence-fit.md`、
`evidence/EVIDENCE-evidence-fit.md`、`pipeline/puma_data/**`。

## 失效模型（Tier 3；每条都对应下面某个场景）

| # | 失效模式 | 能抓住它的层 |
|---|---|---|
| F1 | 鉴权旁路：某业务路由无令牌可达；或篡改/过期/换密钥/`alg=none` 的令牌被接受 | 映射驱动 401 全覆盖 + 令牌变异属性测试 |
| F2 | 跨邮箱泄漏：读到/删到别人的记录，或用 403/404 差异探测记录是否存在 | 双邮箱隔离测试 + 分页遍历属性测试 + 响应体不得含对方问题文本 |
| F3 | 邮箱策略解析被敌意输入绕过（unicode/同形字/超长/控制字符/尾点/IP 字面量） | 播种随机生成器的属性测试：被接受者必为纯 ASCII 小写且结构合规 |
| F4 | 无界内存：JSON 体、multipart、图片、chunked 绕过上限 | 413/415 测试（含匿名 token 路由） |
| F5 | 上游异常被包装成"成功"或把上游原文无限回显进 `detail` | 502/503/504 映射测试 + `detail` 长度与泄漏断言 |
| F6 | 客户端重试造成重复写入（同一个问题进历史两次） | SDK 层断言 POST 不在 5xx 后重复；GET 才重试 |
| F7 | 令牌/密钥泄漏进响应、异常消息或 EVIDENCE | 令牌载荷无密钥测试 + 错误体不得含 JWT 子串 |
| F8 | JWT 解析健壮性（截断/多段/超长/空签名/base64 字母表改动） | 令牌属性测试：一切畸形输入只能得到 401，绝不通过、绝不非 ApiException 抛出 |
| F9 | 分页越界与跨 owner 行混入 | offset/limit 边界测试 + 分页遍历重建集合 |
| F10 | 通过 `record_id` 做路径穿越 | 既有 `imageProxyUsesEncodedRecordIdAndRejectsUnexpectedContent` |
| F11 | 客户端并发竞态（多线程共享 client 时令牌被拉取多次 / 半初始化） | SDK 并发属性测试：N 线程只应触发 1 次取令牌 |
| F12 | 关掉鉴权后语义漂移（本该仍拒绝坏令牌、匿名历史归属） | `PUMA_AUTH_REQUIRED=false` 模式的独立 Spring 上下文测试 |

## Scenarios

```gherkin
Feature: 学生邮箱鉴权（F1/F3/F8/F12）

  Scenario: S1 每一条私有路由在无令牌时都必须是 401
    Given 服务以 puma.auth.required=true 启动
      And 从 Spring 的 handler mapping 取出全部 /api/v1 路由（不写死在测试里）
    When  对每条路由发一个不带 Authorization 的请求
    Then  除 /api/v1/health、/api/v1/auth/token、/api/v1/auth/policy 外，全部为 401 且 code=unauthorized
      And 三个公开路由不得为 401
    # 测试: AuthBoundaryAdversarialTest::everyServedPrivateRouteRejectsAnonymousCallers

  Scenario: S2 任何被改动的令牌都不得通过验证
    Given 一枚对 zhang@stu.pku.edu.cn 有效、TTL 30 天的令牌
    When  用播种随机发生器产生 500 个变异（位翻转、截断、追加、段数变化、base64 字母表改动、alg=none）
    Then  verify() 对每个变异都返回空且只抛 ApiException(401)
      And 不得抛出其他异常类型，不得返回任何 Caller

  Scenario: S3 邮箱策略的属性：被接受的地址必为纯 ASCII 小写且结构合规
    Given 用播种随机发生器生成 2000 个候选地址（含 unicode、同形字、控制字符、超长、空标签、尾点、IP 字面量）
    When  依次调用 normalize()/isEligible()/requireEligible()
    Then  isEligible() 为真 ⇒ 规范化幂等、全小写 ASCII、长度<=254、域末两级含 edu/ac 标签、学生标签在注册域之外
      And  requireEligible() 只抛 403 ineligible_email 或 400 invalid_request，绝不抛别的、绝不返回

  Scenario: S4 策略指纹变化使旧令牌失效
    Given 用学生标签前缀 {stu,student} 签发的令牌
    When  策略改为 {stu} 后验证该令牌
    Then  401 unauthorized

  Scenario: S5 关掉鉴权开关后的语义
    Given 服务以 puma.auth.required=false 启动
    When  无令牌请求 GET /api/v1/questions
    Then  200 且返回该匿名调用者自己的分页对象（items 可为空）
      And 携带被篡改令牌的同一请求仍必须是 401

Feature: 逐邮箱历史与存在性隔离（F2/F9）

  Scenario: S6 两个邮箱的历史互不可见且分页遍历精确重建本人集合
    Given 6 个不同学生邮箱各提问 7 次
    When  每个邮箱用随机 limit/offset 遍历自己的全部分页
    Then  遍历到的 id 集合恰好等于本人 7 个 id（无重复、无缺失）
      And total 恒等于 7，且任何一页都不含他人 id

  Scenario: S7 访问他人记录返回 404，且响应体不泄漏对方内容
    Given 邮箱 A 提问「A 的私有问题文本」
    When  邮箱 B 请求 GET/DELETE /api/v1/questions/{A的id}
    Then  两者都是 404 not_found
      And 两者响应体都不包含「A 的私有问题文本」

  Scenario: S8 错误信封有界且不含令牌材料
    Given 任意会失败的请求（401/403/404/413/422/502/503/504）
    When  收集每个错误响应
    Then  每个响应体都是 {detail, code, status} 三字段
      And detail 长度 <= 500，且不含当前 Bearer 令牌的任何 20 字符以上子串

Feature: 请求体与上游异常（F4/F5/F10）

  Scenario: S9 每条接受 JSON 的路由都拒绝超过 64 KiB 的体
    Given 匿名与已鉴权两种调用者
    When  POST /api/v1/auth/token 与 POST /api/v1/experiments 各发送 65537 字节的 JSON
    Then  两者都是 413 payload_too_large，且都不读入无界内存

  Scenario: S10 上游畸形/不可用不得变成"成功"，也不得回显上游原文
    Given Python 替身分别返回 502 无法解析的体、503、504 超时
    When  调用 /api/v1/datasets、/api/v1/experiments
    Then  code 分别为 upstream_error / upstream_unavailable，detail 有界
      And 失败的问题请求不产生任何历史记录

Feature: Java SDK 客户端行为（F6/F7/F11）

  Scenario: S11 SDK 绝不重复提交一个问题
    Given 桩服务对 POST /api/v1/questions 返回 503
    When  调用 ask(...)
    Then  抛 PumaApiException 且桩服务只收到 1 次 POST
      And 对 GET 的 503 则允许重试（同一测试内对照）

  Scenario: S12 并发共享 client 时令牌只拉取一次
    Given 桩服务的取令牌端点延迟 50 ms
      And 一个共享的 PumaClient（email 模式）与 16 个线程
    When  16 个线程同时调用 history()
    Then  取令牌端点恰好被调用 1 次
      And 16 次调用全部成功

  Scenario: S13 敌意服务端不得让 SDK 产生越界行为
    Given 桩服务分别：返回非 JSON 垃圾、持续 401、在 multipart 文件名里塞引号+CRLF
    When  调用 history() / me() / ask(...)
    Then  垃圾体 → PumaTransportException（不是半个对象）
      And 持续 401 → 有界次数后抛 PumaApiException(401)，不得无限循环
      And 上传体里不得出现注入的额外 header 或额外 part

Feature: Python 记录分页（F9）

  Scenario: S14 records 的 offset 切片不变量
    Given 5 条 validation 记录
    When  以 (limit, offset) 遍历组合（含 offset>total、limit>total、offset=0）
    Then  len(records) == min(limit, max(0, total-offset))
      And records 逐字段等于全体记录的同切片
      And total 与 limit/offset 无关
      And offset/limit 越界（>100000 / 0 / >200）→ 422
```

## Must NOT

- **M1** 不得改变任何对外行为：不新增/删除路由，不改状态码、字段名、错误码语义；
  `docs/openapi/puma-v1.json` 的路由集与错误码枚举不得变化（`ApiContractTest` 守着这条）。
- **M2** 不得削弱、跳过或删除任何既有测试；既有 33 后端 + 10 SDK + 98 pytest 必须**原样**全过。
- **M3** 不得引入任何新依赖（Maven/pip 都不行；环境离线只读）。
- **M4** 不得把真实密钥/令牌写入仓库；测试常量只能是一次性伪造值。
- **M5** 不得触碰验收边界之外的另一条工作线文件（见"验收边界"）。
- **M6** 跑完后源码必须与变异前 sha256 清单**逐文件一致**（变异体全部还原），且套件仍绿。
- **M7** EVIDENCE 里不得出现任何非最终一次新鲜运行得到的数字。
- **M8** 不得把任何未跑的层写成 pass；未跑必须落在 `UNAVAILABLE` 或 `SUBSTITUTED` 并写明原因
  （`SUBSTITUTED` 永远不能写成 pass）。

## 覆盖不到的地方（已知限制，EVIDENCE 会复述）

- 无覆盖率工具：Java 改动行覆盖率**无法测量**（jacoco 缺失且不可安装）。手工变异只能覆盖
  **变异体清单列举的那些行**，不能替代全量改动行覆盖——这是本轮最实的置信度缺口。
- 无 jqwik/hypothesis：属性测试用**播种随机发生器**（固定种子、固定次数）替代，
  只能探索生成器覆盖的输入空间，不能像真属性库那样自动收缩反例。
- 无 pytest-randomly：测试顺序随机化不可得，改为重复运行替代（且只能算 `SUBSTITUTED`）。
- 无独立验证者（用户选 A）：`not performed`，置信度再降一档。
- 不做真实供应商模型调用（无密钥）；套件里的 provider 全部是本地替身，因此
  **本报告对"模型答得对不对"零证据**，只对工程正确性有证据。
- 生产硬化（邮箱归属的 SMTP/SSO 验证、令牌吊销清单）**未实现**，属已知产品限制，不在本轮范围。

## Revisions

- **R1（2026-09-28，本次创建）**：首次成文。折叠用户对三个前置问题的回答（范围 A、隔离 A、
  独立验证 A）；据此把"追认式验证 + 手工变异 + 就地 sha256 自证"写入 Setup plan 与范围表。
  用户在回答前看到的是"待选方案"，因此**这些回答不构成对本 SPEC 的批准**，批准另取。

- **R2（2026-09-28，新测试暴露真实缺陷 → 修功能）**：追认式验证的对抗性场景 S13 发现并修复了一个
  真实缺陷，SPEC 的范围因此**从"只加证据"变为"加证据 + 一处修复"**，如实记录如下：

  - **缺陷**：`PumaClient.read()/convert()` 直接调用 `mapper.treeToValue/convertValue`，没有包住
    反序列化失败。服务端返回**合法 JSON 但结构不符**（例如 `/v1/health` 的 `service` 是数组、
    `/v1/questions` 的 `items` 是数字）时，SDK 抛出的是 Jackson 的
    `tools.jackson.databind.exc.MismatchedInputException` —— 既不是 `PumaApiException` 也不是
    `PumaTransportException`，调用方无法按文档分支处理，且泄漏了内部实现类型。
    `docs/sdk-java.md` 第 122-123 行**本来就承诺**这种情况是 `PumaTransportException`
    （"no usable answer at all / a body that is not the documented JSON"），因此这是实现与已发布
    文档不一致，不是新需求。
  - **RED**：`PumaClientAdversarialTest.validJsonWithTheWrongShapeBecomesATransportFailureNotARawJacksonError`
    首次运行失败，实际异常类型为 `MismatchedInputException`（surefire 报告已留档）。
  - **修法（最小改动）**：`read()` 与 `convert()` 各自用 `try/catch (RuntimeException)` 包住解码，
    转抛 `PumaTransportException("The PUMA backend returned a response that does not match the documented schema", cause)`。
    缺失字段/未知字段的既有语义不变（`convert` 对 missing/null 仍返回 fallback；未知字段仍被忽略）。
  - **不改的东西**：API 形状、状态码、错误码、`PumaApiException` 的既有语义、公开方法签名（M1/M2 未被触碰）。
  - **文档**：`docs/sdk-java.md` 的错误处理注释补一句"包括合法 JSON 但结构不符"，使文档与行为一致。
  - **回归护甲**：该场景的 4 个断言（health / history / question 三个解码路径 + 非 JSON 体）留在
    `PumaClientAdversarialTest`，并纳入变异体清单（MUT-SDK-5）。

- **R3（2026-09-28，追认式验证的过程澄清与边界说明）**：R2 之外的偏差与基线事实，一并记录：

  - **文件清单偏差**：S6/S7 的新用例落在既有文件
    `backend/src/test/java/org/puma/PumaApiIntegrationTest.java`
    （`historyPagingReconstructsExactlyTheOwnersRecordsAcrossMailboxes`、
    `historyPagingBoundsMatchTheDocumentedLimits`、
    `aForeignRecordCannotBeReadOrDeletedAndItsContentNeverLeaks`），而不是新建测试类：
    该文件已有 H2 + MockMvc + 令牌夹具，新开一类要复制全部装配代码，收益为负。
    `AuthDisabledModeTest` 同理复用既有的"鉴权关掉"装配。
  - **基线告警（边界外，不修）**：本环境安装的 ruff 0.16.6 默认规则比这些文件成文时更宽，
    因此 `pipeline/puma/measure_tool.py`（4×I001）、`pipeline/tests/test_{data,measure,panel,pipeline}.py`
    （各 1×I001）、`tools/mutate_contract_clause.py`（EXE001 + 2×ISC004 + PLW1510）共 16 条基线告警。
    这些文件属于别的工作线（M8：不碰），gauntlet 的 lint 层只 gate 本交付物创建/改动的文件，
    基线数量在 EVIDENCE 里写明。
  - **变异层暴露的两个测试缺口**（已回填，见 EVIDENCE 的 MUT-BE-9 / MUT-SDK-6）：邮箱总长度上界
    只有"逐标签也合法但整体超长"的输入才能钉住；SDK 的上游文本截断阈值只在 (500, 5000] 区间内
    才能区分，10KB 的大样本对 500 与 5000 两个阈值都成立。两条都不是产品缺陷，是**测试用例选取
    的漏洞**，按"存活的变异体 = 未被覆盖的行为"处理。

- **R4（2026-09-29，用户指令「修复」的追加轮）**：这一轮**没有**修任何产品缺陷 —— 因为先核验后发现
  报告里那条"疑似未处理异常"是**我的错误推断**。如实记录：

  - **被推翻的推断**：R3 之前我在 EVIDENCE 第 11 节把"`/v1/datasets/records` 的未知 split 走
    `ValueError`"写成"属已知未查"，字里行间暗示会变成 500。**实测不是**：
    `pipeline/puma/app.py` 早就注册了 `ValueError` handler，`?split=bogus` → **422**
    `{"detail":"未知数据分区"}`；公开入口 `/api/v1/datasets/records` 更早就由
    `PumaController.records` 在**转发之前**校验（`SPLITS.contains(split)`）→ **400** `invalid_request`，
    且集成测试用 `CALLS` 计数器证明这一路**没有打到上游**。两层的合法分区集合也完全一致
    （`train|validation|test|official_test_unlabeled|quarantine`）。**结论：无缺陷可修。**
  - **真正缺的只是"没人钉住"**：Python 侧未知 split → 422、五个合法分区、大小写敏感、
    空串语义（Python 层 `split=` 等于"不过滤"；公开 API 层 `split=` 是 400）此前**一条测试都没有**。
    本轮补上：
    `pipeline/tests/test_records_paging.py::test_records_accept_the_documented_splits_and_422_on_anything_else`
    + `PumaApiIntegrationTest.datasetProxiesCountsAndRecordsAndValidatesFilters` 里新增的 `split=""` → 400 断言。
  - **护甲**：新增两个变异体并**实测都被杀死**（清单 23 → 25）：
    `MUT-PY-5`（删掉 Python 的未知分区校验）、`MUT-BE-14`（去掉公开 API 的 split 校验）。
  - **两层语义差异是刻意的**：Python 层把空串当"不过滤"，公开 API 层直接 400 拒绝；后者更严，
    不构成绕过（公开 API 是唯一入口）。两层的语义现在**各自**有断言钉着。

- **R5（2026-09-29，用户指令「修复」的第二段：独立盲测之后）**：本轮第一次有了**独立验证者**
  （独立上下文、不许读本报告、不许改被跟踪文件），它复核了 7 条判据：**5 条证实、2 条推翻**。
  推翻的两条都变成了真实修复：

  - **D1（严重，F1 命中）鉴权绕过**：`AuthFilter.shouldNotFilter()` 用未解码的 `getRequestURI()`
    判断 `/api/` 前缀，而 Spring 按解码后路径路由 → `GET /%61pi/v1/auth/me` 等 **13/13 私有路由
    无令牌可达**（写路由会落库到共享 `anonymous@local`，坏令牌在该前缀下也被静默忽略）。
    **修复**：改用 `UrlPathHelper.defaultInstance.getPathWithinApplication(request)`（解码后的应用内
    路径 = 路由器看到的那一份）。**回归护甲**：新增 `EncodedPathAuthBypassTest`，用
    `webEnvironment = RANDOM_PORT` 起**真容器** + JDK `HttpClient` 发原始编码路径（MockMvc 复现不出
    解码差异，这是一条"必须用真容器"的测试），并要求"编码的私有路径 401" **且** "编码的公开路径仍
    200"（反向对照）。**变异体** `MUT-BE-18` 实测被杀。
  - **密钥卫生**：交付边界内干净（含 git 全历史），但工作树 `tools/capture_parse_inputs.py` 有硬编码
    外部凭据（另一条工作线，只上报不改）、`.env` 有两串 `sk-`（gitignored）。**新增第 11 层**
    `tools/secret_scan.py`（形态 + 高熵规则，含负控与显式 allow 标记）。

  同时修掉三条低危项（各自带测试与变异体）：**D3** `exp`/`iat` 必须是 JSON 数字、`sub` 不得为空
  （`MUT-BE-15/16/17`）；**D4** 注释与实现对齐（前缀匹配，**不动准入策略**）；
  **D6** `POST` 不在 429 上自动重发（`MUT-SDK-7`），与之矛盾的 `docs/sdk-java.md` 同步改写。
  **明确不修**：D2（Tomcat 层 HTML 400，发生在 Spring 之前）、D5（空串 split 的两层语义，已各自钉住）、
  D7（OPTIONS 刻意放行 CORS 预检）、D8（multipart 字段值不转义，boundary 每次新生成故不可利用）——
  理由逐条写在 EVIDENCE 第 14.5 节。

  **对 M1（不改对外行为）的说明**：D1 的修复只**收窄**了一条本就不该存在的通道（编码路径此前绕过
  鉴权），公开契约（三条匿名路由、状态码与错误码枚举）未变，`ApiContractTest` 与 OpenAPI 漂移检查
  仍然全过；D3/D6 同样只收窄（非法声明被拒、POST 不再自动重放）。

  **R5 补记（纵深防御第二步）**：D1 的根因是"过滤器用的路径视图"与"路由器用的路径视图"不一致。
  只把 `getRequestURI()` 换成 `UrlPathHelper` 的解码结果，只补齐了**解码**这一种差异；容器还会做
  **规范化**（剥离 `;` 路径参数、折叠重复斜杠、解析 `.`/`..`、忽略尾部斜杠）。因此 `AuthFilter`
  现在先 `normalize()` 再判断：剥离 `;` 段内容 → 折叠空段与 `.` → 解析 `..`（不允许越过根）→ 丢弃
  尾部斜杠。放行分支仍只有"非 `/api/` 前缀"与"三条精确匿名路径"两种，方向只能是**更严**。
  护甲：`EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler`
  逐个钉死 15 个变体的期望状态码（14×401 + 双重编码 404），并断言**任何变体都不得是 2xx**；
  变异体 `MUT-BE-19/20/21` 分别攻击 `;` 剥离、`..` 解析、`//` 折叠，全部被杀。

  **R5 补记二（第二轮/第三轮盲测的整改）**：第二轮盲测（324 个路径变体 + 头部/协议变体）**打不穿**
  鉴权边界，但提出三条整改与一条方法学指控，全部落地：

  - **N2**：`tools/secret_scan.py` 的文件筛选漏掉**无后缀文件**（`.env` 的 `suffix` 是空串），
    而 `.env` 正是第一轮点名的文件。筛选改为"后缀白名单 ∨ 无后缀/已知文本名"，并按后缀排除
    已知二进制；`--self-test` 增加**无后缀 `.env` 负控**（既验证被选中、也验证里面的凭据被报出）。
  - **N3**：`isBlank()` 不认 NBSP/零宽字符，`sub="\u00A0"` 能拿到 `authenticated: true` 的壳身份。
    `verify()` 改为要求 `sub` 是"可打印 ASCII、恰好一个 `@`、两侧非空、无禁用字符、局部不吃点、
    域名标签非空且不吃 `-`"的**形状卫生**。**故意不复用 `EmailPolicy`**（完整策略在签发侧；
    复用会把两处策略耦在一起）。校验侧**不要求域名含点**、也**不比签发侧更窄**：签发侧
    `EmailPolicy.normalize()` 本来就要求域名至少两个标签（无点域发不出来，所以"含点"这条额外
    要求从来不是耦合源），但校验侧也不许反过来变窄 —— 那才会造成"登录成功、之后每个请求 401"。
  - **N5**：增量构建会因陈旧 class 给出**假红与假绿**（同一份源码 51/1、51/3、51/0），离线环境
    没有 `mvn clean`。gauntlet 的 backend/sdk/smoke 层与变异器每个套件运行前一律 `rm -rf target`
    强制全量重编译；本轮报告里所有 Java 绿色数字都来自这种干净构建，并同时给出 `tree_sha256`。
  - **护甲接线（方法学）**：新增 `TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify`
    —— 让 `EmailPolicy` 真正**生成**邮箱（4 种配置，含**无点白名单域**），逐个走"签发 → 校验"往返，
    样本数 >300。它是对"签发侧语法 vs 校验侧形状规则漂移"的**可执行**防护，并且有一个
    语料按签发侧 `LOCAL_PART` 的 atext 字符集**逐字符**扫描，且**逐配置**断言"被接受样本数 > 0"
    （空档必须让测试红）。**反向（收紧）变异体** `MUT-BE-24/25/26` 专门证明它承重：校验侧一旦多要求
    "域名含点"、禁用 `+`、禁用撇号，它们立刻变红（其中 25/26 由这条往返测试亲手杀掉）。

  **第三轮盲测的判词**：在同一冻结修订（`tree_sha256 5778238a…`，核验前后一致）上给出
  "**信这条鉴权边界，并愿意签字**"，四条保留意见（手跑构建的时效性、形态规则漂移、变异杀灭率
  需机器输出、N8 怪形态的威胁模型）已逐条用机制或文档闭合，见 EVIDENCE 第 14.9 节。
