# PUMA 数据来源、筛选与划分审计

审计日期：2026-09-06。实际下载收据见 `data/downloads.json`，当前规范化数据与精确计数见 `data/processed/manifest.json`。来源可访问、文件已下载、可用于产前视觉任务、临床答案已验证，是不同的状态。

## 复现命令

```bash
uv run --project pipeline python -m puma_data catalog
uv run --project pipeline python -m puma_data bootstrap --data-dir data
uv run --project pipeline python -m puma_data download --sources fetal_planes --data-dir data
uv run --project pipeline python -m puma_data prepare --data-dir data --pmc-max-articles 500
uv run --project pipeline pytest pipeline/tests/test_data.py
uv run --project pipeline python -m puma_data measure-hc18 --splits train validation --limit 0
uv run --project pipeline python -m puma.rescore --judge --blind
```

`bootstrap` 默认下载除 2.09 GB FETAL_PLANES_DB 外的注册来源并生成数据。加 `--include-large` 同时下载该影像库；已下载的完整文件校验后复用。`download --sources ...` 可单独重试失败源。`prepare` 使用本机已经完整下载的来源；不把 `.part` 当成完成文件。`PUMA_DATA_DIR` 可改变存储位置。所有生成数据被 Git 忽略，不随代码推送。

下载支持 HTTP Range 续传；大于 512 MiB 的已知大小档案使用六路、32 MiB 分块，验证 Content-Range 后按序合并。记录每个文件的 SHA-256、实际字节数、来源 URL 和已知上游校验和。HC18 / FETAL_PLANES_DB 按 Zenodo MD5 校验，Huatuo Lite 和 PMC 的 LFS CSV 按上游 SHA-256 校验。来源没有上游摘要时，本地 SHA-256 只保证以后可复核本次下载内容，不冒充上游签名。ZIP 解压预检路径穿越、绝对路径、符号链接、特殊文件、条目数及解压体积。

## 来源与实际用途

| 来源 | 可复用入口 / 实际文件 | 许可证据 | 处理方式 |
| --- | --- | --- | --- |
| HC18 | [Zenodo 1322001](https://zenodo.org/api/records/1322001)；`training_set.zip` 132,986,834 B、`test_set.zip` 43,751,086 B，以及两份 CSV | Zenodo `cc-by-4.0` | 999 张带头围标注训练图、335 张无公开头围金标准官方测试图；生成明确标注为 `label_derived` 的数值 QA |
| FETAL_PLANES_DB | [ZIP 下载](https://zenodo.org/api/records/3904280/files/FETAL_PLANES_ZENODO.zip/content)，2,088,522,169 B；MD5 `2a5fcc2cefb789bcc0f6c1f73e0ea43f` | [Zenodo 元数据](https://zenodo.org/api/records/3904280) `cc-by-4.0` | 原始数据说明为 12,400 张母胎筛查图、1,792 名患者；使用实际 CSV 的 patient / Train 字段；切面标签转 QA，非原生 VQA |
| Voxel51/SLAKE | [固定版本 samples.json](https://huggingface.co/datasets/Voxel51/SLAKE/resolve/794df7cf2fe83d6ac43c78a591fda52bc67ec5e0/samples.json) 2,285,428 B；642 张 JPEG 合计 55,895,191 B | [数据卡](https://huggingface.co/datasets/Voxel51/SLAKE/blob/main/README.md) CC BY 4.0 | CT 282 / MRI 181 / X-Ray 179；仅作通用医学视觉对照，不纳入产前视觉域。7,033 英文 QA 中一条空答案排除 |
| VQA-RAD | [指定 Kaggle ZIP v1](https://www.kaggle.com/api/v1/datasets/download/fredgoyuankai/vqa-rad?datasetVersionNumber=1) 16,922,777 B；[单独 JSON](https://www.kaggle.com/api/v1/datasets/download/fredgoyuankai/vqa-rad/VQA_RAD%20Dataset%20Public.json?datasetVersionNumber=1) | 镜像标签 MIT；[原始 OSF API](https://api.osf.io/v2/nodes/89kps/?embed=license) 明确 CC0 1.0 | 2,248 QA / 314 张被引用图。原始模态 CT/MRI/X-Ray，只作通用对照；隔离跨官方测试图像的训练题 |
| PMC-VQA | [官方 GitHub](https://github.com/xiaoman-zhang/PMC-VQA) 指向的 `xmcmic/PMC-VQA` 已迁移 [RadGenome/PMC-VQA](https://huggingface.co/datasets/RadGenome/PMC-VQA)；v1 `train.csv` 38,081,707 B、`test.csv` 10,710,861 B、`test_clean.csv` 418,686 B | [数据卡](https://huggingface.co/datasets/RadGenome/PMC-VQA/blob/main/README.md) 声明数据 CC BY-SA，未注明版本；逐篇图文有独立许可；GitHub MIT 是代码许可 | 全部三份 CSV 下载并扫描。只下载经论文图注与产前上下文确认的超声图，未下载 18.95 GB `images.zip` 或 v2 图包 |
| Huatuo-26M | [用户来源](https://github.com/FreedomIntelligence/Huatuo-26M)；实际下载 [Huatuo26M-Lite 固定文件](https://huggingface.co/datasets/FreedomIntelligence/Huatuo26M-Lite/resolve/90ce61699e90568db82cdce4c4035c6918d70aa6/format_data.jsonl)，138,220,325 B | Lite 数据卡 Apache-2.0；答案经过重写 | 实测 Lite 177,703 行，按问题中的产科上下文筛出 13,163 条文本；不是完整 26M，也不是视觉金标准 |
| MedDialog | [用户指定 Dropbox 档案](https://www.dropbox.com/scl/fi/awec8otrve87khap6zi7u/med-dialog.zip?rlkey=xabtnfifablbf5c751er8acz8&e=1&dl=1)，171,824,615 B | 该档案的独立数据复用许可未核实 | 实际是英文 source/target 文本，含 base 和加术语两个重叠版本；仅用 base 一次，扫描 246,305 对，产科候选 17,152 对全部进入 quarantine |
| Mengqi97/chinese-medical-dataset | [用户索引仓库](https://github.com/Mengqi97/chinese-medical-dataset)，已下载 README 快照 | 各被链接数据分别授权 | 索引不是一个可直接分割的数据集；具体妇产科对话来源另列 Toyhom |
| Toyhom 妇产科 | [固定 commit CSV](https://raw.githubusercontent.com/Toyhom/Chinese-medical-dialogue-data/26724a4357fcd142f0cab81188cacf1a2dd8a827/Data_%E6%95%B0%E6%8D%AE/OAGD_%E5%A6%87%E4%BA%A7%E7%A7%91/%E5%A6%87%E4%BA%A7%E7%A7%916-28000.csv)，80,068,561 B | [固定 commit LICENSE](https://raw.githubusercontent.com/Toyhom/Chinese-medical-dialogue-data/26724a4357fcd142f0cab81188cacf1a2dd8a827/LICENSE) 是 MIT；原始问诊授权仍需审查 | GB18030 CSV，实测 183,751 对，产前/产科问题筛出 42,203 条；文本检索与问答资源，不作为视觉证据 |
| HyperAI 医学索引 | [用户列表页](https://hyper.ai/cn/datasets?tag=1109)，已保存 HTML 快照 | 每个被链接数据单独许可 | 已定位的产前补充源独立登记为 HC18 与 FETAL_PLANES_DB；不宣称遍历完所有动态列表或下载全部医学数据 |

上述字节数表示下载文件大小，并非解压大小。下载状态采用 `not_downloaded`、`incomplete`、`partial`、`downloaded_subset`、`catalog_only`；`downloaded_subset` 仅表示本项目选择的文件可用，不表示完整来源都已抓取。

## 产前视觉筛选的证据

PMC 筛选只对正确的 `Question + Answer` 进行候选召回，错误选项不参与。然后通过 Europe PMC 的 `fullTextXML` 读取原始图注和文章标题，要求图注明确存在超声术语并有产前/胎儿/妊娠上下文，排除明确的尸检、死胎、离体、模拟体、动物数据。图像经 NCBI PMC CDN 获取，图片字节和解码像素摘要均写入 provenance。图号无法可靠映射、全文无法获取、图片损坏的候选不进入产前视觉集。

三份 v1 CSV 共 228,948 行（含 `test_clean` 与 `test` 重叠），检索出 399 篇候选文章，全部尝试获取全文；`PMC6051485` 返回 404 并明确登记。当前确认并获取 82 张图、126 条原生数据集 QA。这里的“确认”指图像的产前超声域，而非对生成答案做了临床审核。整个数据集的标注质量仍需专家复核；未使用文章图注作为 VQA 输入答案提示。

可独立复核的例子：[PMC8159644 图 3 原文 XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC8159644/fullTextXML) 明确写有“transabdominal ultrasound … 18 weeks of gestation … posterior placenta … fetal head”。对应 `PMC8159644_fig3.jpg` 的两个 QA 是“经腹超声”与“后壁胎盘”。图像下载地址保存在记录 provenance 中。

反例：VQA-RAD 唯一 `ultrasound` 匹配来自“这不代表哪种影像？”的答案；唯一 pregnant 匹配来自“这种模态对孕妇是否安全？”；二者均不能把 X-ray/CT 归成产前超声。PMC 错误选项里的“Ultrasound of a human fetus”同样不能作为图像域证据。

文本筛选使用问题/标题中的产科上下文，避免普通疾病答案中“孕妇慎用”把无关问题归入产科。只生成 `obstetric_text`，不为纯文本配造超声图。规范化文本遮盖邮箱、中国手机号和 18 位数字身份证模式；这是基础去标识化，不能替代完整隐私审查。原始文件仅保留在本地数据目录。

## 规范化与防泄漏

接口及 JSONL 字段定义见 `docs/api-contract.md`。每条记录保留来源、原始文件/行号、官方 split、图像相对路径、标注类型以及筛选证据。`native_vqa`、`label_derived`、`source_text` 不混称为医生标注的视觉问答。

- HC18 数值问题明确给出每像素毫米值，答案单位为 mm。999 个训练金标准来自官方 CSV；335 个官方测试记录答案为空，split 为 `official_test_unlabeled`，不进入任何有监督训练或评分。
- HC18 训练与测试文件编号各自从 1 开始，存在相同文件名；路径和 examination ID 必须带 `training_set` / `test_set` 命名空间。病例分组使用命名空间内的数字编号。不能把两个目录同名图片覆盖，也不能声称已获得不可见的跨目录 patient ID。
- FETAL_PLANES_DB 使用原生 `Patient_num` 连通分组、`Train` 官方划分。标签生成的普通切面题和细分脑切面题随同一图、同一患者一起分配。
- PMC 按 PMCID 文章组隔离，图像与其 QA 随文章分组；`test_clean` 与 `test` 中的完全重复图/问/答只保留一次。文章 ID 只是患者分组代理，不构成跨论文患者独立性的证明。
- SLAKE 镜像仅保留英文逐图 QA，没有原始 patient/split 元数据；按图组划分。
- VQA-RAD 官方训练 1,797 QA / 313 图，测试 451 QA / 203 图，共有 202 张相同图。保留测试，相关训练题进入 quarantine；其余官方训练图再派生验证集。`image_case_url` 有 5 张图存在多种不同 UUID，不能未经核实就当 patient ID。
- 所有来源额外通过相同文件摘要、解码后像素摘要，以及纯文本记录的规范化完整 QA 构造连通分量，传递闭包后分配。视觉任务中“什么模态？CT”之类的通用问答不表示同一个患者，不能将所有 CT 图误合并成一组。
- 无官方 split 的连通组按固定 SHA-256 种子分为约 70% / 15% / 15%；有官方训练集时在其内部按组派生约 15% 验证集。比例以组为单位，因此 QA 数目不保证精确比例。
- 冲突组优先保留官方测试（包括无标签测试），隔离训练/验证冲突侧；官方验证优先于训练。隔离记录不进入检索库和评分。

生成器检查活跃 split 不共享连通组或身份键、record ID 唯一、可评分记录具有答案、产前视觉记录具有域确认。`manifest.version` 对规范化记录和 split 策略求内容摘要；时间戳不参与版本。还分别导出 train / validation / test / quarantine / official_test_unlabeled JSONL。

尚未完成语义近重复文本、感知近重复图像和隐藏患者身份的全面人工审查；精确去重结果不能宣称完全消除了所有临床泄漏风险。源图中的嵌入文字/测量标记也可能让某些任务变成读数任务，必须在正式研究中单独统计。

## HC18 头围测量替代实验（2026-09-09）

卡尺读取捷径被否定：原图不存在稳定的卡尺/十字标注（不同图 ≥235 亮度连通块数量相差一个量级，位置与数量均无固定模式）。gold 经核验等于标注轮廓椭圆周长（Ramanujan 近似）× pixel size，一致偏差 <0.5%，即 gold 是轮廓几何派生而非机器卡尺读数。因此构建独立测量管线（`puma_data.measure`）：工作分辨率灰度 + top-hat 双图三带差分响应，对中心/长轴/短长比/倾角做批量椭圆网格搜索与 5 维局部细化，可选环带亮像素圆锥拟合吸附；置信分低于 `min_score=0.40` 弃权。全部阈值仅在 train 分区 gold 上开发；估计器不读取任何 gold。

一次性结果（全量、含弃权）：train 覆盖率 22.4%，测量均值绝对误差 11.1 mm、中位 7.0 mm，≤5 mm 33.5%、≤10 mm 72.2%；validation 覆盖率 20.3%、MAE 19.1 mm、≤10 mm 74.1%（弃权门泛化良好）；official test 覆盖率 26.3%，无公开 gold，不产生误差统计。预注册 2 mm 工程容差仅高置信子集约 11% 达标——手工特征管线显著弱于卡尺读取，不构成交付级测量能力，也不是临床替代。

附带发现并修复一处离线工具缺陷：测量元数据表曾以裸文件名为键，而 HC18 train/test 编号各自从 1 重启，导致 218 张 test 图被同名训练图的头围值污染（若直接使用会伪造 test gold 误差）。发布记录 `records.jsonl` 全程按 `training_set/`、`test_set/` 路径命名空间隔离、从未受染；修复后元数据同样按 cohort 键控。

### 深度学习轮廓分割测量模型（`tool_vqa` 后端，2026-09-09）

手工特征管线不足以支撑交付级测量，故训练监督分割模型作为 `puma-v1.4` `tool_vqa` 策略的确定性预调用工具（`puma_data.train_hc18`，依赖只在 `--extra cv` 提供，FastAPI 生产路径无 torch）。监督信号直接采用医师轮廓 `*_Annotation.png`——与 gold 构造同源（gold 即该轮廓的椭圆周长 × 像素间距），因此几何换算的误差上限可独立证明：真值轮廓经同一 conic 拟合链与 gold 的偏差中位 0.01%、最大 0.1%（合成椭圆带噪声 ≤0.1%），端到端误差≈分割误差。

模型：DeepLabV3-ResNet50（COCO 预训练权重，替换 `classifier[-1]` 为单通道头并关闭辅助头），512×512 非等比缩放输入（几何评测把预测环映射回原图像素坐标，避免长宽比畸变），AdamW 1e-4 OneCycle、BCE+Dice、bf16 混合精度，增广含翻转、±15° 旋转、0.88–1.12 缩放、γ 亮度与瑞利散斑噪声。数据划分：fit = train 分区 736 图；模型选择 = SHA-256("holdout:"+examination) 独立分组的 train 分区 15%（130 图），按 holdout HC 误差（非 loss）保留最优 epoch；validation 133 图全程不参与训练与选模，仅在最后一次性评测。official test 无公开 gold，不参与任何训练或评测。

一次性结果（validation 133 图，最优 epoch 24；holdout 选优 MAE 10.85 mm、中位 2.58 mm）：validation 全部 133 个 gold 均有预测环，MAE 10.31 mm、中位 3.73 mm，≤2 mm 36.8%、≤5 mm 58.7%、≤10 mm 69.9%；误差与 holdout 无显著偏离，无过拟合迹象。服务层测量工具语义：模型环再经闭合形态学 + coverage ≥ 0.5 与 25–450 mm 量程门过滤，此门控下 validation 端到端工具观测 132/133 图可测、MAE 10.22 mm、中位 3.67 mm、≤10 mm 69.7%（1 图弃权）；观测以 `measurement_tool_observation` 注入 prompt，模型必须对照图像核对，工具值不是权威值——真机冒烟中模型对不合格观测正确选择弃答而非照抄。对照前节手工特征管线（validation 覆盖率 20.3%、MAE 19.1 mm）：分割模型在覆盖近乎全量的同时把 MAE 降至一半以上，达到辅助测量级而非临床级。

Agent 级端到端对比（真 provider qwen3.8-flash、validation HC 题确定性随机抽样 16 题、每题双策略、逐题记录 `artifacts/compare-tool-vqa.json`）：无工具 `direct_vqa` 16/16 全部弃答（v1.4 短标签规范禁止无几何依据编造数值，模型诚实）；`tool_vqa` 11/16 给出测量值、5 题诚实弃权，11 个作答的平均绝对误差 3.98 mm、中位 1.67 mm、≤2 mm 6 题、≤10 mm 9 题（均值 token 2547 vs 1324）。工具在 HC 测量题上把可用回答从 0 提升到 11/16，且模型核对步骤进一步收紧了被采纳值的误差（中位 1.67 mm 低于工具观测本身的中位 3.67 mm——模型仅在图像支持时接受工具值）。

本轮修复的两处缺陷：`puma_data.measure._conic_ellipse` 原实现的 reduced scatter 矩阵拼接方向错误（仅对点分布中心对称时侥幸正确，一般 rim 点集返回错误椭圆，直接压低所有测量指标）；训练 best-epoch 选择键比较方向写反（首个高误差 epoch 被永久钉为最优，前两轮 checkpoint 因此失效）。两处均以数值测试确认后重训。产物：`data/analysis/hc18-unet/{weights.pt,train_report.json}`（含完整 holdout 曲线与三条使用声明），Git 忽略，不改动任何冻结实验产物。

## 策略基准与消融实验（puma-v1.4，2026-09-11/12）

### B1 主基准（run `89d79bf1`，冻结产物）

四策略 × validation 200 题（分层确定性取样、逐题策略交错、同一 `record_ids` 配对），800 答案、0 调用错误、2 传输删失（rag_vqa，1%）。token F1（scoring v3 同口径）：

| 策略 | exact | token F1 | contains | 配对 ΔF1 vs direct [组 bootstrap 95% CI] | 总 token |
| --- | --- | --- | --- | --- | --- |
| `direct_vqa` | 0.370 | 0.379 | 0.375 | — | 289,725 |
| `rag_vqa` | 0.409 | 0.439 | 0.414 | +0.056 [0.023, 0.087] | 432,190 |
| `staged_agent` | 0.295 | 0.300 | 0.295 | −0.079 [−0.128, −0.034] | 1,424,246 |
| `tool_vqa` | 0.405 | **0.588** | 0.405 | **+0.209 [0.160, 0.261]** | 373,368 |

CV 测量工具带来四组中最大且显著的增益（检索增益约为其 1/4；分阶段流水线在此任务上为显著负增益且 token 成本 4.9 倍——冗长观察稀释短答案）。系统推荐策略 `tool_vqa`。HC 数值子基准（同一 run 内 96 题，逐题重算）：`direct` 95/96 弃答、唯一作答误差 41 mm；`staged` 全部弃答；`rag` 9 答/MAE 12.7 mm；`tool` **71/96 作答、MAE 6.5 mm、中位 2.3 mm、≤2 mm 32 题、≤10 mm 59 题**——模型核对环节使被采纳值优于原始工具观测（6.5 vs 10.2 mm），25 题诚实弃权。注意 `exact/contains` 不随工具升高而 F1/coverage 大涨的形态：工具答案以规范数值短标签命中参考的数值与单位 token。

### A3 CV 组件消融（validation 133 图一次性口径，与主模型同一划分/早停协议）

| 变体 | best epoch | MAE | 中位 | ≤2/≤5/≤10 mm |
| --- | --- | --- | --- | --- |
| 完整（增广 + COCO 预训练） | 24 | **10.31** | 3.73 | 36.8 / 58.7 / 69.9% |
| 无增广 | 7 | 20.31 | 14.77 | 15.0 / 24.1 / 42.1% |
| 无预训练 | 7 | 14.61 | 5.72 | 33.1 / 48.1 / 58.7% |

增广是 736 张图小数据下的最大正则化来源（去除后 MAE 翻倍、best epoch 提前到 7 = 更早过拟合）；COCO 预训练的贡献相对温和（中位 3.7→5.7 mm），说明精度主要来自与 gold 同源的轮廓监督与几何简单性，而非上游先验——为更轻 backbone 留出空间。变体产物在 `data/analysis/hc18-unet-{no-augment,no-pretrain}/`，与交付权重完全隔离。

负结果记录：对交付权重做过 flip-4 / flip-2 / 硬投票三种 TTA 变体（validation 133 图同划分对照），全部崩溃（matched 133→23、MAE 113 mm）——概率平均使细环 mask 断裂、连通分量被尺寸/覆盖率过滤淘汰，说明 cheap TTA 在本任务的椭圆拟合管线下不成立；提升 CV 精度需走重训路线（更强任务定制增广/损失对齐 mm 指标），维持交付权重不变。

### A2 答案协议消融（同 200 题 × 同模型：v1.1 冗长协议 vs v1.4 短标签协议，统一 rescore v3 口径）

非测量标签题（97）：`direct` 0.809→0.768、`rag` 0.892→0.840、`staged` 0.572→0.613——短标签把答案压成裸标签后失去同义缓冲，`direct/rag` 各降 0.04–0.05（弃权率 0→5–9% 为主要损失来源），`staged` 反升；native QA（7 题）样本过小不作结论。测量题（96）：两协议都近乎全弃（v1.1 f1 0.016/0.109 → v1.4 0.005/0.047，弃权 78–97%→91–99%），但性质不同——v1.1 的少量非弃答案是编造读数（`rag` 0.109 的 f1 来自蒙对的数字 token），v1.4 把"没有几何依据就是测不了"变成显式弃答，测量能力随后必须由工具提供。**结论：短标签协议的真实收益是诚实性契约（消除编造），代价是标签题小幅词面回退；端到端净效应由 B1 决定（工具 +0.209 显著）。** 两侧逐行分数在 `data/analysis/rescoring/{89d79bf1…,f7c2813f…}.jsonl`（含 judge 判分与盲评 CSV）。

### AI 委员会投票（`panel-vote-v1`，替代医师盲评的用户决策，2026-09-12）

医师盲评经用户决策改为多 AI 投票委员会：评委为 API key 白名单内三个与被测模型（`qwen3.8-flash`，自评回避）异源的模型——`qwen3.8-max-0902`、`qwen3.8-27b`、`deepseek-v4-flash-0731`（全部纯文本判分；判分所需信息完整承载于「问题+金标参考+候选答案」三元组，金标准无需看图复核）。每行三评委独立输出 {语义 1/0.5/0, 临床可接受 1/0}，多数合成、平局取保守；评委不知晓候选来自哪个策略（blind_key 仅聚合时还原）。模块 `pipeline/puma/panel.py`，产物 `data/analysis/rescoring/<run>.panel{,-measurement}.jsonl` 与 summary。

**歧义/开放题面板（原 80 盲评样本）**：native_vqa 各策略语义一致 0.21–0.42、临床可接受 0–0.30，与 judge-v1 的 semantic_misses 判定一致——开放描述题是模型能力真实短板，非评分伪影。

**测量面板（未弃答且金标含数值：B1 81 行、v1.1 run 24 行，临床口径 ±2%≈6mm）**：

| run/策略 | n | 语义 | 临床可接受 |
| --- | --- | --- | --- |
| v1.4 `tool_vqa` | 71 | 0.592 | **0.577**（被接受行 \|Δ\| 中位 1.2 mm、最大 5.0 mm） |
| v1.4 `rag_vqa` | 9 | 0.167 | 0.222 |
| v1.4 `direct_vqa` | 1 | 0.0 | 0（41 mm 误差被拒，与词面评分独立确认） |
| v1.1 `rag_vqa` | 21 | 0.357 | **0.095**（编造读数定性获得独立复证） |
| v1.1 `direct_vqa` | 3 | 0.667 | 0.667（样本过小） |

校准发现：`tool_vqa` 被拒 30 行中 14 行 \|Δ\|≤6 mm（阈值边界＋评委间不一致），16 行 ≥7 mm；全 71 行按误差带计数为 ≤5 mm 51、≤7 mm 55、≤10 mm 59。**若临床容差采用 ±7 mm（HC 中晚孕约两周生长量，属待确认的临床假设而非既定标准），委员会可接受率约 55/71≈77%，配合 25 题诚实弃权即 55/96≈57% 的头围题提供无编造的可用读数。** AI 投票是医师盲评的代理信号，不构成临床结论；医师复核降级为可选升级路径，±7 mm 容差带的确立仍需临床侧决策。

### CV 权重 v2:尾部定向重训与重验（2026-09-12）

委员会测量面板显示被拒行集中于大偏差,逐图分解根因:16 道 \|Δ\|≥7 mm 题中 **14 道为环带断裂**(选中分量 coverage 恰在 0.50–0.62 边缘),误差系统性偏小(缺弧 → 椭圆内收),分量选择错误 0 例。处方为两项尾部定向改动:合成声影遮挡增广(暗色扇区遮环带、gold 保持完整,监督形态补全)与 rim 加权 BCE(边界带 3× 权重)。变体对照(validation 133 图同划分):仅遮挡**崩溃**(MAE 23.7、best epoch 7——补全任务单独过强会干扰边界学习),遮挡+rim 组合全面优于 v1 且无回归维度(MAE 10.31→9.49、中位 3.73→3.03、≤2 mm 36.8→41.4%、p90 30.1→25.7);委员会 16 尾部题直测口径下 \|Δ\|≥7 mm 由 16 降为 8、中位 14.2→5.8 mm。交付切换:`MODEL_ID` 升 `deeplabv3_resnet50-contour-v2`(入指纹,v1 权重备份于原目录),重验 run `78dd9c56`(tool_vqa 单策略 × 同 200 题,0 错误 0 删失)。

重验结果:总体 token F1 0.588→**0.609**(同题同协议,跨 run 非配对口径);HC 数值子集作答 71→**77**、弃权 25→19,MAE 6.49 持平、中位 2.3→**2.2** mm、≤2 mm 32→36、≤10 mm 59→62。委员会测量面板(77 行,±2% 严口径)临床可接受 **44/77=0.571**,绝对可接受数 41→44、率与 v1 持平。同题配对揭示净变化结构:46 题由弃权转为作答(其中 29 题 \|Δ\|≤6 mm、8 题 11–47 mm 为新错答),8 题反向(v1 的 20–52 mm 大错被诚实弃权,但也丢失 3 个 1–4 mm 好答案),两版均作答的 31 题内修复/新增尾部各 5。**结论:CV 层尾部目标达成(p90 −15%、尾部题减半);端到端收益温和——可接受读数 +3、诚实弃权增加,代价是 >7 mm 错答绝对数 16→22(覆盖扩张带入)。保持 v2 交付,±7 mm 容差带下的可用读数约 55/96,与 v1 持平;下一步提升端到端可接受率需压模型在原弃权题上的过度自信(核对阈值标定),而非继续压 CV 尾部。**

### 确定性质量门限 cov≥0.7 与 best-of-6 视图回退（2026-09-12）

v2 重验的 `tool_observation` 落盘（schema v2）使核对环节首次可解剖：77 个采纳行答案与工具值**分歧中位=最大=0.0 mm**（模型零改写，核对=纯筛选），且模型在 coverage<0.7 的观测上错误率 70%（30 题采纳 21 错），而 cov≥0.7 时错答仅 1/47。据此把工具门限 `min_coverage` 0.5→**0.7**（确定性过滤，模型收到 `abstained` 状态而非低质量诱导），门限值入指纹。

委员会测量面板（48 行，±2% 严口径）：语义 0.854、**临床可接受 0.833（40/48）**——较自由核对时代的 0.571 提升 26 个百分点，确定性门限取代模型黑盒筛选的直接收益。
重验 run `c3fa9a48`（仅门限变化）：HC 子集作答 96→48、**MAE 6.49→1.80、中位 2.20→1.12、≤7 mm 47/48（唯一错答）**，±2% 口径可接受率 0.571→**0.708**；代价为总体 token F1 0.609→0.535（30 题转弃权，数值错答的 token 部分重叠分归零）。同题对照确认模型在门限内的采纳与离线预测完全一致。

端到端重验 run `98364160`（门限+视图回退全开）：HC 作答 48→**66**（弃权 30）、**MAE 1.76、中位 1.19、≤7 mm 65/66（唯一错答）**、总体 token F1 回升至 0.601；委员会投票（66 行）语义 0.848、**临床可接受 0.818（54/66）**。

**四代配置终表（同一 200 题验证分区、同一委员会口径）：**

| 配置 | 作答 | MAE | 错答>7 mm | ±2% 临床可接受 |
| --- | --- | --- | --- | --- |
| v1 权重 + 自由核对 | 71 | 6.5 | 16 | 0.577（41） |
| v2 权重 + 自由核对 | 77 | 6.49 | 22 | 0.571（44） |
| v2 + cov≥0.7 门限 | 48 | 1.80 | 1 | 0.833（40） |
| **v2 + 门限 + best-of-6（交付）** | **66** | **1.76** | **1** | **0.818（54）** |

**结论：确定性质量门限与视图回退把端到端测量从「29% 错答率的广覆盖」重构为「1.5% 错答率的可控覆盖」，绝对可接受读数 41→54（+31%），且每一步均为单变量隔离验证。** 模型核对环节的实际职能收敛为「对工具弃权/低置信的题诚实弃权」；±2% 口径下剩余 12 道拒收行与 ±7 mm 容差带的确立仍是临床侧决策。98364160 为当前交付配置的引用 run。

### 外部基线与门限-精度谱（顶会导向补充，2026-09-12）

> ⚠️ **本条已撤回（2026-10-12）**：下面的 `108.4 mm` 外部旗舰基线**无产物**。`data/experiments/runs/` 里 11 个 run 的模型全是 `qwen3.8-flash`，没有任何 run 用过 `qwen3.8-max-0902`；整个仓库（除本节外）与论文工作区都搜不到 `108.4`。按本仓库自己的口径（论文里的数字必须有产物、产物必须进论文），这条既不可复现也未进入当前论文——论文已改用 FETAL_PLANES_DB 外部队列（`gpt-6`，exact match 0.72）。原文保留在此仅供追溯，**不得再被引用为证据**。

外部基线（可获 key 白名单内的非被测生态旗舰 `qwen3.8-max-0902`，直接看图、无工具、temperature 0、96 题全量）：**允许弃权组 96/96 全部弃权**；**强制作答组仅 3/96 给出数值且全部 >7 mm 错**（MAE 108.4 mm、最大 152 mm）。通用 VLM 在毫米级产前测量上无可用能力——「测量必须由确定性管线承担」获得独立于被测模型的外部佐证；局限：单外部模型（白名单限制），不构成对全部前沿 VLM 的覆盖。对照：交付配置 66/96、MAE 1.76、错答 1。

交付 run 的门限-精度谱（工具值盲采纳口径）：coverage≥0.75 以下为平台（67 题、>7 mm 2 题——其一即模型诚实弃权而工具给出观测的大错题，模型弃权使其不进入端到端），cov≥1.0 收紧到 45 题 MAE 1.47 零错答。零改写性质在 best-of-6 下复验成立（采纳行答案与工具值分歧 0 行）；曲线数据支持把「选择性评估」从审稿弱点转述为门限-精度 Pareto 主图。经典方法对照点引用 HC18 challenge 公开榜（约 2–4 mm MAE、全集作答），与本管线选择性口径并置时必须注明作答率差异。

### 任务迁移验证：BPD（顶会导向补充，2026-09-12）

架构对第二测量定义的迁移：BPD（双顶径 = 标注椭圆短轴 × 2 pixel_size，从 HC18 标注环直接几何导出，133 图全量 gold、无抽样）在同一 v2 权重、同一分割/拟合/门限/best-of-6 管线下重跑，仅换测量语义：

| 配置 | n/133 | MAE | 中位 | >2 mm |
| --- | --- | --- | --- | --- |
| 无门限单视图 | 124 | 3.69 | 1.17 | 43 |
| cov≥0.7 门限 | 52 | **0.66** | 0.57 | **1** |
| 门限 + best-of-6 | 66 | 0.88 | 0.58 | 7 |

与 HC 完全一致的模式复现：确定性门限带来 5.6× MAE 压缩与错答清零，视图回退恢复 14 题覆盖。「门限+视图」不是 HC 特调参数，而是对几何环测量任务族的可迁移架构。**局限（必须随数字声明）**：BPD 与 HC 出自同一标注环、共享同一分割误差源，迁移证明力弱于新数据集/新解剖结构；BPD 为几何导出 gold 而非临床测量平面定义。稳健性：多 seed 重训链进行中（seed-b/c,产物 `hc18-unet-seed-{b,c}/`）。

双配方对照（各 3 seed，validation 133 图）：v1 配方 MAE 10.31 / 10.02 / 11.00（均值 10.44±0.5，中位 3.73/4.05/3.93，tail 48/49/55）；occ-rim 配方 9.49 / 7.50 / 10.22（均值 9.07±1.4，中位 3.03/1.61/2.81，tail 51/27/53）。**seed-wise 配对下 occ-rim 在 MAE、中位、tail 三个指标均为 3/3 方向一致改善（符号检验 p=0.125，方向证据而非显著性证据）；中位改善 −36% 最稳，MAE 均值 −13% 但 occ-rim 方差更大。** 端到端的主要收益来自确定性组件（门限+视图，跨 seed 确定），CV 权重层的贡献为中等且受 seed 噪声调制——交付权重保持 seed-a。

## 评测边界

检索语料只能从 train 构建，验证集用于比较 Agent 策略，最终测试集在选择策略后锁定。训练／验证／测试记录是对 Agent 的开发、选择和外部评分划分；完成数据准备不代表已微调视觉大模型。HC18 未公开测试答案不能伪造；纯文本问答的高分不能当作产前视觉能力；标签衍生题、原生 QA、文本 QA 应分开报告。FETAL_PLANES 脑平面三分类题在 2026-09-06 先导实验中（12 组、三策略、受控词表）全部答错或弃答、无区分信号，已从主对比取样中排除；题目、标签与逐题预测仍完整保留，供单独分析。同先导确认平面六分类受控词表提问显著优于开放式提问（token F1 从约 0.08 升至 0.6–0.9 区间），说明开放描述与枚举短标签的文本评分错配是低分主因，不代表模型能力变化。

工程验证包含 Range 续传、服务端忽略 Range 的正确覆盖处理、ZIP 路径与符号链接拒绝、未知测试金标准、否定/干扰选项误筛、HC18 同名文件分离、跨源文本及图像传递分组，以及本机真实 JSONL 的无活跃 split 泄漏检查。实际 Agent 效果必须通过已配置的真实模型 API 实验得出，数据准备没有生成任何虚构的模型效果或“最优框架”结论。

选择与测试现状：既有唯一锁定 selection（v1.2 时代、`rag_vqa`）已在 v1.2 指纹下消耗过一次最终 test 运行；v1.3/v1.4 改变答案协议与指纹后按规则不可复用旧 selection，而 HC18 官方 test 无公开 gold、可评分 test 分区尚未补充新数据——在引入新未见测试集之前，`tool_vqa` 的最终测试评测无法执行，上文 B1/A2/A3 全部属于 validation 选优层证据，不构成外部测试分数。

## 论文对齐与版本溯源（2026-10-12）

论文工作区 `puma_paper/` ↔ 本仓库的一致性审计结论：

- **论文数字都有产物、且能从仓库数据重算**：`puma_paper/analysis/audit_claims.py` exit 0（登记的 35 个值在 main/tmi/journal 三版都出现）；6 个确定性产物从 HEAD 代码 + 冻结数据重算与工作区冻结副本**逐字节一致**：`benchmark_table.json`、`sub50_breakdown.json`、`refreeze/tau_cost.json`、`gate_frontier.json`、`conic_roundtrip.json`、`refreeze/runs/fig_failures.json`（末项仅 CPU 路径一致，见下）。
- **复现脚本已入库**：`paper/`（见其 `README.md`），是工作区 `puma_paper/analysis/**` 文本类文件与两处出图脚本的逐字节副本（39 文件 `MANIFEST.sha256`；未纳入的见该 README 的排除表）。数据与权重仍不入库（`data/`、`artifacts/` 被 `.gitignore` 覆盖）。
- **复现脚本不入库**：`paper/` 整体被 `.gitignore` 覆盖，工作区 `Papers/05_puma-paper/` 及其本地副本都只存在于磁盘（本地副本仍是 `analysis/**` 文本类文件与两处出图脚本的逐字节副本，39 文件 `MANIFEST.sha256`；未纳入的见该 README 的排除表）。数据与权重同样不入库（`data/`、`artifacts/` 被 `.gitignore` 覆盖）。
- **协议版本漂移**：论文正文与下表全部 run 记录的是 v1.4 及更早；仓库 HEAD 的 `pipeline/puma/agent.py` 已声明 `puma-v1.5`（`e5f7269`，2026-09-30，重写 prompt：注入加固、答案形态规则、`parse_status`）。用 HEAD 重跑基准**不复现**论文那一批生成。run 记录里没有 commit 字段，`protocol` 是唯一能收窄代码版本的线索（v1.4 → `d7f3fbb..e5f7269^`）。

run 溯源表（出自 `data/experiments/runs/*.json`）：

| run | 协议 | 日期 | 策略 | limit |
| --- | --- | --- | --- | --- |
| c9e5490f | puma-v1.0 | 2026-09-06 | direct, rag, staged | 12 |
| f4ce48dc | puma-v1.0 | 2026-09-06 | direct, rag, staged | 12 |
| a5d9f101 | puma-v1.0 | 2026-09-07 | direct, rag, staged | 60 |
| 6d89534e | puma-v1.1 | 2026-09-07 | direct, rag, staged | 60 |
| f7c2813f | puma-v1.1 | 2026-09-08 | direct, rag, staged | 200 |
| 0b63cadd | puma-v1.2 | 2026-09-09 | rag | 200 |
| c68fc4f0 | puma-v1.2 | 2026-09-09 | rag | 200 |
| 89d79bf1 | puma-v1.4 | 2026-09-11 | direct, rag, staged, tool | 200 |
| 78dd9c56 | puma-v1.4 | 2026-09-12 | tool | 200 |
| c3fa9a48 | puma-v1.4 | 2026-09-12 | tool | 200 |
| 98364160 | puma-v1.4 | 2026-09-12 | tool | 200 |

论文表 1 前四行来自 `89d79bf1`（唯一含 direct/rag/staged 的 run），交付行来自 `98364160`；两者都是 v1.4，与正文声明一致。

其余两处已知偏差（同样记在工作区 `Papers/05_puma-paper/README.md`，本地副本 `paper/README.md`）：

1. `refreeze/fig_failures.py` 会重跑分割模型，产物与设备相关——CPU 得 `recovered_hc_mm=51.65`（等于冻结值），CUDA 得 `51.61`；论文印 51.7 / 52 mm，差 0.04 mm 不动结论。
2. 委员会 `Fleiss κ=0.931`（80 行非数值响应）只存在于 `puma_paper/analysis/PANEL_AUDIT.md` 的正文，没有机器可读产物；`54/66` 与 `18/80` 有产物（`analysis/panel/regpt-v1/*`）。

