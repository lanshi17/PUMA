# 收口清单（Sign-off index）

- 冻结修订（**当前**，第 7 轮 + R7 复验后的修正：控制字符转义、coverage 未跟踪文件守卫与负控顺序）：`tree_sha256 = 8952db9990287ec4a0c3517fb08da5fe0b06ec98e91541fcbd5759b9ef75a7c4`（**113 文件**，另钉 **13 个检查器脚本哈希**）
- 复算：`python3 tools/source_state.py --verify evidence/source-state.json`
- 最终一次新鲜运行：`tools/gauntlet-api-sdk.sh` → **13 层全过，698 s**（`evidence/gauntlet-summary.json`）
- 上一版冻结修订（第 7 轮收口：启动自述 + 基线修复，已被 R7 后的修正取代）：`c36918ee…`（113 文件）；再上一版（令牌吊销 + 邮箱归属验证 + 第 6 轮修复）：`65819c64…`（111 文件）；更早（仅后端交付）：`b4a9b150…`（85 文件，11 层）
- 本文件是**索引/签核表**，不引入新证据：每一行都指向 EVIDENCE 里已有的原始记录。
  任何"状态"栏都不允许出现"未跑却写 pass"（SPEC M8）。

## 0. 一句话状态

后端 **101** / SDK **24** / pytest **103** 全绿；手工变异体 **61/61 全杀 0 活**；源码清单逐文件哈希一致
（113 文件 + 13 检查器）；gauntlet **13 层全过（698 s）**，其中改动行覆盖层这次是 **vacuous**（相对已提交的
基线 `6305f53` 没有 Python 生产改动 —— 判据的诚实结果，不是 pass 的另一种写法），**补充复核**显式传
`--base 79bfab4` 时为 **3/3 命中**。
**独立验证共 7 轮**：第 1 轮未执行；第 2 轮找出严重鉴权绕过；第 3–5 轮签字；第 6 轮（R6B–R6F）针对 C/D 能力。
**第 7 轮（R7）是窄复验**，只验本轮新增/改动（启动自述 + 护甲修复）：判词是**可以收口、没有阻塞项**，
但它打回我 **5 处过头话**、打到 **3 条边界**（A 按名字脱敏的后果、B 值里的控制字符能伪造日志行、
C Spring 绑定失败会吐值原文），并指出一处 **vacuous 洞** —— B 与 vacuous 洞**已修并复验**，明细见 EVIDENCE §19。

**第 6 轮（R6B）判词是"信带保留"**，并给出两处我自己没找到的真实缺陷：

| # | 缺陷 | 处置 | 独立复核 |
|---|---|---|---|
| ① | STARTTLS **只校链、不校名** → 任意受信 CA 证书即可冒充中转，收割 `smtp-username/password`（AUTH LOGIN）与验证码 | 已修：`setEndpointIdentificationAlgorithm("HTTPS")` + 可选 `smtp-trust-store`；新增 `SmtpMailSenderTlsTest`(3) 真握手，含"删掉修复行→用例变红"的 RED 演练（`evidence/rediscovery-smtp-hostname-red.log`） | R6C：**已修好**（影子删行→攻击复活，只红一条） |
| ② | 冻结 SPEC S25 说"响应**与日志**不含码"，但默认 `delivery=sink` 把明文码写进 INFO 日志；而 **EVIDENCE §16.5 的 F18 判据把"日志"删掉了** | 已修：默认 `PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=false`（码仍留内存供测试）+ `SinkMailSenderTest`(2，含反向对照)；F18 判据恢复成 SPEC 原话（库/响应/日志），文档同步 | R6C：**已修好**（影子删行→攻击复活，只红一条） |

第 6 轮它自己跑出来的（不是我复读）：冻结哈希一致、在**影子工程根**上验证契约层 6 种漂移不是空转、
真服务 **41/41** 黑盒矩阵、文件版 H2 里 `sha256(salt+":"+code)` 逐条复算、套件 78/24/103、
**全量 58/58 变异全杀**、三条自报缺陷的 RED 机理、TOCTOU"晚一次而非永久"、它自己跑的 gauntlet 13/13。
它明确列出的"打不穿"与对我三处措辞偏轻的指正，都记在 EVIDENCE §17。

**R6C 焦点复验（只验上面两处修复）：判词"两处都修好了"**，并额外留下 4 条保留，逐条处置如下：

| R6C 保留 | 处置 |
| --- | --- |
| 中低：默认 SMTP 是**明文**（`start-tls=false`、端口 25）且**无启动告警**（被动嗅探即可拿到 AUTH 登录与验证码） | **已修**：`MailConfig.ownershipStartupWarnings` 对"`delivery=smtp` 未开 STARTTLS"与"`mode=code` 配 `delivery=sink`"各打一条启动 WARN；默认开发组合不打（避免告警变噪音）。`MailConfigWarningsTest`(4) 正向 ×2 + 反向 ×2。**默认值与行为未变**（改成拒绝启动属规格变更，不在本轮授权内） |
| 低：`CLOSURE-CHECKLIST.md` 第 32 行写"13 私有 / 3 公开"（实际 14/4，同文件自相矛盾） | **已修**，并注明来源是 R6C |
| 低：空值布尔环境变量（`...SINK_LOG_CODE=`）导致启动绑定失败（旧族问题） | **记为设计取舍，不改**：宽松解析成 `false` 会让 `PUMA_AUTH_REQUIRED=` 这类开关静默关掉鉴权 —— 现在这种"响亮失败"更安全；`.env.example` 已写明布尔开关要么别设、要么显式赋值 |
| 信息：真实 SMTP/供应商/IdP 未打（离线）、Java 改动行覆盖仍 `UNAVAILABLE` | 沿用 EVIDENCE §16.7 / §17.5，不新开 |
| 低（R6D 新发现）：`delivery=smt`（拼错）或空串回落 sink 却**零告警** | **已修**：告警判据改成跟解析结果走（`!smtpDelivery`），文案带上实际取值，新增"拼错值 + 空值"用例；详见 EVIDENCE §17.6 |
| 信息（R6D）：两条 WARN 是"把静默变可见"，**不是安全门**（启动瞬间、不阻断启动） | 如实保留：要"不会丢"得 fail-fast/health 降级/非零退出码，属行为变更，本轮明确没做 |
| **中低（R6E 新发现，fail-open）**：`MODE=cod`（拼错）或 `MODE=`（空串）与 `off` 等价、零告警 —— 实测可用**别人的**邮箱不带码换到 200 + JWT，`/auth/me` 认那个邮箱 | **已修（fail-fast）并经 R6F 真启动实测**：`OwnershipProperties.rejectUnknownMode()` 拒绝 `off`/`code` 之外的值（含空值）—— `cod`/空串/`Codes` 三种写法退出码 1、端口从未健康，`MODE=cod`+别人邮箱那条 fail-open 路径**结构上不可达**；`off`/不设/`CODE`/`" off "` 正常起且行为一致。`OwnershipPropertiesTest`(4) 钉住，文档三处同步。之所以这里用 fail-fast 而非 WARN：`delivery` 误配是 fail-closed，`mode` 误配是 **fail-open** |

**第 6 轮（R6B–R6F）最终判词（验证者原话，抄自 R6F §7）**：

> R6B 两处缺陷、R6C 日志隐私项、R6D 静默投放项、R6E fail-open 项**全部已修复且被我逐条独立复现**；
> 两个闭集配置（`mode`/`delivery`）的误配不再可能静默发生。在 `mode=code` + `delivery=smtp` +
> `smtp-start-tls=true` 的正确配置下，我找不到会阻塞生产安全的问题。

它同时坚持**不能**写成"生产就绪"（需要运维真的开 STARTTLS、改 delivery、看日志）。它新指出的那条
键名层边界（环境变量**键名**拼错时服务照常起、真名保持默认值），**本轮已按它建议的第一种修法收掉、并经 R7 独立复验**：
`AuthConfigReport` 启动打两行 INFO —— `puma.auth effective configuration:`（代码真正会用的值）与
`puma.auth keys declared in the environment:`（环境里的原始拼写，含大写下划线的环境变量，凭据只报
`(set)`）；三条真启动情形的对照表与"这只是可见、不是拦截"的边界见 EVIDENCE §18。

**它明确回答过"能不能读成 `mode=code` 的生产部署已安全"：不能** —— 差的不是这两处修复，而是传输层默认明文、
"生产必须自己把 delivery 改成 smtp"（文档已披露，属运维要求）与 `scope=mailbox` 的 TOCTOU（晚一次）。
这句原样保留在这里，防止被读成"生产就绪"。

## 1. 验收场景 S1–S14

| 场景 | 判据落点 | 独立复核 | 状态 |
|---|---|---|---|
| S1 私有路由无令牌必 401 | `AuthBoundaryAdversarialTest`（**14 私有 / 4 公开**，路由从 handler mapping 动态取）+ `EncodedPathAuthBypassTest`(2) | 第 2 轮 324 变体；第 3–5 轮复跑；第 6 轮 R6C 指出此行陈旧（原写 13/3）已修 | ✅ |
| S2 篡改令牌不得通过 | `TokenServicePropertyTest`（500 例变异 + 双向边界 + 声明类型/形态载荷） | 第 3 轮 R1–R8 撤销全红；第 5 轮复核 | ✅ |
| S3 邮箱策略属性 | `EmailPolicyPropertyTest`（2000 例 + 双向钉死 + 长度边界）、`EmailPolicyTest`(9) | 第 3 轮 35 项 0 意外；第 5 轮 55 项形态矩阵 | ✅ |
| S4 策略指纹失效 | `TokenServiceTest.policyChangeInvalidatesPreviouslyIssuedTokens` | 第 3/5 轮 | ✅ |
| S5 关闭鉴权开关语义 | `AuthDisabledModeTest`(3) | 第 3/5 轮 | ✅ |
| S6 逐邮箱隔离 + 分页精确重建 | `PumaApiIntegrationTest`（6 邮箱 × 7 条 × 5 轮随机页）+ 分页 132 探针 | 第 3/5 轮 132/0 | ✅ |
| S7 他人记录 404 且不泄漏 | `….aForeignRecordCannotBeReadOrDeletedAndItsContentNeverLeaks`（标记串不出现） | 第 3/5 轮 | ✅ |
| S8 错误信封有界且不含令牌材料 | `AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial`（10 类错误） | 第 3 轮 35 项；第 5 轮 | ✅ |
| S9 >64 KiB JSON 一律拒 | `….oversizedJsonBodiesAndUnsupportedMethodsHaveConsistentErrors` | 第 3/5 轮 | ✅ |
| S10 上游异常不得变"成功" | `….preservesUpstreamValidationStatus`、`….upstreamTimeoutReturns504WithoutHistory` | 第 3/5 轮 | ✅ |
| S11 SDK 绝不重复提交同一问题 | `PumaClientTest` + `PumaClientAdversarialTest`（POST 429/503 只发 1 次；GET 重试作反向对照） | 第 3 轮 SDK 56 项 0 FAIL；第 5 轮 | ✅ |
| S12 并发共享 client 只取一次令牌 | `TokenManagerConcurrencyTest`（16 线程、恰好 1 次） | 第 3/5 轮 | ✅ |
| S13 敌意服务端不得让 SDK 越界 | `PumaClientAdversarialTest`(7) | 第 3/5 轮 | ✅ |
| S14 records 切片不变量 | `pipeline/tests/test_records_paging.py`(5) | 第 3 轮 battery 120 探针 0 FAIL；第 5 轮 | ✅ |
| 追加（第②条保留意见） | `TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify`（逐字符 atext 扫描 + 4 档逐档样本 > 0） | 第 5 轮：逐档 250/133/118/250；`MUT-BE-25/26` 由它单独杀死 | ✅ |

## 1b. 追加轮验收场景 S15–S28（令牌吊销 + 邮箱归属验证，SPEC C/D）

| 场景 | 判据落点 | 独立复核 | 状态 |
|---|---|---|---|
| S15 吊销当前令牌后它立即失效，其它令牌不受影响 | `TokenRevocationTest.revokingThePresentedTokenKillsItAndNothingElse`（含"别人的令牌仍 200"反向对照） | R6B 41/41 黑盒矩阵 | ✅ |
| S16 mailbox 范围吊销只影响该邮箱 | `….mailboxScopeRevokesEveryTokenOfThatMailboxOnly` + `….mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable`（并发窗口的**永久**逃逸已修，含手工 RED 演练） | R6B 黑盒：计数=3 与手里的令牌数一致、别的邮箱不受影响；它另写窗口测试证明"晚一次、非永久" | ✅ |
| S17 请求体里的身份字段不被采信 | `identityInTheBodyIsIgnoredSoNobodyCanLogSomebodyElseOut` | R6B 黑盒：body 注入 `email`/`sub` 无效 | ✅ |
| S18 吊销表有界且幂等 | `….revocationIsIdempotentAndTheTableStaysBounded`（300 条过期条目后 ≤10 行）+ `rejectionsAndUnsupportedScopesAreBounded` | R6B：已吊销行不重复计数 | ✅ |
| S19 缺少 `jti` 的令牌一律 401 | `….aTokenWithoutAnIdCannotBeRevokedAndIsThereforeRefused` + `MUT-BE-31` | R6B 自签无 `jti` 令牌 → 401，带 `jti` 对照 200 | ✅ |
| S20 正确验证码换取令牌（正向必须成功） | `theCodeFromTheMailboxUnlocksExactlyThatMailbox`；SDK 侧 `exchangesAOneTimeCodeForAToken` | R6B 黑盒 41/41 | ✅ |
| S21 缺码 / 错码 / 过期 / 超限一律拒绝 | `wrongCodesExhaustTheAttemptBudgetAndEvenTheRightCodeThenFails`、`expiredCodesAreRejectedButAFreshOneStillWorks`、`theCodeFromTheMailboxUnlocksExactlyThatMailbox`（缺码/空码） | R6B：预算=3 后**正确码也 401**；4 次 challenge → 429 | ✅ |
| S22 验证码单次使用、不可跨邮箱 | `theCodeFromTheMailboxUnlocksExactlyThatMailbox`（复用即 401）+ `aCodeForOneMailboxNeverUnlocksAnother`（含"失败尝试不消耗这枚码"对照） | R6B：复用码/跨邮箱码 401 | ✅ |
| S23 不合格邮箱在 challenge 阶段就被拒，且不产生新 oracle | `challengeRejectsBadMailboxesWithTheSameCodesAsToken` | — | ✅ |
| S24 投递失败 → 503 且该码不可用 | `MailboxOwnershipDeliveryFailureTest`（真打没人监听的端口 → 503 且挑战表为空） | R6B：`MUT-BE-36` 同源 | ✅ |
| **S25 码不落明文：库里是盐+哈希，响应与日志不含码** | `thePlaintextCodeIsNeverStoredAndNeverLeaks`（库 + 响应）+ **`SinkMailSenderTest`（日志：默认不许出现码；开关打开时必须出现 = 反向对照）** | R6B 用文件版 H2 复算 `sha256(salt+":"+code)` 3/3 命中、11 枚明文码 0 命中；**它发现默认 sink 把码写进日志、而我把判据改窄了 —— 已修** | ✅ |
| S26 `ownership=off` 时旧单步流程完全等价 | `MailboxOwnershipDisabledTest` | R6B：`mode=off` 时 challenge→400、旧流程照旧成功 | ✅ |
| S27 手写 SMTP 客户端对假服务器说对了话 | `SmtpMailSenderTest`(7)（真 TLS 握手另见下条） | R6B 自己写假服务器打了 8 个场景 | ✅ |
| S28 SMTP 超时 / 连接失败是有界失败 | `SmtpMailSenderTest`（读超时、端口关闭 → 503）+ `MailboxOwnershipDeliveryFailureTest` + **`SmtpMailSenderTlsTest`**（真握手：名字不对的受信证书 → 503 且不发凭据 / 名字对 → 完整投递 / 不受信 → 503） | R6B 发现 STARTTLS **缺主机名校验**（自建 CA 冒充成功）—— 已修，并有去修复行的 RED 演练 | ✅ |

> 契约与公开路由集合（`ApiContractTest`(3)：文档↔真实路由、`security: []` ↔ `AuthFilter.anonymousPaths()` 的 4 条、
> 每条操作都有 `default=DefaultError`；外加 `AuthBoundaryAdversarialTest` 逐条列出 4 条匿名路由）不属 S15–S28，
> 它在 §1 的 S1–S14 契约族里；R6B 在**影子工程根**上造了 6 种漂移验证它不是空转（5 种变红）。

## 2. 约束 M1–M8（SPEC §Must-NOT）

| 约束 | 状态 | 依据 |
|---|---|---|
| M1 不改对外行为 | ✅（追加轮：**既有**路由/状态码/错误码枚举未变，只**新增**两条路由与 4 个 schema；`mode=off` 时归属流程逐项等价） | `ApiContractTest`(3) 全过；`MailboxOwnershipDisabledTest` 钉住 `off` 的旧行为 |
| M2 不削弱既有测试 | ✅（追加轮：3 处**被迫**修改逐条交代在 EVIDENCE §16.4 —— 其中 D3 载荷一度变空断言，已由变异层抓到并修复） | 只增不改；`AuthBoundaryAdversarialTest` 的公开路由断言由"3 条"改为逐条列出 4 条（收紧） |
| M3 不引入新依赖 | ✅ | 0 依赖变化（无 pom/pyproject 改动） |
| M4 不写真实密钥 | ✅ | 新测试只用一次性伪造常量；`secrets` 层扫交付边界；边界外凭据另见 `CREDENTIAL-ACTION-REQUIRED.md` |
| M5 不碰别的工线 | ✅ | 清单可比对；`tools/capture_parse_inputs.py` 等只上报不改 |
| M6 跑完源码与变异前一致 | ✅ | 变异器逐文件还原自证 + gauntlet 首末层 `source-state` 双验 |
| M7 只用最终一次新鲜数字 | ✅ | 全报告数字来自同一次 `gauntlet-summary.json`（318 s） |
| M8 未跑的层不得写 pass | ✅ | Java 覆盖率 = `UNAVAILABLE`；Python 覆盖率/变异/套件健康 = `SUBSTITUTED`（写明替代物与局限） |

## 3. 独立验证者提出的问题（D 系列 / N 系列）

| 编号 | 严重度 | 处置 | 谁验的 |
|---|---|---|---|
| D1 编码路径鉴权绕过 | 严重 | **已修**（`UrlPathHelper` 解码 + 容器式 `normalize`）+ 真容器回归测试 + 变异体 | 第 2 轮发现；第 3–5 轮复验打不穿 |
| D2 Tomcat 层 400 返回 HTML | 中 | **不修，如实记录**（发生在 Spring 之前） | 第 3 轮确认 |
| D3 `exp`/`iat` 字符串强转、空 `sub` 退化 | 低 | **已修** + 测试 + 变异体 | 第 3–5 轮 |
| D4 学生标签是前缀匹配而注释说 Exact | 低/判断 | **改注释 + 钉住真实语义**（不改准入策略） | 第 3–5 轮 |
| D5 `?split=` 空串语义两层不同 | 信息 | 用测试钉住并记录（SPEC R4） | 第 3–5 轮 |
| D6 SDK 对 POST 的 429 会重发 | 信息 | **已修**（`idempotent && (429 ‖ ≥500)`）+ 测试 + 变异体 | 第 3–5 轮 |
| D7 `OPTIONS` 整段放行 | 信息 | 不修（CORS 预检，无凭据无数据），记为刻意行为 | 第 3–5 轮 |
| D8 multipart 字段值不转义 | 信息 | 不修（boundary 每请求新 UUID），记为已知风险 | 第 3–5 轮 |
| N2 扫描器漏 `.env` | 中 | **已修** + 无后缀 `.env` 负控 | 第 3 轮发现；第 4/5 轮确认 |
| N3 `isBlank()` 不认 NBSP/零宽 → 壳身份 | 低 | **已修**（形态卫生）+ 13 个敌意载荷 + 变异体 | 第 3/4/5 轮 |
| N5 增量构建假红假绿 | 流程 | **已修**（三层 + 变异器先删 target） | 第 3 轮机制复现；第 4/5 轮确认 |
| N8 域名标签怪形态（`a@b..c` 等） | 低 | **已修**（标签非空、不吃首尾 `-`、禁用注入字符）+ 文档明写"形状卫生非安全边界" | 第 4 轮发现；第 5 轮 55 项矩阵 |
| N10 往返不变量有空档（0 样本档） | 中 | **已修**（删不可能存在的档 + 逐档断言 > 0） | 第 4 轮发现；第 5 轮打红验证 |
| N11 语料缺撇号类 | 低 | **已修**（逐字符 atext 扫描）+ `MUT-BE-26` | 第 4 轮发现；第 5 轮闭合 |
| 杀灭率是否可信 | 中 | **已关闭**：第 5 轮授权验证者亲自跑变异器，38/38/0 + 跑前跑后哈希不变 + `git status` 空 diff | 第 5 轮 |

## 4. 明确保留的空白（不隐藏、不粉饰）

| 空白 | 为什么还没消掉 | 需要谁 |
|---|---|---|
| **Java 改动行覆盖率** = `UNAVAILABLE` | 离线缓存只读、无 jacoco/PITest；替代证据是变异层 + 撤销实验（更接近"这条线有没有被测到"） | 有网络的构建环境 |
| 零**真实** provider 调用 | 纪律决定：不用别人的 key 发真实请求；冒烟用 fixture（`coverage: 0.0`、`fixture_model_calls: 22`） | 凭据 owner 授权后 |
| 人手绕过工具链跑 `mvn test` 可能被陈旧 class 骗 | 只能在"人都用 gauntlet/变异器"这条路径上防；已在第 3 轮把机制写清 | 约定俗称 |
| 报告 JSON 的 sha256 跨次不可复现 | JSON 含每轮耗时；**跨次冻结凭据改用渲染表** `evidence/mutation-table.md`（当前 `8c1deaf49222fc6b25e2076084011d7839c3beda309298eede361e0cffeaf563`，**61 行**；旧值 `ff767a4b…` 对应 60 行表、`a61cf964…` 对应 58 行、`3b846cae…` 对应 38 行，均已作废） | 已处置 |
| ~~token 吊销 / 邮箱归属验证~~ | **本轮已实现**（新 SPEC 批准 + 实现 + 护甲 + 变异体 + 第 6 轮盲测）；SSO/OIDC 仍在范围外 | 已处置；SSO 需真实 IdP |
| ~~**真实 TLS 握手路径未测**~~ → 已覆盖并因此抓到真实缺陷 | 第 6 轮盲测用自建 CA 证明 STARTTLS **只校链不校名**（可冒充中转收割 AUTH 凭据与验证码）；已修为 endpoint identification + `SmtpMailSenderTlsTest`(3) 真握手（含 RED 演练）。残留：`AUTH LOGIN` 仍只验 base64 负载，未对真实供应商发信（离线） | 已处置（见 EVIDENCE §17.2） |
| **`scope=mailbox` 不中断进行中的请求** | 无状态鉴权的固有性质：吊销保证"下一次请求进不来" | 设计选择，已明写 |
| **新增台账表 `issued_tokens`** | 为让 `scope=mailbox` 精确而引入的持久化表（按 `expiresAt` 清理并有测试） | 已明写为自觉取舍 |
| **文档被篡改时清单会"照单全收"** | 本轮真实发生过：被中断的盲测留下故意改坏的 `docs/openapi/puma-v1.json`，我照样跑了 `--write` → 清单冻结了篡改版；**抓住它的是 `ApiContractTest`（语义层），不是清单层**（EVIDENCE §16.3 第五件事）。处置：漂移实验只许做在副本上；清单重写前先跑一遍语义层 | 已写进流程 |
| **新 SPEC 不在源码清单边界内** | 清单只钉"被验证源码集" + 原始 SPEC；新增设计文档与 `docs/*.md` 同类（见 EVIDENCE §16.7 第 8 条）。要改边界就得改工具 + 重跑，会推翻正在进行的第 6 轮验证 | 已明写；需要时下一轮再做 |
| `docs/plans/2026-09-06-*.md` 仍描述 React/Vite 前端 | 属于历史计划文档，改动会改树、推翻当前签字 | 需要你确认是否清理 |
| ~~两处历史凭据待轮换~~ **已轮换并清残留（2026-09-30）** | 用户执行、我复核：生效行的 `sk-` 已换新值（`sk-83f562…` → `sk-oEscjQW…`），硬编码的 `openapi-…` 已从源码消除，注释里的旧 `sk-ws-…` 也已在用户确认吊销后删除（自证：新旧 `.env` 只差那一行，19→18）；扫描器边界 16 路径 `rc=0`；另精确化了"从未进过提交"：完整值没有，首 8 末 4 片段（`ROUND2.md:253`）有，但该键已轮换 | 已处置 → `evidence/CREDENTIAL-ACTION-REQUIRED.md` |
| **拼错的键名不会被拦下**（第 7 轮，R7 复验确认并补了一条） | 只做到“启动日志里可见”：两行对照能看出“配了没生效”，但服务照常起、照默认值跑。要拦下就得有合法键名清单（会腐烂，且会把 `PUMA_DB_URLL` 这类无关拼写卷进来），本轮选择不引入。**R7 补充**：命名空间**自身**拼错（`PUMA_AUTX_`/`PMUA_AUTH_`）时连那两行里也不会出现 ⇒ 那层依旧静默 —— 见 EVIDENCE §18.3 / §19.4 | 设计取舍，已明写 |
| **脱敏按“名字”判，所以名字不像凭据的键，值会原样进日志**（R7 边界 A，中） | `SMTP_USERNAME`/`SMTP_FROM`/`SMTP_TRUST_STORE`/`ALLOWED_EMAIL_DOMAINS`/`STUDENT_LABEL_PREFIXES`/`SMTP_HOST`（URL 里嵌口令）各实测 2 次原文；`SMTP_PASSWD`（拼错）、`OIDC_CLIENT_TOKEN` 各 1 次。**不改实现**（判据本就是名字，且有用值要看得见），改为把后果写进 §18.3 第 5 条 + 加特征化用例钉住 | 设计取舍，已明写 → EVIDENCE §19.2 |
| **Spring 自己的绑定失败报错会吐值原文**（R7 边界 C，低） | `PUMA_AUTH_TOKEN_TTL_DAYS=sk-live-…` 会在类型不匹配的失败文本里出现 2 次。不是这两行打的，要改得自定义 Spring 绑定报错 | 边界记录，不修 → EVIDENCE §19.2 |
| **`(unset)` 在真启动里出不来**（R7 记账，信息） | 6 次真启动只出现 `(set)`/`(empty)`；用 `SPRING_APPLICATION_JSON` 显式塞 `null` 也仍渲染 `(empty)`。`.env.example` 列三种形态不算错（第三种由单测覆盖），运维实际只见前两种 | 已如实记录 → EVIDENCE §19.5 |
| ~~第 7 轮没有独立验证者~~ **R7 已补上（2026-09-30）** | 判词是**可以收口、没有阻塞项**；它自己逐个 sha256 核了 113 文件 + 13 工具、逐格复现三条真启动、影子工程独立复跑 `MUT-BE-59/60` 均 killed、16 路径 `--scan` rc=0。**它同时打回 5 处过头话、打到 3 条边界**（见上表与 EVIDENCE §19）；其中控制字符与 vacuous 洞已修并复验 | 已处置 → `evidence/independent-verifier/ROUND7.md` |

## 5. 五个数字怎么自己复算（30 秒–5 分钟）

```bash
python3 tools/source_state.py --verify evidence/source-state.json   # 113 文件 + tree_sha256 + 13 检查器哈希
python3 tools/coverage_changed_lines.py --base 79bfab4              # 补充复核：改动行覆盖 3/3（默认基线本次是 vacuous）
tools/gauntlet-api-sdk.sh                                           # 13 层；约 10 分钟；末层自证源码未变
python3 -c "import json;d=json.load(open('evidence/gauntlet-summary.json'));print(len(d['layers']),d['duration_seconds'])"
python3 -c "import json;d=json.load(open('evidence/mutation-report.json'));print(d['total'],d['killed'],d['survived'])"
python3 tools/secret_scan.py --report .                             # 边界外凭据提示（不参与判定）
```
