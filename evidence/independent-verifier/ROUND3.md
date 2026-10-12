# ROUND 3 — 冻结修订的最终对抗核验

独立验证者第三轮。默认假设不变：**先当它是错的**，找反例；打不穿就直说打不穿，并给出每个变体的原始状态码。
纪律：只读被跟踪文件（未改一个字节）；未跑 `tools/gauntlet-api-sdk.sh`、`tools/mutants_api_sdk.py`、`tools/source_state.py --write`
（`--verify` 是只读的，跑了）；未读 `evidence/EVIDENCE-backend-only-api-sdk.md` 与 `spec/SPEC-backend-only-api-sdk.md` 的 `## Revisions` 段。

---

## 0. 冻结凭据：核验前 / 核验后各一次

```
$ python3 tools/source_state.py --verify evidence/source-state.json      # 核验前
源码状态与清单一致：85 个文件  tree_sha256 5778238a577fa6ffa5a7f5f5bb6cb55b01a55307f90e86ef66f23d1307fa4f1f
$ python3 tools/source_state.py --verify evidence/source-state.json      # 核验后（隔了约 40 分钟、跑完上百个请求与 20+ 次 maven）
源码状态与清单一致：85 个文件  tree_sha256 5778238a577fa6ffa5a7f5f5bb6cb55b01a55307f90e86ef66f23d1307fa4f1f
```

**两次完全一致，这一轮树没动过。** 本报告所有结论都钉在这个 `tree_sha256` 上。关键文件哈希（`r3_final_hashes.txt`）：

| 文件 | sha256 |
|---|---|
| `auth/AuthFilter.java` | `85883c20…`（与 round-2 逐字节相同） |
| `auth/TokenService.java` | `c7d4e9f8…`（本轮新增 `isPlausibleCallerIdentity`） |
| `tools/secret_scan.py` | `102e9972…`（本轮改了 `is_text_candidate`） |

被核验的运行时：我自己从这份源码 `rm -rf backend/target` 后重建的 `evidence/independent-verifier/r3server.jar`（`2e9eac0c…`，Java 25 / Spring Boot 4.1.1 / Tomcat 11.0.24 / H2 mem）。

> 关于上一轮那次「D1 回来了」：作者的说明（那是 `MUT-BE-18` 变异器在注入期间临时改写 `AuthFilter.java`，不是有人在改代码）与我观测到的现象一致——我确实看到 11:36 文件变了、随后又变回来。我接受这个解释。顺带说：**那次事件反而给了 MUT-BE-18 一个运行时证据**，而我这一轮用 R1 撤销独立证明了它的语义等价物会被测试杀掉（见 §4）。

---

## 1. 结论表

| 解除条件 | 结论 | 一句话 |
|---|---|---|
| ① 真容器+编码前缀+写路由进必过层 / 清 target | **达标（1 处残留）** | 干净构建 51/0；gauntlet 三层与 mutants 每个套件前都 `rm -rf target`（读代码确认）；但**增量构建仍能撒谎**：我实测到假绿与假红各一次 |
| ② `secret_scan` 的 `.env` 盲区 | **已修好** | `--report .` 现在报出 `.env` 的两串 `sk-`；负控含无后缀 `.env`；交付边界 `--scan` 通过；`.class`/`.jar`/`.db`/`.mv.db` 确认被排除 |
| ③ `sub` 走形态校验 | **已修好，取舍站得住** | NBSP/零宽/行分隔/非 ASCII/超长全部 401，合法令牌仍 200；20 个身份**零**签发-消费不一致；"不复用 EmailPolicy"的残留风险 = 持密钥者可伪造任意**形态合法**身份（与改前同阶） |
| ④ 护甲不是摆设 | **确实不是** | R1–R8 八种撤销全部变红；逐载荷枚举：R5 下 19 个载荷里 14 个被放行 ⇒ 新护甲真的在承重 |
| A/B/C/D/F 复跑 | 全部维持 | 324 变体 0 打穿；令牌/分页/SDK/回归全绿（见 §5） |

---

## 2. 解除条件①：必过层与构建卫生

**先说结论**：干净构建下 `mvn -o -B -f backend/pom.xml test` = **51 tests, 0 failures, BUILD SUCCESS**（`r3_backend_clean.log`，执行前 `rm -rf backend/target`）。

**代码层面确认（只读 grep）**：
```
tools/gauntlet-api-sdk.sh:123:    rm -rf backend/target          # layer_backend
tools/gauntlet-api-sdk.sh:128:    rm -rf sdk/java/target         # layer_sdk
tools/gauntlet-api-sdk.sh:149:    rm -rf backend/target sdk/java/target   # layer_smoke
tools/gauntlet-api-sdk.sh:171-176: layer backend layer_backend / layer sdk layer_sdk / layer smoke layer_smoke
tools/mutants_api_sdk.py: run_suite() -> for d in spec["clean"]: shutil.rmtree(...)   # backend/sdk 各自清 target
```
`EncodedPathAuthBypassTest` 现在 3 个测试方法（1 条逐路由扫描 + 15 变体语料库 + 编码公开路由反向对照），确在 `layer_backend` 的整套 51 个测试里。

**你问的第二半：不清 target 的增量构建还能不能复现假红？——能，而且我复现了假红与假绿两个方向。**
（`evidence/independent-verifier/r3_revert_raw.log`；实验在副本里做，不动工作区）

```
### E2.0 干净构建当前修订 -> 护甲
    Tests run: 3, Failures: 0 ... EncodedPathAuthBypassTest      BUILD SUCCESS

### E2.1 把源码改回 R1 全量绕过，但给文件一个**旧 mtime**（2000-01-01）
    （没有任何 "Compiling ..." 行）
    Tests run: 3, Failures: 0 ... EncodedPathAuthBypassTest      BUILD SUCCESS   ← 假绿：源码是洞，测试却绿

### E2.2 同一份坏源码，mtime 改成现在
    Compiling 20 source files ...
    Tests run: 3, Failures: 2 ...                                BUILD FAILURE   ← 真结果

### E2.3 源码改回修好的版本，但给它旧 mtime（target 里还留着坏 class）
    （没有任何 "Compiling ..." 行）
    Tests run: 3, Failures: 2 ...                                BUILD FAILURE   ← 假红：源码是好的，测试却红（上一轮的症状）

### E2.4 同一份好源码，mtime 改成现在
    Compiling 20 source files ...
    Tests run: 3, Failures: 0 ...                                BUILD SUCCESS
```

**机制与残余风险**：`maven-compiler-plugin` 的增量判定是 `源文件 mtime > 输出 mtime`，不看内容。所以只要有人**以保留旧时间戳的方式改写源码**（`cp -p`、变异器注入后 restore、`git checkout` 保留时间戳的路径），`target/classes` 就会旧过源码，测试结论正反都可能错。
你现在的三层 + mutants 都先 `rm -rf target`，把**正常路径**堵住了（我实测干净构建必绿）；剩下的是**手跑**：在刚被变异/还原过的树上直接 `mvn test`。建议（非阻塞）：geuntlet 里再加一条"跑完把 `tree_sha256` 与被测源码哈希写进报告"，或强制 `-Dmaven.compiler.useIncrementalCompilation=false`。
> 诚实备注：我试过用 `-Dmaven.compiler.useIncrementalCompilation=false` 单独解决，但那一次 maven 本来就把源文件判成 stale 并重编译了，**没能构成对照**，所以我不宣称该开关有效；可靠的做法仍是删 target。

---

## 3. 解除条件②：`secret_scan.py`

```
$ python3 tools/secret_scan.py --self-test
负控通过：3 个凭据样本全部命中、占位符常量不误报、无后缀的 .env 既被选中也被报出（命中形态：['openapi-jvMl…（形态匹配）']）

$ python3 tools/secret_scan.py --report .
边界外凭据提示（不参与判定）：3 处命中
  .env: sk-ws-H.PMXL…（形态匹配）                     ← round-2 N2 的两个盲区命中，现在报出来了
  .env: sk-83f562c05…（形态匹配）
  evidence/EVIDENCE-backend-only-api-sdk.md: （1 行带 allow 标记，已跳过）
  tools/capture_parse_inputs.py: openapi-jvMl…（形态匹配）
  tools/secret_scan.py: （6 行带 allow 标记，已跳过）

$ python3 tools/secret_scan.py --scan backend/src sdk/java/src pipeline/puma scripts docs backend/pom.xml sdk/java/pom.xml Makefile
密钥扫描通过：8 个路径内无形态明确的凭据，也无高熵赋值常量          # exit 0，交付边界干净
```

**二进制排除逐个实测**（调用工具自己的 `is_text_candidate`）：
```
  backend/target/classes/org/puma/auth/AuthFilter.class   exists=True candidate=False   ← .class 不扫
  storage/puma.mv.db                                      exists=True candidate=False   ← .db / .mv.db 不扫
  backend/target/puma-backend-0.1.0.jar                   exists=True candidate=False   ← .jar 不扫
  .env                                                    exists=True candidate=True    ← 该扫的扫
  Makefile / tools/gauntlet.sh                            exists=True candidate=True
$ python3 tools/secret_scan.py --report backend/target        -> 0 处命中
$ python3 tools/secret_scan.py --report storage               -> 0 处命中
```

**有没有新的漏扫/误扫？**
* 误扫：没有实测到的假阳性。但新规则是**纯名字/后缀判断、不嗅内容**：无后缀的二进制（`.ruff_cache/**` 的 blob、`data/.../.DS_Store`）会**被选中当文本读**。我实测这两处 `--report` 都是 0 命中，所以当前无害，只是白干与潜在噪声（N7，低）。
* 漏扫：`.env*`、无后缀文件、已知文本名都会被选中；`.class/.jar/.db/.mv.db/.png/...` 被排除。我没能构造出新的漏扫例子。
* 一个**正向**发现：我用 `--scan .` 时它撞上我自己并发构建留下的 surefire 临时文件，读失败即返回 `None` 并打印 `❌ 无法读取 …`，**fail-closed 而不是静默跳过**——这个语义是对的（那次失败是我自己造成的，不是工具缺陷）。

---

## 4. 解除条件③：`sub` 形态校验（N3）

### 4.1 形态用例：38 项，只有 1 项"意外"，而那是我自己的期望写错了

```
=== REJECT（必须 401）===
  ok [401] NBSP only (round-2 N3)      ok [401] zero-width space only     ok [401] line separator only
  ok [401] NBSP suffix                 ok [401] zero-width inside local   ok [401] no @ / missing local / missing domain
  ok [401] two @                       ok [401] domain without dot        ok [401] domain leading dot / trailing dot
  ok [401] space inside                ok [401] non-ascii local / domain  ok [401] newline / NUL / DEL in subject
  ok [401] length 321
=== ACCEPT（必须 200，防"一律 401"）===
  ok [200] zhang@stu.pku.edu.cn        ok [200] a@students.pku.edu.cn     ok [200] o'brien@stu.pku.edu.cn
  ok [200] zhang+phd@stu.pku.edu.cn    ok [200] x@stu.example.edu         ok [200] a@mail.stu.pku.edu.cn
  ok [200] A.B@STU.PKU.EDU.CN          ok [200] a@b.c                     ok [200] user_1@sub.example.edu
  ok [200] length exactly 320          ok [200] 服务自己签发的令牌（POST /auth/token 后立刻用）
                + 正常的 POST /auth/token -> 200 -> GET /auth/me -> 200
SUMMARY: 38 sub-shape checks, 1 unexpected
  unexpected: quoted local part with space -> 401 (expected 200)
```
那唯一的"unexpected"是 `"a b"@x.c`：我在脚本里把它归到 INFO 并预期 200，但形态规则拒绝任何含空格的 `sub`——**这是规则按文档行事，不是缺陷**（RFC 5321 允许引号局部部含空格，但 `EmailPolicy` 从不签发这种地址，实测见下）。

### 4.2 签发/消费一致性：20 个身份，**0 处不一致**（`probe_issue_consume.py`）

这才是"不复用 EmailPolicy"的真正风险面：签发侧放行、消费侧拒绝。
```
zhang@stu.pku.edu.cn / 带首尾空格 / zhang+phd@… / o'brien@… / A.B@STU.PKU.EDU.CN
a@students.pku.edu.cn / a@stupa.pku.edu.cn / a@stu.edu.com / a@mail.stu.pku.edu.cn / x@stu.example.edu
……以上签发 200，用同一令牌 GET /api/v1/auth/me 全部 200
a@xn--bcher-kva.edu / user_1@sub.example.edu      -> 403 ineligible_email（根本没签发）
a@b.c / ü@stu.pku.edu.cn / "a b"@… / 尾点 / 前导点 / 双点 / 400 长度   -> 400 invalid_request
SUMMARY: 20 candidates, 0 issuer/verifier mismatch
```
注意 `ü@stu.pku.edu.cn` 在**签发侧就被 400 拒掉**（"A valid email address is required"），所以"签发方将来放宽到 IDN，消费方悄悄 401"这条我不想凭空假设，只作为**未来风险**列出。

### 4.3 关于"故意不复用 EmailPolicy"的取舍：**站得住，但边界要说清**

我的判断：
1. **它确实不是安全边界，而是"身份形状卫生"检查。** 拿不到签名密钥的人构造不出通过签名校验的令牌，所以这条规则挡的不是攻击者，而是"签发侧将来出错"和"空/零宽/垃圾 sub 退化成匿名身份"这类**内部一致性**问题。按这个定位，复用完整 `EmailPolicy` 确实会把签发策略硬编码进校验侧，让策略收紧变成"校验侧也改"，两边各有各的真相。
2. **但"不复用"并没有消除耦合，只是把耦合降级成"弱化副本"**：`isPlausibleCallerIdentity` 就是 EmailPolicy 的一个更弱的子集（可打印 ASCII + 恰一个 @ + 非空 + 域名有点）。它和签发侧的**语法规则**仍然必须保持同步，否则会出现"登录成功、之后每个请求 401"的用户级故障。我做的 20 例一致性测试是对这一点的最小证据；如果你要更强的保证，需要把签发侧接受的语法**枚举**一遍（离线没有 hypothesis，得手写表驱动）。
3. **`pol` 指纹不管这条规则**：它只哈希 `required/educationDomain/studentPrefixes/allowedDomains`（我读了 `AuthProperties.policyFingerprint()`）。这没问题是**因为**这条规则不是身份策略、只是形状卫生——但如果将来有人把它当作身份策略用（例如从中推断"这是学生"），那就会错：`a@evil.com` 形态合法、`/auth/me` 也会 200。
4. **残留风险量级**：(a) 密钥泄漏 ⇒ 可伪造任意形态合法的身份 —— **与改前完全同阶**，这条规则不改变它；(b) 规则放行的怪形态（实测）：`a@b..c`、`a@-b.c`、`<script>alert(1)</script>@example.com` 都能通过并把该串原样回显到 `/auth/me` 的 `email` 字段（JSON 转义，需签名密钥才能构造）。建议（非阻塞）：域名段加"标签非空、不以 `-` 开头/结尾"，local part 至少排除 `<>&"'` 之类；**但前提不变——没有密钥就构造不出来**。

---

## 5. 解除条件④：护甲不是摆设（也不只是"新护甲"）

副本位置 `evidence/independent-verifier/revert/`（工作区未动）。撤销对象是冻结修订；原始输出在 `r3_revert_raw.log` 与 `r3_revert_stdout.log`。

| 撤销 | 期望 | 实测（surefire） |
|---|---|---|
| baseline（原样） | 绿 | `EncodedPathAuthBypassTest 3/0`、`TokenServicePropertyTest 3/0` |
| **R1** `path()` = 裸 `getRequestURI()`（round-1 根因，**= MUT-BE-18 的语义等价物**） | 红 | Encoded **2 failures**（`everyPrivateRoute…:78 绕过了鉴权`、`normalisation…:115 状态码不符`） |
| **R2** `path()` = `normalize(getRequestURI())`（上轮中间修订形态） | 红 | Encoded **2 failures** |
| **R3** `path()` = 解码但不 `normalize()` | 红 | Encoded **1 failure** |
| **R4** TokenService 去掉 `exp/iat` 的 `isNumber()` | 红 | TokenService **1 failure**（`载荷 …"iat":"1"… 必须被拒绝`） |
| **R5** `isPlausibleCallerIdentity` 整体改 `return true` | 红 | TokenService **1 failure**（首个被放行者 `sub:""`；见下逐载荷） |
| **R6** 只删"可打印 ASCII"循环 | 红 | TokenService **1 failure**（`sub=s@stu.pku.edu.cn␣`） |
| **R7** 只删"域名含点"规则 | 红 | TokenService **1 failure**（`sub=s@localhost`） |
| **R8** 只删长度守卫 + `@` 结构检查 | 红 | TokenService **1 failure**（`sub=@stu.pku.edu.cn`） |

**逐载荷枚举**（把副本里那两圈断言换成打印，再分别跑，`r3_revert_stdout.log`）：

```
baseline: 19/19 载荷全部 rejected
R4 (去掉 isNumber): ACCEPTED = 2 个（"iat":"1"、"exp":"9999999999" 各一个）；其余 17 个仍 rejected
R5 (去掉形态校验): ACCEPTED = 14 个
   载荷: sub:"" / sub:"   "（2 个）
   sub: NBSP / 零宽 / "s@stu.pku.edu.cn␣" / "@stu.pku.edu.cn" / "s@" / "s@@…" / "s@localhost" / "s@.pku.edu.cn" / "s@stu.pku.edu.cn."（共 9 个）
```

**对你第 4 点的结论（直说）**：
* 你说的"上一轮那 9 个载荷被写进 `sign(claims)` 循环、根本没到 subject 校验"——**对"subject 校验"这部分是对的，但对"护甲是摆设"这个判断不成立**：那圈载荷走的是 `sign(claims)`（claims 是 JSON 字符串，这是正确用法，不是把已签令牌当 claims 再签），它们**确实到达了 `verify()`**，并且被 `isNumber()` 挡下（R4 会让测试变红）。所以它们是承重的，只是承的是"类型敌意"那一层，不是 subject 形状那一层。
* 新加的那圈 `craft(...)` 是**真正承重**的：R5/R6/R7/R8 四种撤销都会让它变红，R5 下 9 个 subject 载荷全被放行。
* 唯一仍**无区分力**的是 `sub:123`：去掉 `isNumber`/形态校验它都被拒（被旧的 `isTextual()` 挡住）。它属于"防御性冗余"，不是缺陷，但报"9 个新载荷全部有区分力"会略微夸大。
* 另外：`sub:""` 与 `sub:"   "` 现在被**两处**独立挡下（形态规则 + 旧的 `isBlank()`），是纵深防御而非冗余缺陷。
* 诚实备注：`run_revert_checks3.py` 里 R5 的第一次写法是在方法首行插 `return true;`，javac 报 `无法访问的语句`（编译失败，不是测试失败）。我改成"整方法体替换"后才是有效实验，上表用的是修正版。

---

## 6. A/B/C/D/F 在冻结修订上的复跑

* **A（我自己的绕过探针，`r3_bypass.log`）**：5/5 明文私路由 401；6/6 编码前缀私路由 401；`/%61pi/v1/health` → **200**（反向对照，证明不是"凡 `%` 就 401"）；`/./api/…`、`/api/./…`、`/%61%70%69/…`、`/%61pi//v1/…`、`/%61pi/v1/auth/me/` 全 401；`%2f`/`%00` 仍是 Tomcat 的 HTML 400；坏 token 401；编码写路由 **401 且 `marker in history: False`**；有效令牌明文路径 200。
* **B（324 变体语料库，`r3_paths.log`/`r3_paths.json`）**：
  ```
  无令牌：private {401: 151, 404: 49, 400: 54}   public {200: 22, 404: 35, 400: 11, 401: 2}
  私有 handler 命中 0；私有 2xx 0；5xx 0；变体总数 324
  ```
  与 round-2 数字逐格相同。**打不穿**。公开侧那 2 个 401（`/api%3bv1/health`、`/api%3bv1/auth/policy`）与私有 404 全是 fail-closed，不泄露数据。
* **C**：round-2 令牌battery 35 项 0 意外（NBSP 那行现在 401，脚本把它标成 `expect None` 所以打印 `FAIL` 是**标注假象**，摘要行 `0 unexpected` 为准）+ 本轮 38 项形态检查 + 20 项签发/消费一致性。
* **D（SDK HTTP 级，`r3_probe_sdk.log`）**：**56 项 0 FAIL**；`POST 429 maxAttempts=3 -> 1 request, 2ms, PumaApiException(429, invalid_request)`；GET 429 仍 3 次；5xx/DELETE/`maxAttempts=1` 行为不变。另 `mvn -o -B -f sdk/java/pom.xml test` = **18 tests, 0 failures**。
* **F（回归）**：
  * 后端全量（清 target）：**51/0 BUILD SUCCESS**
  * Python：`pytest pipeline -q` → **103 passed**
  * records 分页探针：**132 checks, 0 failures**
  * round-1 行为 battery：**120 探针 0 FAIL**（邮箱策略前缀语义未变：`students.`/`studentaffairs.`/`stupa.`→200、`xstu.`→403；逐邮箱隔离未变：B 读/删 A 的记录 404、多档分页无 marker、A 仍能读自己的；签名类 401 全保持）
  * 上轮我提的四个残留：D3(NBSP) **已修**、N2(`.env`) **已修**、N5(假红/假绿) **已缓解**（残留在手跑场景，§2）、N1(中间修订回退) **已解释**。

---

## 7. 新发现（都不阻塞）

* **N6（流程，中）** 源码以保留旧 mtime 的方式被改写时，增量 `mvn test` 会给出假绿（E2.1）或假红（E2.3）。正常编辑不受影响；三层与 mutants 已 `rm -rf target`。**手跑 `mvn test` 前请清 target**，或在报告里带上源码哈希与 `tree_sha256` 以便复查。
* **N7（工具，低）** `is_text_candidate` 只看名字/后缀、不嗅内容：无后缀的二进制（`.ruff_cache/**`、`.DS_Store`）会被当文本读。实测 0 假阳性，属白干。
* **N8（信息）** 形态规则放行 `a@b..c`、`a@-b.c`、含 `<script>` 的 local part（需签名密钥），并把该串回显到 `/auth/me`；`"a b"@x.c` 这类 RFC 合法但含空格的写法则被拒（签发侧也从不签发）。
* **N9（标注）** `sub:123` 载荷无区分力（与 `isTextual` 冗余）；`sub:""`/`"   "` 与形态规则双重覆盖。不影响安全性，只影响"变异体被杀"这类说法的精度。

---

## 8. 我**没有**核验的

1. **变异体杀灭率**：`tools/mutants_api_sdk.py` 被禁，我没跑，所以 `MUT-BE-17/18/22/23` 的"被杀"我**没有**独立复核；我只独立证明了两件事：`MUT-BE-18` 的语义等价物（裸 `getRequestURI()`）会让护甲 2 failures；新形态规则的四个部分各自会让测试变红。**这是本报告最大的"未覆盖项"。**
2. **并发/时序**：SDK `TokenManager` 16 线程竞态仍只看作者测试绿灯，我自己的探针是单线程。
3. **真实上游**：所有交互打在我的 stub（8099）。
4. **`.env` 两串 key 的有效性/归属**：未做活性验证，也不使用他人凭据。
5. **作者自述与实现的一致性**：未读 EVIDENCE/spec Revisions，故不评判"作者说的是否与代码一致"，只对我自己跑出来的字节负责。

---

## 9. 最终判词

> **在这个冻结修订（`tree_sha256 = 5778238a577fa6ffa5a7f5f5bb6cb55b01a55307f90e86ef66f23d1307fa4f1f`，85 文件，核验前后一致）上：我信这条鉴权边界。**

理由（全部是我自己打出来的，不是引用作者绿灯）：
1. round-1 的致命洞 D1 关了，而且这一轮我用 **324 个规范化/编码/协议变体 + 10 种头部 + absolute-form/HTTP-1.0/HEAD** 反复打，无令牌下 **0 个 2xx、0 个私有 handler、0 个未授权写入、0 个 5xx**；同时编码的公开路由仍 200（不是"一律 401"的假修复）。
2. 护甲有真区分力：R1–R8 八种撤销全部变红（含 `MUT-BE-18` 的语义等价物、含新形态规则的三个独立部件），逐载荷枚举证明新载荷真的走到校验。
3. 上轮四个残留 D3/N2/N5/N1 全部有了着落（修好/修好/缓解/解释），且这轮改动没弄坏任何已验证项：51/0、18/0、103 passed、132/0、120 探针 0 FAIL。

保留意见（每条都给"需要什么证据"）：
1. **手跑 `mvn test` 的时效性（N6）** —— 证据：我给了 E2.1/E2.3 的原始输出（假绿/假红各一次）。**需要**：任何"绿"的结论都注明"清过 target"；geuntlet 报告里带上源码哈希 + `tree_sha256`。（三层与 mutants 的代码我读了，它们确实清 target。）
2. **形态规则与签发策略的漂移（4.3）** —— 证据：20 例零不一致（我跑的）。**需要**：把签发侧放行的语法做一遍表驱动枚举（离线无 hypothesis），或把该规则接进签发侧测试；否则将来放宽签发语法会造成"能登录、用不了"。
3. **变异体杀灭率（§8.1）** —— 我无法跑 `mutants_api_sdk.py`。**需要**：你跑完后把 `evidence/mutation-report.json` 的原始输出给我（我不读你的散文结论，只读机器输出），我就能复核 `MUT-BE-17/18/22/23` 是否真的被杀。
4. **形态规则放行的怪形态（N8）** —— 证据：`a@b..c`、`a@-b.c`、`<script>…@example.com` 实测 200。**需要**：仅在"密钥可能落到非受信方手里"的威胁模型下才需要收紧，否则请把它明确写成"形状卫生、非安全边界"。

**相比 round-2 的那句"信但没信心"：现在是"信，且愿意为这一版签字"**——因为这一版我看到了两样上轮没有的东西：一次真实的、可复现的撤销反证（八种），以及一份核验前后一致的冻结凭据。

---

## 附录：本轮证据文件

| 文件 | 内容 |
|---|---|
| `r3_backend_clean.log` | 清 target 后后端全量 51/0 BUILD SUCCESS |
| `r3_bypass.log` | A：绕过探针（含编码公开路由 200 的反向对照） |
| `r3_paths.log` / `r3_paths.json` | B：324 变体逐条状态码（`r2_paths.json` 是同一内容的旧名） |
| `r3_tokens2.log` / `r3_tokens.json` | C：round-2 令牌 battery（35 项） |
| `r3_tokens3.log` / `r3_tokens.json` | C：`sub` 形态 38 项 |
| `r3_issue_consume.json` | C：签发/消费一致性 20 例 |
| `r3_probe_sdk.log` | D：SDK 56 项（429 计数与耗时） |
| `r3_sdk_suite.log` | D：SDK 单测 18/0 |
| `r3_probe_backend.log` / `r3_probe_paging.log` | F：120 探针 / 132 项分页 |
| `r3_revert_raw.log` | E：R1/R4/R5 的**完整 maven 原始输出** |
| `r3_revert_stdout.log` | E：八种撤销 + E2 增量实验的过滤摘要 |
| `run_revert_checks3.py` / `r3_frozen/` | 撤销脚本与冻结源码快照（AuthFilter/TokenService） |
| `r3_revert_R4.java` / `r3_revert_R5.java` | 两个 TokenService 撤销变体 |
| `r3server.jar` (`2e9eac0c…`) | 我实际打的那只 jar |
| `r3_final_hashes.txt` | 核验结束时的关键文件哈希 |
| `revert/` | 撤销实验副本（已清 target，工作区未被触碰） |
