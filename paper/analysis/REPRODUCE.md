# 复现指南：论文里每个数字对应哪条命令

面向审稿人、合作者，以及三个月后的我们自己。

**本文档已按改稿后的论文（审计定位）重写。** 论文从"工具接地 VQA 方法"改成了"在
两个预注册划分上审计选择性测量的失效模式"，表与节都换过了：旧的"表 5 冻结划分""§5.5 风险控制"
以及 999 全队列 replay 的三行数字**已不在论文中**。下面每一行都对应**当前**论文里的元素。

约定：

- `PAPER` = `puma_paper/`，`ROOT` = PUMA 仓库根（`code/` 是指向 `../PUMA` 的软链）
- Python 一律用仓库虚拟环境：`PAPER/code/pipeline/.venv/bin/python`
- 所有产物写在 `PAPER/analysis/` 下，**不改动 `code/` 仓库**
- API 调用需要 `code/.env` 里的 `PUMA_API_KEY`；标 ⚡ 的条目会花钱和时间

---

## 一键核对：论文数字 ↔ 产物（`analysis/audit_claims.py`）

```bash
code/pipeline/.venv/bin/python analysis/audit_claims.py     # exit 0 = 全部对得上
```

它做两件事，对应本项目真实发生过的两类事故：

1. **论文里的数字必须有产物**——曾经有一条 `108.4 mm` 的"旗舰基线"，论文里写着，仓库里查无此物；
2. **产物必须出现在论文里**——外部队列跑了一小时、写进了交接文档，却在三版 PDF 里一个字都没有。

判定时允许四舍五入与百分比写法（`0.1935` 可以印成 `0.194` 或 `19.4%`），也允许定小数写法
（`0.0702` 印成 `0.070`）。报 `MISSING` 是提示去人看，不是证明没有。

改稿后已重做登记表：移除了论文**故意删掉**的项（999 replay 的覆盖率行、被删的 `tab:ablation`
的中位数、sub-50 mm 的 MAE），并新增了审计一节的全部数字（`refreeze/tau_cost.json`、
`refreeze/runs/fig_failures.json`、`sub50_breakdown.json`）。当前状态：**全部通过，exit 0**。

## 当前论文的元素 ↔ 命令

| 论文元素 | 命令 | 产物 |
| --- | --- | --- |
| **表 2** 冻结表（两划分 × L=50/55/70 六行） | `code/pipeline/.venv/bin/python analysis/refreeze/tau_cost.py` | `analysis/refreeze/tau_cost.json` |
| **§5.3** τ 维度覆盖率代价（19.0 / 12.1 点） | 同上 | 同上 |
| **§5.3** 校准分区 CP 上界（L=50: 0.070–0.097；L=70: 0.099/0.057/0.085） | 同上 | 同上 |
| **Fig. 2** 失效案例图（977 / 945） | `code/pipeline/.venv/bin/python analysis/refreeze/fig_failures.py` | `paper/figures/fig_failures.pdf`、`refreeze/runs/fig_failures.json` |
| **§5.3 首段** 全队列缺陷句（45 读数 / 44 of 53 粗错） | `code/pipeline/.venv/bin/python analysis/sub50_breakdown.py` | `analysis/sub50_breakdown.json` |
| **表 1** 配对基准块（Direct/Retrieval/Staged/Tool VQA，单 run） | `code/pipeline/.venv/bin/python analysis/benchmark_table.py` | `analysis/benchmark_table.json` |
| **表 1** 交付 run 块（tool 臂，含修正下界） | 同上 | 同上 |
| **表 1** 离线确定性重放块（L=25 / L=50） | 同上 | 同上 |
| **表 1** 的 $p$ 值与 Holm 校正 | `python analysis/stats/paired_tests.py` | `analysis/stats/paired_tests.json` |
| **§5.4** 分割质量（9.49 / 3.03 / 10.31 …） | 读训练报告 | `code/data/analysis/hc18-unet-occ-rim/train_report.json`（v2）、`hc18-unet/train_report-v1.json`（v1） |
| **§5.4** 强制作答（4.18 mm / 19.4%） | ⚡ 读已存汇总 | `analysis/external/gpt-6.forced.summary.json` |
| **§5.4** 外部 plane 题（exact match 0.72） | ⚡ 读已存汇总 | `analysis/external/gpt-6.external.summary.json` |
| **Discussion** 335 张无标注行为检查（0.573） | 读已存报告 | `analysis/unseen/unseen_behaviour_report.json` |
| **Fig. 1** 流程示意图 | `PYTHONPATH=code/pipeline code/pipeline/.venv/bin/python paper/make_figures.py` | `paper/figures/fig_pipeline.pdf` |
| **Method** conic 链路断言（0.01% / 0.1%） | `code/pipeline/.venv/bin/python analysis/conic_roundtrip.py` | `analysis/conic_roundtrip.json` |
| **§5.3** 全队列 replay（背景审计） | `python analysis/gate_frontier.py --dump analysis/hc18_observations.jsonl --run code/data/experiments/predictions/983641605e394c9f90adc2643c04e4db.jsonl` | `analysis/gate_frontier.json` |
| 原始划分重建与污染量化（115/22/19） | `python analysis/refreeze/make_split.py` | `analysis/refreeze/delivered_split_reconstruction.json` |

### 一条只能靠跑脚本、不能靠比对文字验证的断言

```bash
code/pipeline/.venv/bin/python analysis/conic_roundtrip.py
```

论文 method 说"金标准轮廓过同一条 conic 链，median deviation 0.01%、max 0.1%"。这句话**没有任何
现成产物**，所以 `audit_claims.py` 无法用文字比对验证——论文报的是**刻意放松的界**
（实测 0.0068% / 0.0587%），文本探测看不见。

**注意**：掩膜必须先缩放到 512²。直接喂原始分辨率会得到约 36% 的偏差——那是探针的各向异性拉伸，
不是发现。

## 划分、训练与评估

两套预注册划分、BatchNorm 尾批修复、以及为什么必须有第二套划分，全部写在
**`analysis/refreeze/README.md`**，此处不重复。摘要：

- **v1 = split 1**：`make_split.py` → `split.json`（digest `ab8b22d3…`，560/106/177/156）
- **v2 = split 2**：`make_split_v2.py` → `split-v2.json`（digest `89381e5f…`，577/121/149/152）
- 两条链都是：训练 3 个 seed → `eval_tool.py` 导出全部候选 → `freeze_analysis.py` 冻结分析
- **v2 一条命令跑完**：`bash analysis/refreeze/run_v2.sh`（GPU，约 1 小时；CPU 上每 seed 十几小时）
- **联合 (L, τ) 校准**：`calibrate_2d.py v2-seed-a v2-seed-b v2-seed-c`

## 文末说明：哪些数字没有"一条命令"

诚实起见，列清楚：

1. **表 1 的来源 run 现在明写在题注里，并有重算脚本。** 这张表**不是单一 run 支撑的**：
   前四行（四个策略臂）来自四臂交错 run `89d79bf1`——只有那个 run 含 direct/retrieval/staged，
   所以配对检验只能用它；第五行来自交付 run `98364160`，该 run 只有 tool 臂，故单独成块、
   其 plane 列不与上面四行配对；最后两行是同一批已存候选的离线确定性重放（无语言模型）。
   `analysis/benchmark_table.py` 从预测文件、run 记录与 `hc18_observations.jsonl` 重算全部格子。
   $p$ 值与 Holm 校正仍由 `stats/paired_tests.py` 产出。
2. **`sub50_breakdown.py` 与 `tau_cost.py` 是新补的**：论文里"45 读数 / 44 of 53"原先只存在于
   `GATE_DEFECT.md` 的散文里，`gate_frontier.json` 并不按测量大小拆分粗错；审计一节的全部数字
   此前只在内联计算里出现过。这两个脚本把"论文数字 ↔ 产物"这条链补完整。
3. **`runs/dryrun/` 不是证据**（用整队列 dump 冒充分区的链路演练），见
   `refreeze/runs/dryrun/NOT_EVIDENCE.md`。
