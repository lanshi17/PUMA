# ROUND 5 — 焦点复核（N10/N11 闭环）＋ 我亲自跑的变异器

第五轮。纪律不变：只读被跟踪文件（**唯一例外是你本轮明确授权的变异器**，它会临时改写源码并在结束时自证还原）；未读 `EVIDENCE-backend-only-api-sdk.md` 与 spec 的 `## Revisions` 段。

## 0. 冻结凭据与"我这轮到底动过什么"

```
本轮开始前（12:28）: 85 个文件  tree_sha256 b4a9b150f7cf3774d193ee40009956163c40daa5f9d4f60a101724aa0c13087e
变异器跑完后      : 85 个文件  tree_sha256 b4a9b150f7cf3774d193ee40009956163c40daa5f9d4f60a101724aa0c13087e
另做独立洁净性检查 git status --porcelain：跑前 56 行 / 跑后 56 行，diff 为空（无一个被跟踪文件留在改动状态）
```
**报告 sha256（你给的）已核对**：`evidence/mutation-report.json` = `eba4e2bd6e98…42575` ✓ 与我开工时读到的完全一致。
> 说明一处操作：我跑变异器会把 `evidence/mutation-report.json` 改写成**我这次运行**的输出（这是工具设计）。为了把交付树留成你冻结的样子，我把你的原件从备份还原了（并保留了我这次运行的副本 `r5_mutation-report-verifier-run.json`）。两个文件的差别见 §3.3。

---

## 1. 结论

1. **维持签字**，并且把签字依据从"你的机器表"升级成"**我自己跑出来的机器结果**"。上一轮那条"变异杀灭率仍是工具自证"的保留意见，**本轮销掉**。
2. **N10 闭合**：4 档配置逐个实测都有真实样本（250 / 133 / 118 / 250，总计 751 > 300）；那条"每档必须 > 0"的断言**不是死代码**——我用两种方式把它打红（真实收窄 + 构造空档），报错就是它自己的 N10 文案。
3. **N11 闭合**：`'` 与 `+` 两种"校验侧比签发侧更窄"的回退，现在**都由往返测试单独杀死**（我手工复现 + 我的变异器运行双重确认）。
4. 剩两条**记录性**保留（都不阻塞签字）：`mutation-report.json` 的字节哈希不可跨次复现（含耗时字段）；人手不清 target 跑 `mvn test` 的时效性残留。

---

## 2. N10：逐档样本数 + 空档断言是否真的会红

### 2.1 逐档被接受样本数（我插打印，跑你冻结的原版源码）
```
R5-ROUNDTRIP config=教育域 + 学生标签            accepted=250
R5-ROUNDTRIP config=白名单 pku.edu.cn            accepted=133
R5-ROUNDTRIP config=白名单 ucl.ac.uk（另一个机构） accepted=118
R5-ROUNDTRIP config=关闭教育域要求                accepted=250
TokensPropertyTest: Tests run: 4, Failures: 0      （总样本 751 > 300）
```
round-4 那个"无点内网域档 = 0 样本"的空洞没有了；四档全非空。

**同时我确认了你的更正**：`EmailPolicy.normalize()` 第 51–52 行 `labels.length < 2` → 400，所以**无点域本来就发不出来**（我用 round-3 的签发侧探针也见过 `a@b.c` 类短域被 400）。也就是说我 round-4 指出的那条"耦合"在签发侧**不可达**；你这轮"删掉不可能存在的档 + 把不变量做成可执行断言"是对的处理。校验侧现在仍接受 `s@localhost`/`s@internal`（round-4 实测 200），属于纯防御性宽容，无害。

### 2.2 "空档断言会红吗"——两种打红方式
| 实验 | 做法 | 结果 |
|---|---|---|
| **EM1（真实收窄）** | 把 `EmailPolicy` 的学生标签匹配改成 `return false;`（= 签发侧收窄） | `BUILD FAILURE`，`everyMailbox…RoundTrips…:250` → 报 **`配置「教育域 + 学生标签」必须真的有被接受的样本 …（N10）`** |
| **EM2（构造空档）** | 只让第 4 档的候选池变成必然被策略拒绝的 `a@b` | `BUILD FAILURE`，`:252` → 报 **`配置「关闭教育域要求」必须真的有被接受的样本 …（N10）`** |

⇒ 这条断言**真的会红**，而且是它自己那条 N10 文案，不存在"加了断言但永远不触发"。

---

## 3. N11：往返测试是否真承重 + 我跑的那次变异器

### 3.1 我手工施加（用你 `mutants_api_sdk.py` 里的原文）
```
MUT-BE-25（校验侧禁用 '+'）：BUILD FAILURE
   TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify:241
   -> killed BY THE ROUND-TRIP TEST
MUT-BE-26（校验侧禁用撇号）：BUILD FAILURE
   TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify:241
   -> killed BY THE ROUND-TRIP TEST
```
两个都是**唯一失败用例**就是那条往返测试（见 §3.4 我运行里的 `failing_tests` 只含它一条）。

### 3.2 我自己跑变异器：`python3 tools/mutants_api_sdk.py`
* 退出码 **0**；原始 stdout（47 行）**逐字收在附录 C**，也留在 `r5_mutants_stdout.log`。
* 开头：`唯一性预检通过：38 个变异体，涉及 11 个文件`；结尾：
```
还原自证：全部目标文件 sha256 与变异前一致 ✅
还原后 backend 套件（mvn -o -B -f backend/pom.xml test）：✅ 全过
还原后 python 套件（pytest pipeline/tests/test_records_paging.py）：✅ 全过
还原后 sdk 套件（mvn -o -B -f sdk/java/pom.xml test）：✅ 全过
手工变异：38/38 杀死，0 存活，0 编译失败
```
* 我这边的**独立**核对（不依赖它的自证）：`source_state --verify` 跑前/跑后都是 `b4a9b150…`；`git status --porcelain` 前后逐行相同（56 行，diff 空）。

### 3.3 我的运行 vs 你交付的机器表/报告
```
我这次运行的 report json：total=38 killed=38 survived=[] invalid=0   （38 条 mutant 全部 killed）
逐字段对比（delivered vs mine）：语义差异 0 —— 字段/id/verdict/failing_tests 全同
唯一差异：seconds（MUT-BE-1：7.6 vs 7.7 …），即 json 里有耗时 → 字节哈希不可跨次复现
   delivered json sha256 = eba4e2bd6e98…42575（你声称的，一致）
   my run   json sha256 = 91773653db3c…97c7（同一份语义，不同字节）
   渲染表 mutation-table.md = 3b846cae…（两边**逐字节相同**）
```
⇒ **"干净应用、没有吞掉的失败、存活集为空"这三条，现在由我自己的运行背书**（38/38/0/0 + 独立树哈希 + git 洁净）；你交付的表格的语义与我的运行完全对得上。
⇒ 唯一要记录的：**表头那个 json sha256 只标识"某一次运行"，不是可复现常量**（耗时字段）。如果它要当冻结凭据用，建议哈希前剥掉 `seconds`（或改为哈希渲染后的 `mutation-table.md`，那个是稳定的）。

### 3.4 全表逐行对账（我运行里的 `failing_tests` vs 表里"最先失败"）
```
表行数 38 / 我运行 mutant 数 38
33 个 Java 行（backend+sdk）：表里的点名用例与我运行里 failing_tests 的前若干项 **逐个完全一致**（0 处不符）
5 个 Python 行：仅**格式**差异 —— 表里写成 `test_xxx`，我运行里是 `pipeline/tests/test_records_paging.py::test_xxx`
```
具体到你点名的三个：
```
MUT-BE-24 -> killed | failing_tests = [TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections]   （与表、与你自述一致）
MUT-BE-25 -> killed | failing_tests = [TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify]  ✓
MUT-BE-26 -> killed | failing_tests = [TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify]  ✓
```
另外一条信息（不构成问题，供你判断）：38 个里有 **25 个只有唯一一个失败用例**，也就是说这些变异体的杀灭依赖单条测试；要杀掉 `MUT-BE-24` 的正是 `enforcesExpiry…`（往返测试抓不到它，这点你已在报告里写清）。

---

## 4. 剩余保留（两条，记录性）

1. **报告哈希不可复现**（见 §3.3）：`mutation-report.json` 含 `seconds` → 每次运行字节都不同（`eba4e2bd…` vs `91773653…`，语义 0 差异）。渲染表稳定。**需要**：把耗时字段排除在哈希之外，或改用 `mutation-table.md` 当冻结凭据。
2. **人手不清 target 跑 `mvn test`**（round-3 E2.1/E2.3 机制，本轮未变，且工具链三层与变异器都自带清理）。**需要**：绿数字一律注明"干净构建 + 源码哈希"——你这轮已经这么做。

**已销掉的保留**：变异杀灭率（§3.2/§3.3，我自己的运行背书）；round-4 的 N10/N11（§2/§3.1）。

---

## 5. 最终判词

> **在这个冻结修订（`tree_sha256 = b4a9b150f7cf3774d193ee40009956163c40daa5f9d4f60a101724aa0c13087e`）上：维持签字。**

这一轮新增的三条硬证据：
1. N10 闭合：四档样本 250/133/118/250（总 751），且"每档 > 0"断言被我用两种方式打红（真实收窄 → `:250`；构造空档 → `:252`）。
2. N11 闭合：`+` 与撇号两种收窄都由往返测试**单独**杀死（手工复现 + 变异器运行一致）。
3. **我自己跑完 38 个变异体：38 杀死 / 0 存活 / 0 编译失败**，并且跑前跑后 `tree_sha256` 与 `git status` 双重证明树被干净还原。

保留：§4 那两条记录性事项，都不影响这条边界是否可信。

---

## 附录 A：本轮证据文件

| 文件 | 内容 |
|---|---|
| `r5_mutants_stdout.log` | 我这次变异器运行的**原始 stdout**（47 行，附录 C 逐字收录） |
| `r5_mutation-report-verifier-run.json` | 我这次运行的 report（sha256 `91773653…`） |
| `r5_backup/mutation-report.json` | 交付原件的备份（`eba4e2bd…`，已还原到 `evidence/`） |
| `r5_git_before.txt` / `r5_git_after.txt` / `r5_git_final.txt` | 跑前/跑后/还原后的 `git status --porcelain`（三者一致） |
| `r5_spotcheck.log` / `r5_spotcheck_stdout.log` | 逐档样本计数、MUT-BE-25/26 手工复现、EM1/EM2 打红 |
| `run_spotcheck5.py` | 上述手工实验脚本 |
| `r5_frozen/` | 本轮冻结快照（TokenService / EmailPolicy / TokenServicePropertyTest） |
| `revert/` | 实验副本（已清 target） |

## 附录 B：时间线（可核对）
```
12:2x  读冻结凭据 b4a9b150…、报告 sha256 eba4e2bd…
12:2x  逐档样本计数 / MUT-BE-25/26 手工复现 / EM1+EM2 打红（全部在副本 revert/ 内）
12:28  git status 基线（56 行）+ source_state --verify = b4a9b150…
12:28  启动 `python3 tools/mutants_api_sdk.py`（全程无并发接触树）
~12:4x 退出码 0；source_state --verify 仍 = b4a9b150…；git status 与基线逐行相同
~12:5x  结构化比对两份 report（语义差异 0），还原交付原件，写本报告
```

## 附录 C：变异器原始 stdout（逐字，未删改）
```text
唯一性预检通过：38 个变异体，涉及 11 个文件
MUT-PY-1     ✅ 杀死  [S14] 切片忽略 offset：第 2 页起永远返回第 1 页  例: pipeline/tests/test_records_paging.py::test_records_slice_matches_the_full_filtered_list_exhaustively, pipeline/tests/test_records_paging.py::test_records_paged_walk_reconstructs_every_record_exactly_once, pipeline/tests/test_records_paging.py::test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound, pipeline/tests/test_records_paging.py::test_records_split_filter_keeps_total_and_slice_consistent  (2.5s)
MUT-PY-2     ✅ 杀死  [S14] offset 上界被放宽：文档写的 100000 不再被强制  例: pipeline/tests/test_records_paging.py::test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound  (0.6s)
MUT-PY-3     ✅ 杀死  [S14] total 随分页变化：翻页时总数会缩水，客户端无法判断是否读完  例: pipeline/tests/test_records_paging.py::test_records_slice_matches_the_full_filtered_list_exhaustively, pipeline/tests/test_records_paging.py::test_records_paged_walk_reconstructs_every_record_exactly_once, pipeline/tests/test_records_paging.py::test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound  (0.4s)
MUT-PY-5     ✅ 杀死  [S14] 未知分区校验被删除：bogus split 会静默返回空列表而不是 422  例: pipeline/tests/test_records_paging.py::test_records_accept_the_documented_splits_and_422_on_anything_else  (0.6s)
MUT-PY-4     ✅ 杀死  [S14] 负 offset 被接受：会退化成 Python 的负索引切片  例: pipeline/tests/test_records_paging.py::test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound  (0.6s)
MUT-BE-1     ✅ 杀死  [S1] 过滤器整体失效：所有业务路由变成匿名可访问  例: AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial, AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers, AuthDisabledModeTest.aPresentTokenIsStillVerifiedWhenAuthenticationIsOptional, AuthDisabledModeTest.historyStaysScopedToTheMailboxThatOwnsIt  (7.7s)
MUT-BE-2     ✅ 杀死  [S1] required=true 时无令牌也放行（配置开关被忽略）  例: AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial, AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers, PumaApiIntegrationTest.everyBusinessRouteRequiresAValidBearerToken, EncodedPathAuthBypassTest.everyPrivateRouteRejectsAnonymousCallersEvenWhenThePathIsPercentEncoded  (7.6s)
MUT-BE-3     ✅ 杀死  [S2] 签名校验被删除：任何篡改令牌都能通过  例: AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial, AuthDisabledModeTest.aPresentTokenIsStillVerifiedWhenAuthenticationIsOptional, PumaApiIntegrationTest.everyBusinessRouteRequiresAValidBearerToken, TokenServicePropertyTest.neverAcceptsATamperedTokenAndNeverThrowsAnythingElse  (7.7s)
MUT-BE-4     ✅ 杀死  [S2] 过期校验被删除：过期令牌永久有效  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections, TokenServiceTest.rejectsTamperedExpiredAndForeignTokens  (7.7s)
MUT-BE-5     ✅ 杀死  [S4] 策略指纹被忽略：收紧策略后旧令牌仍然有效  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections, TokenServiceTest.policyChangeInvalidatesPreviouslyIssuedTokens  (7.7s)
MUT-BE-6     ✅ 杀死  [S2] 时钟偏移检查被放宽 10 倍：未来签发的令牌被接受  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.7s)
MUT-BE-7     ✅ 杀死  [S3] 学生标签要求被删除：任何教育域邮箱都能进（含教师/个人邮箱）  例: PumaApiIntegrationTest.tokenEndpointOnlyIssuesToStudentEducationMailboxes, EmailPolicyPropertyTest.acceptsOnlyLowercaseAsciiStudentMailboxesUnderEducationDomains, EmailPolicyPropertyTest.pinsBothDirectionsOfTheEligibilityRule, EmailPolicyTest.acceptsOnlyStudentLabelsUnderEducationDomains  (7.7s)
MUT-BE-8     ✅ 杀死  [S3] 教育域要求被删除：商业域名也算合格  例: EmailPolicyPropertyTest.acceptsOnlyLowercaseAsciiStudentMailboxesUnderEducationDomains, EmailPolicyPropertyTest.pinsBothDirectionsOfTheEligibilityRule, EmailPolicyTest.acceptsOnlyStudentLabelsUnderEducationDomains  (7.9s)
MUT-BE-9     ✅ 杀死  [S3] 总长度上界被删除：超长地址进入令牌与日志  例: EmailPolicyPropertyTest.rejectsAddressesThatExceedThePublishedLengthLimits  (7.6s)
MUT-BE-10    ✅ 杀死  [S9] JSON 体上限放大 1000 倍：匿名调用者可以让服务缓存 60MB  例: PumaApiIntegrationTest.oversizedJsonBodiesAndUnsupportedMethodsHaveConsistentErrors  (7.6s)
MUT-BE-11    ✅ 杀死  [S6] offset 上界与文档/SDK 的 MAX_OFFSET 不一致  例: PumaApiIntegrationTest.historyPagingBoundsMatchTheDocumentedLimits  (7.7s)
MUT-BE-12    ✅ 杀死  [S7] 按 id 直查而不带 owner：可以读到别人的记录  例: AuthDisabledModeTest.historyStaysScopedToTheMailboxThatOwnsIt, PumaApiIntegrationTest.aForeignRecordCannotBeReadOrDeletedAndItsContentNeverLeaks, PumaApiIntegrationTest.historyIsPrivateToItsOwnerAndDeletable  (7.8s)
MUT-BE-15    ✅ 杀死  [S2] exp 退化为 Jackson 的字符串强转：'9999999999' 这类非标准声明被接受  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.9s)
MUT-BE-16    ✅ 杀死  [S2] iat 退化为字符串强转：非标准 NumericDate 被接受  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.9s)
MUT-BE-17    ✅ 杀死  [S2] sub 不再做可打印 ASCII / 禁用字符检查：NBSP、零宽字符、注入型载荷又能当身份（N3/N8）  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.9s)
MUT-BE-23    ✅ 杀死  [S2] 域名标签卫生被删除：a@b..c、a@-b.c 这类形态被当成身份（N8）  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.8s)
MUT-BE-24    ✅ 杀死  [S2] **收紧**变异（反向）：校验侧多要求「域名含点」→ 那条 `s@localhost` 反向对照必须变红（校验侧比签发侧更窄就是缺陷）  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.9s)
MUT-BE-25    ✅ 杀死  [S2] **收紧**变异（反向）：校验侧禁用 `+` —— 签发侧明确接受 `zhang+phd@…`，校验侧更窄就是「登录成功、之后全 401」  例: TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify  (8.0s)
MUT-BE-26    ✅ 杀死  [S2] **收紧**变异（反向）：校验侧禁用撇号 —— 签发侧接受 `o'brien@…`（N11 点名的语料空洞）  例: TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify  (7.7s)
MUT-BE-18    ✅ 杀死  [S1] D1 回归：用未解码的 URI 判断前缀，%61pi 前缀整段跳过鉴权  例: EncodedPathAuthBypassTest.everyPrivateRouteRejectsAnonymousCallersEvenWhenThePathIsPercentEncoded, EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler  (7.8s)
MUT-BE-22    ✅ 杀死  [S2] 退回 isBlank()：NBSP/零宽字符/非邮箱形态的 sub 又能拿到一个 authenticated 壳身份（N3）  例: TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections  (7.7s)
MUT-BE-19    ✅ 杀死  [S1] 不再剥离 `;` 路径参数：/api;x/v1/questions 看起来不像 /api/ 前缀而跳过鉴权，容器却把它映射到私有路由  例: EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler  (7.6s)
MUT-BE-20    ✅ 杀死  [S1] 不再解析 `..`：/foo/../api/v1/questions 被当成非 API 路径放行  例: EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler  (7.7s)
MUT-BE-21    ✅ 杀死  [S1] 不再折叠重复斜杠：//api//v1//questions 跳过鉴权，容器却把它映射到私有路由  例: AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial, AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers, AuthDisabledModeTest.aPresentTokenIsStillVerifiedWhenAuthenticationIsOptional, AuthDisabledModeTest.historyStaysScopedToTheMailboxThatOwnsIt  (7.6s)
MUT-BE-14    ✅ 杀死  [S14] 公开 API 不再校验 split：未知分区被转发到上游（400 变 200/502）  例: PumaApiIntegrationTest.datasetProxiesCountsAndRecordsAndValidatesFilters  (7.8s)
MUT-BE-13    ✅ 杀死  [S6] total 变成全局计数：泄漏他人记录数量  例: AuthDisabledModeTest.historyStaysScopedToTheMailboxThatOwnsIt, PumaApiIntegrationTest.historyIsPrivateToItsOwnerAndDeletable, PumaApiIntegrationTest.historyPagingReconstructsExactlyTheOwnersRecordsAcrossMailboxes  (7.5s)
MUT-SDK-1    ✅ 杀死  [S11] POST 在 5xx 后被重试：同一个问题可能被提交两次  例: PumaClientAdversarialTest.aThrottledQuestionIsNeverSubmittedTwice  (4.4s)
MUT-SDK-2    ✅ 杀死  [S12] 双重检查锁的内层复查被删除：并发时每个线程各拉一次令牌  例: TokenManagerConcurrencyTest.sixteenThreadsOnASharedClientFetchExactlyOneToken  (4.0s)
MUT-SDK-3    ✅ 杀死  [S13] multipart 头不再转义：文件名可注入额外 header/part  例: PumaClientAdversarialTest.aHostileFileNameCannotInjectAMultipartHeaderOrPart  (3.2s)
MUT-SDK-4    ✅ 杀死  [S13] 401 每次都重取令牌：持续 401 时把令牌端点打满  例: PumaClientAdversarialTest.aPersistentlyRejectedTokenStopsAfterABoundedNumberOfAttempts  (3.3s)
MUT-SDK-5    ✅ 杀死  [S13] 解码失败不再包装：泄漏 Jackson 异常类型（R2 修复的回归位）  例: PumaClientAdversarialTest.validJsonWithTheWrongShapeBecomesATransportFailureNotARawJacksonError  (3.3s)
MUT-SDK-7    ✅ 杀死  [S11] D6 回归：POST 在 429 上被自动重发，同一道题可能提交两次  例: PumaClientAdversarialTest.aThrottledQuestionIsNeverSubmittedTwice  (4.0s)
MUT-SDK-6    ✅ 杀死  [S13] 上游原文的截断阈值被放宽：不可信文本大段进入异常消息  例: PumaClientAdversarialTest.untrustedUpstreamTextIsBoundedInExceptionMessages  (3.3s)

还原自证：全部目标文件 sha256 与变异前一致 ✅
还原后 backend 套件（mvn -o -B -f backend/pom.xml test）：✅ 全过
还原后 python 套件（pytest pipeline/tests/test_records_paging.py）：✅ 全过
还原后 sdk 套件（mvn -o -B -f sdk/java/pom.xml test）：✅ 全过

手工变异：38/38 杀死，0 存活，0 编译失败
报告：evidence/mutation-report.json
```
