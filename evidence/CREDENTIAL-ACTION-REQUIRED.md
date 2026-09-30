# 需要**人去执行**的一件事：轮换两处历史凭据

- 生成时间：2026-09-29
- 对应冻结修订：`tree_sha256 = b4a9b150f7cf3774d193ee40009956163c40daa5f9d4f60a101724aa0c13087e`（85 文件）
- 本文件是**操作清单**，不是新证据；它不改变任何被跟踪文件。

## 结论先说

这两处凭据**不在 git 历史里**（我查了），所以**不需要改写历史**，只需要在 provider 侧**吊销/轮换**：

```
$ git ls-files --error-unmatch tools/capture_parse_inputs.py   → 未匹配（未被跟踪）
$ git ls-files --error-unmatch .env                            → 未匹配（未被跟踪）
$ git check-ignore -v .env                                     → .gitignore:1:.env  （被忽略）
$ git log --all --oneline -S"openapi-jvMlw"                    → 无输出（历史中从未出现）
$ git log --all --oneline -S"sk-83f562"                        → 无输出（历史中从未出现）
```

⇒ 秘密只存在于工作树文件里，**没有进过提交**。所以处置是"去签发方吊销"，而不是"filter-repo 重写历史"。

## 两处位置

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

## 建议执行顺序（每步都可自行验证）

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

## 为什么这件事没有在做本轮交付时顺手做掉

- 轮换需要 **provider 侧权限**，我没有、也不应该拿别人的 key 去试（"验证有效性"本身就是一次
  凭据外泄面扩大）。
- `tools/capture_parse_inputs.py` 属于**另一条工作线**，本轮 SPEC 的约束 M5 明确禁止改动它；
  我只加了自动扫描防止**新增**同类问题（`secrets` 层，第 11 层）。
