# PUMA · 产前超声多模态助手

Prenatal Ultrasound Multimodal Assistant：用于产前超声视觉问答、数据整理和 Agent 对比的研究工作台。

前端 **React + Vite + TypeScript**，业务服务 **Spring Boot 4.1.1**，AI 与数据流水线 **Python / FastAPI**。第一版通过兼容 OpenAI 的多模态 Chat Completions API 推理。GPU 不是启动依赖；本地模型微调尚未实现。

## 启动

需要 Node.js 22+、Java 21+、Maven、uv。已在本机 Java 25、Python 3.12 上进行验证。

```sh
make setup
cp .env.example .env
```

在 `.env` 中填写供应商的真实配置，密钥只保留在本机：

```dotenv
PUMA_API_BASE_URL=https://your-provider.example/v1
PUMA_MODEL=your-vision-model
PUMA_API_KEY=your-local-key
```

Base URL 包含 `/v1` 等供应商 API 前缀，不包含 `/chat/completions`。模型必须支持 `messages[].content` 中的 `image_url` 图片输入。系统发送解码、移除元数据并缩放到最长边 1600 像素的 PNG；图片上可见的患者文字不会自动去除，上传前应自行去标识。

分别在三个终端启动：

```sh
make pipeline   # http://127.0.0.1:8000，内部 API 文档 /docs
make backend    # http://127.0.0.1:8080/api/health
make frontend   # http://127.0.0.1:5173
```

Python 自动读取根目录 `.env`；Java 的自定义配置使用环境变量，默认地址无需设置。服务尚未配置模型时，数据工作台仍可使用；问答和实验会明确返回 503，不会生成假答案。

也可以使用 Docker Compose：

```sh
docker compose up --build -d
```

前端位于 http://127.0.0.1:5173，业务服务绑定 localhost:8080；Python 仅在容器内部网络开放。业务记录保存至 `business-data` 卷，研究数据使用本地 `data/`。这是本机研究部署，未提供公网身份认证与多租户隔离。

## 数据准备

实际审计、下载范围和处理结果见 [数据审计](docs/data-audit.md)。原始文件、校验和、分区清单位于 Git 忽略的 `data/`，不随代码发布。

```sh
uv run --project pipeline python -m puma_data --help
uv run --project pipeline python -m puma_data catalog
uv run --project pipeline python -m puma_data bootstrap
```

下载和准备命令的可选参数以 `--help` 为准。下载保留源 URL、固定版本和校验记录；网页目录不被当作一个已下载的数据集。

| 来源 | 在 PUMA 中的用途 |
| --- | --- |
| SLAKE、VQA-RAD | 通用医学视觉对照，不算产前超声 |
| PMC-VQA | 先筛选元数据，再核对论文图注和关联图像；未确认候选不进入主评测 |
| Huatuo26M-Lite、中文妇产科对话 | 筛选产科文本用于训练分区检索；Lite 不等于下载完整 26M |
| MedDialog | 保留来源和授权状态，未经确认的条目不进入检索 |
| FETAL_PLANES_DB | 母胎超声切面标签构造问答，标记 `label_derived` |
| HC18 | 胎儿头围标签构造数值问答，明确像素间距；官方无公开答案的 test 不评分 |

同患者、检查、论文、图像内容和重复文本的关联记录通过连通分组保持在同一分区。优先保留官方测试集；官方训练部分再划出验证集；无官方划分时按固定 seed 约 70/15/15 分组分配。官方训练与测试存在同图冲突时隔离训练侧。患者未知时只声称检查／论文／图像组隔离，不虚构患者标识。近重复图像与跨来源同患者身份仍需要人工复核，精确哈希去重不能保证消除所有泄漏。

数据清单：

```text
data/
  raw/                     原始数据与上游元数据
  downloads.json           实际下载状态、字节数和校验和
  processed/records.jsonl   统一问答记录与分区
  processed/manifest.json  数据版本、来源和统计
  experiments/runs/        实验状态、指标与冻结配置
  experiments/predictions/ 逐题预测与评分记录
  experiments/selections/  验证集选优记录
```

## Agent 与评测

| 策略 | 模型与检索调用 |
| --- | --- |
| `direct_vqa` | 图片和问题直接回答 |
| `rag_vqa` | 从训练分区产科文本检索，再结合图片回答 |
| `staged_agent` | 视觉观察 → 训练分区检索 → 回答 → 一次证据自检 |

默认使用相同模型、温度 0 和每题 1200 个输出 token 上限。分阶段策略按 1/4、1/2、1/4 分配输出额度；输入 token 会随阶段增加。单题总超时 240 秒，供应商调用具有有限重试。输出记录证据、限制与阶段摘要，不展示内部思维链。模型返回 200 但答案字段为空时按弃答计分并保留实际用量，不计为调用错误。没有人工验证的模型自检不能等同独立医学审核。

在「实验对比」选择验证分区、策略和最多 200 个样本。取样先按来源／任务分层，再在层内按独立组轮流取题，避免小分层被大分层挤出；脑平面三分类题（丘脑／小脑／侧脑室）因先导实验显示无区分信号而不进入主对比，数据与逐题预测仍保留，可单独分析。系统保存样本 ID、实际数据文件哈希、模型／端点配置指纹与逐题结果。推理函数不接收参考答案；检索只使用 `train` 分区的 `obstetric_text`，不导入验证／测试问答。

完成验证后可锁定一个没有调用错误、基础设施删失不超过 5%、包含至少两个独立组的策略。连接超时、重试耗尽的上游 429/5xx 与单题 240 秒上限属于删失：该题不计入任何策略的均分与配对差，仅单独报告删失数；认证失败、请求形状错误或模型输出不可用仍算调用错误并阻止锁定。最终测试必须使用该锁定配置；数据、模型或协议变化会拒绝复用。一个选优记录仅允许启动一次最终测试，重复点击返回原记录或错误。根据测试结果继续改进后，需要新的未见测试集；创建新实验记录本身不会让旧测试集重新独立。

报告精确匹配、token F1、覆盖率、错误数、延迟、已报告 token、调用数，以及按独立组 bootstrap 的区间和配对差值。原生 VQA 与标签构造问答分层统计；数值题另给毫米误差和预设 2 mm 容差命中率。该容差用于工程实验，并非临床合格标准。供应商不提供 usage 或重试请求缺少用量时会标记用量不完整，不把缺失费用当作零成本。

自动推荐只根据本次验证样本的 token F1、精确匹配与延迟排序，不能代表临床正确性或普遍最优。真实模型结果应补充医师盲评、图像依赖对照、异常病例覆盖和费用分析。当前没有内置伪造的准确率或“已训练完成”结果。

## 验证与开发

```sh
make test
uv run --project pipeline ruff check --config pipeline/pyproject.toml pipeline/puma pipeline/tests/test_pipeline.py
```

Python 测试覆盖图像安全、训练／测试隔离、供应商错误、预算、评分及实验冻结；模拟模型仅用于工程测试。Spring 测试使用真实 HTTP 本地替身验证 Python 调用和 H2 持久化。前端测试与构建位于 `frontend/`。

目录与协议：

- [接口约定](docs/api-contract.md)
- [已批准设计](docs/plans/2026-09-06-puma-design.md)
- [实现计划](docs/plans/2026-09-06-puma-implementation.md)
- [业务服务说明](backend/README.md)

训练／验证／测试划分是为后续实验准备的数据产物，不意味着已完成模型参数训练。真实 Agent 质量比较需要你配置的多模态 API；本仓库的工程测试结果不能替代这一实验。
