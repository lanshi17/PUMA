# AI 委员会审计：缺陷根因、修复与复现

对象：`pipeline/puma/panel.py`（`PANEL_VERSION = panel-vote-v1`，默认评委 `qwen3.8-max-0902, qwen3.8-27b, deepseek-v4-flash-0731`），
以及冻结 run `983641605e394c9f90adc2643c04e4db` 的测量行面板结果。

## 缺陷 1：评委 token 预算 200 被推理过程吃光

`panel.py:130` 调用评委时写死 `max_tokens=200`。对会输出隐藏推理的评委模型，200 个 token 可能**全部**耗在推理上，
`content` 返回空；`provider.py` 对空内容抛错，`vote_row` 把这一票记成"评委调用失败"。

直接证据（本会话实测，prompt 与原 panel 完全一致）：

| 评委 | max_tokens=200 | max_tokens=2000 |
| --- | --- | --- |
| `gpt-5.6-luna` | `content=None`，reasoning 690 字符，completion 200 | 合法 JSON，completion 393 |
| `gpt-6-astra` | JSON **被截断**（"…约1.4%，在"），completion 200 | 合法 JSON，completion 140 |

也就是说，这不是评委能力问题，是**调用预算配错**。原始 run 里第三个评委缺票 33/66（50%）、33/77、38/81、20/48，与此完全吻合。

**修复**：`analysis/panel/rebuild_panel.py` 把预算提到 2000，并加一次重试 + JSON 解析校验（截断的 JSON 也能靠 `{...}` 截取挽救）。

## 缺陷 2：缺票后委员会退化成同族双评委

原 run 中 `deepseek-v4-flash-0731` 大面积缺票后，剩下的两个评委 `qwen3.8-max-0902` 与 `qwen3.8-27b` 同属 qwen3.8 家族，
在全部 66 行临床判定上**完全一致**：$P_o=1.000$，$P_e=0.702$，Cohen's $\kappa=1.000$。
论文中"三个异源模型"的表述与事实不符。

## 修复后的重建结果（异源评委家族）

用 `gpt-5.6-luna, gpt-5.6-terra, gpt-6-astra`（与被打分的 `qwen3.8-flash` 不同家族）重跑全部 66 个测量行：

| 指标 | 原 panel | 重建 panel |
| --- | --- | --- |
| 缺票行数 | 33/66 | **0/66** |
| 临床可接受 | 54/66 = 0.8182 | **54/66 = 0.8182** |
| 语义一致 | 0.788 / 0.636 / 0.712（随聚合口径变） | **0.8182** |
| Fleiss κ (clinical) | 1.000（同族双评委） | 1.000 |
| Fleiss κ (semantic) | — | 0.8971 |
| Krippendorff α (clinical / semantic) | — | 1.000 / 0.9124 |

**头条数字在完全不同的一族评委下逐位复现**（54/66）。这是很强的稳健性证据。

## 关键发现：数值题上委员会等于一条确定性规则

面板 prompt 对数值测量题的规定是"与参考值偏差在 ±2% 内视为可接受"。
把这条规则直接实现成代码（解析候选/参考的数字与 mm/cm 单位，判 $|cand-ref| \le 0.02\,ref$），再与重建 panel 的 `clinical_final` 逐行比对：

```
rows with parseable reference: 66
deterministic ±2% rule agrees with panel clinical verdict on 66/66 = 1.0000
```

**66/66 完全一致。** 两个推论：

1. κ = 1.000 不是"评委抄答案"，而是**任务本身确定**：金标准是数值，判据是算术。同族与否都不影响一致性。
2. 对数值测量行，**AI 委员会不提供任何超出算术规则的信息**。用三个 LLM 去算一次除法并不可取，也不可辩护。

## 主观子集（4 份盲评 CSV，共 80 行）——委员会在这里才真正有用

这正是应该用委员会的地方：判读对象是胎儿结构/平面/可答性，**没有算术捷径**，一致性统计因此携带信息。

| | 原 panel | 重建 panel |
| --- | --- | --- |
| 行数 | 80 | 80 |
| 临床可接受 | 15/80 = 0.1876 | **18/80 = 0.2250** |
| 缺票 | 15/240 票 = 6.2% | **0/240 票 = 0%** |
| Fleiss κ (clinical) | 未计算 | **0.9310** |
| Fleiss κ (semantic) | 未计算 | **0.8708** |
| Krippendorff α (clinical / semantic, ordinal) | 未计算 | **0.9313 / 0.9334** |

分 run 的临床可接受率（重建）：`0b63cadd` 1/6、`89d79bf1` 2/24、`c68fc4f0` 10/33、`f7c2813f` 5/17。

两点必须写进论文：

1. **κ = 0.931 而非 1.000**。测量行的 κ = 1.000 是算术确定性造成的；主观行落到 0.93，说明评委确实在独立判断、
   且分歧是真实存在的。这比"三个模型完全一致"可信得多，也说明委员会在这 80 行上是**有信息量**的。
2. **只有约 22% 的主观回答达到临床可接受**。这是论文里最该低调但最该如实报告的数：模糊题上系统的可用率远低于
   测量题（测量题 81.8%）。两档要分开报告，不能合并成一个"总体可接受率"。

## 对论文的处置

- 测量行的可接受率**改为报告确定性规则**：±2% 容差下 54/66 = 81.8%，并说明在一族独立评委（gpt-5.6-luna/terra/gpt-6-astra）与
  原评委上都得到同一个数——这让该数字从"委员会意见"升级为**可复算的客观量**。
- **AI 委员会只用于主观子集**（4 份盲评 CSV 共 80 行：胎儿结构/平面/可答性判断），那里一致性统计才真正携带信息。
  该结果见 `analysis/panel/regpt-v1/*.blind.summary.json`。
- 表述修正：删除"三个异源模型"，改为逐一列出评委家族、报告 Fleiss κ / Krippendorff α，并声明
  "AI 委员会是医师盲评的代理，不构成临床结论"。
- 局限里补一句：数值题的可接受性可由算术判定，因此 AI 委员会的价值集中在**非数值**判读上。

## 复现

```bash
# 测量行（66 行）
python3 analysis/panel/rebuild_panel.py --run-id 983641605e394c9f90adc2643c04e4db \
    --scope measurement --tag regpt-v1 --judges gpt-5.6-luna,gpt-5.6-terra,gpt-6-astra

# 主观行（4 × 盲评 CSV）
python3 analysis/panel/rebuild_panel.py --run-id <blind_run_id> --scope blind --tag regpt-v1 ...
```

评委与接入点从 `code/.env` 的 `PUMA_JUDGE_BASE_URL / PUMA_JUDGE_API_KEY / PUMA_JUDGE_MODELS` 读取；
未设置时回落到 `PUMA_API_*`。换成第二个供应商的 key 只需填这三个变量，脚本无需改动。
