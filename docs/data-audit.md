# PUMA 数据来源、筛选与划分审计

审计日期：2026-09-06。实际下载收据见 `data/downloads.json`，当前规范化数据与精确计数见 `data/processed/manifest.json`。来源可访问、文件已下载、可用于产前视觉任务、临床答案已验证，是不同的状态。

## 复现命令

```bash
uv run --project pipeline python -m puma_data catalog
uv run --project pipeline python -m puma_data bootstrap --data-dir data
uv run --project pipeline python -m puma_data download --sources fetal_planes --data-dir data
uv run --project pipeline python -m puma_data prepare --data-dir data --pmc-max-articles 500
uv run --project pipeline pytest pipeline/tests/test_data.py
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

## 评测边界

检索语料只能从 train 构建，验证集用于比较 Agent 策略，最终测试集在选择策略后锁定。训练／验证／测试记录是对 Agent 的开发、选择和外部评分划分；完成数据准备不代表已微调视觉大模型。HC18 未公开测试答案不能伪造；纯文本问答的高分不能当作产前视觉能力；标签衍生题、原生 QA、文本 QA 应分开报告。FETAL_PLANES 脑平面三分类题在 2026-09-06 先导实验中（12 组、三策略、受控词表）全部答错或弃答、无区分信号，已从主对比取样中排除；题目、标签与逐题预测仍完整保留，供单独分析。同先导确认平面六分类受控词表提问显著优于开放式提问（token F1 从约 0.08 升至 0.6–0.9 区间），说明开放描述与枚举短标签的文本评分错配是低分主因，不代表模型能力变化。

工程验证包含 Range 续传、服务端忽略 Range 的正确覆盖处理、ZIP 路径与符号链接拒绝、未知测试金标准、否定/干扰选项误筛、HC18 同名文件分离、跨源文本及图像传递分组，以及本机真实 JSONL 的无活跃 split 泄漏检查。实际 Agent 效果必须通过已配置的真实模型 API 实验得出，数据准备没有生成任何虚构的模型效果或“最优框架”结论。
