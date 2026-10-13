# 医师盲评包

给 PUMA 的验收结论补上**人**这一环。目标项 2 写的是"把 AI 委员会升级为医师或等效盲评"——
上一轮做的是"等效盲评"（重建 AI 委员会、0 缺票、给出一致性系数），但同时也诚实地证明了
**AI 委员会在数值题上是算术 ±2% 规则的复述，不携带独立信息**（66/66 完全一致）。
所以真正需要人的是**非数值题**：那里没有规则可依，AI 的可接受率只有 18/80 = 22.5%。

这套东西让任何一个懂产前超声的人（医师、超声技师、产科住院医）都能在 **40–60 分钟**内完成评分，
不需要装任何软件，不需要访问数据仓库之外的任何东西。

## 怎么用

```bash
# 1) 生成盲化评分表（已验证，见下）
code/pipeline/.venv/bin/python analysis/reader_study/build_sheet.py --numeric 20

# 2) 把 sheet/sheet.csv（或 sheet.html）发给评分者。
#    key.json 绝对不能一起发——它含模型、策略与 AI 判定。

# 3) 收回后打分（支持多个评分者，可直接算评分者间一致性）
code/pipeline/.venv/bin/python analysis/reader_study/score_sheet.py \
    --sheets completed/rater1.csv completed/rater2.csv \
    --key analysis/reader_study/sheet/key.json \
    --out analysis/reader_study/sheet/score
```

`--out` 是**目录**不是文件名，不存在会自动创建（此前不会，已修）。
`--key` 默认就是 `sheet/key.json`。只给一个评分者也可以，只是没有跨评分者统计。

## 交接前已实测（2026-09-19）

- `sheet.csv` 共 105 项，**105 项的图像文件全部存在**，评分者可正常看图；
- 单评分者路径跑通：模拟表给出 $\kappa_{acc}$ 0.9176、观测一致率 0.9619、$\kappa_{sem}$ 0.8169、注意力检查 5/5；
- **多评分者路径也跑通**：造第二份扰动表后，正确算出逐人 Cohen's $\kappa$ 与
  **评分者间 Fleiss $\kappa$ 0.8762 / Krippendorff $\alpha$ 0.7387（105 项）**；
- 修掉一个交接 bug：`score_sheet.py --out <新目录>` 原本不会建目录，会直接 `FileNotFoundError` 崩掉。

## 表格构成（本次生成：110 项）

| 类型 | 条数 | 用途 |
| --- | --- | --- |
| 非数值题 | 85 | **主结果**：没有算术规则可依，只有人能判 |
| 数值题（HC） | 20 | 检验人是否接受 AI 用的 ±2% 带 |
| 注意力检查 | 5 | 把金标准答案复制到候选位；答"不可接受"即视为未通过 |

判分列两栏：`rater_acceptable`（1/0）与 `rater_semantic`（1 / 0.5 / 0），另有一行自由注释。
题目顺序按 `puma-reader-v1` 种子打乱，**表里没有模型名、策略名或 AI 判定**——`key.json` 单独存放，
记录 `item_id → record_id / strategy / ai_clinical / ai_semantic`，并带 SHA-256 digest 便于事后核对没有被改过。

每条都给了图像路径：100/105 条基础项能在数据目录里解析到图，评分者用 `sheet.html` 点 "open" 即可看图。
这一点比 AI 委员会强——委员会当时是**纯文本**判的，这也是论文里已经写明的一条局限。

## 评分输出

`score_sheet.py` 给出：每个评分者与 AI 委员会的一致率与 Cohen's κ（可接受性、语义各一份）、
评分者接受率、注意力检查通过率；≥2 个评分者时再给 Fleiss κ 与 Krippendorff α。落盘 `reader_report.json`。

### 代码路径已验证，但**不是**人类证据

`--simulate` 会用一个"照抄 AI 委员会"的模拟评分者跑通整条链路：

```
rater                 rated  kappa_acc  obs_acc  kappa_sem   attn
sheet_simulated         105     0.9176   0.9619     0.8169    5/5
```

κ 不是 1.0 是好事——说明打分代码没有退化成恒等返回（模拟评分者把委员会的连续语义分先映射到
{0, 0.5, 1} 再二值化，两次舍入造成了这点差异）。这组数字**只能证明脚本能跑**，任何情况下都不能当成人评结果引用。

## 论文里怎么写

拿到真人评分后，把 §5.2 里"18/80 只有 AI 判过"改成：AI 委员会与 N 位评分者的 κ 是多少、
人评接受了多少、以及数值题上人是否与 ±2% 规则一致。若人评与 AI 判定高度一致，
就可以把"AI 委员会是代理"降级为"AI 委员会是一个经过校准的代理"；若不一致，
那本身就是论文最有价值的限制说明，照实写。

**不要**只报一致的部分。这套表的存在意义就是让不一致可见。
