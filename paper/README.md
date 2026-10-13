# 论文复现脚本（`puma_paper/analysis` 的版本化副本）

本目录是论文工作区 `puma_paper/` 的**脚本与说明**副本，拷贝日期 2026-10-12，内容逐字节相同、未做任何修改（除本 README 与 `MANIFEST.sha256`）。产物、数据与稿件本体都不入库。

纳入规则：`analysis/` 下的**文本类文件全部入库**（脚本、README、审计与改稿记录）；二进制、数据、权重、稿件本体不入库。论文工作区不是版本库，脚本与决策记录只存在于磁盘上；把它们放进仓库，这条复现链才可以被审计、被回溯。

## 目录映射

| 仓库路径 | 论文工作区路径 |
| --- | --- |
| `paper/analysis/**` | `puma_paper/analysis/**` |
| `paper/make_figures.py` | `puma_paper/paper/make_figures.py` |
| `paper/figures/gen_svg.py` | `puma_paper/paper/figures/gen_svg.py` |

`MANIFEST.sha256` 是拷贝时 39 个文件的逐文件 sha256（不含本 README）；在工作区里 `sha256sum -c MANIFEST.sha256` 可检查副本是否已与工作区漂移。

## 运行前提

脚本按**工作区布局**解析路径：`<workspace>/{analysis,paper,code}`，其中 `code` 是指向本仓库的软链（`puma_paper/code -> ../PUMA`）。因此：

- 把本仓库检出为 `puma_paper/code`，脚本放在 `puma_paper/analysis/`，稿件放在 `puma_paper/paper/`；
- 数据是必需的，但**不在本仓库**（`data/`、`artifacts/`、`storage/` 都在 `.gitignore` 里）：`data/processed/records.jsonl`、`data/experiments/{predictions,runs}/*`、`data/analysis/*/weights.pt`、`data/raw/hc18/`；
- Python 用 `code/pipeline/.venv/bin/python`；部分步骤需要 GPU。

逐条命令与「论文每个数字对应哪条命令」的对照表见 [`analysis/REPRODUCE.md`](analysis/REPRODUCE.md)；划分与训练细节见 [`analysis/refreeze/README.md`](analysis/refreeze/README.md)。克隆本仓库但缺数据时，这些脚本能读出方法与判定口径，但算不出数字。

## 已核验（2026-10-12）

- `analysis/audit_claims.py` exit 0：登记的 35 个值在 `main`/`tmi`/`journal` 三版都出现。
- 从 HEAD 代码 + 冻结数据重算，6 个确定性产物与工作区里的冻结副本逐字节一致：`benchmark_table.json`、`sub50_breakdown.json`、`refreeze/tau_cost.json`、`gate_frontier.json`、`conic_roundtrip.json`、`refreeze/runs/fig_failures.json`（后者仅在 CPU 路径一致，见下）。
- 论文方法段逐条对应仓库实现：`deeplabv3_resnet50-contour-v2`（`pipeline/puma/measure_tool.py:13`，训练见 `pipeline/puma_data/train_hc18.py`）、512×512 非等比缩放与回映射、BCE+Dice、v2 的 rim-weighted BCE 与声影遮挡增广、Halir–Flusser 直接最小二乘椭圆拟合、Ramanujan 周长 × pixel spacing、16 角分箱完整度 `c`（`train_hc18.py:228`）、门限 `c>=0.7` 与量程 `(25.0, 450.0) mm`（`measure_tool.py:29`）、4 个 ±28 px 平移 + 2 个 0.94/1.06 缩放视图（`measure_tool.py:15`）、四态观测 `measured`/`abstained`/`error`/`unavailable`（`measure_tool.py:170-177`）。

## 已知偏差

1. **协议版本**：论文正文与 `data/experiments/runs/*.json` 记录的是 `puma-v1.4`；仓库 HEAD 的 `pipeline/puma/agent.py` 已声明 `puma-v1.5`（提交 `e5f7269`，2026-09-30，重写 system prompt：注入加固、答案形态规则、新增 `parse_status`）。用 HEAD 重跑基准**不会**复现 v1.4 那批生成；论文描述的是冻结 run，不是 HEAD 代码。
2. **`refreeze/fig_failures.py` 会重跑分割模型**，因此产物与设备相关：CPU 得 `recovered_hc_mm=51.65`（与冻结产物一致），CUDA 得 `51.61`。论文印 51.7 / 52 mm，0.04 mm 的差不动结论。
3. **`audit_claims.py` 的登记表不是全覆盖**：委员会 `κ=0.931`（80 行非数值响应）只写在 `analysis/PANEL_AUDIT.md` 的正文里，没有机器可读产物可登记。

## 未纳入本目录（留在未版本化工作区）

| 文件 | 原因 |
| --- | --- |
| `analysis/writing_review_20260921/**`（4.6 MB） | 带日期的旧稿快照：`original/` 是改稿前的稿件与插图（二进制），本仓库不收稿件本体 |
| `analysis/bench_infer.py` | 硬编码了已失效的绝对路径（`/home/lanshi/...`），且不在复现链上 |
| `*.json` / `*.jsonl` / `*.pt` / `*.log` / `paper/**/*.pdf` / `paper/**/*.png` | 产物、权重、原始语料与出图成品；脚本可重建，不入库 |

工作区脚本一旦改动，请重新拷贝并重算 `MANIFEST.sha256`，否则两份副本会静默分叉。
