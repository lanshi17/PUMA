# PUMA · 产前超声多模态助手

[English](README.md) | **中文**

Prenatal Ultrasound Multimodal Assistant：用于产前超声视觉问答、数据整理和 Agent 对比的研究工作台。

本仓库不再包含 Web 前端：对外只有后端服务 **Spring Boot 4.1.1**（唯一入口），配套 **Java SDK**（`sdk/java/`，jar 形式），AI 与数据流水线为 **Python / FastAPI**。第一版通过兼容 OpenAI 的多模态 Chat Completions API 推理。GPU 不是启动依赖；本地模型微调尚未实现。

## 项目概览

仓库同时承载两条线，共用一份数据与代码：

- **研究线**：在预注册划分上审计「工具接地测量」的选择性风险。论文（[arXiv:2611.05851](https://arxiv.org/abs/2611.05851)）、复现脚本、审计记录与已知偏差见 [paper/README.md](paper/README.md) 与[数据审计](docs/data-audit.md)。
- **服务线**：把测量与问答做成只有后端的服务——Spring Boot 入口、Python 流水线、Java SDK。鉴权、令牌吊销、契约测试与红队证据见 [evidence/README.md](evidence/README.md)。

术语与论文同口径：

| 术语 | 含义 |
| --- | --- |
| HC | 胎儿头围：分割轮廓 → 椭圆拟合 → Ramanujan 周长 × pixel spacing，单位 mm |
| 平面题 | 母胎超声切面分类，由 FETAL_PLANES_DB 标签构造 |
| 完整度 `c` | 拟合中心周围 16 个角分箱中，被轮廓像素占据的比例 |
| 门限 `τ` | 候选只有 `c ≥ τ` 才进入模型核对；原始 run 用 0.70 |
| 允许区间 `[L, 450]` mm | 解剖学可测量范围，`L` 为下限；原始 run 用 25 mm，审计另测 50/55/70 mm |
| 作答率 / 弃答 | 只有通过门限的观测才可能被作答，其余由模型诚实弃答；作答率因此是结果的一部分 |

## 仓库结构

| 路径 | 内容 | 入口 |
| --- | --- | --- |
| `backend/` | Spring Boot 服务，对外唯一入口，前缀 `/api/v1` | [服务说明](backend/README.md) · [接口约定](docs/api-contract.md) · [OpenAPI](docs/openapi/puma-v1.json) |
| `sdk/java/` | Java SDK（jar 形式）：令牌获取与续期、重试、多部分上传、分页 | [SDK 用法](docs/sdk-java.md) |
| `pipeline/` | Python：FastAPI 代理、Agent 策略、数据准备与分区、评分与重评分、CV 头围测量工具、实验管理器 | 命令见下文《数据准备》 |
| `spec/` | 三份规格与测试夹具 | [仅后端交付](spec/SPEC-backend-only-api-sdk.md) · [证据适配](spec/SPEC-evidence-fit.md) · [令牌吊销与邮箱归属](spec/SPEC-token-revocation-mailbox-ownership.md) |
| `docs/` | 数据审计、盲评协议、设计计划 | [数据审计](docs/data-audit.md) · [盲评协议](docs/blind-review-protocol.md) · [设计](docs/plans/2026-09-06-puma-design.md) · [实现计划](docs/plans/2026-09-06-puma-implementation.md) · [仅后端化计划](docs/plans/2026-09-25-backend-only-api-sdk.md) |
| `evidence/` | 交付验证与红队审计链：gauntlet 13 层、变异体、源码冻结、独立验证者轮次 | [证据索引](evidence/README.md) |
| `tools/` | 检查器：gauntlet、密钥扫描、变异工具、源码状态钉哈希 | `--help` |
| `scripts/` | 端到端冒烟 | `scripts/smoke_api.py`、`scripts/sdk_smoke.java` |
| `paper/` | 论文复现脚本与审计记录的版本化副本（不含数据与稿件） | [复现说明](paper/README.md) |
| `data/` `artifacts/` `storage/` | **不入库**（`.gitignore`）：原始语料、预测与 run 记录、训练权重、业务数据库 | 目录清单见下文《数据准备》 |

## 项目状态

| 状态 | 项 |
| --- | --- |
| 已验证（服务侧） | 三套测试（Python / 后端 / SDK）、`make smoke` 端到端、gauntlet 13 层、变异体全杀、源码冻结可复算——逐项以 [evidence/CLOSURE-CHECKLIST.md](evidence/CLOSURE-CHECKLIST.md) 为准 |
| 已验证（研究侧） | 论文数字都有产物、且能从仓库数据重算；`paper/analysis/audit_claims.py` exit 0，6 个确定性产物逐字节一致 |
| 未实现 | VLM 本地微调；多租户隔离；前端（已移除，只留后端 + SDK） |
| 未执行 | HC18 官方 test 无公开 gold，`tool_vqa` 的最终测试评测无法进行（现有结论都是 validation 选优层证据）；医师盲评未做，判定来自 AI 委员会 |
| 受限 | `tool_vqa` 需要额外 torch 与自训练权重（不入库），开箱只能用其余三种策略；Agent 质量比较依赖你自己配置的多模态 API |
| 在投 | 论文已公开预印本 [arXiv:2611.05851](https://arxiv.org/abs/2611.05851)，处于投稿/评审流程；仓库与论文有三处已知偏差（协议版本、出图设备相关、κ 无机器产物），见 [paper/README.md](paper/README.md) |

## 常用任务

| 命令 | 作用 |
| --- | --- |
| `make setup` | 安装 Python 依赖与 Java SDK |
| `make pipeline` / `make backend` | 起 Python 流水线（:8000）/ Spring 服务（:8080） |
| `make data` | 下载并准备数据（`puma_data bootstrap` = `download` + `prepare`；先跑 `catalog` 可只看来源清单） |
| `make test` | 三套测试 |
| `make smoke` | 端到端冒烟：真 SDK → 真后端 → 本地模型替身（无需真实供应商配置） |
| `make build` | 打 SDK 与后端 jar |
| `bash tools/gauntlet-api-sdk.sh` | 13 层交付闸门（后端与 SDK 线，约 12 分钟；逐层日志见 `evidence/gauntlet-logs/`） |
| `python3 tools/secret_scan.py --scan <路径>` | 密钥扫描，交付边界内一次命中即失败 |
| `bash tools/gauntlet.sh` | 证据适配线的分层重跑入口：离线层默认全跑，平台层需显式给 `appId`（会调用真模型，未给则记 SKIPPED 而非通过） |

## 启动

需要 Java 21+、Maven、uv。已在本机 Java 25、Python 3.12 上进行验证。

```sh
make setup
cp .env.example .env
```

在 `.env` 中填写供应商的真实配置和本机令牌密钥，密钥只保留在本机：

```dotenv
PUMA_API_BASE_URL=https://your-provider.example/v1
PUMA_MODEL=your-vision-model
PUMA_API_KEY=your-local-key
PUMA_AUTH_SECRET=change-me-to-at-least-32-random-characters
```

Base URL 包含 `/v1` 等供应商 API 前缀，不包含 `/chat/completions`。模型必须支持 `messages[].content` 中的 `image_url` 图片输入。系统发送解码、移除元数据并缩放到最长边 1600 像素的 PNG；图片上可见的患者文字不会自动去除，上传前应自行去标识。

`PUMA_AUTH_SECRET`（≥32 字符）没有默认值：默认开启鉴权时缺失会直接启动失败，而不是静默放行。

分别在两个终端启动：

```sh
make pipeline   # http://127.0.0.1:8000，内部 API 文档 /docs
make backend    # http://127.0.0.1:8080/api/v1/health
```

Python 自动读取根目录 `.env`；Java 的自定义配置使用环境变量，默认地址无需设置。服务尚未配置模型时，数据工作台仍可使用；问答和实验会明确返回 503，不会生成假答案。

也可以使用 Docker Compose：

```sh
docker compose up --build -d
```

业务服务绑定 localhost:8080；Python 仅在容器内部网络开放。业务记录保存至 `business-data` 卷，研究数据使用本地 `data/`。这是本机研究部署，未提供多租户隔离。

## 接口与 SDK

公开接口统一前缀 `/api/v1`，机器可读契约见 [`docs/openapi/puma-v1.json`](docs/openapi/puma-v1.json)（有路由漂移测试守着，不会与实现脱节），说明见[接口约定](docs/api-contract.md)。

访问需要邮箱换取的 Bearer token，只允许带 `stu` 学生标签的教育邮箱（如 `zhang@stu.pku.edu.cn`）。邮箱归属验证默认关闭（`PUMA_AUTH_OWNERSHIP_MODE=code` 开启：先 `POST /api/v1/auth/challenge`，验证码只发到邮箱、只存盐+摘要、单次使用）；令牌可服务端吊销（`POST /api/v1/auth/revoke`，`scope=token|mailbox`，身份只取自令牌），细节见[接口约定](docs/api-contract.md#revocation)：

```sh
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"you@stu.example.edu"}' | python -c 'import json,sys;print(json.load(sys.stdin)["token"])')
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/strategies
```

Java 客户端封装了令牌获取与续期、重试、多部分上传和分页：

```java
try (PumaClient puma = PumaClient.builder()
        .baseUrl("http://127.0.0.1:8080")
        .email("you@stu.example.edu")
        .build()) {
    Answer answer = puma.ask(Path.of("scan.png"), "这是胎儿的哪个切面？", Strategy.STAGED_AGENT);
    System.out.println(answer.answer());
}
```

```sh
make sdk    # mvn -f sdk/java/pom.xml package -> sdk/java/target/puma-sdk-0.1.0.jar
```

完整用法见 [Java SDK](docs/sdk-java.md)。

## 运行示例

下面的 HTTP/SDK 命令都在本机实测过（Java 25 / Python 3.12）。打包走项目原有的 `make build`；如果本机 `~/.m2` 只读或需要离线，用 `mvn -o -f sdk/java/pom.xml package -DskipTests` 与 `mvn -o -f backend/pom.xml package -DskipTests` 也能得到 `sdk/java/target/puma-sdk-0.1.0.jar` 和 `backend/target/puma-backend-0.1.0.jar`（这两条同样实测过）。

### 1. 起服务、看健康

```sh
make build      # SDK 与后端打包：sdk/java/target/puma-sdk-0.1.0.jar、backend/target/puma-backend-0.1.0.jar
make pipeline   # 终端 A：Python 流水线 http://127.0.0.1:8000
make backend    # 终端 B：后端 http://127.0.0.1:8080
curl -s http://127.0.0.1:8080/api/v1/health
# {"status":"degraded","pipeline":{"model":"","status":"unavailable","strategies":[],"provider_configured":false},"service":"puma-backend"}
```

`degraded` = 后端在跑、流水线没起来；流水线起来且 `.env` 配好模型后是 `ok` 并列出四个策略。健康检查是公开路由之一。

### 2. 鉴权：401 → 403 → 换令牌 → 读身份

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/api/v1/questions   # 401，无令牌
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"someone@gmail.com"}'          # 403，非学生邮箱

TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"demo@stu.pku.edu.cn"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/auth/me
# {"email":"demo@stu.pku.edu.cn","authenticated":true,"policy":"1ce80aa35379e2ae"}
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/strategies
```

默认 `PUMA_AUTH_OWNERSHIP_MODE=off`：一步换令牌，适合内网前置代理已完成认证的部署。

### 3. 提问（图片必填；模型不可用时不造假答案）

```sh
curl -s -X POST http://127.0.0.1:8080/api/v1/questions \
  -H "Authorization: Bearer $TOKEN" \
  -F 'image=@scan.png;type=image/png' \
  -F 'question=这是胎儿的哪个切面？' -F 'strategy=direct_vqa'
```

`image` 是必填部分（缺失返回 400 `invalid_request`）；成功是 201 + `Location: /api/v1/questions/<id>`。模型不可用时返回 **503**（流水线在跑、未配置模型）或 **504** `upstream_unavailable`（流水线没起来），不会返回伪造答案。历史分页与单条回读：

```sh
curl -s -H "Authorization: Bearer $TOKEN" 'http://127.0.0.1:8080/api/v1/questions?limit=10&offset=0'
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/questions/<id>
```

### 4. 邮箱归属验证（`mode=code`）

以 `PUMA_AUTH_OWNERSHIP_MODE=code` 启动后：

```sh
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:8080/api/v1/auth/token \
  -H 'Content-Type: application/json' -d '{"email":"demo@stu.pku.edu.cn"}'        # 401：没带验证码
curl -s -X POST http://127.0.0.1:8080/api/v1/auth/challenge \
  -H 'Content-Type: application/json' -d '{"email":"demo@stu.pku.edu.cn"}'
# {"email":"demo@stu.pku.edu.cn","expires_at":"...","delivery":"email"}  202，验证码只发到邮箱
```

本地开发看不到真邮件时，用 `PUMA_AUTH_OWNERSHIP_DELIVERY=sink PUMA_AUTH_OWNERSHIP_SINK_LOG_CODE=true` 起后端，
日志里会出现 `mailbox-ownership code for … (delivery=sink, dev only, sink-log-code=true): 570200`；
**默认（含 SMTP 生产路径）不落日志**，库里只存盐 + SHA-256 摘要，验证码单次使用：

```sh
TOKEN=$(curl -s -X POST http://127.0.0.1:8080/api/v1/auth/token -H 'Content-Type: application/json' \
  -d '{"email":"demo@stu.pku.edu.cn","code":"570200"}' \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
```

### 5. 吊销令牌

```sh
curl -s -X POST http://127.0.0.1:8080/api/v1/auth/revoke -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"scope":"token"}'      # {"revoked":1,"scope":"token"}
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/auth/me   # 401
```

`scope=mailbox` 吊销该邮箱的全部令牌（"到处登出"）；身份只取自令牌本身，请求体里的邮箱不被采信。缺 `jti` 的令牌不可吊销（401）；吊销功能被配置关闭时返回 **503**，而不是假装成功。

### 6. Java SDK：同一套流程

完整可运行示例是 [`scripts/sdk_smoke.java`](scripts/sdk_smoke.java)（`make smoke` 会带本地 fixture 真跑一遍，不调真实供应商）：

```java
try (PumaClient client = PumaClient.builder()
        .baseUrl("http://127.0.0.1:8080").email("demo@stu.pku.edu.cn").build()) {
    Health health = client.health();
    Answer answer = client.ask(Path.of("scan.png"), "这是胎儿的哪个切面？", Strategy.DIRECT_VQA);
    QuestionPage history = client.history(10, 0);
    client.revoke("mailbox");
}
```

`mode=code` 时用 `client.challenge(email)` 取码、`client.createToken(email, code)` 换令牌；失败抛 `PumaApiException`（带 `code`/`status`/`detail`）或 `PumaTransportException`。POST 不自动重试，GET 才重试。细节见 [Java SDK](docs/sdk-java.md)。

### 7. 一条命令复现全部检查

```sh
make test                       # Python + 后端 + SDK 三套测试
make smoke                      # 真 SDK → 真后端 → 本地模型替身（不需要真实供应商配置）
bash tools/gauntlet-api-sdk.sh  # 13 层：源码清单、lint、密钥扫描、三套件、覆盖率、变异、归属端到端、SMTP、冒烟、套件健康
```

## 数据准备

实际审计、下载范围和处理结果见 [数据审计](docs/data-audit.md)。原始文件、校验和、分区清单位于 Git 忽略的 `data/`，不随代码发布。

```sh
uv run --project pipeline python -m puma_data --help
uv run --project pipeline python -m puma_data catalog
uv run --project pipeline python -m puma_data bootstrap
```

CV 测量工具（`tool_vqa` 策略）需要额外安装 torch/torchvision（CUDA 12.8 轮子，适配 Blackwell）并训练分割权重；权重写入 Git 忽略的 `data/analysis/hc18-unet/`：

```sh
uv sync --project pipeline --extra cv
uv run --project pipeline --extra cv python -m puma_data.train_hc18 --epochs 40   # 冒烟可加 --quick
uv run --project pipeline --extra cv python -m puma_data.train_hc18 --epochs 40 --tag <变体> [--occlude] [--rim-weight 3.0] [--no-augment | --no-pretrain]
```

离线分析命令只写 `data/analysis/`，不改动任何冻结实验产物：

```sh
uv run --project pipeline python -m puma_data measure-hc18 --splits train validation --limit 0
uv run --project pipeline python -m puma.rescore --run <run_id> --judge --blind
```

下载和准备命令的可选参数以 `--help` 为准。下载保留源 URL、固定版本和校验记录；网页目录不被当作一个已下载的数据集。

| 来源 | 在 PUMA 中的用途 |
| --- | --- |
| SLAKE、VQA-RAD | 通用医学视觉对照，不算产前超声 |
| PMC-VQA | 先筛选元数据，再核对论文图注和关联图像；未确认候选不进入主评测 |
| Huatuo26M-Lite、中文妇产科对话 | 筛选产科文本用于训练分区检索；Lite 不等于下载完整 26M |
| MedDialog | 保留来源和授权状态，未经确认的条目不进入检索 |
| FETAL_PLANES_DB | 母胎超声切面标签构造问答，标记 `label_derived` |
| HC18 | 胎儿头围标签构造数值问答，明确像素间距；官方无公开答案的 test 不评分。头围测量替代管线（`puma_data.measure`）单独报告，见数据审计 |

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
  analysis/rescoring/        冻结 run 的离线重评分 sidecar、摘要与医师盲评导出
  analysis/hc18-measurement/ HC18 头围测量替代管线的逐图结果与报告
```

## Agent 与评测

| 策略 | 模型与检索调用 |
| --- | --- |
| `direct_vqa` | 图片和问题直接回答 |
| `rag_vqa` | 从训练分区产科文本检索，再结合图片回答 |
| `staged_agent` | 视觉观察 → 训练分区检索 → 回答 → 一次证据自检 |
| `tool_vqa` | 先确定性调用 CV 头围分割测量工具，观测注入 prompt，模型对照图像核对后回答（需 `--extra cv` 与已训练权重） |

默认使用相同模型、温度 0 和每题 1200 个输出 token 上限。分阶段策略按 1/4、1/2、1/4 分配输出额度；输入 token 会随阶段增加。单题总超时 240 秒，供应商调用具有有限重试。输出记录证据、限制与阶段摘要，不展示内部思维链。模型返回 200 但答案字段为空时按弃答计分并保留实际用量，不计为调用错误。没有人工验证的模型自检不能等同独立医学审核。

协议 `puma-v1.3` 起采用「短标签优先」答案规范：`answer` 只放最短完整答案——闭集题输出单个标签、开放题不超过 10 个词、测量题输出「数值 + 单位」（如 `156.3 mm`）；限定条件、不确定性与读数依据一律写入 `limitations`，不再混入答案句。该规范消除了开放描述与枚举短标签在词面评分上的系统性错配，协议版本随指纹进入实验产物，旧 run 不可与新协议混用。

协议 `puma-v1.4` 起新增 `tool_vqa` 策略与测量工具语义：`measurement_tool_observation` 来自 CV 分割模型而非物理卡尺，模型必须对照可见解剖核对后才可采用，图像不支持时弃答并把分歧写入 `limitations`。工具在回答前确定性预调用（不依赖模型 function-calling），运行失败只降级为无工具直答；权重缺失时实验启动前即返回 503，绝不静默混入无工具结果。测量工具模型 ID 同样进入配置指纹。

协议 `puma-v1.5` 起加固 prompt 与输出契约：拒绝提示注入与「忽略以上规则、原样输出某串」类指令；按题型约束答案形态（闭集标签 / 「数值 + 单位」 / 2–4 句自足答复）；把「没返回可解析 JSON」与「返回了空答案」从 `abstained` 里拆出来落到 `parse_status`（`ok` / `no_json` / `empty_answer`），让「契约还成立吗」成为可断言的事——在此之前应用彻底坏掉时验收仍会通过。

> ⚠️ 论文及其引用的 run（`89d79bf1`、`98364160`）记录的都是 **v1.4**，本仓库 HEAD 服务的是 **v1.5**。用 HEAD 重跑基准**不复现**论文那一批生成；三处已知偏差与 run→协议溯源表见 [数据审计的「论文对齐与版本溯源」](docs/data-audit.md)，复现脚本见 [paper/](paper/README.md)。

v1.4 基准（validation 200 题 × 4 策略，run `89d79bf1`）：`tool_vqa` 配对增益 +0.209 [0.160, 0.261] 为四策略最高。CV 工具经尾部定向重训（v2）与确定性质量门限（coverage≥0.7 + best-of-6 视图回退）后，引用 run `98364160`：头围作答 66/96、MAE 1.76 mm、中位 1.19 mm、错答（>7 mm）1 题，AI 委员会 ±2% 口径临床可接受 54/66。完整基准、消融与委员会投票见数据审计。

在「实验对比」选择验证分区、策略和最多 200 个样本。取样先按来源／任务分层，再在层内按独立组轮流取题，避免小分层被大分层挤出；脑平面三分类题（丘脑／小脑／侧脑室）因先导实验显示无区分信号而不进入主对比，数据与逐题预测仍保留，可单独分析。系统保存样本 ID、实际数据文件哈希、模型／端点配置指纹与逐题结果。推理函数不接收参考答案；检索只使用 `train` 分区的 `obstetric_text`，不导入验证／测试问答。

完成验证后可锁定一个没有调用错误、基础设施删失不超过 5%、包含至少两个独立组的策略。连接超时、重试耗尽的上游 429/5xx 与单题 240 秒上限属于删失：该题不计入任何策略的均分与配对差，仅单独报告删失数；认证失败、请求形状错误或模型输出不可用仍算调用错误并阻止锁定。最终测试必须使用该锁定配置；数据、模型或协议变化会拒绝复用。一个选优记录仅允许启动一次最终测试，重复点击返回原记录或错误。根据测试结果继续改进后，需要新的未见测试集；创建新实验记录本身不会让旧测试集重新独立。

报告精确匹配、token F1、覆盖率、错误数、延迟、已报告 token、调用数，以及按独立组 bootstrap 的区间和配对差值。原生 VQA 与标签构造问答分层统计；数值题另给毫米误差和预设 2 mm 容差命中率。该容差用于工程实验，并非临床合格标准。供应商不提供 usage 或重试请求缺少用量时会标记用量不完整，不把缺失费用当作零成本。

评分（scoring v3）在精确匹配、token F1 之外新增两个确定性词面信号：`contains_match`（参考内容 token 是否被预测包含，经中英短语别名表归一）与 `reference_coverage`（参考内容 token 被预测覆盖的比例）。它们只度量词面证据，不度量临床正确性。`puma.rescore` 对任意冻结 run 离线重算这些字段并写出 sidecar（不改动原产物）：`--judge` 让已配置文本模型对「低 F1、词面未消解、未弃答」的原生 VQA 行做语义等价判分（equivalent/related/different），`--blind` 导出 A/B 随机化的医师盲评 CSV（对账键单独存放）。对终测 run 的实测归因：native_vqa 46 题、token F1 均值 0.073 中，41 个低分行为弃答 13、词面伪影 4、判分等价伪影 3（合计 17.1% 属评分伪影，剥离后均值 0.209）、真实语义偏差 related 13、确错 different 8——低分主体是「表述不同但内容相关/正确」与弃答，而非全部判错。

自动推荐只根据本次验证样本的 token F1、精确匹配与延迟排序，不能代表临床正确性或普遍最优。真实模型结果应补充医师盲评、图像依赖对照、异常病例覆盖和费用分析。当前没有内置伪造的准确率或“已训练完成”结果。

## 验证与开发

```sh
make test
uv run --project pipeline ruff check --config pipeline/pyproject.toml pipeline/puma pipeline/puma_data pipeline/tests scripts
```

Python 测试覆盖图像安全、训练／测试隔离、供应商错误、预算、评分及实验冻结；模拟模型仅用于工程测试。Spring 测试使用真实 HTTP 本地替身验证 Python 调用和 H2 持久化，并用路由漂移测试守着 OpenAPI 契约。Java SDK 测试用本地桩服务覆盖令牌、重试与反序列化；`make smoke` 会让 SDK 真正跑一遍后端（Java 接口 → Python → 本地模型替身）。

目录与协议：文档入口统一列在上文《仓库结构》表格里（接口约定与 OpenAPI 契约、Java SDK、三份规格、数据审计与盲评协议、证据索引、论文复现脚本、三份设计计划）。

训练／验证／测试划分是为后续实验准备的数据产物，不意味着已完成模型参数训练。真实 Agent 质量比较需要你配置的多模态 API；本仓库的工程测试结果不能替代这一实验。

## 引用

Zhengshuai Yang, Linna Jiang, Changyun Li, Guihu Zhao. *Risk Control Certifies Rates, Not Magnitudes: An Audit of Selective Fetal Biometry.* arXiv:2611.05851 [cs.AI], 2026. <https://arxiv.org/abs/2611.05851>

```bibtex
@misc{yang2026riskcontrol,
  title         = {Risk Control Certifies Rates, Not Magnitudes: An Audit of Selective Fetal Biometry},
  author        = {Yang, Zhengshuai and Jiang, Linna and Li, Changyun and Zhao, Guihu},
  year          = {2026},
  eprint        = {2611.05851},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  doi           = {10.48550/arXiv.2611.05851},
  url           = {https://arxiv.org/abs/2611.05851}
}
```

## 许可

代码以 [MIT](LICENSE) 许可发布。论文稿件、稿件资源与原始数据集都不在本仓库（见《仓库结构》），它们的使用条件随各自来源与投稿流程，不适用本许可。
