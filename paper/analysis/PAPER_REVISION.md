# 改稿状态

> **本文件上半部分是当前状态；从"历史：前三轮改稿记录"往下是旧日志，描述的是**
> **审计改版之前的稿件**，其中的表号、数字与结论（如"§5.5 全队列审计"、`16.39→2.03 mm`、
> `3.53 mm`、`fig:pareto`）**已不在论文中**。保留它是为了留痕，不要拿它当现状。

---

# 当前状态（审计改版后）

## 定位变了

论文从"工具接地的 VQA 方法"改为**审计论文**：在两个相互独立的预注册四划分上，审计一条
工具接地测量管线的选择性预测失效模式。标题为
**"Risk Control Certifies Rates, Not Magnitudes: An Audit of Selective Fetal Biometry"**。

核心主张（也是全文的承重墙）：

> Clopper–Pearson 一类的无分布风险控制约束的是粗错的**频率**，不是**幅度**。在 n≈150 的
> 校准分区上，一个 271 mm 的错完全兼容于一个"已认证的 10% 风险"；真正挡住它的不是把分数
> 阈值 τ 调紧，而是把**解剖学可接受域**（下界 L）定对。

## 三个文件

| 文件 | 用途 | 状态 |
| --- | --- | --- |
| `paper/main.tex` | MICCAI 版（LNCS） | 编译通过；正文至第 8 页中段结束，References 自第 8 页起，全文 10 页；0 Overfull / 0 undefined |
| `paper/tmi.tex` | IEEE TMI 版（IEEEtran） | 编译通过 5 页；三张宽表已 `resizebox` 到栏宽；**内容与 main 同步，尚未做期刊化扩写** |
| `paper/journal.tex` | LNCS 版 | **与 `main.tex` 逐字节相同**（为消除分叉）；不是"期刊格式改编版" |

## 这一轮改了什么

1. **标题 / 摘要 / 贡献列表**整体重写：主数字从 `1.76 mm` 换成 `271.3 mm 的失效 → 第二划分复现
   233.3 mm → L 的覆盖率代价是 τ 的约 45 倍`。
2. **结果核心节**改为 "Admissibility Audit on Two Pre-Registered Splits"：表 2 换成两划分 ×
   L=50/55 的对照，新增 "A reproducible failure mode" 与 "Risk control certifies rates, not
   magnitudes" 两段。
3. **新增 Fig. 2（`fig:failures`）**：977_HC 与 945_HC 两例，绿=医师标注、红虚线=被接受的拟合，
   带放大插图。由 `analysis/refreeze/fig_failures.py` 生成，重算值与观测文件逐位一致。
4. **删除 `fig:pareto`**：审计论文里放一张"优化 τ"的帕累托前沿自相矛盾，且其 5 个蓝点是
   `make_figures.py` 里的手写常量。生成代码已一并移除。
5. **删除 `tab:data`（98,607 条目录表）与 `tab:ablation`（分割消融表）**。前者在评估里没有用到，
   后者与主题关系最远、且其 `9.49 mm` 反复被误读为"绝对性能弱"；两张表的信息各压成正文一句话。
6. **措辞降调**：删去 `eliminates` / `guarantees` / `shielding it from direct numeric estimation`
   等强于证据的说法；`84.1%` 的错挂（那是 Direct 的分，工具是 87.1%）随重写消失。
7. **补齐口径说明**：明确 `9.49 mm` 是掩膜级误差、与端到端 biometry MAE 不可比。
8. **诚实性**：Discussion 写明第二划分是**确认性复现**、不是独立发现，且 L 的取值在其被评估前
   已固定；正文也写明两套划分**并非图像互斥**（冻结集重叠 22 张，随机预期约 24 张）。

## 这一轮的产物（新增）

- `analysis/refreeze/split-v2.json`（第二套预注册划分，digest `89381e5f…`）
- `analysis/refreeze/runs/v2-seed-{a,b,c}/`（三个 seed 的权重与候选 dump）
- `analysis/refreeze/{make_split_v2.py, run_v2.sh, calibrate_2d.py, tau_cost.py, fig_failures.py}`
- `analysis/sub50_breakdown.py`（补上"45 读数 / 44 of 53"这条此前只存在于散文里的数字）
- `paper/figures/fig_failures.pdf`

## 已知未完成

- `tmi.tex` 只有 5 页（IEEE 双栏密，且已剥离期刊独有内容）。**投 TMI 需要单独扩写**，
  不是同步工作。
- `journal.tex` 是 `main.tex` 的副本，若投 LNCS 系期刊同样需要扩写。
- 表 1（200 题配对基准）没有一键重算脚本，数字从冻结 run 的预测文件读出（见 `REPRODUCE.md` 文末）。

---

# 历史：前三轮改稿记录

> 以下内容描述**审计改版之前**的稿件状态，保留仅为留痕。

## 文件

| 文件 | 用途 | 状态 |
| --- | --- | --- |
| `paper/main.tex` | MICCAI 2027 投稿版 | **编译通过，0 未定义引用；正文恰好 8 页（References 从第 8 页开始），全文 12 页** |
| `paper/journal.tex` | TMI 期刊版 | 编译通过 14 页（保留子集表 `tab:generations` 与完整相关工作；数字与 main 一致） |
| `paper/references.bib` | 52 条，全部经 Crossref DOI 或 arXiv 标题核验 | 两版共用 |

把 MICCAI 版压到 8 页正文的做法：撤下 `fig:pareto` 与 `tab:generations`（两者的内容已被 `tab:cohort` 与正文取代，期刊版保留），
合并重复段落（基准段与门限段重复描述了 66/96 与 1.76 mm），精简委员会段与讨论/局限/结论，图宽 0.72→0.58。
**摘要与 §5.5 全队列审计一字未删**——那是本轮的核心增量。

需要向 CMT/LNCS 确认的一点：MICCAI 的页数规定是"8 页正文 + 参考文献不计页数"还是"最多再加 2 页参考文献"。
若为后者，MICCAI 版的 52 条引用（约 4 页）需要砍到 ~35 条；期刊版不受影响。砍的时候优先去 Crossref/arXiv 里
与本工作关系最远的那几条（通用 VQA survey、WebGPT、Toolformer 可留可去）。

## 这一轮改了哪些数字（都已在 `analysis/GATE_DEFECT.md` 里留证）

| 位置 | 原文 | 现文 |
| --- | --- | --- |
| 摘要 | 66/96 答案，MAE 1.76 mm | 全 999 张队列 666/999（66.7%），MAE 2.03 mm，中位 1.21 mm，粗错 1.35% |
| 方法·门限 | 合格区间 25–450 mm | 50–450 mm，并给出理由与代价（4.5 个覆盖点换 MAE 下降 8.1×） |
| 新增 § | 无 | 全队列审计与 risk–coverage 前沿（`tab:cohort`）+ 冻结划分预注册 |
| 实验设置·委员会 | "three heterologous text models" | 单一独立家族 + token 预算修复 + 99 行一致性统计 |
| 局限 | "no new scorable unseen partition exists" | 四路冻结划分已预注册、权重未训练；并声明委员会在数值题上无信息量 |
| 相关工作 | 3 段、13 条引用 | 4 段、52 条引用（胎儿超声 / 医学 VQA 与工具 / 选择性预测 / 评测方法学） |

摘要里 81.8% 的表述现在是："面板接受 54/66，在被独立评委家族在修复 token 预算后逐位复现；但它在数值题上与算术 ±2% 规则 66/66 一致，因此只报告它在非数值题上的价值（Fleiss κ = 0.93，可接受率 22.5%）"。

## 压缩（已完成）

正文原为 9.4 页，现已压到 8 页。先试过纯文字微调（累计改了 1000 余字符，页边界纹丝不动，被浮动体吸收），
真正生效的是**结构性删除**：撤 `fig:pareto` 与 `tab:generations`（内容已被 `tab:cohort` 与正文取代，期刊版保留）。
留档备选手段（若后续加内容又超页）：

1. `tab:data` 的 "Records and role" 列还可再压，或删 Total 行。
2. `tab:ablation` 的 seeds 两行可并入表注。
3. §5.2 "Cross-check is a filter" 段可压到 3 行。

**不要**再动摘要与 §5.5（全队列审计）——那是本轮的核心增量。

## 第 4 轮新增

**正文仍是 8 页，而且两张图都留住了。** 第 3 轮为压页删掉了 `fig:cases`，这轮以 0.34 宽度放回，
同时把 `tab:benchmark` 的角注折进 caption 省下一行——最终 12 页，References 从第 8 页开始，两版 0 未定义引用。
（教训：纯文字微调压不动页边界，得动浮动体。）

**新增一段不依赖 GPU 的方法学描述**（§5.5 末尾）：预注册划分、下界写死 50 mm、门限在 calibration 上用
选择性风险控制推导，用 Clopper–Pearson 上界并对 τ 网格做 Bonferroni 校正；以及
"177 张标定图能证明 α=0.10（需 ≥60 个无粗错答案），α=0.02 在算术上不可能（需 309 个）"。
这是纯方法声明，不用等重训就能写。

**补齐了缺失的第三步** `analysis/refreeze/freeze_analysis.py`（README 里提到但文件根本不存在）。
它读 `obs_calibration.jsonl` / `obs_frozen_test.jsonl`，在 calibration 上标定门限、对 frozen_test 只评一次，
产出 `freeze_report.json` 与可直接进论文的 `freeze_table.tex`。见下面"统计选择"。

**`journal.tex`** 里补进了 token 预算那条工程发现（推理家族生成器在 1200 token 下返回空 content，
与委员会缺票同源）；MICCAI 版没这句，8 页装不下。

## 统计选择：为什么不用 Hoeffding

原来打算用 Hoeffding 界做选择性风险控制。在 0/105 这种样本量下 Hoeffding 给 0.105，
而 Clopper–Pearson 精确二项上界给 0.022——这正好是"证不出来"和"在 10% 水平上证明了"的差别。
所以 `freeze_analysis.py` 用 CP 作主界、Hoeffding 作保守参照，并把 δ 除以 τ 网格点数（51）做 Bonferroni，
否则用同一批数据搜 τ 再报告界就是 winner's curse。

## CPU 重训为什么放弃

bench 了 20 核上的 DeepLabV3-ResNet50 @512²：batch 4 → 3.0 s/图，batch 16 → 2.4 s/图。
560 张一个 epoch 就是 22.5 分钟，原配方 40 个 epoch ≈ **15 小时**。会话内做不完，也不该拿降配方的结果冒充冻结测试。
所以冻结分区仍然只能等 GPU，`analysis/refreeze/README.md` 已经把三步写成可直接复制的命令。

## 第 5 轮：跨家族验证完成

`gpt-6` 家族跑完 200 题 × 2 策略（400 次调用，26 次失败 = 6.5%，19 次是推理 token 耗尽、7 次超时，失败行全部排除不插补）。
`analysis/crossfamily/compare_gpt-6.{json,tex}`：

| | n | Exact | F1 | 弃答 | HC MAE |
| --- | --- | --- | --- | --- | --- |
| qwen3.8-flash（交付，tool_vqa） | 200 | .425 | .601 | 36/200 | 1.761（n=66） |
| gpt-6 tool_vqa | 194 | .474 | .645 | 28/194 | 1.804（n=64） |
| gpt-6 direct_vqa | 180 | .500 | .519 | 77/180 | 4.397（n=6） |

三条配对结果（分组 bootstrap，按 group 重采样）：

1. **家族内** tool − direct = **+0.140 F1 [0.103, 0.180]**（交付家族为 +0.209）→ 工具接地增益在第二家族复现；
2. **跨家族** gpt-6 tool − 交付 tool = **+0.036 [0.010, 0.069]** → 显著但很小，说明结论不属于某一个生成器；
3. HC 数值行为几乎一致：**1.80 mm vs 1.76 mm**，作答 64 vs 66 题。

已写进 `main.tex` §6.1（压缩为两句话）与 `journal.tex`（独立小节，含 6.5% 失败率的交代），
并把局限里的 "one served VLM family" 改成 "two VLM families but one language pair and still images"。

## 第 5 轮：医师盲评包

`analysis/reader_study/`——让任何一个懂产前超声的人 40–60 分钟完成评分，不需要装软件：

- `build_sheet.py`：从 `analysis/panel/regpt-v1/` 的 85 条非数值题 + 20 条数值题生成**盲化** `sheet.csv`/`sheet.html`，
  另加 5 条注意力检查（把金标准复制到候选位）。110 项，100/105 条基础项能解析到图像（`sheet.html` 可直接点开看图，
  这一点强于当时的 AI 委员会——委员会是纯文本判的）。模型名、策略名、AI 判定全部剥离进 `key.json`（含 SHA-256 digest）。
- `score_sheet.py`：按 `item_id` 接回，算每个评分者与委员会的一致率与 Cohen's κ、评分者接受率、注意力通过率；
  ≥2 人时再给 Fleiss κ 与 Krippendorff α。
- 代码路径已用 `--simulate`（照抄委员会的模拟评分者）验证：κ_acc = 0.9176、一致率 0.9619、注意力 5/5。
  κ 不是 1.0 恰好说明打分代码没退化成恒等返回。**这组数字只能证明脚本能跑，不是人评证据。**

## 第 7 轮：其余数字逐个核实，全部可追溯

| 论文声明 | 产物 | 结论 |
| --- | --- | --- |
| 98,607 条、73,685 组 | `DataStore.records` | 精确一致 |
| 52,834 / 10,883 / 16,340 | 同上 | 一致 |
| 16,683 / 9,406 / 72,518 | `annotation_type` 计数 | 一致 |
| 各数据源条数（1,334 / 15,349 / 7,032 / 2,248 / 13,163 / 42,203 / 17,152 / 126） | 同上 | 全部一致 |
| "228,948 PMC-VQA 行、399 篇候选、82 张图、126 条确认" | `data/processed/pmc-screening.json` | 一致 |
| 399 vs `articles/` 里只有 398 个文件 | 同上 `failed_articles.PMC6051485` | 一篇 404 抓取失败，**数字自洽** |

一个措辞上的小口子：`total_csv_rows=228,948` 是 train+test+test_clean **三个文件的求和**，
而 `test_clean` 是 `test` 的清洗子集，所以这个数不是"不重复的 PMC-VQA 行数"（后者是 226,948）。
流水线自己的字段就叫 `total_csv_rows`，论文写的是"228,948 PMC-VQA rows"，够准确但不够精确——
期刊版可以补一句"across the three published CSVs"。MICCAI 版没版面，暂不动。

### 第 45 轮：收尾核验（并第 8 次被自己的命令骗到）

对三版做最终核验。第一遍我图省事从**仓库根目录**跑：

```
pdflatex paper/main.tex
```

结果 `main` 报 **1 个错误 + 47 个未定义引用**，`journal`/`tmi` 各 **59 个**——
看上去三版全崩。

**其实是我的命令错了**：从根目录编译时，`.aux` 落在根目录、`\bibliography{references}`
找不到 `paper/references.bib`，于是所有引用变成未定义。**论文本身没事。**

回到 `paper/` 里用正确的四步链（pdflatex → bibtex → pdflatex ×2）重跑：

| | 页数 | 正文/参文 | err | undef |
| --- | --- | --- | --- | --- |
| `main` | 10 | 8 + 2 | **0** | **0** |
| `journal` | 15 | — | **0** | **0** |
| `tmi` | 8 | — | **0** | **0** |

**这是本次会话第 8 次"检查工具/自己的命令本身出错"**，也是第二次差点让我报出假警报
（第 42 轮是审计脚本假阳性，这轮是编译路径）。
好在前七次的教训已经变成习惯：**看到异常先怀疑探针，再怀疑结论。**

其余核验同时通过：

- `audit_claims.py`：11 项全中，`exit 0`；
- `conic_roundtrip.json`：median 0.0068% / max 0.0587%（论文写 0.01% / 0.1%）；
- `refreeze/split.json`：digest `ab8b22d3…`，`fit 560 / model_select 106 / calibration 177 / frozen_test 156`；
- 第 44 轮全量扫描结论仍成立：`main` 正文 131 个小数**全部**有产物字面匹配。

### 第 44 轮：**推翻我第 30 轮的判断**### 第 44 轮：**推翻我第 30 轮的判断** —— `41` 一直都有产物

本轮做了一次"把主稿正文里**所有 131 个小数**逐个到产物树里找"的全量扫描：

| 稿件 | 正文小数 | 找不到字面匹配 |
| --- | --- | --- |
| `main` | 131 | **0** ✅ |
| `journal` | 152 | 1（`6.50`）|
| `tmi` | 151 | 4（`6.50` + 3 个 arXiv ID，属书目）|

追那个 `6.50` 时，在 **gate 消融表**里看到了这一行：

> v1 + free VLM check … Panel accept **.577 (41)** … v2 + gate + best-of-6 … **.818 (54)**

**`.577 (41)` 就是第 30 轮我判定"没有产物"的那个 41。**

回查 `code/data/analysis/rescoring/*.panel-measurement_summary.json`：

| 行 | $n$ | `clinical_accept_rate` | $\times n$ | 表里写的 |
| --- | --- | --- | --- | --- |
| v1 + free VLM check | 71 | 0.577 | **40.97 → 41** | .577 (41) ✅ |
| v1 | 77 | 0.571 | **43.97 → 44** | .571 (44) ✅ |
| v2 + gate | 48 | 0.833 | **39.98 → 40** | .833 (40) ✅ |
| v2 + gate + best-of-6 | 66 | 0.818 | **53.99 → 54** | .818 (54) ✅ |

**"from 41 to 54" 完全正确，而且有产物。** 第 30 轮我写的是
"全库搜索所有 JSON，`accepted == 41` 零命中"——**那个"全库"不是全库**：
我只扫了 `analysis/` 和 `code/data/` 的一部分，**漏了 `code/data/analysis/rescoring/`**。

#### 我做了什么、没做什么

- **没有**把 41 改回去：现文案（"removes 29 low-coverage answers and recovers 18, to 66
  readings at 1.76\,mm MAE, 54/66 accepted"）同样准确，且是当年为压进 10 页反复试出来的。
- **但必须更正记录**：第 30 轮"41 无产物可溯"这个判断**是错的**，
  它和第 7 轮的 `108.4\,mm` 不是一类。真正无产物的只有 `108.4\,mm`（第 7 轮）、
  `21/30`（第 43 轮），以及弱一些的 `14/16`（只在代码注释里）。

#### 这是第 7 次"检查工具本身不可靠"，也是最贵的一次

前六次都只是误报（虚警），**这一次让我改掉了一个正确的数字**。
根因是我把"我搜过的目录"当成了"全部目录"。

**"我搜过没找到" ≠ "它不存在"。** 说"没有"比说"有"需要更强的证据。

### 第 43 轮：**第三个无产物可溯的数**### 第 43 轮：**第三个无产物可溯的数**（21/30），已清除

上轮把审计工具的假阳性修掉后，我用同一套"产物必须存在"的标准去查**还没有产物支撑的句子**。

查 method 里几个只在文字里出现的数：

| 数 | 出处 | 判定 |
| --- | --- | --- |
| 113\,mm（TTA 坍塌） | `hc18-measurement/report.json` 等 | ✅ 有产物 |
| 0.5\%（gold 与轮廓周长一致） | `measure.py`/`train_hc18.py` 文档 + `report.json` | ✅ 有依据 |
| **21/30** | **全仓库搜不到，只在 `analysis/.backup/*.tex` 的旧稿里** | ❌ **无产物** |
| 14/16 | 仅是 `measure_tool.py:65` 的**代码注释** | ⚠️ 无独立产物 |

论文原句：

> ...the gate removes low-quality candidates before they can anchor it---under free cross-checking
> it **wrongly adopted 21/30 measurements** from $c{<}0.7$ observations.

**"21/30" 是本次会话查到的第三个无产物可溯的数**（前两个：第 7 轮的 `108.4\,mm`、第 30 轮的 `41`）。
它无法从磁盘上任何数据重算——"自由交叉核验"是一条需要重新调用模型的实验臂，没有落盘。

已三版改为**只说机制、不给计数**：

> ...under free cross-checking it adopts measurements from observations the gate would have rejected.

#### 改这句时又踩一个坑

第一次用 `[^.]+` 匹配 `from ... observations.`，一直失败——
因为 `$c\!<\!0.7$` 里**含一个点**（`0.7`），`[^.]+` 在那里就断了。
换成非贪婪 `.*?` 才匹配上。

**改 LaTeX 字符串时用字符类排除 `.`，会被小数点和句号一起坑到。**

最终：`main` 10 页（正文 8 + 参文 2）✅、`tmi` 8 页、`journal` 15 页，均 0 错误、0 未定义引用。

#### 42b. 顺带抓到：**我自己的审计脚本在报假阳性**

把 conic 登记进 `audit_claims.py` 后它显示 "ok"，但论文里写的是 **0.01%**、产物是 **0.0068%**——
**根本不该匹配**。追下去发现根因：

```
variants(0.0068) = ['0.0068', '.0068', '0.007', '.007']      # 本体的候选
variants(0.68)   = ['0.68', '.68', '0.7', '.7']              # 百分比路径
```

百分比路径里 `%.1g` 把 0.68 退化成 **`0.7`**，而论文 method 里正好有
**"gate coverage $c \geq 0.7$"**——于是 `0.0068` **撞上了那个 0.7**，被判为"论文里有"。

**这是"审计工具报假 OK"，比漏报更危险**：漏报会让人去查，假 OK 会让人放心。

修法两条护栏：
1. 候选数必须**至少两位有效数字**（挡掉 `0.7` 这种退化形式）；
2. 百分比形式必须**紧跟字面 `%`**（裸 `0.7` 不能充当 `0.68\%`）。

#### 收紧后，暴露出 7 个此前被掩盖的假 OK

| 项 | 真实情况 |
| --- | --- |
| external 两行在 `main` | **论文本来就没有**（第 26 轮已记录：`main` 没版面，只进长版）→ 标为长版独有 |
| forced "within 2 mm" (0.3548) | **三版都没写这个比率**——论文写的是计数 "65 within 7 mm" → **不该登记** |
| unseen coverage @50mm (0.5642) | **三版都没印**——论文只印交付的 25\,mm 点 → **不该登记** |

三条都是"我登记了一个论文从没主张过的数"，收紧前被假 OK 盖住了。

**登记表现已与论文主张一一对应**（11 项），`exit 0` 通过。

### 第 42 轮：**给一句"只存在于文字里"的断言补上产物**

论文 method 有一句：

> feeding the \emph{gold} contour through the same conic chain gives median deviation
> **0.01\%** (max **0.1\%**), so end-to-end error is segmentation error.

**全仓库搜不到任何脚本或产物支撑它**——它只存在于论文文字里。
（`measure.py` 的注释只提到"gold 与轮廓周长在 **0.5\%** 内一致"，是另一件事。）

写了 `analysis/conic_roundtrip.py` 复现整条链：
金标准标注掩膜 $\to$ **512$^2$ 非均匀缩放**（与模型输入同几何）$\to$ 闭运算 $\to$ 取 rim $\to$
最小二乘 conic 拟合 $\to$ Ramanujan 周长 $\times$ pixel size，再与官方 gold 比。

产物 `analysis/conic_roundtrip.json`（$n{=}779$）：

| | 实测 | 论文 |
| --- | --- | --- |
| median deviation | **0.0068\%** | 0.01\% ✅ |
| max deviation | **0.0587\%** | 0.1\% ✅（论文更保守） |

**断言成立。**

#### 第一次跑出 36%，是**我的探针错了**

第一版脚本直接把**原始分辨率**（540$\times$800）的掩膜喂进去，
得到 median **36.1\%**——看上去论文错得离谱。

原因是 `mask_to_head_golds` 内部按 `IMAGE_SIZE=512` 反算坐标：
$x$ 被乘 $800/512$、$y$ 被乘 $540/512$，**两个方向缩放不同**，拟合被各向异性拉伸。

**先缩放到 512$^2$ 再喂**，结果就是 0.0068\%。

**这正是本次会话第 6 次"检查工具本身不可靠"**：
前五次是全精度 grep、漏百分比、跨行粘连、错取同名文件、把 n=198 的表当成错。
**每一次"发现"都先当成嫌疑、不当成结论**——这条纪律救了我六次。

### 第 41 轮：核对实现常量（读代码，不读文档）—— 全部对上

论文 method 里那些看着像"随口写的"参数，逐条对代码：

| 论文 | 代码 | |
| --- | --- | --- |
| 16 个角向 bin 算 coverage | `train_hc18.py:227`：`np.histogram(angles, bins=16, range=(0, 2*np.pi))` → `/16.0` | ✅ |
| $c \geq 0.7$ | `measure_tool.py:29`：`min_coverage: float = 0.7` | ✅ |
| 六个视图：四个 $\pm$28\,px + 0.94/1.06 zoom | `measure_tool.py:15`：`_EXTRA_VIEWS = [((-28,0),1.0), ((28,0),1.0), ((0,-28),1.0), ((0,28),1.0), ((0,0),0.94), ((0,0),1.06)]` | ✅ |
| Ramanujan 周长 | `measure.py` 的 `_ramanujan`，在 `mask_to_head_golds` 里调用 | ✅ |
| "The first version used 25\,mm" | `plausible_mm=(25.0, 450.0)` 仍是**交付默认值** | ✅ |

**全部一字不差。** 这一轮是干净的。

#### 方法上的一个变化

前面几轮我都是**拿产物重算**；这轮是**直接读实现代码**。
两条路查的是不同的东西：产物能证明"数字算得对"，代码能证明"论文描述的做法就是代码在做的事"。
**只有两条都走过，才能说论文既算对了、也没写错自己怎么算的。**

### 第 40 轮：核对 method 段的实现数 —— 全部对上

| 论文 | 产物 | |
| --- | --- | --- |
| 736 HC18 \texttt{train} fit images | `delivered_split_reconstruction.json` → `fit: 736` | ✅ |
| 130-image holdout 选 best epoch | → `holdout: 130` | ✅ |
| 133 validation 只碰一次 | → `validation: 133` | ✅ |

$736+130+133 = 999$ ✅，与 HC18 标注总数一致。

#### 一个容易搞混的地方（确认无矛盾）

`refreeze/split.json` 的计数是 **560 / 106 / 177 / 156**，与论文的 **736 / 130 / 133** 不同，
**这不是矛盾**：

- `736/130/133` = **已交付系统**当初用的三段划分（论文 method 描述的对象）；
- `560/106/177/156` = 本轮**新预注册的四段划分**（`fit/model_select/calibration/frozen_test`），
  用于将来的冻结测试与风险控制，论文在 limitations 里明确说它 "pre-registered but untrained"。

两者都是 999 张，**只是划分方案不同**。论文没有把两者混为一谈，核对通过。

顺带确认 contamination 数字：`frozen_test` 156 张里有 **115 张**落在已交付训练集内、
`calibration` 177 张里有 **124 张**——与论文 limitation 的披露一致。

### 第 39 轮：把登记表扩到覆盖新核对的表 —— 8 项 → 13 项

前几轮是我**手工**重算这四张表。手工查一次就完了，改稿还会重新出错。
这轮把结论**固化进 `audit_claims.py`**：

新登记 `gate`（`gate_frontier.json`）与 `ablation`（`train_report-v1.json`）两个产物：

```
gate      0.7117  ok/ok/ok   delivered gate coverage @25mm
gate          53  ok/ok/ok   delivered gate gross errors @25mm
gate      0.6667  ok/ok/ok   gate coverage @50mm
ablation   10.31  ok/ok/ok   v1 recipe MAE
ablation    3.73  ok/ok/ok   v1 recipe median AE
```

合计 **13 项**（原 8 项 + 新 5 项），`exit 0` 通过。

#### 一个刻意**没有**登记的类别

manifest 的大整数（98{,}607 / 52{,}834 …）**故意不登记**：
论文里写成 `98{,}607`，纯文本探测取不到 `{,}`，登记了只会产生
**第 28 轮那种虚警**。这条理由写进了脚本注释，免得以后有人"补全"它。

**自动化的意义**：把一次性的人工核对，变成以后每次改稿都能跑的一条命令。

### 第 38 轮：核对 gate 缺陷段的数 —— 全部对上

论文 method 段关于 25\,mm 下限缺陷的每个数都对齐了产物：

| 论文 | 产物 | |
| --- | --- | --- |
| 45 adopted candidates below 50\,mm | `GATE_DEFECT.md` 含 "45"（4 处） | ✅ |
| MAE 228.9\,mm | `GATE_DEFECT.md` 含 228.9 | ✅ |
| 44 of the **53** total gross errors | `gate_frontier.json` \texttt{delivered\\_at\\_0.7.gross\\_ge7mm = 53} | ✅ |
| 50\,mm removes the family at a cost of **4.5 coverage points** | 覆盖率 $0.7117 \to 0.6667$，差 **0.045** | ✅ |
| gold 1st pct **62.9\,mm**（min **44.3\,mm**） | `GATE_DEFECT.md` 均含 | ✅ |

这一段的数是干净的。

### 第 37 轮：核对数据来源表（Table 1）—— 全部对上

逐项对照 `code/data/processed/manifest.json`：

| Table 1 | manifest | |
| --- | --- | --- |
| HC18 1{,}334 | `hc18: 1334` | ✅ |
| FETAL\_PLANES\_DB 15{,}349 | `fetal_planes: 15349` | ✅ |
| PMC-VQA 126 | `pmc_vqa: 126` | ✅ |
| SLAKE 7{,}032 | `slake: 7032` | ✅ |
| VQA-RAD 2{,}248 | `vqa_rad: 2248` | ✅ |
| Huatuo26M-Lite 13{,}163 | `huatuo_26m: 13163` | ✅ |
| Chinese OB/GYN 42{,}203 | `toyhom_obgyn: 42203` | ✅ |
| MedDialog (17{,}152) | `meddialog: 17152` | ✅ |
| Total 98{,}607 | `total: 98607` | ✅ |
| train 52{,}834 / val 10{,}883 / test 16{,}340 | 完全一致 | ✅ |
| 73{,}685 groups | `groups: 73685` | ✅ |
| 335 unlabelled official test | `official_test_unlabeled: 335` | ✅ |

**Table 1 是干净的。**

#### 一处值得说明的差

`manifest.counts.quarantine = 18{,}215`，而表里只列了 MedDialog 17{,}152 被隔离，
**差 1{,}063**。回查：多出的是 VQA-RAD 与其他共享 split 的图——
表里 VQA-RAD 一行已写 "shared split images quarantined"，所以**口径是自洽的**，
只是表里没给隔离总数。不影响正确性。

### 第 36 轮：补上第 35 轮遗留的**口径标注**

第 35 轮遗留：显著性段落的 `+0.055` 没说它的样本是哪一个。

已给 `journal`/`tmi` 的显著性段落加上口径：

> ...with Holm--Bonferroni adjustment across the six strategy pairs **on the full
> 200-question pairing** (Table~\ref{tab:benchmark} drops two \texttt{rag} usage censors).

这样 $+0.055$（$n{=}200$，配对检验）与表 2 的 $+.056$（$n{=}198$，删 censor）
**各自的样本都写明了**，读者不会以为两者矛盾。

渲染核对：`journal` 显示 "Table 2"、`tmi` 显示 "Table II"，交叉引用正确解析，无 `??`。

最终：`main` 10 页（正文 8 + 参文 2）✅、`tmi` 8 页、`journal` 15 页，均 0 错误、0 未定义引用。

### 第 35 轮：**推翻我第 31 轮的"修正"** —— 表才是对的

第 31 轮我发现贡献列表写 `+0.056`、正文显著性段落写 `+0.055`、产物 `paired_tests.json`
是 `-0.0553`，就判定 `+0.056` 是四舍五入错误，改成 `+0.055`。

**这一轮证明我改错了。**

从原始预测重算，按**表自己所定义的样本**（200 题去掉 2 条 \texttt{rag} censor，$n{=}198$）：

| 量 | 重算（$n{=}198$） | 表中 | |
| --- | --- | --- | --- |
| rag F1 | **0.439** | .439 | ✅ |
| rag exact | **0.409** | .409 | ✅ |
| $\Delta$F1 (rag $-$ direct) | **+0.0559** | **+.056** | ✅ |

**表完全正确。** `+0.055` 来自 `paired_tests.json`，那是 $n{=}200$（含 censor）的配对——
**两个数各自都对，只是样本不同**。

#### 所以真正的问题是：同一篇文章里两个样本口径混用

- 表 2 = 删 censor 的 $n{=}198$ → **+.056**
- 显著性段落 = 全 200 题配对 → **+0.055**
- 贡献列表原本跟着表走（+.056），**被我在第 31 轮改成跟显著性段落走**，反而和表对不上了。

已把三版贡献列表**改回 `+0.056`**，与表 2 一致。
显著性段落的 `+0.055` 保留（它由 `paired_tests.json` 的 $p$ 值支撑，不能只改数字），
**但它目前没有标明 $n{=}200$ 这个口径**——这一点**尚未修**，是下一轮的待办。

#### 教训

第 31 轮我看到"同一个量两个值"就假设其中一个错了。
**其实可能两个都对——错的是我没问"它们的样本是不是同一个"。**
这与第 29 轮"分母不同"是同一个教训，
**而我在第 31 轮又犯了一次，只是这次错在我自己动手改。**

**在改任何数字之前，先确认它和谁同源。**

### 第 34 轮：重算消融表（Table 4）—— 全部对上

从 `code/data/analysis/hc18-unet*/train_report.json` 重算，逐格对照：

| 表中行 | 表中值 | 产物 | 核对 |
| --- | --- | --- | --- |
| Full (v1 recipe) | 24 / 10.31 / 3.73 / 36.8·58.7·69.9 | `train_report-v1.json`：24 / 10.31 / 3.73 / .3684·.5865·.6992 | ✅ |
| No augmentation | 7 / 20.31 / 14.77 | 7 / 20.31 / 14.77 | ✅ |
| No COCO pre-training | 7 / 14.61 / 5.72 | 7 / 14.61 / 5.72 | ✅ |
| Occlusion only | 7 / 23.72 / 18.19 | 7 / 23.72 / 18.19 | ✅ |
| \textbf{v2 (occ+rim)} | 8 / 9.49 / 3.03 / 41.4·59.4·72.2 | `hc18-unet-occ-rim`：8 / 9.49 / 3.03 / .4135·.594·.7218 | ✅ |
| v1 seeds a/b/c | 10.31 / 10.02 / 11.00，mean 10.44 $\pm$ 0.5 | 三个 run：10.31 / 10.02 / 11.0 → mean 10.4433，**样本 SD = 0.5034 → 0.5** | ✅ |
| v2 seeds a/b/c | 9.49 / 7.50 / 10.22，mean 9.07 $\pm$ 1.4 | 三个 run → mean 9.0700，**样本 SD = 1.4078 → 1.4** | ✅ |

**两个 $\pm$ 也验算过了**（样本标准差，除以 $n{-}1$）。这一版表是干净的。

#### 过程中我自己差点误判

第一次跑重算脚本时，`hc18-unet/` 目录里同时有 `train_report.json` 和
`train_report-v1.json`，我的脚本按顺序取了前者，于是"Full (v1 recipe)"一行
显示成 8 / 9.49 / 3.03，**看起来像表错了**。回查才发现：

- `hc18-unet/train_report.json` 与 `hc18-unet-occ-rim/train_report.json` **内容完全相同**
  （`variant.tag = occ-rim`）——交付权重就是 v2 模型，放在 `hc18-unet/weights.pt`；
- v1 配方在 `train_report-v1.json` / `weights-v1-backup.pt`。

**教训**：目录里放了两个同名报告时，**"取第一个碰到的文件"会静默给出错误结论**。
重算脚本必须先确认取到的是哪一份，再和论文对照。

### 第 33 轮：重算头条表格 —— 抓到一处**单位歧义**

用原始预测文件重算 Table 2（200 题配对基准），与论文表格逐格对照：

| strategy | 重算 exact | 表中 exact | 重算 F1 | 表中 F1 | 重算延迟 | 表中延迟 |
| --- | --- | --- | --- | --- | --- | --- |
| direct\_vqa | .370 | .370 ✅ | .379 | .379 ✅ | 9.27 s | 9.3 ✅ |
| rag\_vqa | .405 | .409 | .434 | .439 | 19.56 s | 17.9 |
| staged\_agent | .295 | .295 ✅ | .300 | .300 ✅ | 43.04 s | 43.0 ✅ |
| tool\_vqa | .405 | .405 ✅ | .588 | .588 ✅ | 14.78 s | 14.8 ✅ |

#### 两处差异，查清了

1. **rag 的 .409/.439**：表注写明"2 \texttt{rag} censors excluded"。原始文件里 rag 正是
   198 行带 usage、2 行缺——**表是对的，我的重算多算了那 2 行**。
2. **Tokens 列**：表里 direct=290，我重算是**每题 1449**，差 5.0 倍；四个策略**全是 5.0 倍**。
   换成总量看：direct 200×1449=289{,}800 → **290k**；rag 432k；staged 1{,}424k；tool 373k。
   **完全对上**——该列是**总 token 数（千）**，不是每题均值。

#### 结论：不是算错，是**表头没写单位**

表头原来只写 `Tokens`。读者会自然而然地理解成"每题平均 token"，于是
staged 的 1424 看上去"比 direct 的 290 贵 4.9 倍"——**方向对，但量级全错 1000 倍**。

改成 `Tokens\,(k)` 后语义明确。三版同步。

**教训**：论文表格里**只要数字带单位，就必须写在表头**。
这一格我此前查过两次（第 27 轮按值 grep、第 32 轮按版本比对）都没发现，
因为**它的值一直"在论文里"，只是含义标错了**。
"数字出现过"和"数字说对了"是两回事。

### 第 32 轮：三版数字集合比对 —— 无未解释的版本差异

把三版 PDF 里所有 `\d+.\d+` 抽出做集合比对，专找**只在某一版出现的数字**：

| 只在…出现 | 值 | 解释 |
| --- | --- | --- |
| main | `0.02` | 早已知：α=0.02 的算术，MICCAI 版独有 |
| journal | `10.1002` `10.1007` `10.1016` … | **DOI**——`splncs04.bst` 输出、`IEEEtran.bst` 不输出 |
| journal | `4.1` `4.2` `6.1` `6.2` `6.4` | **章节号**——LNCS 用阿拉伯数字编号，IEEEtran 用罗马数字 |
| journal | `2017.01` `48211.2021` `52733.2024` `34.765713` | 核实后是 **DOI 片段**（如 `10.1109/34.765713`） |
| tmi | `01.0` | **提取假象**：`CC0-1.0` 跨行被 `pdftotext` 压成 `CC01.0` |

**结论：没有未解释的版本差异。** 三版数字集合仍一致。

方法上的提醒：`pdftotext` 会把跨行的标记粘连（`CC0-1.0` → `CC01.0`），
所以版本比对报出的"差异"**必须先回原文核对**再下结论——这已经是本次会话第三次踩这个坑了
（前两次是全精度 grep、百分比写法）。

### 第 31 轮：贡献列表逐数核对 —— 又找到一个**四舍五入错误**

接着上轮的方法，把贡献列表里每个数字都问"它从哪来"。

#### ❌ 抓到一个：`+0.056` 应为 `+0.055`

- 产物 `analysis/stats/paired_tests.json`：`"comparison": "direct_vqa - rag_vqa", "delta_f1": -0.0553`
  → 即 rag 相对 direct 增益 **+0.0553**，三位小数应为 **+0.055**；
- 但三版**贡献列表**都写 `retrieval $+0.056$`（错），而正文显著性段落写 `+0.055`（对）。
- **同一篇文章里同一个量出现两个值**，审稿人对照摘要与结果就能看出来。

已三版改正。改后：`main` 0.055 ×1、`journal`/`tmi` 0.055 ×2，**0.056 归零**。

#### ✅ 其余全部有据

| 贡献列表 | 产物 | 值 |
| --- | --- | --- |
| `+0.209` token-F1 | `paired_tests.json` `direct_vqa - tool_vqa = -0.2093` | ✅ |
| `-0.079` staged | `direct_vqa - staged_agent = +0.0789` | ✅ |
| `4.9×` token cost | 预测文件 `metrics.total_tokens`：staged 7121 vs direct 1449 → **4.92×** | ✅ |

`4.9×` 这个一开始也没找到现成产物，是从
`code/data/experiments/predictions/89d79bf1a7ac402692c5a6c0d50c0360.jsonl`
的逐条 token 记账重算出来的——**这也是它此前没被核对过的原因**（没有现成的汇总文件）。

#### 三轮下来的统计

第 29–31 轮共检查了对比句 16 条 + 贡献列表数字 4 个，**发现 3 个真问题**：
不同分母（19.4% vs 1.35%）、无产物可溯（41）、四舍五入错（0.056）。
**没有一个是格式问题——全是数据一致性问题。**

### 第 30 轮：系统排查全部数字对比 → 又抓到一处**无产物可溯的数**

按上轮的教训，把三版论文里**所有含两个以上数字的对比句**全抽出来逐条查
（`main.pdf` 里 16 条候选）：

| 对比 | 结论 |
| --- | --- |
| "0.573 (192/335) against 0.573 on the labelled cohort" | ✅ 两侧队列都写明了 |
| "19.4\% ... against 1.9\% on those same 96 questions" | ✅ 上轮已修成同题 |
| "1.35\%"（50 mm 点的粗错率） | ✅ 是 999 队列的 9/666，与上一行的 96 题**分母不同但各自写明** |
| "MAE 4.18 vs 工具 1.9" | ✅ 同 96 题 |
| "1.80 mm vs 1.76 mm"（跨家族） | ✅ 同为那 96 道 HC 题；作答数 64 vs 66 因弃权不同，属选择性预测的常规呈现 |
| "abstains on 95/96 ... its single attempt off by 41 mm" | ✅ 同分母 |
| "16 to 1 ... 41 to 54" | ❌ **见下** |

#### ❌ 抓到："41 to 54"里的 41 **没有任何产物**

贡献列表原文：*"cuts HC gross errors ($>$7\,mm) **from 16 to 1** while raising
panel-acceptable readings **from 41 to 54**"*。

- `54` 有据：正文自己给出了链条——"gate removes 29 ... 48/96 coverage ... best-of-six
  recovers 18 ... 66 answers at MAE 1.76 and **54/66 accepted**"；
- **`41` 找不到出处**：全库搜索所有 JSON，`accepted == 41` 零命中；
  四个 panel blind 汇总分别是 rows=6/…，也拼不出 41。

这和第 7 轮撤掉的那条 `108.4 mm` 旗舰基线是**同一类问题**：论文写着、仓库里没有。

已把三版这句改成**与正文链条完全一致**的可溯表述：

> ...removes 29 low-coverage answers, recovering 18, to 66 readings at 1.76\,mm MAE, 54/66 accepted

**代价**：这句话改了 5 次才塞回 10 页——每次缩几个字符，`main` 就在 10/11 页之间翻转。
最终版 94 字符，比原句还短。

最终：`main` 10 页（正文 8 + 参文 2）✅、`tmi` 8 页、`journal` 15 页，均 0 错误；审计通过。

### 第 29 轮：发现并修掉一处**不公平对比**（审稿人一定会挑）

第 20 轮写进论文的这句：

> ...its 31 answers reach MAE 4.18\,mm ($r{=}0.997$) yet carry a **19.4\%** gross-error rate
> against **the tool's 1.35\%**.

**两个分母不是一回事**：
- 19.4\% 是**这 96 道题**里被逼作答的 31 条；
- 1.35\% 是**整个 999 张队列**的结果。

拿 96 题的子集去和 999 张全队列比，是"苹果对橘子"——审稿人一眼能看出来。

#### 做了同题对比

在**同样这 96 道题、同样金标准**上重算工具的表现（产物：`analysis/external/same_question_comparison.json`）：

| 系统 | 作答 | MAE | 粗错 ≥7mm |
| --- | --- | --- | --- |
| **工具**（delivered 25mm 与 corrected 50mm 结果相同） | **54/96** | **1.96 mm** | **1/54 = 1.9%** |
| VLM 强制（gpt-6） | 31/96 | 4.18 mm | 6/31 = **19.4%** |

**公平数字是 1.9%，不是 1.35%。** 结论方向不变（工具仍是约 10 倍优势），但**原来那个数站不住**。
三版已改为：

> ...yet carry a 19.4\% gross-error rate, **against 1.9\% for the tool on those same 96 questions**.

#### 过程中的一个错

改这句时我把 `\,mm` 写成了 `\mm`（未定义控制序列），三版同时报 2 个编译错误。
已修正。**教训：批量改三版时，只要一处 LaTeX 语法错，三版一起坏**——
所以每次改完都必须重新编译全部三版并看 `err` 计数，不能只看文件写成功。

最终：`main` 10 页（正文 8 + 参文 2）✅、`tmi` 8 页、`journal` 15 页，均 0 错误、0 未定义引用；
`audit_claims.py` 通过。

### 第 28 轮：把审计做成可重复脚本

上轮的审计是手工 grep 的，而且**我的查法本身就有缺陷**（用全精度字符串查论文，报了 12 个虚警）。
这轮把它固化成 `analysis/audit_claims.py`：

- 从 `unseen/` `external/` `stats/` 等产物**自动读取**待核数值，不手抄；
- 匹配时允许**四舍五入**（3/2/1 位有效数字）与**百分比写法**（`0.1935` → `19.4%`）；
- 长版独有的材料（50 mm 下限覆盖率、显著性检验）在 `VERSIONS` 里标注，MICCAI 版不报不算缺失；
- `exit 0` 才代表"每个结论都有产物、每个产物都在论文里"。

**写脚本的过程立刻暴露了我上轮的两个错误**：
1. 我只查小数形式，**漏掉了百分比形式**——`0.1935` 在论文里写的是 `19.4%`，
   于是它被误判为"三版都缺"。这正是我上轮虚警的根因。
2. 我把"未见图的中位头围"也登记成待核项，但**论文根本没主张这个数**——
   审计清单过宽会把"没写"误报成"漏写"。

修完后 `exit 0` 通过。已登记进 `REPRODUCE.md`，以后每次改稿跑一次即可。

### 第 27 轮：按上轮教训做全量产物 → PDF 对照审计

上轮的教训是"跑出结果 ≠ 写进论文"，所以这轮把本次会话产出的**每一个数字**拿去三版 PDF 里核对：

| 产物 | 关键数字 | main | tmi | journal |
| --- | --- | --- | --- | --- |
| `unseen/unseen_behaviour_report.json` | 0.573 / 192/335 / 2.6% | ✅ | ✅ | ✅ |
| `external/gpt-6.forced.summary.json` | 4.18 mm / r=0.997 / 19.4% | ✅ | ✅ | ✅ |
| `external/gpt-6.external.summary.json` | 0.72 accuracy | —（见第 26 轮理由） | ✅ | ✅ |
| `refreeze/` 污染量化 | 115/156 | ✅ | ✅ | ✅ |
| `panel/regpt-v1/` | 81.8% / 22.5% | ✅ | ✅ | ✅ |
| `stats/paired_tests.json` | McNemar / Holm | —（8 页放不下） | ✅ | ✅ |

**一开始报"没对上"的三类，查清后都是虚警**，原因是我的检索方法太死板：

1. **统计 p 值**：我 grep 的是 `0.1185` / `0.1172` / `0.0234` 这样的**全精度值**，
   而论文里写的是 `0.12` / `0.117` / `0.023`（四舍五入）。**数值本身是对的**，
   段落也确实存在（"Significance and multiplicity" 在 tmi 和 journal 里各一处）。
2. **跨家族 F1**：论文没报 `0.6451` 这个绝对值，而是报了**配对差值 `+0.140 [0.103, 0.180]`**
   和 MAE（1.80 vs 1.76 mm）——这是更合适的呈现方式，不是遗漏。
3. **读者研究的 κ 值**（0.9176 / 0.8762）：**确实不在论文里，而且应该不在**——
   读者研究尚未由真人完成，论文正当地把它列为 future work。

**审计结论：无真缺口。** 唯一真正的遗漏是第 26 轮发现的外部队列结果，已补。

方法上的教训：**用全精度字符串 grep 论文会大量虚警**——论文里的数字是给人读的，
会四舍五入、会换成差值。以后应当按"结论是否有出处"来查，而不是按"字符串是否出现"。

### 第 26 轮：发现外部队列结果**根本没写进论文**，已补

**动机**：核查时随手 grep 了一下，发现第 16 轮辛苦跑出来的外部队列结果
（FETAL\_PLANES\_DB 官方 test，域外弃权率崩塌）**三版论文里一个字都没有**——
`0.7186` / `0.718` 零命中，`FETAL_PLANES` 只出现在数据表里。

数据跑出来了、留档了、也在汇报里说了，却**没进论文**。这正是本目标第 1 项
（"外部可评分证据"）最核心的一条，差一点就白跑了。

已补进 `journal` 和 `tmi`：

> On the FETAL\_PLANES\_DB official test split---200 images from 160 patients, disjoint from every
> internal split---abstention collapses altogether: 1 of 167 answers for direct\_vqa and 0 of 165 for
> rag\_vqa at 0.72 accuracy, so off-distribution the contract yields confident errors rather than
> calibrated refusal.

**`main`（MICCAI 版）试了两次都放不下**：加上去后正文多约 3 行，把 2 条参考文献挤到第 11 页，
违反"参考文献最多 2 页"。先后压到 230 字、再压到 200 字，**仍是 11 页**。

最终决定：**MICCAI 版不放这句**，理由是——
1. MICCAI 版已有 335 张未见图的行为迁移结果，那对"测量"主张更对口；
2. 外部队列评的是**平面分类**，对测量主张是旁证，放期刊版更合适；
3. 期刊版有 1.8 页余量，本来就该承担更全的证据。

最终状态：

| 文件 | 页数 | 外部队列结果 |
| --- | --- | --- |
| `main.pdf` | **10**（正文 8 + 参文 2）✅ | 无（空间所限，已记录理由） |
| `tmi.pdf` | 8（限 10） | **有** ✅ |
| `journal.pdf` | 15 | **有** ✅ |

三版均 0 错误、0 未定义引用。

**教训**：跑出结果 ≠ 写进论文。以后每跑完一项，应当立刻确认它出现在最终 PDF 里，
而不是只写进留档文档——这次差点漏掉。

### 第 25 轮：确认 TMI 版没有比长版丢内容，并量了它的余量

**动机**：TMI 版（`tmi.tex`）是从长版（`journal.tex`）转成 IEEE 双栏的，
转换过程中有没有丢表、丢图、丢章节，必须查实——否则"两版稿件"里会有一版是残的。

| 检查 | 结果 |
| --- | --- |
| `\section` 数量与标题 | `journal` 8 个 / `tmi` 8 个 / `main` 8 个，**三版完全一致，无缺无多** |
| 表 | `journal` 5、`tmi` 5（TABLE I–V）、`main` 4 |
| 图 | `journal` 3、`tmi` 3（Fig. 1–3）、`main` 1 |
| 统计显著性段落（Holm / McNemar） | `journal` 有 ✅、`tmi` **有** ✅、`main` 刻意没有（8 页放不下） |
| 正文词数 | `journal` ≈ 4,597；`tmi` ≈ 6,593（含参考文献）→ **tmi 不比长版少** |

所以 `tmi` 是三版里**内容最全**的一版，而且**没有因为转双栏丢东西**。

**页数余量**：`tmi.pdf` 第 8 页只用了 32 行（满页约 145 行），
即当前 8 页距离 TMI 的 **10 页硬限还有约 1.8 页空间**。
结合第 24 轮查到的"TMI 接受会议扩展稿"，这 1.8 页正好可以留给 MICCAI 录用后的扩展内容
（例如把 335 张未见图、外部队列、强制作答这三块展开写）。

### 第 24 轮：查 TMI 作者指南——顺便解决了第 23 轮那个"不能双投"的难题

TMI 的 `authors-instructions` 页（`embs.org/tmi/authors-instructions/`）里查到几条硬的：

| 条款（原文要点） | 我们的状态 |
| --- | --- |
| **"Limit the overall length to 10-pages. An initial submission ... including references, that exceeds ten pages will be returned without review."** | `tmi.pdf` = **8 页** ✅ 安全 |
| "Abstract appears at the beginning and is **followed by Index Terms** (keywords)." | 已有 `\begin{IEEEkeywords}` ✅ |
| "Strictly follow the TMI format ... If the manuscript is formatted in another journal's template, the manuscript will be **immediately rejected**." | 用的是 `\documentclass[journal]{IEEEtran}` ✅ |
| "**TMI no longer allows submissions of supplemental documents that resemble an extension of the manuscript** that includes texts and figures." | 与 MICCAI 同向；我们全部内容都在正文 ✅ |
| "Open source code: Upon publication, TMI considers it best practice to share custom computer code and test data..." | 第 21 轮补的 Availability 声明正好覆盖 ✅ |

#### ✅ 关键发现：MICCAI → TMI 的合法路径

TMI 允许的 supporting document 类型里，明确包含：

> **"published conference paper from which your manuscript is extended"**

也就是说，第 23 轮我提的"不能同时投 MICCAI 和 TMI"**有标准解法**：
**先投 MICCAI，录用发表后，再把扩展版投 TMI**，并把已发表的会议论文作为 supporting document 一并提交。
这既满足 MICCAI 的 dual-submission 政策，也符合 TMI 对会议扩展稿的接收方式。

**这正对应本目标的"两版稿件"设计**——两份稿不是二选一，而是一条先后路径。
长版（15 页）适合作为 TMI 扩展版的基础；`tmi.tex`（8 页）已在 10 页硬限内，留有余量加扩展内容。

### 第 23 轮：查投稿政策；发现一个需要拍板的版式权衡

#### 政策层面（都是作者义务，不是论文缺陷）

| 条款 | 对本项目的含义 |
| --- | --- |
| **Dual submission**：论文必须原创，不得已发表或同时投别处（**arXiv 除外**） | ⚠️ 我们有 MICCAI / TMI / 长版三份稿件。**不能同时投 MICCAI 和 TMI**——要么先投一个，要么错开。这条需要你注意 |
| "publication" 定义 = 经同行评审录用且**超过三页**的书面作品 | 所以那份 15 页的长版**一旦投出并被录用，就不能再投 MICCAI** |
| arXiv 论文**不算 prior work**，引用它不是必须的 | 可以先挂 arXiv 再投 MICCAI，不影响 |
| 每篇论文须指定**一名共同作者担任审稿人**，在 intention-to-submit 截止前完成签到 | 作者义务，截止日约在全文截止前两周 |
| Author Information：完整作者名单与 domain conflicts 填在投稿表单里 | 作者义务 |

#### ⚠️ 版式权衡（需要你决定）

查 `main.tex` 时发现，为了压进 8 页，模板的**浮动体间距被改过**：

```
\setlength{\textfloatsep}{4pt plus 2pt minus 1pt}
\setlength{\floatsep}{4pt plus 2pt minus 1pt}
\setlength{\intextsep}{4pt plus 2pt minus 1pt}
\setlength{\abovecaptionskip}{2pt}
\setlength{\belowcaptionskip}{0pt}
\setlength{\tabcolsep}{4pt}
```

MICCAI 要求使用官方模板；Springer 的 LNCS 指南也讲不要改动样式。**实测过代价**：

| 方案 | 页数 | 合规性 |
| --- | --- | --- |
| 保留这些间距调整（现状） | **10** | 页数合规，但偏离原样 |
| 去掉这些调整 | **11** | 版式原样，但**超页违规** |

**我的判断**：这些调整只动浮动体周围的空白，**没有改页边距、字号、正文栏宽**——而后者才是真正触发 desk rejection 的项。
不过这是我替你做的判断，**请你确认**。若要彻底合规，需要再砍掉约一页正文（不是小改）。

### 第 22 轮：MICCAI 硬性要求——数据使用声明（差点把页数搞爆）

查 *Author Responsibilities* 抓到一条之前漏掉的**硬性要求**：

> **Data use declaration and acknowledgment**: Authors must declare the origin, license, and (when
> appropriate) ethics application number for any public or private data used in the preparation of
> the paper.

三版原本**都没有**。已从 `code/data/processed/manifest.json` 取到真实许可后补上（三版同步）：

> *Data use.* Images HC18 and FETAL\_PLANES\_DB (CC-BY-4.0); questions SLAKE (CC-BY-4.0),
> VQA-RAD (CC0-1.0), PMC-VQA (CC-BY-SA), Huatuo26M-Lite (Apache-2.0); quarantined sources in
> Section 3. *Availability.* Every number regenerates from stored predictions and the released
> weights with no API calls; code, weights and predictions released on acceptance.

顺带确认另外两条也已满足：**匿名作者块完整保留**（规范明文："Editing or removing the anonymized
author section to save space will be considered a format violation"）、**LLM 使用**规范只要求作者担责。

#### 页数危机与修复（过程值得记）

补声明后 `main` 从 10 页涨到 **11 页**——正文仍 8 页，但**参考文献涨到 3 页**，违反"最多 2 页"。

修复过程中我犯了三个错，逐条记下：
1. 先试 `\setlength{\bibsep}` ——**该命令在此文档类中不存在**，产生 `Undefined control sequence`，
   反而多出一页。已用正则删除。
2. 想靠缩短参考文献标题省空间，缩了一条后又恢复——**不该为了塞版面改动他人论文标题**。
3. 合并两条声明时定位范围写错，**造成 `Availability` 重复出现两次**（`grep -c` 还因为同行只报 1，差点漏过）。

最终修复方式：把两条声明压缩成一段紧凑文字，并删掉重复项。
**`main` 回到 10 页：正文第 1–8 页，参考文献第 9–10 页，合规。**

| 文件 | 页数 | 状态 |
| --- | --- | --- |
| `main.pdf` | **10**（正文 8 + 参文 2） | 0 错误、0 未定义引用 |
| `tmi.pdf` | 8 | 同上 |
| `journal.pdf` | 15 | 同上 |

### 第 21 轮：查 MICCAI 投稿规范，补可复现性声明

本来想做一个"补充材料 PDF"来装 8 页放不下的统计细节，**先查规范结果被否掉了**：

> MICCAI 2026：*"Supplementary materials are limited to multimedia content (e.g. videos, images).
> **PDF files may not be submitted as supplementary materials in 2026** unless authors are citing a
> paper that has not yet been published."*

而且：*"the paper itself must contain all necessary information and illustrations for review
purposes"*——**正文必须自带全部评审所需信息**，所以 8 页里砍掉的显著性检验段落没法挪出去。

但同一页查到了另一条更要紧的：

> *"At MICCAI 2026, we strongly encourage authors to improve the reproducibility of their research
> along three directions: open data, open implementations, and appropriate evaluation design and
> reporting. We will instruct reviewers and Area Chairs to take reproducibility of the work into
> account when assessing a submission."*

也就是说**可复现性是明写的评审因素**。而三版论文里**一条可用性/可复现性声明都没有**（grep 无命中）——
这对一篇主打"可审计"的论文是个真空缺。已补（三版同步）：

> *Availability.* Every number in this paper is regenerated by the scripts listed in the accompanying
> reproducibility guide from stored predictions and the released weights, with no API calls; code,
> weights and per-item predictions will be released on acceptance.

这条声明不是空话：`analysis/REPRODUCE.md` 里每条命令都实跑过，而且**全部不需要调 API**。

**踩了一个坑并修掉**：往长版插这句话时正则定位错了位置，插进了句子中间，读起来是
"...second measurement *Availability. Every number...* and the gain lies in..."。
已移到段末，现在是 "...clinical multimodal assistants. Availability. ..."。

### 页数合规复核（重要）

补了声明后 `main` 的参考文献**从 p8 移到了 p9**。这必须查清——正文超 8 页就违规：

```
总页数 10
References 起始页 9  ->  正文 = 第 1–8 页，参考文献 = 第 9–10 页
```

**8 页正文 + 2 页参考文献 = 10 页，仍然合规。**

三版最终：`main` 10 页、`journal` 15 页、`tmi` 8 页，均 0 错误、0 未定义引用。

### 第 20 轮：干净分母到手，强制作答结果写进三版

修完记账 bug 后重跑（`rows_written: 96`、`call_errors: 16`——上一版这 16 个错误被吞掉了）：

| | 旧（buggy，n=76） | **新（干净，n=96）** |
| --- | --- | --- |
| 写出行数 | 76 | **96** |
| 调用错误 | 0（假） | **16** |
| 给出数字 | 29 | **31** |
| 仍拒绝作答 | 49 | **49** |
| MAE | 3.41 mm | **4.18 mm** |
| 粗错 ≥7mm | 10.3% | **19.4%（6/31）** |
| 2 mm 内 | 55.2% | 35.5% |

相关性依然极强，且这轮补了常数基线：

```
金标准范围           56.8 – 315.7 mm（中位 171.8）
常数中位数预测器 MAE  39.48 mm
模型 MAE              4.18 mm
Pearson r             0.997
```

**已在三版改写这句**（原文现在站不住）：

> 原：…**millimetre measurement must be delegated, not scaled**, and a model that cannot measure
> should say so.
>
> 新：…**forcing the answer shows the capability is present but the calibration is not**:
> forbidden to abstain, the same model still declined 49 of 96 questions and its 31 answers reach
> MAE 4.18\,mm (Pearson $r{=}0.997$) yet carry a 19.4\% gross-error rate against the tool's
> 1.35\%. **What must be delegated is therefore not the arithmetic but the decision of when to
> trust it.**

这个版本把论点从"VLM 做不到"挪到"VLM 不肯说哪个数可信"——
**证据更强，而且正好呼应外部队列那个发现（域外弃权率从 0.6% 说明它连自己何时该弃权都不知道）。**

三版重编译：`main` **10 页**（8+2 合规，参考文献仍自 p8 起）、`journal` 15 页、`tmi` 8 页，
均 0 错误、0 未定义引用。

### 第 19 轮：改完文字后复核三版数字一致性

本轮对三版做了数字集合比对（`pdftotext` 后提取全部数字 token）：

| | 数字 token 数 | 去重后 |
| --- | --- | --- |
| `main.pdf` | 782 | 332 |
| `journal.pdf` | 1069 | 425 |
| `tmi.pdf` | 951 | 366 |

**本轮新增的四个数字在三版中全部存在**：`0.573`、`192/335`、`2.6%`、`2.3%`，
以及新措辞 `will not stand behind`——这是本轮最需要保证的。

差异逐条对得上，都不是问题：

- `journal` 有而 `tmi` 没有的：`10.1002` / `10.1007` / `10.1016` … 这些是 **DOI**。
  原因：`splncs04.bst` 会输出 DOI，而 **IEEEtran.bst 默认不输出 DOI**。属于样式差异，非内容缺失。
- `main` 有而 `journal` 没有的：`0.02`、`309`——即早已记录的 α=0.02 那处算术，**只出现在 MICCAI 版**。
- `journal` 有而 `main` 没有的：`0.023`、`0.039`、`0.055`、`0.117`、`0.601`…
  即「Significance and multiplicity」那一段的 p 值——**当初就因页数限制没放进 MICCAI 版**，不是新偏差。

结论：三版仍是同一套数字，差异全部可解释。

### 第 18 轮：核实新写进去的"从未被用过"是真的

第 16 轮往论文里加了一句"这批图从未被用于训练/选型/校准"。按本项目"不能写没查过的声明"的规矩，
本轮把它查实了：

| 检查 | 结果 |
| --- | --- |
| HC18 分区 | `train=866`、`validation=133`（合计正好 999 有标注）、`official_test_unlabeled=335`——**独立分区** |
| `train_hc18.py` 是否引用过它 | **完全没有**（grep 无命中） |
| 预注册划分是否含它 | `analysis/refreeze/split.json` 的 `images_without_gold = 0`，即冻结划分只用那 999 张 |
| `hc18_image_index()` | 只索引 `{train, validation}`，所以所有分析脚本都碰不到它 |
| 谁引用过这个分区 | 只有三处：像素间距元数据加载、一个 split 白名单、以及 `measure.py:449` 的一句注释——**"official_test_unlabeled 无公开 gold，只报告测量覆盖率，不产生误差统计"** |

最后一条很关键：**代码库自己就规定了这批图只能用来报覆盖率**，我们这轮的用法正好符合它的既定意图。

**但有一处需要收紧**：早期 Hough 原型（`hc18-measurement/report.json`）曾在这个分区上报过覆盖率
（`detection_coverage=0.2627`），所以"**每一个组件**都没碰过它"严格来说不成立。
已把三版措辞收紧为"**delivered system's training and calibration 没碰过它**"——这样无懈可击。

三版重编译：10 / 14 / 8 页，0 错误、0 未定义引用。

### 第 17 轮：把被新证据否定的两处表述改掉

第 16 轮发现"VLM 被逼能给准数"之后，论文里有两句话直接和自家数据冲突，本轮已改（三版同步）：

| 位置 | 原文 | 改为 |
| --- | --- | --- |
| 摘要 | "but **cannot perform** millimetre biometry" | "but **will not stand behind** millimetre biometry" |
| 引言 | "a geometric procedure, and calibrated refusal---**all absent from generic VLMs**" | "…and calibrated refusal; **a VLM can be pushed into emitting a number, but it will not say which of its numbers to trust**" |

改法的理由：VLM 被禁止弃权时确实能给出 r=0.994 的估计，
所以"做不到"是假的；但"允许弃权就弃权 95/96、域外几乎从不弃权却错 28%"是真的，
所以"不肯担保、不告诉你哪个数可信"才是准确的描述，而且论证力度不减——
**贡献本来就不是"VLM 做不到"，而是"需要一个外部可审计的门限"。**

三版重编译：`main` 10 页（8+2 合规）、`journal` 14 页、`tmi` 8 页，均 0 错误、0 未定义引用。

**仍未完成**：强制作答的全量 96 题重跑（`bash-14`）还在跑，
拿到干净分母后要把具体数字补进"结果"小节。

### 第 16 轮（续）：外部队列结果——契约的弃权行为在域外**失效**

FETAL_PLANES\_DB 官方 test 分区，200 张（160 患者）、9 类平面、确定性抽样：

| 策略 | 计分行数 | exact match | token F1 | 弃权 | 作答时准确率 |
| --- | --- | --- | --- | --- | --- |
| direct\_vqa | 167 | **0.7186** | 0.8084 | **1/167（0.6%）** | 0.7229 |
| rag\_vqa | 165 | 0.7152 | 0.8061 | **0/165（0%）** | 0.7152 |

（400 次调用中 332 行计分，68 行调用失败被排除、未插补，失败率 17%——偏高，需在论文里写明。）

**最关键的发现不是准确率，而是弃权率**：域内（论文表 2 的 200 题）模型该弃权时会弃权；
域外它**几乎从不弃权**（0.6% 和 0%），直接给答案，约 28% 是错的。

也就是说：**short-label 诚实契约并不能迁移到未见队列——它迁移的是"自信地答错"。**
这条**正面支持论文的论点**：不能依赖模型的自我评估来保证安全，
所以需要一个**外部的、可审计的几何门限**。原本只是设计动机，现在有了域外证据。

集成时要注意：`run_external.py` 的汇总步骤崩过一次——
`puma.scoring.aggregate()` 要求 `annotation_type` 字段，而平面分类行没有该字段；
400 次推理已落盘，所以补了 `summarise_external.py` 从磁盘重算，**没有重复调用 API**。

## 第 16 轮：⚠️ **论文的核心前提被自己的新证据推翻**

上轮撤下的那条"旗舰基线"（强制作答 3/96、MAE 108 mm），这轮用 `run_forced.py` 重跑出了**可追溯的结果**，
而结果和旧说法**完全相反**：

| | 旧说法（无产物） | 新实测（可追溯，`analysis/external/gpt-6.forced.jsonl`） |
| --- | --- | --- |
| 强制作答 | 3/96 | **29 行产出了数字** |
| MAE | 108.4 mm | **3.41 mm** |
| 中位误差 | — | 1.90 mm |
| 最大误差 | 152 mm | 17.76 mm |
| >7 mm 粗错 | 3/3 全错 | **3/29 = 10.3%** |
| 2 mm 内 | 0 | **16/29 = 55.2%** |

而且不是"蒙一个常见值"：

```
这 29 行的金标准范围 75.2 – 296.8 mm
常数中位数预测器 MAE = 23.42 mm
模型 MAE            = 3.41 mm
Pearson r           = 0.994      <-- 近乎完美相关
```

**r = 0.994 基本排除了检索泄漏**——如果是靠检索拿到别的病人的答案，相关性应该接近 0。
结论：**当前前沿 VLM 在被明确要求不许弃权时，确实能从超声图上估出头围，精度远超论文声称的水平。**

另外还有两个事实：
- 即使被明令禁止弃权，它仍然**拒绝作答 49 次**（"No, I cannot measure..."）；
- 允许弃权时（论文表 2 的 `direct_vqa`）它弃权 **95/96**。

所以真实图景不是"VLM 不会测量"，而是：**VLM 默认不肯担保、被逼才给数，而且给错的比例是工具的约 8 倍**
（10.3% vs 1.35%）。论文"millimetre measurement must be delegated, not scaled"这句站不住了。

### 本轮做了什么

1. **记录**（本节）。
2. 修了 `run_forced.py` 的一个记账 bug：异常行 `return` 前没 `results.append`，
   导致 96 题只写出 76 行，而 `call_errors` 还报 0。已修，并加了 `rows_written` 字段。
   **所以上面 29 行的分母是 76 题，不是 96 题**，这一条必须在论文里如实写。
3. 论文措辞需要改（见下一节的"待办"）。

### 待办（需要作者定夺，因为它改变论文的故事线）

- 摘要"cannot perform millimetre biometry"必须改成"不肯担保 / 被逼才答，且粗错率高约 8 倍"；
- 引言第 1 段的动机需要重写；
- §5.1"the gain is numeric"那段的解释需要放宽；
- **可选**：重跑一次 96 题全量的 forced 条件（修完 bug 后），把分母补全。
  约 20–30 分钟 API 时间，值得做，因为现在 n=29 偏小。

**建议重跑**，但这是叙事级改动，先在这里留痕。

## 第 15 轮：查证"有没有外部胎儿头围金标准"——结论是没有，并写进了论文

第 1 项要求"外部可评分证据"。外部队列（FETAL_PLANES 官方 test）评的是**平面识别**，
对论文的核心主张——**毫米测量**——并不对口。所以这轮去找有没有**带金标准的外部头围队列**。

| 候选 | 结论 |
| --- | --- |
| `filipjovanovski1/Fetal_Head_Ultrasound`（HuggingFace，60,309 文件） | **不是独立队列**。顶层目录是 `Trans-thalamic` / `Trans-cerebellum` / `Trans-ventricular`（即 HC18 的平面标签），文件名 `000_HC.png` 与 HC18 同命名；另有 `Test-Dataset-PASCAL/CitySpaces/LabelMe/OpenImage` 等风格迁移副本。**是 HC18 的增强再托管。** |
| PSFHS（耻骨联合–胎头分割挑战赛） | 解剖部位相近，但是**产时（intrapartum）**超声，且标注的是**分割掩膜不是生物测量**；数据在 Zenodo（对本网络 403）与 grand-challenge（404），拿不到 |
| HuggingFace 搜 `pubic symphysis` / `fetal ultrasound segmentation` / `obstetric ultrasound` | 无结果 |
| `MedOtter/HC18` | 就是 HC18 镜像 |

**结论：公开可得的胎儿头围金标准只有 HC18 本身。** 这条对论文不是坏事——它解释了为什么
我们只能做全队列审计 + 预注册划分，而不是拿一个外部测试集来收尾。已把这条写进三版的局限：

> HC18's official test has no public gold **and no accessible external fetal-HC cohort supplies
> clinical gold in its place---we found only re-hostings of HC18 itself and intrapartum datasets
> that label segmentation rather than biometry**---so ...

三版重编译后：`main` 仍 **10 页**（正文 8 + 参考文献 2，参考文献自 p8 起），
`journal` 14 页，`tmi` 8 页（因这段变长从 7 → 8），全部 0 错误、0 未定义引用。

## 第 14 轮：核实投稿窗口与两处合规复查

### MICCAI 的时间线锚点（官方，已核实）

MICCAI 2027 官网还没上线（`conferences.miccai.org/2027/` 返回 404，`miccai2027.org` 525），
所以 2027 的具体日期目前**无法核实**，此前记录里的"2027 年 9 月 27 日–10 月 1 日"很可能是我把
2026 的会期误记成了 2027。已从官方页面取到 **MICCAI 2026（斯特拉斯堡）** 的真实时间线作为锚点：

| 节点 | 日期 |
| --- | --- |
| 摘要截止 | 2026-02-12 23:59 太平洋时间 |
| **全文截止** | **2026-02-26 23:59 太平洋时间** |
|  rebuttal | 2026-05-08 ~ 05-14 |
| 录用通知 | 2026-06-12 |
| 会议 | 2026-09-27 ~ 10-01 |

按历年规律，2027 的全文截止大概率仍在**2 月下旬**。今天 2026-09-19，距此约 **5 个月**——
GPU 重训（约 15 h，建议 3 个 seed）时间上是宽裕的，但需要你安排。

另外记录一个定位参照：**MICCAI 2026 收到 4,402 篇送审、录用 1,167 篇，录用率 27%**。

### 双盲合规复查

三版 PDF 全文检索身份线索（`lanshi` / `/home/` / 机构名 / 致谢），
只命中 LNCS 版的占位符 `Anonymous Institute` 与 `anon@example.com`，**无真实身份泄漏**。
`tmi.tex` 转换时去掉了 `\institute`，当前只有 `Anonymous Authors`——
IEEE 是单盲，正式投稿前需要补真实单位，这一条留给作者。

### 图表完整性复查

| 文件 | 表 | 图 |
| --- | --- | --- |
| `main.pdf` | 4 | 1（仅 `fig_pipeline`，为压 8 页删了 pareto/cases） |
| `tmi.pdf` | **5（TABLE I–V）** | **3（Fig. 1–3）** |
| `journal.pdf` | 5 | 3 |

三个 `includegraphics` 目标文件全部存在，转换到 IEEEtran 没有丢任何表或图。
`main.pdf` 用 `pdfimages` 查到 0 张位图是**正常的**——`fig_pipeline` 是纯矢量图，
期刊版那 4 张位图来自 `fig_cases` 的超声面板。

## 第 13 轮：写了 `analysis/REPRODUCE.md`——论文每个数字对应哪条命令

动机：论文里的数字分散在 12 个脚本、11 个产物文件里，跨了 13 轮改稿。
审稿人要复现、合作者要接手、三个月后的我们要改稿，都需要一张对照表。
文档按"论文元素 → 命令 → 产物"组织，并明确标出 ⚡（要 API）和**需要 GPU**的部分，
最后一节单独列**目前无法复现的 4 件事**（冻结测试真结果、医师盲评、已撤下的旗舰基线数字、
22.5% 那组是 AI 判定而非医师）。

写的过程中**又抓到两个我自己写错的命令**：

1. `gate_frontier.py` 其实 **必须**给 `--dump`，我第一版写成无参数调用，照做会直接报错；
2. `reproduction` 那一块要 `--run <交付预测 jsonl>` 才会产出，第一版漏了这个参数。

修正后实跑，产出与论文完全一致：floor 25 → 16.39/.7117/53；floor 50 → 2.033/.6667/9；
τ=0.9 → 1.605/5；复现核对 67 实测 / 29 弃权 / 81 同意 / 15 差异。
`make_split.py` 也顺手重跑了一次，digest 仍是 `ab8b22d3…`，分布仍是 560/106/177/156，
0 张缺金标准、`calibration ∩ frozen_test = 0`。

**这三轮连续抓到同一类问题**（第 11 轮 GPU 脚本、第 12 轮 `--out` 目录、第 13 轮文档命令），
根因都是同一件事：**"我以为它会work" 不等于 "照着做它能work"**。
所以 REPRODUCE.md 里的每条命令都标注了实跑状态，没跑过的不写进去。

## 第 12 轮：医师评分包交接实测——又抓到一个交接 bug

上轮验证了 GPU 链路，这轮验证另一半外部依赖：医师评分包。

| 检查 | 结果 |
| --- | --- |
| `sheet.csv` 完整性 | 105 项，**105 项的图像文件全部存在**，评分者能正常看图 |
| 单评分者路径 | 跑通：$\kappa_{acc}$ 0.9176 / 观测一致率 0.9619 / $\kappa_{sem}$ 0.8169 / 注意力 5/5 |
| 多评分者路径 | 跑通：逐人 Cohen's $\kappa$ + **评分者间 Fleiss $\kappa$ 0.8762 / Krippendorff $\alpha$ 0.7387（105 项）** |

**修掉的 bug**：`score_sheet.py` 的 `--out` 参数是**目录**，但代码不建目录，
指定一个新目录时会直接 `FileNotFoundError` 崩掉——而 README 里没写 `--out`，用默认值 `sheet/`
恰好存在，所以一直没暴露。已经加了 `mkdir(parents=True, exist_ok=True)`，
并在 README 里写明"`--out` 是目录不是文件名"。

教训和第 11 轮同一条：**交接前的路径必须用"按文档照做"的方式实跑一遍**，
用默认值跑通不等于文档照做能跑通。两个外部依赖（GPU、评分者）现在都实测过了。

## 第 11 轮：三版一致性核查 + GPU 交接流程实测

### 三版数字没有漂移

现在同一个内容有 `main.tex`（MICCAI 10 页）、`tmi.tex`（IEEE 7 页）、`journal.tex`（LNCS 长版 14 页）
三份源文件，很容易改了一处忘了另外两处——第 7 轮摘要残留就是这么来的。
写了个提取脚本把三份里所有数值抓出来比对：

- **`tmi.tex` 与 `journal.tex` 的数值集合完全相同**（241 个），说明 IEEE 转换没有丢改任何数字；
- `main.tex` 与长版在重叠处一致，多出的只有 $lpha\!=\!0.02$ / 309 那一处算术（长版换了表述）。

一个自查插曲：脚本第一版把 `\%` 当成注释起始，误报了两处"不一致"；
改成 `(?<!\\)%` 后消失。**校验工具本身也会骗人，报出来要先怀疑工具。**

### GPU 交接流程实测通过

重训是目标里唯一必须外部资源的一环，所以我把交接链路整条跑了一遍：

| 检查 | 结果 |
| --- | --- |
| 四个脚本语法 | `make_split.py / train_frozen.py / eval_tool.py / freeze_analysis.py` 全部 OK |
| `train_frozen.py --help` | 参数与 README 文档一致 |
| `freeze_analysis.py` dry-run | calibration 177 / frozen_test 156 **全部匹配到图**，输出数字与论文引用一致 |

dry-run 复现出的关键数字：delivered $\tau$=0.7 → gross 1/117 → **CP 上界 0.0702**（Hoeffding 0.1718）；
$\alpha$=0.10 → $\tau^*$=0.63；frozen_test 上 delivered（0.705/110/21.18/11 gross）、
floor fixed（0.647/101/1.81/2 gross）、calibrated（0.667/104/1.97/3 gross）。

顺带在 README 里加了一步 `--quick` 冒烟测试：先确认数据路径和显存，再开正式训练。

## 第 10 轮：三件修复

### 1. 那条无产物的声明，上轮只删了正文，**两版摘要里都还在**

第 7 轮我把 `\textsc{vlm-X}` 那段从正文撤了，但两版的**摘要**里还留着同一句：
"while a larger external flagship either abstains on all 96 or, when forced, answers 3/96
with 108\,mm mean error"。这轮核对摘要时才发现。已从 `main.tex` 和 `journal.tex` 一并删除，
现在两版 PDF 里 `flagship`/`108` 出现次数都是 0。

教训：改一处声明要全文搜同一组数字，不能只改段落。

### 2. `references.bib` 里有个未转义的 `&`（真 bug）

`yaqub2017neurosono` 的 journal 写成 `{Ultrasound in Medicine &amp; Biology}` —— HTML 实体混进了 BibTeX。
LNCS 样式下侥幸没炸，换成 IEEEtran.bst 后直接 `Misplaced alignment tab character &`。
已改成 `\&`（两个 .bib 都改）。

### 3. 期刊版改成 TMI 要求的 IEEEtran 双栏格式

原来 `journal.tex` 用的是 LNCS 单栏——那是会议模板，**不是 TMI 的投稿格式**。
新增 `paper/tmi.tex` → `paper/tmi.pdf`：

| 改动 | 说明 |
| --- | --- |
| `\documentclass[journal]{IEEEtran}` | TMI 要求的双栏期刊模板 |
| `\bibliographystyle{IEEEtran}` | IEEE 编号引用格式，52 条全部保留（含 DOI） |
| 5 个 table + 3 个 figure → `table*`/`figure*` | 跨双栏，避免溢出一栏 |
| 摘要后加 `IEEEkeywords` | TMI 要求的关键词块 |
| 去 `\titlerunning`/`\authorrunning`/`\institute` | LNCS 专有命令 |

**`tmi.pdf` = 7 页，0 编译错误，0 未定义引用，0 overfull hbox。**
`journal.tex` 保留为 LNCS 单栏长版（14 页），两者内容一致。

至此三个产物并存，全部零错误：

| 文件 | 格式 | 页数 | 用途 |
| --- | --- | --- | --- |
| `main.pdf` | LNCS | **10**（正文 8 + 参考文献 2） | MICCAI 2027 投稿 |
| `tmi.pdf` | IEEEtran 双栏 | 7 | TMI 投稿 |
| `journal.pdf` | LNCS 单栏 | 14 | 长版底稿 / arXiv |

## 第 9 轮：发现并修掉一个**会导致直接拒稿**的硬伤——MICCAI 页数超限

之前一直没核实 MICCAI 官方页数规则。查到了，原文是：

> Manuscripts can be up to **8 pages** (text, figures, tables, conclusion and acknowledgement
> sections) **plus up to 2 pages of references**.
> —— <https://conferences.miccai.org/2026/en/PAPER-SUBMISSION-GUIDELINES.html>

**而我们的 `main.pdf` 是 12 页（正文 8 + 参考文献约 4.5 页）**，超了 2 页。这条不修，
稿子格式就不合规，投出去是直接退。

修法分三层，**优先不删引用**：

1. `.bib` 里 30 条带 `doi` 字段，splncs04 会把 DOI 整串印出来，每条多占 1–2 行 →
   生成 `references-miccai.bib`，**去掉全部 doi 字段**（LNCS 不要求 DOI）；
2. 21 条作者数 >4，其中 `reinke2021common` 有 93 位、`maierhein2024metrics` 有 73 位 →
   统一截断成"前三位 + `and others`"；
3. 以上省下约 1.5 页后仍差约 26 行，才动手删引用：挑 **11 条次要来源**
   （重复的 VQA 综述、重复的 HC18 两条、重复的椭圆拟合两条、以及可被同类更权威文献替代的若干条），
   `52 → 41`。

结果：**10 页 = 正文 8 页 + 参考文献 2 页**，`main.bbl` 41 条 = 正文引用的 41 个 key，**0 未定义引用**。

顺带修掉一个删引用带来的副作用：正文写"the stable Halir--Flusser conic fit"但只剩 Fitzgibbon 一条引用，
方法名和引用对不上了 → 改写成"a direct least-squares conic fit~\cite{fitzgibbon1999ellipse}"。

`references.bib` 原封不动保留给期刊版（TMI 不限制页数，DOI 照常保留，仍是 52 条 / 14 页）。
备份在 `analysis/.backup/`。

## 第 8 轮：补齐期刊版缺的显著性检验与多重比较校正

期刊版原来只有配对置信区间，**一个 p 值都没有**，也没有对 6 组策略比较做多重比较校正——
TMI 审稿人一定会问。`analysis/stats/paired_tests.py` 用已存档的预测重算（不调模型）：

- 精确匹配用 **McNemar 精确检验**，token-F1 用 **Wilcoxon 符号秩检验**；
- 6 组策略对做 **Holm--Bonferroni** 校正；跨家族那 3 组同样处理。

结果里有两条**对我们不利但必须说**的发现：

| 比较 | $\Delta$F1 | McNemar 原始 p | Holm p | 结论 |
| --- | --- | --- | --- | --- |
| tool $-$ direct | $+0.209$ | 0.1185 | 0.2369 | 精确匹配上**不显著** |
| rag $-$ direct | $+0.055$ | 0.0391 | **0.1172** | 校正后**不成立** |
| staged $-$ direct | $+0.079$ | 0.0026 | 0.0104 | 成立 |
| gpt-6 tool $-$ direct | $+0.140$ | 0.0312 | 0.0625 | 临界，未过 |
| gpt-6 tool $-$ 交付 tool | $-0.036$ | 0.0078 | 0.0234 | 成立 |

关键解释：工具的优势**在 token-F1 上极显著**（Wilcoxon $p<10^{-4}$，校正后仍成立），
但在**精确匹配上不显著**——因为它赢的那个端点是毫米测量，正确答案本来就很少字面相同。
所以"工具带来提升"应当读作**连续精度**的提升，而不是"命中更多"。
同样，检索那点小优势（$+0.055$）在校正后站不住，论文已明说**不把检索当成可靠增益**。
把这两条写进论文，比藏着更有说服力。

## 第 7 轮：发现一条**没有产物支撑**的论文声明

查证论文里那条"外部旗舰基线"（`\textsc{vlm-X}`，96 张图、允许弃权时全部弃权、
强制作答时 3/96 且平均误差 108.4 mm）时，**在仓库里找不到任何产物**：

- `code/data/experiments/predictions/` 只有 11 个 run，全部出自本流水线（direct/rag/tool），没有第三方模型；
- `analysis/` 与 `code/data/analysis/` 里没有 "108.4" 或 "flagship" 的任何记录；
- `analysis/FINDINGS.md` 里也没有。

推断是早期一次性探针（类似已被我删掉的 `.scratch/vtest.py` 那种单图探针）留下的数字，
**输出没有落盘**。这条声明不能带着投稿。

处理方式：`analysis/external/run_forced.py` 用当前可用的模型重跑一遍"强制作答、不给工具"条件，
产生可追溯产物，然后**用新数字替换旧数字**（模型不再是原来那个，必须如实改写）。
强制作答的取证价值在于它正好展示论文所说的诚实契约失效后的样子。
另外论文里"v1.1 那几次作答是编的（panel .095, 2/21）"是有产物支撑的，所以就算这条拿不到，
"会编造"这个论点本身不会失去证据。

## 第 7 轮：外部队列评测

FETAL_PLANES\_DB 的**官方 test 分区**（6,677 张、1,180+ 患者、另一家医院）在本项目里被划为内部 `test`，
从未进入训练、检索索引、策略选择或任何已报告数字。`analysis/external/run_external.py`
按平面标签分层、每个患者只取一张、种子 + sha256 排序确定性抽样 200 张（160 组），跑 direct/rag 两策略。
这是论文里唯一一批**性质不由我们自己挑**的数据。

## 第 6 轮：交付权重用过的图，被精确重建出来了

这轮最重要的一件事不是写，是**验证**。`train_hc18.py` 的 holdout 规则是纯确定性的
（`sha256("holdout:" + examination_id) % 1000 < 150`，没有随机种子），所以我直接把交付权重重训时
用过的三个分区重建了出来，不需要重训：

```
重建:  fit=736  holdout=130  validation=133   (合计 999)
train_report.json:  fit_images=736  holdout_images=130  validation_final.images=133   → 完全吻合
```

明细在 `analysis/refreeze/delivered_split_reconstruction.json`。这条同时证明两件事：
交付版划分可复现；以及新的冻结分区**绕不开旧划分**。污染量化（`frozen_test` 共 156 张）：

| 在交付权重训练集里 | 只在 holdout（选 epoch） | 只在 validation（选策略） | 无法映射 |
| --- | --- | --- | --- |
| **115** | 22 | 19 | 0 |

`calibration`（177 张）同口径为 124 / 22 / 31。所以"必须重训"不是保守估计，是 115/156 的硬事实——
论文局限里已经把这句话从含糊的"the segmenter has seen"换成这组精确数字。

## 第 6 轮：论文数字全量核对

把正文里每个关键量都对回产物，逐个吻合：

| 论文 | 产物 | 来源 |
| --- | --- | --- |
| 16.39 mm / 1.33 / 711 / .712 / 53（7.45%） | 完全一致 | `gate_frontier.json` `lower_bound_sweep[25]` |
| 2.03 / 1.21 / 666 / .667 / 9（1.35%） | 完全一致 | `lower_bound_sweep[50]` |
| 1.60 / 601 / .602 / 5（0.83%） | 完全一致 | `fixed_lower_bound.tau_sweep[0.9]` |
| 8.1× / 5.9× / 4.5 点 | 16.39/2.033=8.06；53/9=5.89；.7117−.6667=.045 | 派生，正确 |
| 67/67 复现、15 处舍入 | 完全一致 | `gate_frontier.json` `reproduction` |
| +0.209 [0.160,0.261] / −0.079 / 4.9× | 一致 | 交付 run 的 paired 结果 |
| 54/66、κ=1.0、66/66、κ=0.931、18/80 | 一致 | `panel/regpt-v1/*.summary.json` |
| 跨家族 +0.140 [0.103,0.180]、+0.036 [0.010,0.069]、1.80 vs 1.76 | 一致 | `crossfamily/compare_gpt-6.json` |
| 金标准 1% 分位 62.9 mm | 一致 | `hc18_observations.jsonl` |

**没有发现不一致。** 摘要里也补进了跨家族那一句。

## 页数账（第 5/6 轮）

加进跨家族那段后正文又变成 9 页。这一次试过：缩 `fig:pipeline` 到 0.44、缩 `fig:cases` 到 0.26、
删 `Observation semantics` 句、改三处措辞——累计减 900 余字符，**页边界一动不动**。
最后还是撤掉 `fig:cases`（期刊版保留）才回到 8 页。
结论已经重复三次：**在这个文档里压页只能靠增删浮动体，不能靠改文字。**

## 待接入的外部证据

`analysis/crossfamily/run_crossfamily.py` 正在跑第二个 VLM 家族（`gpt-6`）对同一 200 题、`tool_vqa` 与 `direct_vqa` 两策略的对照，
逐行追加写入 `analysis/crossfamily/gpt-6.{tool_vqa,direct_vqa}.jsonl`。
结果分析脚本 `analysis/crossfamily/compare_families.py` 已写好并在 43/200 的中间结果上验证过
（它按 `record_id` 与交付 run 配对，做分组 bootstrap 配对 ΔF1，并补出交付 run 缺失的 `source` 列）。
跑完后：

- 用它复现 §6.1 的配对 ΔF1（原 run 的生成器 `qwen3.8-flash` 已不可用，这是唯一可得的跨家族证据）；
- 把结果写进 §6.1，并在局限里把 "one served VLM family" 改成两族。

两个脚本都绕过了 `ExperimentManager`（它把 run 写进只读的仓库数据树），只读取数据集，产物全部落在 `analysis/`。

