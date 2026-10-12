# 第 6 轮 F 次（R6F）窄复验报告 —— 只验 R6E 那条 fail-open（`mode` 拼错/留空静默等于 `off`）的修复

**验证者**：独立验证者（R6B–R6E 的同一人）
**被验证修订**：**111 文件** / `tree_sha256 = 65819c64ba1a08d4ca99e0e6ebb74cfaef72d7633831a3680bdded2b3faf6bed`
**参照修订**：我 R6E 验过的 `5b777acf…`
**验证时间**：2026-09-29 19:12 → 19:30（+08:00）
**原始产物**：`evidence/independent-verifier/r6f_*`（清单见 §8）

---

## 0. 判词

> ## 修好了，而且是**真启动层面的 fail-fast**，不是又加一条 WARN。你 R6E 那条可以从收口清单里划掉。
>
> **拒启实测**（不是读代码；`timeout` 式的真起进程，看退出码 + 端口是否曾经健康）：
>
> | `PUMA_AUTH_OWNERSHIP_MODE` | 端口是否健康过 | 退出码 | 根因原文（日志里的 `Caused by:`） |
> |---|---|---|---|
> | `cod` | **no** | **1** | `IllegalStateException: puma.auth.ownership.mode must be 'off' or 'code' (got 'cod')…` |
> | ``（空串，显式传值） | **no** | **1** | 同上，`(got an empty value; unset it to use the default)` |
> | `Codes`（我另加的） | **no** | **1** | 同上，`(got 'Codes')` |
>
> 拒启发生在**建 bean 阶段、Web 端口还没开**，所以：
> **我 R6E 复现的那条 fail-open 路径现在结构上不可达** —— `MODE=cod` + 别人的邮箱 + 不带码 → 进程根本起不来，
> 不可能再返回 200 + JWT。
>
> **放行实测**（都健康 200，行为与文档一致）：
>
> | mode | /auth/token（**别人的**邮箱，不带 code） | /auth/challenge | 启动 WARN |
> |---|---|---|---|
> | `off` | **200**（单步流程，文档如此） | 400 | 0 |
> | `code` | **401** | **202** | 1（sink 那条） |
> | **完全不设** | **200** | 400 | 0（默认 `off`） |
> | `CODE`（我另加） | **401** | 202 | 1 |
> | `" off "`（我另加） | **200** | 400 | 0 |
>
> 后两格是我特意加的：`rejectUnknownMode()` 用的是 `trim()` + `equalsIgnoreCase`，与 `codeRequired()` **同一套规范化**，
> 所以**大写/带空格的旧写法不会被这次收紧误杀**（这一点很关键：如果校验只认小写，那么以前真能用的
> `MODE=CODE` 会突然起不来 —— 实测没有这个问题）。
>
> 新用例 `OwnershipPropertiesTest`(4) 我也读了：真断言（`assertThatThrownBy` + 消息内容），
> 并且把"六种大小写/空格写法必须放行"单独钉了一条。后端 **92/0**、SDK 24、pytest 103、定向 5 类 28/0（都是我自己跑的）。

### 0.1 你问的四件事，逐条回答

1. **能从收口清单里划掉 R6E 那条吗？** —— **能。** 依据是"路径不可达"（拒启，且端口从未打开）而不是"多了一条提醒"。
2. **还有没有"正确配置下会阻塞生产安全"的发现？** —— **没有。**
   在 `mode=code` + `delivery=smtp` + `smtp-start-tls=true`（因而主机名校验生效）+ 码不进日志这套正确配置下，
   我这一轮没有再找到任何会阻塞生产安全的问题。
3. **"最强说法"要不要改写？** —— **要，可以往上抬一档**（我改写后的句子见 §7，仍保留边界，不写成"生产就绪"）。
4. **还有没有误配检测的同类空白？** —— 值域这一层**没有**了；剩下的空白在**键名**这一层（所有环境变量共有，非本属性特有），
   我给了一行实测证据 + 建议的处置（§6）。

---

## 1. 哈希与边界

```
$ python3 tools/source_state.py --verify evidence/source-state.json
源码状态与清单一致：111 个文件  tree_sha256 65819c64ba1a08d4ca99e0e6ebb74cfaef72d7633831a3680bdded2b3faf6bed
$ sha256sum docs/openapi/puma-v1.json
64669c2df720b27fca69d2a3d8201e4c2acca350547b35cde6364c54fa7accdb   ← 仍与 R6B/R6C/R6D/R6E 完全相同
```

### 1.1 相对 R6E 只动了三个文件（**我自己比出来的**）

用我记录过的旧哈希逐条比（12 个取样文件）⇒ **只有 `OwnershipProperties` 变了，另加 1 个新测试**：

```
*变了[R6C] backend/src/main/java/org/puma/auth/OwnershipProperties.java  b8b5618a93c1ec94 -> 8bb04e1a34acdf7c
新增:      backend/src/test/java/org/puma/auth/OwnershipPropertiesTest.java
未变：MailConfig(R6E) / MailConfigWarningsTest(R6E) / SinkMailSenderTest(R6E) / SmtpMailSender(R6C) /
      AuthFilter / TokenService / ChallengeService / RevocationStore / SmtpMailSenderTlsTest /
      MailboxOwnershipTest / AuthBoundaryAdversarialTest
```

三个文档/示例的 mtime 都是 **19:00:58**（`docs/api-contract.md` / `backend/README.md` / `.env.example`），
与"本轮改了它们"相符；这三处的内容我逐句核过（§5）。`application.yml` 未动。
19:09–19:10 那批 mtime 变动又是变异工具"跑-还原"的老面孔（内容哈希未变，见上面的"未变"）。

### 1.2 我读到的实现（`OwnershipProperties.rejectUnknownMode()`）

```java
@PostConstruct
void rejectUnknownMode() {
    String value = mode == null ? "" : mode.trim();
    if (!"off".equalsIgnoreCase(value) && !"code".equalsIgnoreCase(value)) {
        throw new IllegalStateException("puma.auth.ownership.mode must be 'off' or 'code' (got "
                + (value.isEmpty() ? "an empty value; unset it to use the default" : "'" + value + "'")
                + "). Any other value used to fall back to 'off', which silently skips mailbox "
                + "ownership verification - so it is refused at startup instead.");
    }
}
```

* 字段默认 `private String mode = "off"`，`application.yml` 是 `${PUMA_AUTH_OWNERSHIP_MODE:off}` ⇒ **不设就正常起**（实测）。
* 规范化（`trim()` + `equalsIgnoreCase`）与 `codeRequired()` **完全一致** ⇒ 校验的"合法集"与运行时的"生效集"同一套，不会错开。
* 抛的是 `IllegalStateException`，从 `@PostConstruct` 出去会打断上下文刷新 ⇒ 进程非 0 退出（实测退出码 1）。

---

## 2. 主验之一：拒启（原始输出）

```
$ bash evidence/independent-verifier/r6f_startup_run.sh     （原始：r6f_startup.log；单份日志 r6f_srv_<name>.log）

################ 拒启场景 mode='cod' ################
端口曾经健康过吗: no（应为 no）    进程退出码: 1（应非 0）
--- 日志里与拒启有关的原文 ---
  40: WARN … ConfigServletWebServerApplicationContext : Exception encountered during context initialization -
      cancelling refresh attempt: … UnsatisfiedDependencyException: Error creating bean with name 'authController'
      … Unsatisfied dependency expressed through constructor parameter 4: Error creating bean with name
      'puma.auth.ownership-org.puma.auth.OwnershipProperties': Invocation of init method failed
  94:Caused by: java.lang.IllegalStateException: puma.auth.ownership.mode must be 'off' or 'code' (got 'cod').
      Any other value used to fall back to 'off', which silently skips mailbox ownership verification -
      so it is refused at startup instead.

################ 拒启场景 mode='' ################
端口曾经健康过吗: no（进程退出码: 1）
  94:Caused by: java.lang.IllegalStateException: puma.auth.ownership.mode must be 'off' or 'code'
      (got an empty value; unset it to use the default). …            ← 你要的这句提示在 ✅

################ 拒启场景 mode='Codes'（我另加的）################
端口曾经健康过吗: no（进程退出码: 1）
  94:Caused by: java.lang.IllegalStateException: … (got 'Codes'). …
```

**"不是起来了但功能没开"这一点是硬证据**：三次都是**端口从未健康**（健康检查轮询 40 s 全部失败）
且进程退出码 **1**；`/auth/token` 之类的探针根本没有服务可打。

**你要求复跑的那条 R6E 攻击路径**：`MODE=cod` + `someone.else@stu.pku.edu.cn` + 不带码 ——
在 R6E 时它返回 `200 + JWT`（`/auth/me` 也是 200），现在**第一步就卡在拒启**：服务不存在，路径不可达。
（对照：`MODE=code` 时同样的请求是 401，见 §3。）

> **一点观感（不是保留）**：拒启日志里没有 Boot 的 `APPLICATION FAILED TO START / Description / Action` 友好块，
> 根因在第 94 行（共 102 行）的最后一个 `Caused by:`。但 `tail` 就一定看得到、消息唯一且自带解释
> （"…so it is refused at startup instead"），退出码 1 + 端口不开也给了编排层明确信号 —— 够用。

---

## 3. 主验之二：放行（原始输出）

```
################ 放行场景 mode='off' ################
健康检查: yes    整份启动日志的 WARN 数: 0
POST /auth/token {email='someone.else@…'}（不带 code）→ HTTP 200
POST /auth/challenge → HTTP 400          ← 文档规定的单步流程

################ 放行场景 mode='code' ################
健康检查: yes    整份启动日志的 WARN 数: 1（sink 那条）
POST /auth/token {email='someone.else@…'}（不带 code）→ HTTP 401   ← 闸在
POST /auth/challenge → HTTP 202

################ 放行场景 mode='UNSET'（完全不设）################
健康检查: yes    整份启动日志的 WARN 数: 0
POST /auth/token → HTTP 200 ; POST /auth/challenge → HTTP 400      ← 默认 off，与文档一致

################ 放行场景 mode='CODE'（我另加的）################
健康检查: yes    WARN 数: 1 ; /auth/token → 401 ; /auth/challenge → 202     ← 大写照常生效，没被误杀

################ 放行场景 mode=' off '（我另加的）################
健康检查: yes    WARN 数: 0 ; /auth/token → 200 ; /auth/challenge → 400
```

---

## 4. 新用例与套件

`OwnershipPropertiesTest`（61 行，4 条）都是真断言：

| 用例 | 断言 |
|---|---|
| `theTwoDocumentedValuesAreAcceptedInAnyCasingOrPadding` | 6 种写法（`off/OFF/"off "/" code"/CODE/"Code\t"`）都放行，并逐个核对 `codeRequired()` 与 `equalsIgnoreCase(trim())` 一致 |
| `aTypoIsRefusedAtStartupInsteadOfSilentlyDisablingTheGate` | `assertThatThrownBy(...).isInstanceOf(IllegalStateException).hasMessageContaining("must be 'off' or 'code'").hasMessageContaining("'cod'")` |
| `anEmptyValueIsRefusedTooAndTheMessageSaysToUnsetIt` | 消息含 `empty value` 与 `unset it to use the default` |
| `theDefaultValueIsOffAndPassesValidation` | 默认值 `off` 通过，`codeRequired()==false` |

```
$ mvn -o -B -f backend/pom.xml test -Dtest='OwnershipPropertiesTest,MailConfigWarningsTest,MailboxOwnershipTest,TokenRevocationTest,ApiContractTest'
[INFO] Tests run: 4, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.OwnershipPropertiesTest
[INFO] Tests run: 5, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.MailConfigWarningsTest
[INFO] Tests run: 9, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.MailboxOwnershipTest
[INFO] Tests run: 7, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.auth.TokenRevocationTest
[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0 -- in org.puma.ApiContractTest
[INFO] Tests run: 28, Failures: 0, Errors: 0, Skipped: 0          ← BUILD SUCCESS

$ rm -rf backend/target && mvn -o -B -f backend/pom.xml test
[INFO] Tests run: 92, Failures: 0, Errors: 0, Skipped: 0          ← 自称 92 属实（88+4）
$ mvn -o -B -f sdk/java/pom.xml test        → Tests run: 24, Failures: 0, Errors: 0
$ pipeline/.venv/bin/python -m pytest pipeline/tests -q → 103 passed
```

---

## 5. 文档三处（逐句核过，与实现一致）

| 位置 | 原文 | 判定 |
|---|---|---|
| `docs/api-contract.md` 77–78 | "`PUMA_AUTH_OWNERSHIP_MODE` accepts exactly `off` and `code`; any other value (including an empty one) refuses startup, because falling back to `off` would silently skip the ownership check." | ✅ 与 `rejectUnknownMode()` 逐字对应 |
| `backend/README.md` 33 | 表格 `PUMA_AUTH_OWNERSHIP_MODE \| off \| off keeps the single-step token flow; code requires a one-time mailbox code. **Closed set: any other value (including empty) refuses startup** rather than silently falling back to `off`" | ✅ |
| `.env.example` 34–36 | "`# mode is a closed set: only \`off\` (default) or \`code\`. Any other value - including an empty one - REFUSES STARTUP instead of silently falling back to \`off\` (that fallback would skip …`" | ✅ 而且就在 `# PUMA_AUTH_OWNERSHIP_MODE=code` 这一行下面，注释掉的示例不会被误当成空值 |

三处都没说"会 WARN"之类的旧话，也没有留下"回落 off"的旧描述 ⇒ **文档与实现一致**。

---

## 6. 误配检测的同类空白盘点（回答你的最后一个问题）

我把所有 `@ConfigurationProperties` 的字符串属性过了一遍：

* `AuthProperties` 是 **record**，紧凑构造器里已经 fail-fast（`tokenTtlDays` 范围、`required=true` 时 `secret` 长度），
  其余字符串是 `studentLabelPrefixes` / `allowedEmailDomains` 两个 **CSV 开放集**（任何学号标签/域名都是合法的），
  两个开关是 `boolean`（垃圾值在绑定阶段就响亮失败）⇒ **不是闭集，没有同类空白**。
* `RevocationProperties` 只有一个 `boolean`。
* `OwnershipProperties` 的字符串里只有两个"闭集语义"：`mode`（**已 fail-fast**）与 `delivery`（**开放集，但不再静默**）。

**值域这一层：没有残留空白了。** 具体地：

* `delivery` 写错 → **fail-closed**（码发不出去、没人能登录）且现在**必带启动 WARN**（R6E 验过：拼错/空串都报，文案带实际取值）。
  你选择"WARN 而不是拒启"是**有理由且我同意**的：两者后果不对称（一个把闸跳过、一个只是邮路不通），
  一律拒启反而会把"临时想看看 sink 行为"的合法用法打死。
* `mode` 写错 → **fail-open**（这正是它必须 fail-fast 的原因）⇒ 已拒启。
  这个"按后果选手段"的取舍是自洽的，我认为是本轮最对的一处判断。

**但还有一层空白，在"键名"而不在"键值"**：环境变量**名字**写错时，Spring 默认忽略未知属性，
于是真名保持默认（`off` = 最宽松的那个），**没有任何信号**。我自己实测了这个变体：

```
################ 键名写错：PUMA_AUTH_OWNERSHIP_MOED=code（真名 MODE 不设）################
健康: yes（起来了）  整份启动日志的 WARN 数: 0
POST /auth/token（不带 code）→ HTTP 200 （又回到 fail-open：归属校验没开，且无人知晓）
```

即：值写错现在会拒启，**键写错仍然是静默的**（`MOED`、`MDOE`、`PUMA_AUTH_OWNERSHIP_MODE_`…）。
我要把话说完整：**这不是本属性特有的问题**，而是所有 Spring 应用对所有环境变量的通病
（`PUMA_DB_URLL`、`PUMA_AUTH_REQUIRD` 一样静默）；应用层只能做部分缓解，
真正干净的做法是部署侧的配置 schema/CI 校验。

**建议（选一个即可，我都不认为是收口阻塞项）**：
（a）启动时把**生效值**打一行 INFO（例如 `ownership: mode=off delivery=sink …`），运维一眼能对上；
（b）或者在 `OwnershipProperties` 里顺带检查 `System.getenv()` 里以 `PUMA_AUTH_OWNERSHIP_` 开头但不在已知集合的键，打一条 WARN。
我倾向（a）：一行、零维护、对所有键都管用；也**可以什么都不做而只如实入档**——它是部署纪律问题。

---

## 7. 最终判词（可原样抄进交付报告的"收口"段）

> ### R6F 最终判词
>
> **R6E 那条 fail-open 已修复，可以从收口清单里划掉。** 依据不是"多了一条提醒"，而是**路径不可达**：
> `PUMA_AUTH_OWNERSHIP_MODE=cod` / `=空串` / `=Codes` 三种写法在**真启动**里一律**拒启**（退出码 1、
> Web 端口从未打开、根因是 `IllegalStateException: puma.auth.ownership.mode must be 'off' or 'code' …`），
> 所以我在 R6E 用**别人的邮箱**换到可用令牌的那条路现在走不通；而 `off` / `code` / **不设**（默认 `off`）/
> `CODE` / `" off "` 五种写法都照常启动、行为与文档一致（`off` 单步 200、`code` 不带码 401 且 `/auth/challenge` 202）。
> 值域这一层已无静默误配的余地：`mode` 非法值**拒启**（fail-open 用 fail-fast 兜），
> `delivery` 非法值**必带启动 WARN** 且本身 fail-closed（fail-closed 用 WARN 兜）——按后果选手段，自洽。
>
> **我改写后的"最强说法"（替换 R6D/R6E 那句）**：
> **"R6B 的两处真实缺陷、R6C 的日志隐私项、R6D 的静默投放项、R6E 的 fail-open 项，全部已修复且被我逐条独立复现；
> 两个闭集配置（`mode` / `delivery`）的误配不再可能静默发生。在 `mode=code` + `delivery=smtp` +
> `smtp-start-tls=true` 的正确配置下，我找不到会阻塞生产安全的问题。"**
> 边界照旧（不写成"生产就绪"）：仍需运维自己打开 STARTTLS、把 `delivery` 改成 `smtp`、并真的看一眼启动日志；
> 真实 SMTP 中转/供应商/IdP 仍未打过（离线）；`scope=mailbox` 的 TOCTOU 仍是"晚一次"；
> 另外环境变量**键名**写错仍然静默（所有环境变量共有，非本属性特有，建议启动打一行生效值 INFO，或如实入档）。
>
> **是否阻塞收口：不阻塞。** 我认为可以收口。

---

## 8. 纪律与收工对账

```
$ diff r6f_gs_before.txt r6f_gs_after.txt      → 空（git status --porcelain 59 行逐行一致）
$ 11 个关键文件前后对比（含 docs/api-contract.md、backend/README.md、.env.example）→ 全部一致
$ python3 tools/source_state.py --verify …     → 111 文件 / 65819c64…（收工后仍是它）
$ pgrep -a java                                → 无 java 进程
$ ss -ltn | grep 1819x                         → 18190–18198 全部已释放
```

* 新增文件全部在 `evidence/independent-verifier/` 下（`r6f_*`）；**真源码与官方 `evidence/*.json` 一个字节未动**
  （本轮没触发官方 gauntlet，也没覆写官方报告）。
* 所有起服务的实验都是**直连 `java -jar` + 显式 env**（空串场景显式传值，先自证长度为 0）。

### 8.1 签字依据

| # | 结论 | 原始产物 |
|---|---|---|
| 1 | 111 文件 / `65819c64…`；openapi 仍 `64669c2d…` | `r6f_before.txt` / `r6f_after.txt` |
| 2 | 相对 R6E 只动 `OwnershipProperties` + 1 新测试（+3 文档 mtime 19:00:58） | §1.1 哈希比 |
| 3 | `cod` / 空串 / `Codes` 一律拒启（端口从未健康、退出码 1、根因原文） | `r6f_startup.log` + `r6f_srv_cod.log` / `r6f_srv_empty_mode.log` / `r6f_srv_typo_code.log` |
| 4 | `off` / `code` / 不设 / `CODE` / `" off "` 全部正常启动且行为符合文档 | `r6f_startup.log` |
| 5 | 空串提示语含 "unset it to use the default" | `r6f_srv_empty_mode.log:94` |
| 6 | 新用例 4/0；定向 28/0；后端 92/0；SDK 24；pytest 103 | `r6f_focus_tests.log` / `r6f_backend_suite.log` / `r6f_sdk_suite.log` / `r6f_pytest.log` |
| 7 | 三处文档与实现一致 | §5 引文 |
| 8 | 键名写错仍静默（通用问题） | `r6f_key_typo_probe.log` |
| 9 | 我没改交付物 | §8 对账块 |

---

> **后续（R7）**：R6F 留的那条"环境变量**键名**写错仍静默"已有对应实现（`AuthConfigReport` 启动两行自述），
> 我做了窄复验 —— 见 **`evidence/independent-verifier/ROUND7.md`**（新冻结修订 113 文件 / `c36918ee…`）。
> 结论：拼错的键**确实会出现在声明行**（`PUMA_AUTH_OWNERSHIP_MOED=code` 实测可见），但不阻止启动；
> 我另外打到两条名字判据的边界（凭据放进名字不含凭据词的键会原文进日志、值里的换行能造日志行）与
> coverage 的 vacuous 洞（未跟踪的新生产文件被静默跳过），均如实记账。
