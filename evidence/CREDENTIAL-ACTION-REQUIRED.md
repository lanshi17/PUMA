# 需要**人去执行**的一件事：轮换两处历史凭据 —— **已执行（2026-09-30）**

- 生成时间：2026-09-29；**收口时间：2026-09-30**（用户执行轮换，我做复核）
- 对应冻结修订：`tree_sha256 = c36918ee900ad3a3b7953a44d5c48adc385647a7299b2e84eb704ae6c43e1ac0`（113 文件）
- 本文件是**操作清单 + 收口记录**，不是新证据；它不改变任何被跟踪文件。

## 1. 处置结果（2026-09-30 复核）

| # | 位置 | 原形态（遮盖） | 现状（我这次实测） | 判定 |
|---|---|---|---|---|
| 1 | `tools/capture_parse_inputs.py:19`（硬编码） | `openapi-jvMl…` | 源码里已无硬编码（2026-09-29 改为读 `PUMA_PARSE_INPUTS_KEY`，缺失时 rc=2）；`.env` 里也没有设它；扫描器不再命中 | ✅ 已消除 |
| 2 | `.env:7`（生效行） | `sk-83f562c05…` | 现在是 `sk-oEscjQWxE…`（长度 51）—— **值已换** | ✅ 已轮换 |
| 2b | `.env:4`（**注释行**） | `sk-ws-H.PMXL…` | **已删除**（2026-09-30，用户确认该键已在 provider 侧吊销后授权删除）；删除自证：新旧文件只差这一行（行数 19 → 18），`.env` 现在只剩生效的 `sk-oEscjQW…` | ✅ 已清除 |

复核用的命令与输出（都是真跑的，不是抄的）：

| 命令 | 结果 |
|---|---|
| `python3 tools/secret_scan.py --scan <16 个边界路径>` | `密钥扫描通过：16 个路径内无形态明确的凭据，也无高熵赋值常量`，**rc=0** |
| `python3 tools/secret_scan.py --self-test` | 负控通过（3 个样本全命中、占位符不误报、无后缀 `.env` 既被选中也被报出），**rc=0** |
| `python3 tools/secret_scan.py --report .` | 删除前 3 处、**删除后 4 处**（都是**边界外提示**，不是判定）：`.env` 里那串**生效的** `sk-oEscjQWxE…`（这是当前在用的键，本来就该在）、`evidence/independent-verifier/r6b_probe_live.py` 里验证者**自造**的高熵样本、`.git/objects/*` 里带 allow 标记的行。原来的 `sk-ws-H.PMXL…` 命中已消失 |
| `git grep -n "<三个前缀>" HEAD` | 命中的**全部是被遮盖的记录**（`sk-83f562c05…`、`sk-ws-H.PMXL…`、`openapi-jvMl…` 出现在 evidence 与日志里），**没有完整值** |

**更正一条我自己写错的复核命令**：原文第 4 步写 `--scan .` 期望 rc=0 —— 那是错的。`--scan .` 会把 `.env`、
`.git/objects/**`、`evidence/independent-verifier/**` 一起算进"边界内"，只要工作树里还有任何凭据形状的串
（包括验证者自造的假样本）它就非零。真正的判定是 gauntlet 用的那 16 个边界路径（见上表第一行）。

## 2. 把"从未进过提交"这句话说准（2026-09-30 复核）

* **完整值**没有进过任何提交 ✓ —— `git log --all -S<前缀>` 的三个命中，来源都是**被遮盖的文档行本身**。
* 但有**首 8 末 4 的片段**进了提交：`evidence/independent-verifier/ROUND2.md:253` 写过 `.env:7` 的
  `sk-83f562…2959`。该键**已轮换**，所以这个片段现在指向一枚作废的键。
* 结论不变（**不需要 `filter-repo` 改写历史**），但准确说法是"历史里只有被遮盖/截断的片段，且已被轮换"，
  原稿那句"历史中从未出现"太绝对。这也正是"轮换优先于删文件"的理由：删文件改不了已经公开的片段，
  换值可以。

## 3. 残留已清除：`.env:4` 那行注释（2026-09-30 收尾）

```
删除前  .env:4  #PUMA_API_KEY=sk-ws-H.PM…      ← 旧键，注释掉的残留
删除前  .env:7  PUMA_API_KEY=sk-oEscjQW…      ← 当前生效（已轮换）

删除后  .env:6  PUMA_API_KEY=sk-oEscjQW…      ← 全文件只剩这一个凭据形状的串
```

用户确认该键**已在 provider 侧吊销**，并要求删除这一行。删除动作与自证：

* 只删这一行：删前把整个文件复制到 `.tmp/env-before-delete.txt`（`.tmp/` 不入库），删后断言
  "旧文件 == 新文件的前半 + 这一行 + 新文件的后半"，并且**该行必须以 `#` 开头**（否则脚本拒绝执行）。
  行数 19 → 18。
* 删除后复扫：16 个边界路径 `rc=0`；`--report .` 里 `sk-ws-H.PMXL…` 的命中消失，`.env` 只剩生效键。
* `.env` 依旧被 `.gitignore` 覆盖、不进任何提交 —— 这一点没有变。

**结论：`evidence/CREDENTIAL-ACTION-REQUIRED.md` 这份清单已全部执行完毕**（三处凭据：源码硬编码已消除、
生效键已轮换、注释残留已删除）。本文件保留为记录，不再是待办。

---

## 4. 原行动清单（存档，2026-09-29 当时写下的）
> ⚠️ **本段是当时的原始输出，其中第 3 行“历史中从未出现”已被 §2 更正**（R7 复验实测 `-S'sk-83f562'`=2 提交、
> `-S'sk-ws-'`=3 提交，命中的都是 `evidence/**` 里的**遮盖提及**；完整值确实没进过提交，但首 8 末 4 的片段进过）。
> 保留原文是为了留痕，**不要**把这一段当成结论。

### 当时的结论先说

这两处凭据**不在 git 历史里**（我查了），所以**不需要改写历史**，只需要在 provider 侧**吊销/轮换**：

```
$ git ls-files --error-unmatch tools/capture_parse_inputs.py   → 未匹配（未被跟踪）
$ git ls-files --error-unmatch .env                            → 未匹配（未被跟踪）
$ git check-ignore -v .env                                     → .gitignore:1:.env  （被忽略）
$ git log --all --oneline -S"openapi-jvMlw"                    → 无输出（历史中从未出现）
$ git log --all --oneline -S"sk-83f562"                        → 无输出（历史中从未出现）
```

⇒ 秘密只存在于工作树文件里，**没有进过提交**。所以处置是"去签发方吊销"，而不是"filter-repo 重写历史"。

### 当时的两处位置

| # | 位置 | 形态（已遮盖） | 性质 | 归属 |
|---|---|---|---|---|
| 1 | `tools/capture_parse_inputs.py:19` | `openapi-jvMl…` | 硬编码在源码里的 OpenAPI/平台密钥 | **另一条工作线**的文件（本轮纪律：只上报、不修改） |
| 2 | `.env:4`、`.env:7` | `sk-ws-…`、`sk-83f562c05…` | 模型/provider 密钥 | 本机开发环境（gitignored，永不提交） |

自动扫描的当前输出（`python3 tools/secret_scan.py --report .`）：

```
边界外凭据提示（不参与判定）：3 处命中
  .env: sk-ws-H.PMXL…（形态匹配）
  .env: sk-83f562c05…（形态匹配）
  tools/capture_parse_inputs.py: openapi-jvMl…（形态匹配）
```

**我从来没有用这两处凭据发过任何真实请求**（第 4 轮起明确记录：零真实 provider 调用），
所以**无法判断它们是否仍然有效** —— 这既是不泄露的纪律，也是"必须假定它们已泄露"的原因。

### 当时的建议执行顺序

1. **在 provider 侧吊销/轮换这三串值**（`openapi-…` 一处、`sk-…` 两处）。轮换优先于吊销，
   如果无法区分是哪台机器在用，先建新 key、确认没有调用者再删旧 key。
2. **更新本地 `.env`**（保持 gitignored；不要写进任何文档、不要贴进聊天）。
3. ~~把 `tools/capture_parse_inputs.py` 改成读环境变量~~ —— **已完成（2026-09-29，用户授权）**：

   ```
   KEY = os.environ.get("PUMA_PARSE_INPUTS_KEY", "")   # 缺失时 rc=2，fail-closed
   ```

   同时：`.env.example` 增加 `PUMA_PARSE_INPUTS_KEY=`（空占位），脚本 docstring 写明
   `set -a; . ./.env; set +a` 的用法。**源码里已无硬编码凭据** —— 扫描器从 3 处命中降到 2 处
   （只剩 `.env` 里那两串 `sk-`，等你轮换）。注意该文件**未被 git 跟踪**，所以这次改动不影响任何
   已提交内容；也**没有**顺手动它的两条既有 ruff E702 风格告警（非本任务范围，留给它的 owner）。
4. **复扫确认**：

   ```bash
   python3 tools/secret_scan.py --report .     # 期望：命中数下降（.env 更新后不再命中旧形态）
   python3 tools/secret_scan.py --scan .       # 期望：rc=0（交付边界内本来就没有凭据）
   python3 tools/secret_scan.py --self-test    # 检查器自身负控（3 个样本必须命中，含无后缀 .env）
   ```

5. **顺带的加固**（可选、非本轮范围）：给 `tools/` 下的脚本加一条 pre-commit 钩子调用
   `tools/secret_scan.py --scan`；`.gitignore` 已经覆盖 `.env`，无需改动。

### 为什么当时没有顺手做掉

- 轮换需要 **provider 侧权限**，我没有、也不应该拿别人的 key 去试（"验证有效性"本身就是一次
  凭据外泄面扩大）。
- `tools/capture_parse_inputs.py` 属于**另一条工作线**，本轮 SPEC 的约束 M5 明确禁止改动它；
  我只加了自动扫描防止**新增**同类问题（`secrets` 层，第 11 层）。
