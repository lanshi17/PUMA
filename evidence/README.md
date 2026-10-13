# 证据索引（交付验证与红队审计链）

本目录是被跟踪的**验证证据**，不是运行产物。它回答一个问题：这一版代码被怎么验证过——谁验的、用什么命令、结果如何、缺陷怎么修的、哪些结论已被后续轮次取代。

**权威入口是 [CLOSURE-CHECKLIST.md](CLOSURE-CHECKLIST.md)**：里面钉着当前冻结修订的 `tree_sha256`、纳入清单的文件数与检查器脚本哈希、以及复算命令。本文件只是导览，**不复述那里的数字**：累加型报告里各节的数字是"当时那一刻"的快照。

## 从哪里读起

| 想知道什么 | 读 |
| --- | --- |
| 当前冻结的是哪一版代码、怎么复算 | [CLOSURE-CHECKLIST.md](CLOSURE-CHECKLIST.md) |
| 逐轮谁在什么时候发现了什么、怎么修的 | [EVIDENCE-backend-only-api-sdk.md](EVIDENCE-backend-only-api-sdk.md)（累加日志，最新以最后一节为准） |
| 证据适配条款与引用解包的验证 | [EVIDENCE-evidence-fit.md](EVIDENCE-evidence-fit.md) |
| 变异体是否真被测试杀死 | [mutation-report.json](mutation-report.json)（机器产物）+ [mutation-table.md](mutation-table.md)（渲染视图，标注"勿手改"） |
| 工作树是否与冻结的源码树一致 | `python3 tools/source_state.py --verify evidence/source-state.json`（冻结值在 [source-state.json](source-state.json)） |
| 13 层闸门每一层跑了什么、结果如何 | [gauntlet-logs/](gauntlet-logs/)（每层一个 log）与 [gauntlet-summary.json](gauntlet-summary.json)（耗时与逐层状态） |
| 独立验证者（对抗式盲测）各轮发现 | [independent-verifier/REPORT.md](independent-verifier/REPORT.md) 与 `independent-verifier/ROUND2…ROUND7*.md` |
| 为什么"测试不是摆设" | `rediscovery-*.log`：三份 RED 演练——把缺陷改回去，看对应用例是否变红 |
| 凭据轮换这件事 | [CREDENTIAL-ACTION-REQUIRED.md](CREDENTIAL-ACTION-REQUIRED.md)（操作清单 + 收口记录，不是新证据） |
| 其余机器产物 | [smoke.json](smoke.json)、`evidence-fit-*.json`、`citation-probe.json`、`gauntlet-contrast.json`、[independent-probes/](independent-probes/) |

`tools/gauntlet-api-sdk.sh` 是重跑闸门的入口（13 层）；`tools/gauntlet.sh` 是证据适配线的分层入口（离线层默认全跑，平台层需显式给 `appId`）。

## 读这些文件的前提

- **累加日志**：同一份文件里较早节与最后一节的数字可以不同，按节内记录的 `tree_sha256` 对齐代码版本再比较；不要跨节混用。
- **有些"红"是设计好的**：`rediscovery-*.log` 与部分盲测轮次记录的是**故意改坏**的实验（证明用例能失败），不能当缺陷清单引用。
- **本目录不含部分产物**：独立验证者的一次性产物（jars、影子源码树、编译产物）、含**可回放 JWT** 的原始探针输出、以及带自造密钥的探针脚本都不入库，原因逐条写在 `.gitignore` 的注释里。工作树里可能仍在，但不会被提交；截断或打码后的取证摘录保留在报告与日志中。
- 证据描述的是一次交付（仅后端 API + SDK）的验证状态，**不覆盖**研究侧的数字；后者的对应物在 [../paper/README.md](../paper/README.md) 与 [../docs/data-audit.md](../docs/data-audit.md)。
