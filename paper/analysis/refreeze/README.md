# 冻结测试协议（pre-registered，两套划分）

对象：论文 Results 里 "Admissibility Audit on Two Pre-Registered Splits" 一节，以及 Discussion
中关于可接受域（admissibility region）与方法学结论的全部数字。

> **当前论文引用的是两套划分。** `split.json`（v1，digest `ab8b22d3…`）是论文的 **split 1**；
> `split-v2.json`（v2，digest `89381e5f…`）是 **split 2**，一次确认性复现。v1 已经被评估过，
> 所以 v2 既是为了复现，也是因为 v1 的冻结集已经"被看过"——任何在看过冻结集之后才决定的参数，
> 都不能再声称是一次性评估。

## 为什么必须重训

HC18 的 999 张标注图在原协议里已经全部消耗：**736 fit / 130 模型选优 / 133 策略选优**，三者并集
就是全部，不存在"既没训练过也没选优过"的图；官方 test 的 335 张没有公开金标准。要拿到干净测试
分区，只能重新划分 + 重训。

## 交付权重的划分已精确重建（不是估计）

原训练脚本的 holdout 规则纯确定性，没有随机种子：

```python
examination = record["provenance"].get("examination_id", path.name)
sha256(("holdout:" + examination).encode()).hexdigest()[:8] -> int -> % 1000 < 150
```

作用域是 **app split == "train" 的 866 张**（不是全部 999 张）。重建结果
`fit=736 / holdout=130 / validation=133`，与 `train_report.json` 完全吻合。

⚠️ **必须用 `examination_id`，不能用文件名。** HC18 里 335 张无标注官方测试图与标注图
**有 218 处 basename 重名**（如 `130_HC.png` 同时存在于 `training_set/` 与 `test_set/`）。
按文件名 join 会静默串号：实测会把 v1 冻结集的污染数从 **115 算成 121**。

重建结果见 `delivered_split_reconstruction.json`：**v1 冻结集 156 张中有 115 张**
（fit 115 / holdout 22 / validation 19）落在交付权重的开发过程里。所以 v1 自身也需要重训，
这正是两套划分都各训了三个 seed 的原因。

## 两套划分

| | v1 = split 1 | v2 = split 2 |
| --- | --- | --- |
| 生成脚本 | `make_split.py` | `make_split_v2.py` |
| seed 常量 | `puma-refreeze-v1:` | `puma-refreeze-v2b:` |
| digest | `ab8b22d3…` | `89381e5f…` |
| fit / model_select | 560 / 106 | 577 / 121 |
| calibration / frozen_test | 177 / 156 | 149 / 152 |
| run tag | `seed-{a,b,c}` | `v2-seed-{a,b,c}` |
| 训练 seed | 20260909 / 10 / 11 | 同左 |

分区比例固定 58 / 12 / 15 / 15，由 `sha256(seed + examination_id)` 确定性分桶。

v2 的 seed **只按分区均衡**挑：候选里它让四个分区都落在标称值 2.4 张以内
（577/121/149/152 对 579/120/150/150），选择时没有看任何模型结果。准则写在
`make_split_v2.py` 的注释里。该脚本**写 `split-v2.json`，不碰 `split.json`**，
所以 v1 的产物始终可复现。

### 两套划分之间的关系（论文已如实交代）

- 它们从同一批 999 张里独立抽取，**不是图像互斥**：v1 与 v2 的冻结集有 **22 张重叠**
  （随机预期约 24 张）。
- 每个 split **内部** `calibration ∩ frozen_test = 0`。
- 真正成立的性质：**每个 split 的冻结集只被该 split 自己训练/选优/标定出来的权重打分，且只碰一次。**
- v2 是在 v1 的失效被发现**之后**注册的，是**确认性复现**而非独立发现；在 v2 上检验的
  `L` 取值（50/55/70）在 v2 训练与评估之前就固定在 `calibrate_2d.py` 的网格里。

## ⚠️ BatchNorm 尾批崩溃（换种子复现必踩）

`train_frozen.py` 的 DataLoader 现在带条件 `drop_last`：

```python
drop_last = len(fit) % args.batch == 1
```

不加这行时，**只要 fit 分区大小 ≡ 1 (mod batch)，每个 epoch 最后一个 batch 只剩 1 张图，
DeepLabV3 的 ASPP 里 BatchNorm 直接抛错**：

```
ValueError: Expected more than 1 value per channel when training,
            got input size torch.Size([1, 256, 1, 1])
```

v1 的 fit=560 恰好被 batch=8 整除，从未暴露；v2 的 fit=**577 = 576 + 1**，而 577 对任何整除
576 的 batch size（2/3/4/6/8/12…）余数都是 1，一跑就崩。**对 v1 该表达式恒为 False，
已发表结果逐比特不受影响。**

## 门限如何"从工程调参升级为有标定依据"

`freeze_analysis.py` 在 `calibration` 上做选择性风险控制：对 τ 网格（0.50–1.00，步长 0.01）
逐个计算经验风险与覆盖，取满足风险 ≤ α 的最小 τ，并报告有限样本上界。三个细节决定这个界有没有意义：

1. **用 Clopper–Pearson 精确上界，不用 Hoeffding。** 0/105 这种小样本下 Hoeffding 给 0.105，
   精确二项上界给 0.022——这正是"证不出来"与"在 10% 水平上证明了"的差别。Hoeffding 作为保守参照一并输出。
2. **对网格做 Bonferroni 校正。** 用同一批数据搜阈值再报告界会犯 winner's curse，所以默认把 δ
   除以网格点数，代码里是 `grid_delta`。
3. **下界 L 也要标定，而且它比 τ 重要。** v1/v2 的结果都是：τ 的标定在数值上几乎不改变工作点
   （两个 seed 的标定行与固定行逐位相同），而真正挡住 271 mm / 233 mm 那类灾难的是 L。
   `calibrate_2d.py` 因此把 L 与 τ 放在一张网格上联合标定。

## 执行

可复现性最强的一环是**导出候选、事后施加门限**：`eval_tool.py` 落盘每张图的**全部**环分量
（单视图 + 触发时的 6 视图回退），门限与下界都事后施加。同一份 dump 因此既支持在校准集上定门限，
也支持对冻结集只评一次。

### v1 链（split 1）

```bash
cd <PUMA 仓库>
uv sync --project pipeline --extra cv

# 0) 冒烟（3 epoch，确认路径与显存）
uv run --project pipeline --extra cv python ../puma_paper/analysis/refreeze/train_frozen.py \
    --split-json ../puma_paper/analysis/refreeze/split.json --tag smoke --seed 0 --quick

# 1) 三个 seed（需要 GPU；CPU 上每 seed 十几小时）
for s in "seed-a 20260909" "seed-b 20260910" "seed-c 20260911"; do set -- $s
  uv run --project pipeline --extra cv python ../puma_paper/analysis/refreeze/train_frozen.py \
      --split-json ../puma_paper/analysis/refreeze/split.json \
      --tag $1 --seed $2 --epochs 40 --occlude --rim-weight 3.0
done

# 2) 导出候选（每个 tag 两次）
for tag in seed-a seed-b seed-c; do for part in calibration frozen_test; do
  uv run --project pipeline --extra cv python ../puma_paper/analysis/refreeze/eval_tool.py \
      --tag $tag --partition $part
done; done

# 3) 冻结分析（纯 CPU，几秒）
for tag in seed-a seed-b seed-c; do python ../puma_paper/analysis/refreeze/freeze_analysis.py --tag $tag; done
```

### v2 链（split 2，确认性复现）

```bash
bash analysis/refreeze/run_v2.sh      # 冒烟 -> 三 seed -> 导出 -> 冻结分析 -> 联合校准
```

只写 `runs/v2-*`。实测在 RTX 5060 Ti 上每 seed 约 20 分钟（40 epoch，约 29 s/epoch）。

### 联合 (L, τ) 校准与那个 271 mm 的失效

```bash
code/pipeline/.venv/bin/python analysis/refreeze/calibrate_2d.py v2-seed-a v2-seed-b v2-seed-c
```

在 16×51=816 点的 (L, τ) 网格上做 Clopper–Pearson 风险控制（α=0.10，Bonferroni
δ=0.10/816≈1.2e-4），复用 `freeze_analysis.py` 的 `pick/select/score/cp_upper`，方法学与论文一致。

论文引用的全部审计数字由下面这个脚本一次性复算并落盘：

```bash
code/pipeline/.venv/bin/python analysis/refreeze/tau_cost.py     # -> tau_cost.json
```

覆盖：冻结表在 L=50/55/70 下的六行、τ 维度的覆盖率代价（split 1 = 19.0 点，split 2 = 12.1 点）、
以及六个校准分区的 CP 上界（L=50 时 0.070–0.097，全部认证）。该 JSON 也是
`analysis/audit_claims.py` 用来核对"这些数字确实进了 PDF"的产物。

## 失效案例图

```bash
code/pipeline/.venv/bin/python analysis/refreeze/fig_failures.py   # -> paper/figures/fig_failures.pdf
```

两个面板复现被接受的那个假圆环。**注意 977_HC.png 的候选来自 `0,0,1.06` zoom 回退视图**：
`eval_tool.py` 在视图帧里拟合、只把周长除以 scale——纯平移不改变周长，所以**报出的 HC 是对的**，
但**中心会偏 |size−512|/2/scale 个视图像素**（这两张图约 22 个源像素），照那个约定直接画椭圆会
飘在环外。`fig_failures.py` 精确反投影了 `dump_observations.shift_crop`。脚本会打印重算值，
应与 `obs_frozen_test.jsonl` 的 `selected` 逐位一致（977 → 53.32 mm / c=0.75，945 → 51.65 mm / c=0.875）。

## 报告纪律

- `runs/<tag>/freeze_report.json` 与 `freeze_table.tex` 是论文数字的来源；`summary_*.json` 是速览。
- 门限一律事后施加在 dump 上，**不要在导出阶段就把门限烤进产物**，否则同一份 dump 无法同时支持
  标定与一次性评估。
- 冻结集只评一次；任何在看过冻结集之后才决定的参数都必须重新冻结——v2 就是这么来的。
- `runs/dryrun/` 是代码链路演练（用整队列 dump 冒充分区），**不是证据**，见 `runs/dryrun/NOT_EVIDENCE.md`。

## 通过判据

- `frozen_test` 上的作答率、MAE、中位、>7 mm 错答数与 calibration 标定预期一致（无系统性乐观偏差）；
- **报告最差单例误差，不只报均值。** 本项目的核心发现就是：CP 认证的是粗错的**频率**而非幅度，
  在 n≈150 上一个离群点完全兼容于一个"已认证的 10% 风险"。均值 + 粗错率不足以暴露这类失效。
- **α 只承诺到 0.10**：177 张的 calibration 在 0 粗错时能取到的最优 CP 上界约 5.4%，所以 α=0.05
  在现有划分下证不出来；若要承诺 5%，需要加大 calibration 分区并升 digest，不要换更松的统计量蒙混。
- 3 个 seed 的端到端 MAE 变异系数 < 0.25。
