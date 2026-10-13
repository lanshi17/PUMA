# 这不是证据

`runs/dryrun/` 下的数字是用**交付版权重**跑的，而那些权重训练时见过全部 999 张标注图。
所以它只验证 `freeze_analysis.py` 这条链路能跑通、能出表，**不能**当作冻结测试结果引用。

真正的 `frozen_test` 数字要等 `train_frozen.py` 在 GPU 上按 `fit` 分区重训之后，
用 `runs/<tag>/weights.pt` 重跑 `eval_tool.py` + `freeze_analysis.py` 才会产生。
