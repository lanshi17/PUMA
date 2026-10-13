# MICCAI 投稿清单（CMT 表单用）

来源：MICCAI 2026 Paper Submission Guidelines（2027 征稿未发布前的最新已公布规则）
URL: https://conferences.miccai.org/2026/en/PAPER-SUBMISSION-GUIDELINES.html
检查日期：2026-10-11

---

## 1. Statement of Novelty / Impact（≤500 字符，作者匿名）

**推荐版（456 字符，留 44 字符余量）**

```
Risk control bounds how often a system errs, not how badly. On two pre-registered HC18 splits (three retrained seeds each), exact Clopper-Pearson calibration of a completeness threshold is indistinguishable from a hand-set floor yet remains compatible with a 271.3 mm error. An anatomically defined admissibility region, not the threshold, removes that family for 0.4 coverage points instead of 19. Significance: impact of the conclusion, not a new method.
```

备选（均在限额内，余量更小）：

- 497 字符：结尾改为 "Significance: impact of the conclusion, not a new architecture."
- 495 字符：以 "Selective prediction bounds how often a system errs..." 开头的版本

⚠️ 起草时第一版 **644 字符，超限 144**。提交前务必再数一次实际字符数（CMT 的计数口径可能与 `len()` 不同）。

---

## 2. 分类选择（必需）

- **Primary**：MIC（或 CAI——本工作是评估/方法学，建议 MIC 下的 evaluation/trustworthy AI 方向）
- **Secondary**：**必须**在 Body、Modalities、Application 三类里**各选至少一个**
  - Body：Fetal / Obstetric
  - Modalities：Ultrasound
  - Application：Obstetrics / Clinical translation / Trustworthy AI
- 官方说明：分类用于 Toronto Paper Matching System 匹配审稿人，选区越完整匹配越好

---

## 3. 强制事项（缺一项即桌面拒）

- [ ] **意向投稿**（title / 完整作者列表 / 利益冲突 / 分类 / 摘要）
- [ ] **至少一位共同作者注册为审稿人**（每篇论文需一位唯一审稿人；学生审稿人须有一作发表记录）
      → 官方原文："Your paper will be desk-rejected if none of your co-authors signed up."
- [ ] 使用官方模板，**不得改动**（已按此整改：`documentclass[runningheads]{llncs}`、官方匿名作者块、`\keywords` 段、无任何垂直间距改写）
- [ ] 正文 ≤8 页 + 参考文献 ≤2 页（当前：正文恰好 8 页，References 第 9–10 页）
- [ ] 数据使用声明（来源 / 许可 / 伦理审批）——**已写在正文 Availability 段**
- [ ] 双盲：PDF 元数据、正文、代码/数据链接均不得泄露身份（已核查：元数据为空、无本地路径、无仓库链接）

---

## 4. 补充材料规则（2026 起收紧）

- **仅限多媒体**（avi / mp4 / wmv）；**PDF 不得作为补充材料**（除非引用未发表论文的匿名版）
- 不得包含证明、额外分析、结果或幻灯片
- 正文必须自足：审稿人**无义务**查看补充材料
- 本项目正文已**删除**对 supplementary 的承诺（原第 114 行"retained in supplementary paired tests"）

---

## 5. 辅助命令（本地自查）

```bash
cd puma_paper/paper
pdflatex main && bibtex main && pdflatex main && pdflatex main
pdfinfo main.pdf | grep -iE "author|title|subject"     # 应为空
pdffonts main.pdf | awk 'NR>2 && $(NF-3)=="no"' | wc -l # 应为 0
strings main.pdf | grep -iE "/mnt/data|lanshi"          # 应为空
cd .. && code/pipeline/.venv/bin/python analysis/audit_claims.py   # exit 0
```

---

## 6. 尚未完成

- `paper/tmi.tex`（IEEE 版）仅 5 页，投 TMI 需扩写方法细节、完整相关工作与更充分分析
- `paper/journal.tex` 与 `main.tex` 逐字节相同，非期刊化扩写版
