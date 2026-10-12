# SPEC — Token 吊销 + 邮箱归属验证（Tier 3）

- 状态：**待批准**（批准即授权，未批准不动实现）
- 日期：2026-09-29
- 前置交付：`spec/SPEC-backend-only-api-sdk.md`（已批准、已验证、已由独立验证者签字 5 轮）
- 本 SPEC 是**增量**：S15–S26 是新增验收场景，F13–F22 是新增失效模式。既有 S1–S14 / F1–F12
  与 M1–M8 约束**继续有效**，尤其是"测试只增不改""不引入新依赖""公开契约的变化必须同步
  OpenAPI + 契约测试"。

## 0. 为什么做这两件事（威胁模型）

现状的两个洞（都是本轮之前就如实记账的，不是新发现）：

1. **令牌不可撤销**：HS256 无状态令牌一旦泄露（日志、截图、共享机器），在 `exp` 之前一直有效，
   最长 30 天；服务端没有任何"现在就把这枚令牌作废"的手段。
2. **邮箱归属未验证**：任何人只要知道一个合格的学生邮箱（例如公开的院系邮箱），就能
   `POST /auth/token` 直接拿到**代表那个邮箱**的令牌 —— 也就是说鉴权边界只证明"这个邮箱合格"，
   没有证明"调用者控制这个邮箱"。这是当前最大的语义缺口。

威胁模型（明确写清我们防谁、不防谁）：

- **防**：网络/日志泄露的令牌被长期滥用；拿到同学邮箱字符串就冒充其身份读写其历史记录。
- **不防**：持有 `PUMA_AUTH_SECRET` 的人（能签任意身份与任意 `jti`）；能读服务器内存/磁盘的
  本地攻击者；邮箱服务商本身的妥协。

## 1. 新增失效模式（F13–F22）

| # | 失效模式 | 能抓住它的层 |
|---|---|---|
| F13 | 已吊销令牌仍可用（`verify` 没查吊销表、查到旧缓存、按错字段比对） | 吊销后立即使用 → 401；**反向对照**：未吊销的令牌仍 200 |
| F14 | 跨邮箱吊销：A 能让 B 的令牌失效（或反之，`sub` 取自请求体） | 双邮箱对抗测试：只能吊销自己；请求体里出现邮箱字段也不被采信 |
| F15 | 吊销表无界增长（每枚过期令牌留一行） | 过期清理 + 行数上界断言（插入 N 枚后清理，行数 ≤ 上界） |
| F16 | 归属验证可被爆破（6 位码无限尝试 / 无过期 / 可重复使用） | 尝试次数上限 + 码 TTL + 单次使用；超限后即使码正确也拒 |
| F17 | 码跨邮箱使用 | A 的码用于 B → 拒 |
| F18 | 验证码从响应/日志/存储里泄漏（明文存库、回显、进 `detail`） | 响应体不含码；库里字段是盐+哈希；异常消息不含码 |
| F19 | 归属校验变成"一律拒绝"（发信失败后码仍可用、或所有码都判错） | 反向对照：正常流程必须成功；发信失败 → 503 且该码不可用 |
| F20 | 归属校验变成"一律通过"（`ownership=code` 时无码也能拿令牌） | 缺码/空码/乱码 → 400/401；只有正确码才签发 |
| F21 | 邮件头注入 / SMTP 客户端把上游错误当成功 | 发件人显示名与收件人都做 CRLF 拒绝；SMTP 5xx → 503 且不签发令牌 |
| F22 | 关掉归属验证（`ownership=off`）后旧流程被破坏（M1 兼容性） | 独立 Spring 上下文：`off` 模式下旧单步流程**逐字节等价**（既有测试原样通过） |

## 2. 设计（要落到实现的最小形态）

### 2.1 吊销（C）

- 令牌已有 `jti` 声明（本轮之前就有），因此吊销只需按 `jti` 记账。
- **实现补充（批准后落地时发现必须）**：`scope=mailbox` 的语义是「把所有*尚未*单独吊销的令牌都作废」，
  而这一点无状态令牌自己枚举不出来；因此除吊销表外还记一本**签发台账**（`issued_tokens`：`jti` /
  `subject` / `issuedAt` / `expiresAt`，按 `expiresAt` 清理）。不采用「某时刻之前一律拒绝」的时间截断，
  因为它在「同一秒内签发的新令牌」上要么误杀、要么留下一个真实的时间窗；台账让语义精确且可测。
- `RevocationStore` 接口 + H2/JPA 实现（表 `revoked_token`：`jti` 主键、`subject`、`expires_at`、
  `revoked_at`）。`verify()` 先做原有全部校验，再查吊销表 → 命中即 401 `unauthorized`。
- **`jti` 变为必需**：令牌缺 `jti` / `jti` 非文本 → 401（我们签发时总是带 `jti`；这条**收窄**了
  verify，与 D3 的"收窄方向"一致，写进 SPEC 说明）。
- 新端点（**已认证**）：`POST /api/v1/auth/revoke`
  - body `{"scope":"token"}`（默认）→ 吊销**当前这枚**令牌；
  - body `{"scope":"mailbox"}` → 吊销该邮箱的**全部**令牌（"到处登出"）；
  - `scope` 只接受这两个值，其它 → 400 `invalid_request`；
  - **身份只从令牌取**，body 里任何 `email`/`sub` 字段一律忽略（F14）；
  - 响应 `{"revoked": <int>, "scope": "..."}`（吊销枚数，仅统计自己）；
  - 重复吊销同一枚：幂等，200，`revoked` 为 0。
- 过期清理：写入时顺带删除 `expires_at < now` 的行，并有测试断言行数有界（F15）。
- 配置：`puma.auth.revocation-enabled`（默认 `true`）。关闭时 `verify` 不查表（只影响性能与
  撤销能力，不影响其它校验）；**关掉时吊销端点返回 503**（不做假动作）。
- 公开契约：**不新增错误码**（复用 `unauthorized` / `invalid_request`），只新增 1 条**需认证**路由。

### 2.2 邮箱归属（D）

- 配置 `puma.auth.ownership.mode`（`off` | `code`，**默认 `off`**，保持既有行为 = M1 兼容）；
  配套开关见 `application.yml`（`delivery`、`code-ttl-minutes`、`max-attempts`、
  `max-challenges-per-window`、`window-minutes`、`smtp-*`）。
- `ownership=code` 时：
  1. `POST /api/v1/auth/challenge`（**匿名**，与 `/auth/token` 同级）
     - body `{"email": "..."}`；
     - 先走**完全相同的** `normalize` + `requireEligible`（不合格同样 403 `ineligible_email`，
       不制造新的枚举 oracle）；
     - 生成 6 位数字码（`SecureRandom`），存**盐 + SHA-256 哈希**（不存明文），TTL 5 分钟，
       尝试上限 5 次，同一邮箱 15 分钟内最多签发 3 次（超额 → 429 `invalid_request`
       —— 复用既有码，不新增）；
     - 通过 `MailSender` 投递；投递失败 → 503 `upstream_unavailable` 且**该码立即作废**（F19）；
     - 响应 `202 {"email", "expires_at", "delivery": "email"}` —— **绝不回显码**（F18）。
  2. `POST /api/v1/auth/token` 增加可选字段 `code`；`ownership=code` 时**必须**提供，
     校验通过后签发（并消费该码，单次使用）；缺码/错码/过期/超限 → 401 `unauthorized`
     （不区分"码错"与"码过期"，避免 oracle）。
- `MailSender` 接口，两种实现（由 `puma.auth.ownership.delivery` 选择）：
  - `sink`（默认，测试/开发）：投递到**有界内存记录**（最多 100 条）并打一行日志；文档写明
    "仅开发用，日志里会出现码"；
  - `smtp`：**手写最小 SMTP 客户端**（JDK `Socket`/`SSLSocket`，支持可选 `STARTTLS` 与
    `AUTH LOGIN`）：`EHLO → [STARTTLS] → [AUTH] → MAIL FROM → RCPT TO → DATA → QUIT`，
    超时、行数/字节上界、CRLF 与点填充（dot-stuffing）处理、响应码必须为期望类别否则失败。
- **零新依赖**（M3）：不引入 `spring-boot-starter-mail`/`jakarta.mail`；只用 JDK。
- 明确**不做（本 SPEC 范围外）**：OIDC/SSO（需要 IdP 配置与发现流程，属独立工作），
  短信/验证码以外的因子，DKIM/SPF，HTML 邮件。

## 3. 公开契约变化（必须同步，否则契约测试会红）

| 变化 | 说明 |
|---|---|
| 新增 `POST /api/v1/auth/revoke` | 需认证 |
| 新增 `POST /api/v1/auth/challenge` | **匿名** —— 匿名路由从 3 条变 4 条（`AuthFilter` 白名单 + 契约测试 + OpenAPI 同步）；`AuthBoundaryAdversarialTest` 原本只断言「3 条」，改为逐条列出 4 条（比数个数更强） |
| `POST /api/v1/auth/token` 请求体新增可选 `code` | `ownership=off` 时行为与现在完全一致（未知字段仍按现有 Jackson 策略处理） |
| 错误码枚举 | **不新增** |
| `jti` 变为必需 | 既有属性测试的 `craft()` 辅助方法补一个 `jti`（那些用例考的是 exp/iat 与 sub 卫生，不是缺 id） |
| SDK | `PumaClient` 新增 `challenge(email)` 与 `revoke(scope)`；文档同步；SDK 测试与变异体同步 |

## 4. 场景（Gherkin，S15–S26）

```gherkin
Feature: 令牌吊销（F13/F14/F15）

  Scenario: S15 吊销当前令牌后它立即失效，其它令牌不受影响
    Given ownership=off，zhang 与 li 各持一枚有效令牌
    When  zhang 用自己令牌 POST /auth/revoke {"scope":"token"}
    Then  zhang 再用同一枚令牌访问任意私有路由 → 401 unauthorized
      And li 的令牌仍 200（反向对照）
      And zhang 重新 /auth/token 拿到的**新**令牌仍 200

  Scenario: S16 mailbox 范围吊销只影响该邮箱
    When  zhang POST /auth/revoke {"scope":"mailbox"}
    Then  zhang 手上**所有**令牌都 401
      And li 的令牌仍 200

  Scenario: S17 请求体里的身份字段不被采信
    When  zhang 发 {"scope":"mailbox","email":"li@stu.pku.edu.cn","sub":"li@..."}
    Then  只有 zhang 自己的令牌被吊销，li 的令牌仍 200

  Scenario: S18 吊销表有界且幂等
    Given 插入远超上界的过期条目并触发清理
    When  多次对同一枚令牌重复吊销
    Then  行数 ≤ 上界（过期条目被清掉）
      And  重复吊销返回 200 且 revoked=0，不抛异常

  Scenario: S19 缺少 jti 的令牌一律 401
```

```gherkin
Feature: 邮箱归属验证（F16–F22）

  Scenario: S20 正确验证码换取令牌（正向必须成功）
    Given ownership=code，zhang@stu.pku.edu.cn 合格
    When  POST /auth/challenge {"email":"zhang@..."} → 202 且响应体不含 6 位码
      And 从 MailSender 取到码
      And POST /auth/token {"email":"zhang@...","code":"<正确>"}
    Then  200 且拿到可用令牌

  Scenario: S21 缺码/错码/过期/超限一律拒绝
    When  分别用 缺码、错码、过期码、超过尝试上限后的正确码 换取令牌
    Then  全部 401 unauthorized，且没有任何一枚令牌被签发

  Scenario: S22 验证码单次使用、不可跨邮箱
    When  用 A 的码第二次兑换，或把 A 的码用于 B
    Then  401

  Scenario: S23 不合格邮箱在 challenge 阶段就被拒，且不产生新 oracle
    When  POST /auth/challenge 用不合格/畸形邮箱
    Then  403 ineligible_email / 400 invalid_request，与 /auth/token 同码同状态

  Scenario: S24 投递失败 → 503 且该码不可用
    Given MailSender 抛错
    When  POST /auth/challenge
    Then  503 upstream_unavailable
      And 即便猜中码也换不到令牌

  Scenario: S25 码不落明文：库里是盐+哈希，响应与日志不含码
    Then  revoked/challenge 表字段中不存在明文码
      And 错误响应的 detail 不含码

  Scenario: S26 ownership=off 时旧单步流程完全等价
    Given ownership=off
    Then  既有 POST /auth/token {"email"} 行为、状态码、错误码与原实现逐项一致
      And  既有测试文件原样通过（只增不改）
```

```gherkin
Feature: SMTP 客户端（F21）

  Scenario: S27 手写 SMTP 客户端对假服务器说对了话
    Given 测试内起一个假 SMTP 服务器（本地 socket）
    When  delivery=smtp 投递一封归属验证码邮件
    Then  服务器观察到 EHLO/MAIL FROM/RCPT TO/DATA/QUIT 序列与期望一致
      And  DATA 里的收件人与主题不含未转义 CRLF
      And 服务器返回 5xx 时投递被判失败（→ 503，不签发令牌）

  Scenario: S28 SMTP 超时/连接失败是有界失败
    Given 服务器不响应或端口关闭
    Then  在配置超时内失败，返回 503，不悬挂线程、不重试到超时之外
```

## 5. 验收判据（完成即"可交付"）

1. 上述 S15–S28 有可执行测试落点，且**既有 S1–S14 全部原样通过**（只增不改）。
2. 13 层 gauntlet 全过（在原 11 层基础上新增 2 层：**吊销/归属的端到端真容器层** + **SMTP 假服务器层**）。
3. 每个新增护甲配 **至少一个变异体**并全杀（预期新增 ≥ 8 个：吊销不查表、跨邮箱吊销、无过期清理、
   码不过期、码可复用、码跨邮箱、SMTP 把 5xx 当成功、`ownership=off` 时误要求码、缺 `jti` 放行）。
4. 源码清单哈希一致 + 独立验证者**新一轮盲测签字**（第 6 轮），攻击面包括：
   爆破、跨邮箱、body 身份注入、码回显、SMTP 注入/超时、吊销竞态。
5. 文档同步：`docs/api-contract.md`、`docs/openapi/puma-v1.json`、`docs/sdk-java.md`、
   `README` 的鉴权段落、`.env.example` 新配置项。
6. 不做的事要写清：SSO/OIDC 未实现（附理由），撤回机制（短信等）未实现。

## 6. 约束（在原 M1–M8 之上追加）

| # | 约束 |
|---|---|
| M9 | **不引入新依赖**（SMTP 用 JDK socket 手写；不允许 `spring-boot-starter-mail`） |
| M10 | `ownership=off` + `revocation-enabled` 默认配置下，**公开契约与行为与前一版一致**（除新增两条路由） |
| M11 | 验证码**不落明文**：库里只有盐+哈希；响应/日志/异常消息不含码 |
| M12 | 新增的每条护甲都要有**反向对照**（"一律拒绝"和"一律通过"都是缺陷） |
| M13 | 新代码不碰其它工作线（`tools/capture_parse_inputs.py` 已在用户授权下改为读环境变量，本轮不再动它） |

## 7. 风险与取舍（写清以便反驳）

- **`code` 模式与 `off` 模式的行为分叉**是真实复杂度：用"独立 Spring 上下文的等价性测试"（S26）兜住。
- **手写 SMTP** 比引依赖更容易写错（TLS、认证、点填充）。取舍：**零新依赖**是原 SPEC 的硬约束，
  而"邮件投递"是归属验证的必要条件；因此把 SMTP 客户端限制在最小可用子集，并用假服务器测试
  协议序列 + 注入 + 超时 + 5xx 四类行为；同时保留 `sink` 与将来换 HTTP 中继的口子。
- **吊销查表带来每请求一次 DB 读**：可接受（H2 嵌入式；问题历史本来就走 DB）。若日后成为瓶颈，
  优化不应改变"吊销立即生效"的语义（F13）。
- **SSO 不做**：OIDC 需要真实 IdP 与发现/JWKS 流程，且"验证 RS256 签名"虽可仅用 JDK 完成，
  但缺 IdP 就无法产生可信证据 —— 做了也只能是没证据的摆设。需要时另立 SPEC。
