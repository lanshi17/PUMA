import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronRight,
  CircleHelp,
  Clock3,
  Database,
  ExternalLink,
  FileImage,
  FlaskConical,
  History,
  Info,
  Layers3,
  LoaderCircle,
  LockKeyhole,
  MessageSquareText,
  RefreshCw,
  ScanLine,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  api,
  errorMessage,
  formatDate,
  formatDuration,
  formatNumber,
  formatPercent,
  STRATEGIES,
  strategyName,
  validateImage,
} from "./api";
import type {
  Answer,
  DataRecord,
  DatasetSummary,
  Experiment,
  Health,
  Selection,
  Split,
  Strategy,
} from "./api";

type Workspace = "questions" | "datasets" | "experiments";
const navigation = [
  { id: "questions", label: "图像问答", caption: "Visual Q&A", icon: ScanLine },
  {
    id: "datasets",
    label: "数据工作台",
    caption: "Data workspace",
    icon: Database,
  },
  {
    id: "experiments",
    label: "实验对比",
    caption: "Agent evaluation",
    icon: FlaskConical,
  },
] as const;

function Notice({
  children,
  kind = "info",
}: {
  children: ReactNode;
  kind?: "info" | "error" | "success";
}) {
  return (
    <div
      className={`notice notice-${kind}`}
      role={kind === "error" ? "alert" : "status"}
    >
      <Info size={17} />
      <div>{children}</div>
    </div>
  );
}

function Empty({
  icon,
  title,
  children,
}: {
  icon: ReactNode;
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="empty-state">
      <div className="empty-icon">{icon}</div>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}

function App() {
  const [workspace, setWorkspace] = useState<Workspace>("questions");
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [checking, setChecking] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const checkHealth = useCallback(async () => {
    setChecking(true);
    try {
      setHealth(await api.health());
      setHealthError("");
    } catch (error) {
      setHealth(null);
      setHealthError(errorMessage(error));
    } finally {
      setChecking(false);
    }
  }, []);
  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);
  const configured = Boolean(health?.pipeline?.provider_configured);
  const pipelineUnavailable = health?.pipeline?.status === "unavailable";
  const serviceIssue =
    healthError ||
    (pipelineUnavailable
      ? "AI 分析服务未连接。请启动 Python 服务，并检查业务服务中的分析服务地址。"
      : "");
  const currentNavigation = navigation.find((item) => item.id === workspace)!;

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        跳转到工作区
      </a>
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(event) => {
            event.preventDefault();
            setWorkspace("questions");
          }}
          aria-label="PUMA 首页"
        >
          <span className="brand-symbol">
            <ScanLine size={27} strokeWidth={1.5} />
          </span>
          <span>
            <strong>
              PUMA<span className="brand-point">.</span>
            </strong>
            <small>PRENATAL ULTRASOUND</small>
          </span>
        </a>
        <div className="workspace-label">
          研究工作台 <span>WORKSPACE</span>
        </div>
        <nav className="main-nav" aria-label="工作区">
          {navigation.map((item) => (
            <button
              key={item.id}
              aria-label={item.label}
              className={`nav-item ${workspace === item.id ? "active" : ""}`}
              aria-current={workspace === item.id ? "page" : undefined}
              onClick={() => setWorkspace(item.id)}
            >
              <item.icon size={20} strokeWidth={1.6} />
              <span>
                {item.label}
                <small>{item.caption}</small>
              </span>
              {workspace === item.id && (
                <ChevronRight className="nav-arrow" size={15} />
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="connection-card">
            <span
              className={`status-dot ${configured ? "online" : "offline"}`}
            />
            <span>
              {checking
                ? "正在检查服务"
                : healthError
                  ? "业务服务未连接"
                  : pipelineUnavailable
                    ? "AI 分析服务未连接"
                    : configured
                      ? "模型已配置"
                      : "模型尚未配置"}
              <small>{health?.pipeline?.model || "等待服务端配置"}</small>
            </span>
          </div>
          <button
            className="settings-button"
            onClick={() => setSettingsOpen(true)}
          >
            <Settings2 size={17} />
            服务配置说明
            <ChevronRight size={14} />
          </button>
          <div className="research-note">
            <ShieldCheck size={16} />
            <p>
              用于产前超声研究与评估
              <br />
              模型回答需由专业人员核实
            </p>
          </div>
          <span className="sidebar-version">PUMA / RESEARCH EDITION</span>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            工作台
            <ChevronRight size={13} />
            <span>{currentNavigation.label}</span>
          </div>
          <div className="topbar-right">
            <span className="research-tag">科研用途</span>
            <button
              className="icon-button"
              aria-label="打开服务配置说明"
              onClick={() => setSettingsOpen(true)}
            >
              <CircleHelp size={19} />
            </button>
            <span className="avatar" aria-label="研究工作区">
              研
            </span>
          </div>
        </header>
        <main id="main-content" tabIndex={-1}>
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                PRENATAL ULTRASOUND MULTIMODAL ASSISTANT
              </div>
              <h1>{currentNavigation.label}</h1>
              <p>
                {workspace === "questions"
                  ? "从一张超声图像开始，让每一次回答都有据可查。"
                  : workspace === "datasets"
                    ? "审阅原始数据、分组划分与标注，建立可追溯的评测基础。"
                    : "在验证集上比较策略，锁定配置后进行最终测试。"}
              </p>
            </div>
          </div>
          {!checking && (serviceIssue || !configured) && (
            <div className="service-notice">
              <Notice kind={serviceIssue ? "error" : "info"}>
                {serviceIssue ||
                  "尚未配置多模态模型。完成服务端配置后，即可开始图像问答与实验评估。"}
              </Notice>
              <button
                className="text-button"
                onClick={() => void checkHealth()}
                disabled={checking}
              >
                <RefreshCw size={14} />
                重新检查
              </button>
            </div>
          )}
          <div hidden={workspace !== "questions"}>
            <Questions configured={configured} />
          </div>
          {workspace === "datasets" && <Datasets />}
          {workspace === "experiments" && (
            <Experiments configured={configured} />
          )}
          <footer className="page-footer">
            <span>PUMA · Prenatal Ultrasound Multimodal Assistant</span>
            <span>研究结果不替代临床诊断</span>
          </footer>
        </main>
      </div>
      <Configuration
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        health={health}
        onRefresh={checkHealth}
        checking={checking}
      />
    </div>
  );
}

function Configuration({
  open,
  onClose,
  health,
  onRefresh,
  checking,
}: {
  open: boolean;
  onClose: () => void;
  health: Health | null;
  onRefresh: () => Promise<void>;
  checking: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) dialog.current?.showModal();
    else dialog.current?.close();
  }, [open]);
  return (
    <dialog
      className="configuration-dialog"
      ref={dialog}
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      aria-labelledby="config-title"
    >
      <div className="dialog-heading">
        <span className="section-kicker">CONNECTION</span>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label="关闭配置说明"
        >
          <X size={20} />
        </button>
      </div>
      <h2 id="config-title">连接多模态模型</h2>
      <p>
        在 Python 服务端设置以下环境变量，然后重启服务。模型需要支持 OpenAI
        兼容的图像输入接口。
      </p>
      <dl className="environment-list">
        <div>
          <dt>PUMA_API_BASE_URL</dt>
          <dd>模型提供方的 API 地址</dd>
        </div>
        <div>
          <dt>PUMA_API_KEY</dt>
          <dd>模型提供方的 API 密钥</dd>
        </div>
        <div>
          <dt>PUMA_MODEL</dt>
          <dd>支持视觉输入的模型名称</dd>
        </div>
      </dl>
      <Notice>密钥仅保存在服务端环境中。此页面不收集或保存 API 密钥。</Notice>
      <div className="config-status">
        <span>当前模型</span>
        <code>{health?.pipeline?.model || "未配置"}</code>
      </div>
      <button
        className="primary-button"
        disabled={checking}
        onClick={() => void onRefresh()}
      >
        <RefreshCw size={16} className={checking ? "spin" : ""} />
        {checking ? "正在检查" : "重新检查连接"}
      </button>
    </dialog>
  );
}

function Questions({ configured }: { configured: boolean }) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [question, setQuestion] = useState("");
  const [strategy, setStrategy] = useState<Strategy>("staged_agent");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [history, setHistory] = useState<Answer[]>([]);
  const [historyError, setHistoryError] = useState("");
  const [historyLoading, setHistoryLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const answerRegion = useRef<HTMLDivElement>(null);
  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      setHistory(await api.history());
      setHistoryError("");
    } catch (cause) {
      setHistoryError(errorMessage(cause));
    } finally {
      setHistoryLoading(false);
    }
  }, []);
  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const selectFile = (chosen: File | undefined) => {
    if (!chosen || busy) return;
    const validation = validateImage(chosen);
    if (validation) {
      setError(validation);
      return;
    }
    setError("");
    setFile(chosen);
    setAnswer(null);
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!file || !question.trim() || !configured || busy) return;
    setBusy(true);
    setError("");
    setAnswer(null);
    try {
      const response = await api.ask(file, question.trim(), strategy);
      setAnswer(response);
      setHistory((items) =>
        [response, ...items.filter((item) => item.id !== response.id)].slice(
          0,
          50,
        ),
      );
      setHistoryError("");
      setTimeout(
        () =>
          answerRegion.current?.scrollIntoView({
            behavior: "smooth",
            block: "start",
          }),
        100,
      );
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <form
        onSubmit={(event) => void submit(event)}
        className="question-layout"
      >
        <section className="panel image-panel" aria-labelledby="image-title">
          <div className="panel-heading">
            <h2 id="image-title">
              <FileImage size={18} />
              超声图像
            </h2>
            <span className="muted-label">IMAGE INPUT</span>
          </div>
          <div
            className={`image-stage ${dragging ? "dragging" : ""} ${preview ? "has-image" : ""}`}
            onDragOver={(event) => {
              event.preventDefault();
              if (!busy) setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              selectFile(event.dataTransfer.files[0]);
            }}
          >
            <span className="stage-ruler" aria-hidden="true" />
            <div className="stage-top">
              <span>
                <span className="small-dot" />
                {preview ? "已载入图像" : "等待图像输入"}
              </span>
              <span>PUMA VIEWER</span>
            </div>
            {preview ? (
              <img
                className="ultrasound-preview"
                src={preview}
                alt={`待分析图像：${file?.name}`}
              />
            ) : (
              <button
                className="upload-target"
                type="button"
                onClick={() => input.current?.click()}
                disabled={busy}
              >
                <svg
                  className="biometry-mark"
                  viewBox="0 0 230 170"
                  aria-hidden="true"
                  focusable="false"
                >
                  <ellipse
                    className="bm-ellipse"
                    cx="115"
                    cy="85"
                    rx="88"
                    ry="64"
                  />
                  <g className="bm-caliper">
                    <line x1="14" y1="85" x2="216" y2="85" />
                    <line x1="14" y1="76" x2="14" y2="94" />
                    <line x1="216" y1="76" x2="216" y2="94" />
                  </g>
                </svg>
                <strong>拖入一张超声图像</strong>
                <span>或点击此处选择文件</span>
                <small>PNG、JPEG、WebP · 最大 10 MiB</small>
              </button>
            )}
            <div className="stage-bottom">
              <span>
                {file
                  ? `${(file.size / 1024 / 1024).toFixed(2)} MiB · ${file.type.split("/")[1].toUpperCase()}`
                  : "上传后可在此预览原始图像"}
              </span>
              <ScanLine size={17} />
            </div>
          </div>
          <input
            ref={input}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="visually-hidden"
            tabIndex={-1}
            aria-label="选择超声图像"
            disabled={busy}
            onChange={(event) => {
              selectFile(event.target.files?.[0]);
              event.target.value = "";
            }}
          />
          <div className="image-toolbar">
            <div className="file-label">
              <FileImage size={16} />
              <span title={file?.name}>{file?.name || "尚未选择图像"}</span>
            </div>
            <button
              className="text-button"
              type="button"
              disabled={busy}
              onClick={() => input.current?.click()}
            >
              {file ? "更换图像" : "选择文件"}
            </button>
            {file && (
              <button
                className="icon-button"
                type="button"
                disabled={busy}
                onClick={() => {
                  setFile(null);
                  setAnswer(null);
                }}
                aria-label="移除已选图像"
              >
                <Trash2 size={16} />
              </button>
            )}
          </div>
          <div className="image-guidance">
            <ShieldCheck size={17} />
            <p>
              上传前请去除姓名、就诊号等身份信息。清晰的原始图像有助于模型识别。
            </p>
          </div>
        </section>
        <section
          className="panel question-panel"
          aria-labelledby="question-title"
        >
          <div className="panel-heading">
            <h2 id="question-title">
              <MessageSquareText size={18} />
              提出问题
            </h2>
            <span className="tag">多模态</span>
          </div>
          <div className="question-form-body">
            <label htmlFor="question">你想了解这张图像的什么信息？</label>
            <div className="textarea-wrap">
              <textarea
                id="question"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                disabled={busy}
                maxLength={2000}
                placeholder="例如：这张图像显示了什么解剖结构？请说明判断依据及不确定之处。"
                rows={4}
                required
              />
              <span className="character-count">{question.length} / 2000</span>
            </div>
            <div className="suggestions">
              <span>试着提问</span>
              {["识别解剖结构", "判断标准切面", "说明图像局限"].map(
                (label, index) => (
                  <button
                    key={label}
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      setQuestion(
                        [
                          "这张产前超声图像显示了什么解剖结构？请结合可见特征说明判断依据。",
                          "这张图像是否符合某个胎儿超声标准切面？请描述可见标志，并说明不确定之处。",
                          "这张图像有哪些影响判读的局限？哪些信息无法从单张图像中确定？",
                        ][index],
                      )
                    }
                  >
                    {label}
                  </button>
                ),
              )}
            </div>
            <fieldset className="strategy-fieldset" disabled={busy}>
              <legend>
                问答策略<span>选择本次回答方式</span>
              </legend>
              {STRATEGIES.map((item) => (
                <label
                  className={`strategy-option ${strategy === item.id ? "selected" : ""}`}
                  key={item.id}
                >
                  <input
                    type="radio"
                    name="strategy"
                    value={item.id}
                    checked={strategy === item.id}
                    onChange={() => setStrategy(item.id)}
                  />
                  <span className="radio-decoration" aria-hidden="true" />
                  <span className="strategy-copy">
                    <strong>
                      {item.name}
                      <small>{item.short}</small>
                    </strong>
                    <span>{item.description}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            {error && <Notice kind="error">{error}</Notice>}
            <button
              className="primary-button submit-button"
              type="submit"
              disabled={!file || !question.trim() || busy || !configured}
            >
              {busy ? (
                <LoaderCircle size={18} className="spin" />
              ) : (
                <Sparkles size={18} />
              )}
              {busy ? "正在分析图像…" : "开始分析"}
              {!busy && <ArrowRight size={17} />}
            </button>
            <p className="submit-hint">
              {busy
                ? "模型正在处理图像与问题，请等待服务返回结果。"
                : !configured
                  ? "配置模型连接后可开始分析"
                  : "图像将发送至服务端配置的模型提供方"}
            </p>
          </div>
        </section>
      </form>
      {busy && (
        <div className="working-banner" role="status">
          <LoaderCircle size={19} className="spin" />
          <div>
            <strong>{strategyName(strategy)} 正在运行</strong>
            <span>完成后将展示回答、可用证据与各阶段摘要。</span>
          </div>
        </div>
      )}
      {answer && (
        <div ref={answerRegion} className="answer-region">
          <AnswerPanel answer={answer} />
        </div>
      )}
      <section className="panel history-panel" aria-labelledby="history-title">
        <div className="panel-heading">
          <h2 id="history-title">
            <History size={18} />
            最近问答<span className="count-badge">{history.length}</span>
          </h2>
          <button
            className="text-button"
            disabled={historyLoading}
            onClick={() => void loadHistory()}
          >
            <RefreshCw size={14} className={historyLoading ? "spin" : ""} />
            刷新
          </button>
        </div>
        {historyError ? (
          <div className="panel-padding">
            <Notice kind="error">{historyError}</Notice>
          </div>
        ) : history.length === 0 ? (
          <div className="history-empty">
            <MessageSquareText size={24} strokeWidth={1.3} />
            <div>
              <strong>
                {historyLoading ? "正在读取问答记录" : "这里将保存你的研究问答"}
              </strong>
              <p>
                {historyLoading
                  ? "请稍候。"
                  : "上传图像并完成一次分析后，即可回看回答与评估信息。"}
              </p>
            </div>
          </div>
        ) : (
          <div className="history-list">
            {history.map((item) => (
              <button
                className={`history-row ${answer?.id === item.id ? "selected" : ""}`}
                key={item.id}
                onClick={() => {
                  setAnswer(item);
                  setTimeout(
                    () =>
                      answerRegion.current?.scrollIntoView({
                        behavior: "smooth",
                        block: "start",
                      }),
                    50,
                  );
                }}
              >
                <span className="history-row-icon">
                  <FileImage size={19} />
                </span>
                <span className="history-row-copy">
                  <strong>{item.question}</strong>
                  <small>
                    {item.image_name} · {strategyName(item.strategy)}
                  </small>
                </span>
                <time dateTime={item.created_at}>
                  {formatDate(item.created_at)}
                </time>
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

function AnswerPanel({ answer }: { answer: Answer }) {
  return (
    <section className="panel answer-panel" aria-labelledby="answer-title">
      <div className="panel-heading">
        <h2 id="answer-title">
          <BookOpen size={18} />
          分析结果
        </h2>
        <span className={`tag ${answer.abstained ? "tag-amber" : ""}`}>
          {answer.abstained ? "暂无法确定" : "已完成"}
        </span>
      </div>
      {answer.metrics.usage_complete === false && (
        <div className="usage-notice">
          <Notice>
            模型提供方未返回完整用量，显示的 token 数量仅为已知部分。
          </Notice>
        </div>
      )}
      <div className="answer-layout">
        <div className="answer-main">
          <div className="answer-question">
            <span>本次问题</span>
            <p>{answer.question}</p>
            <small>
              {answer.image_name} · {formatDate(answer.created_at)}
            </small>
          </div>
          <p className="answer-text">{answer.answer}</p>
          {answer.limitations.length > 0 && (
            <div className="limitations">
              <h3>
                <ShieldCheck size={15} />
                局限与不确定性
              </h3>
              <ul>
                {answer.limitations.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="answer-metrics">
            <span>
              <Clock3 size={14} />
              {formatDuration(answer.metrics.latency_ms)}
            </span>
            <span>{formatNumber(answer.metrics.total_tokens)} tokens</span>
            <span>{answer.metrics.calls} 次调用</span>
            <span title={answer.model}>{answer.model}</span>
          </div>
        </div>
        <aside className="evidence-section">
          <h3>
            <Search size={16} />
            参考证据<span>{answer.evidence.length}</span>
          </h3>
          {answer.evidence.length ? (
            answer.evidence.map((item) => (
              <article className="evidence-item" key={item.id}>
                <div>
                  <span>{item.source}</span>
                  <small title="检索相关性分数，不代表诊断置信度">
                    相关性{" "}
                    {Number.isFinite(item.score) ? item.score.toFixed(3) : "—"}
                  </small>
                </div>
                <p>{item.text}</p>
                <code>{item.id}</code>
              </article>
            ))
          ) : (
            <p className="subtle-empty">本次回答未返回检索证据。</p>
          )}
        </aside>
      </div>
      {answer.stages.length > 0 && (
        <div className="stages-section">
          <h3>
            <Layers3 size={16} />
            执行阶段<span>服务返回的过程摘要</span>
          </h3>
          <div className="stage-list">
            {answer.stages.map((stage, i) => (
              <article className="stage-item" key={`${stage.name}-${i}`}>
                <div className="stage-marker">{i + 1}</div>
                <div>
                  <h4>
                    {stage.name}
                    <span>{formatDuration(stage.latency_ms)}</span>
                  </h4>
                  <p>{stage.summary}</p>
                  <small>{stage.status}</small>
                </div>
              </article>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

const domainLabels: Record<string, string> = {
  prenatal_visual: "产前超声图像",
  general_medical_visual: "通用医学图像",
  obstetric_text: "产科文本",
  general_medical_text: "通用医学文本",
};
const splitLabels: Record<string, string> = {
  train: "训练集",
  validation: "验证集",
  test: "测试集",
  quarantine: "待审阅",
  official_test_unlabeled: "官方无标注测试集",
};
const annotationLabels: Record<string, string> = {
  native_vqa: "原生问答",
  label_derived: "标签生成",
  source_text: "来源文本",
};
const roleLabels: Record<string, string> = {
  prenatal_labels: "产前超声标注",
  general_medical_control: "通用医学对照",
  caption_confirmed_prenatal_candidates: "图注确认的产前样本",
  obstetric_text: "产科文本检索",
  source_catalog: "数据来源目录",
};
const modalityLabels: Record<string, string> = {
  ultrasound: "超声图像",
  mixed: "混合医学图像",
  text: "医学文本",
  catalog: "来源索引",
};
const sourceStatus: Record<string, string> = {
  downloaded: "已下载",
  downloaded_subset: "已下载选定部分",
  catalog_only: "仅目录索引",
  incomplete: "下载未完成",
  processed: "已处理",
  ready: "已就绪",
  available: "可获取",
  pending: "待下载",
  not_downloaded: "未下载",
  blocked: "待处理",
  manual_download_required: "需手动下载",
  metadata_only: "仅元数据",
  partial: "部分下载",
  failed: "下载失败",
  requires_auth: "需要授权",
};

function Datasets() {
  const [data, setData] = useState<DatasetSummary | null>(null);
  const [records, setRecords] = useState<DataRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [split, setSplit] = useState<Split>("validation");
  const [selected, setSelected] = useState<DataRecord | null>(null);
  const [error, setError] = useState("");
  const [recordError, setRecordError] = useState("");
  const [loading, setLoading] = useState(true);
  const [recordsLoading, setRecordsLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let current = true;
    setLoading(true);
    api
      .datasets()
      .then((response) => {
        if (current) {
          setData(response);
          setError("");
        }
      })
      .catch((cause) => {
        if (current) setError(errorMessage(cause));
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [refresh]);
  useEffect(() => {
    let current = true;
    setRecordsLoading(true);
    setSelected(null);
    setRecords([]);
    setTotal(0);
    api
      .records(split)
      .then((response) => {
        if (current) {
          setRecords(response.records);
          setTotal(response.total);
          setRecordError("");
        }
      })
      .catch((cause) => {
        if (current) setRecordError(errorMessage(cause));
      })
      .finally(() => {
        if (current) setRecordsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [split, refresh]);
  return (
    <div className="data-workspace">
      <div className="workspace-tools">
        <span>
          <span
            className={`status-dot ${data?.manifest_version ? "online" : "offline"}`}
          />
          {data?.manifest_version ? "已载入数据清单" : "等待数据清单"}
          {data?.manifest_version && (
            <code title={data.manifest_version}>
              {data.manifest_version.slice(0, 12)}
            </code>
          )}
        </span>
        <button
          className="secondary-button"
          disabled={loading || recordsLoading}
          onClick={() => setRefresh((value) => value + 1)}
        >
          <RefreshCw size={15} className={loading ? "spin" : ""} />
          刷新数据
        </button>
      </div>
      {error && <Notice kind="error">{error}</Notice>}
      <div className="stats-grid">
        {[
          {
            label: "已收录记录",
            value: data?.summary.total,
            note: "包含清单内所有领域",
          },
          {
            label: "训练集",
            value: data?.summary.train,
            note: "检索与后续训练",
          },
          {
            label: "验证集",
            value: data?.summary.validation,
            note: "比较与选择 Agent",
          },
          {
            label: "测试集",
            value: data?.summary.test,
            note: "锁定策略后的最终评估",
          },
        ].map((item) => (
          <div className="stat-card" key={item.label}>
            <span>{item.label}</span>
            <strong>{formatNumber(item.value)}</strong>
            <small>{item.note}</small>
          </div>
        ))}
      </div>
      <div className="split-note">
        <ShieldCheck size={19} />
        <div>
          <strong>以患者、检查或来源文献为组划分数据</strong>
          <p>
            避免同图问答跨集合泄漏。官方划分与来源约束以生成的数据清单为准。
          </p>
        </div>
        <span className="group-count">
          {formatNumber(data?.summary.groups)} 个分组
        </span>
      </div>
      {data && Object.keys(data.summary.by_domain).length > 0 && (
        <div className="domain-list">
          {Object.entries(data.summary.by_domain).map(([domain, count]) => (
            <span key={domain}>
              {domainLabels[domain] || domain}
              <strong>{formatNumber(count)}</strong>
            </span>
          ))}
        </div>
      )}
      {data?.warnings.map((warning, i) => (
        <Notice key={i}>{warning}</Notice>
      ))}
      <section className="panel sources-panel">
        <div className="panel-heading">
          <h2>
            <Database size={18} />
            数据来源
            <span className="count-badge">{data?.sources.length ?? "—"}</span>
          </h2>
          <span className="muted-label">来源与许可可追溯</span>
        </div>
        {data?.sources.length ? (
          <div className="table-scroll">
            <table className="source-table">
              <thead>
                <tr>
                  <th>数据集</th>
                  <th>用途 / 模态</th>
                  <th>下载状态</th>
                  <th>许可与使用说明</th>
                  <th>
                    <span className="visually-hidden">来源链接</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.sources.map((source) => (
                  <tr key={source.id}>
                    <td>
                      <strong>{source.name}</strong>
                      <small>{source.id}</small>
                    </td>
                    <td>
                      <span>{roleLabels[source.role] || source.role}</span>
                      <small>{modalityLabels[source.modality] || source.modality}</small>
                    </td>
                    <td>
                      <span className="status-label">
                        <span
                          className={`status-dot ${["downloaded", "processed", "ready"].includes(source.status) ? "online" : "offline"}`}
                        />
                        {sourceStatus[source.status] || source.status}
                      </span>
                      <small>
                        {source.downloaded_bytes > 0
                          ? `${(source.downloaded_bytes / 1024 / 1024).toFixed(1)} MiB`
                          : "暂无已下载文件"}
                      </small>
                    </td>
                    <td>
                      <span className="license-text">
                        {source.license || "待核实"}
                      </span>
                      {source.notes && (
                        <small className="source-notes">{source.notes}</small>
                      )}
                    </td>
                    <td>
                      <a
                        className="icon-button"
                        href={source.url}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`打开 ${source.name} 来源页面`}
                      >
                        <ExternalLink size={16} />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty
            icon={<ArrowDownToLine size={24} />}
            title={loading ? "正在读取数据来源" : "尚无可展示的数据来源"}
          >
            完成数据下载与清单生成后，在此查看真实下载状态。
          </Empty>
        )}
      </section>
      <section className="panel records-panel">
        <div className="panel-heading">
          <h2>
            <BookOpen size={18} />
            样本浏览
          </h2>
          <div className="record-controls">
            <label htmlFor="record-split" className="visually-hidden">
              样本集合
            </label>
            <select
              id="record-split"
              value={split}
              onChange={(event) => setSplit(event.target.value as Split)}
            >
              <option value="train">训练集</option>
              <option value="validation">验证集</option>
              <option value="test">测试集</option>
            </select>
            <span className="muted-label">
              {formatNumber(total)} 条 · 展示前 {records.length} 条
            </span>
          </div>
        </div>
        {recordError ? (
          <div className="panel-padding">
            <Notice kind="error">{recordError}</Notice>
          </div>
        ) : records.length ? (
          <div className="record-browser">
            <div className="record-list">
              {records.map((record) => (
                <button
                  className={`record-item ${selected?.id === record.id ? "selected" : ""}`}
                  key={record.id}
                  onClick={() => setSelected(record)}
                >
                  <span className="record-icon">
                    {record.image_path ? (
                      <FileImage size={19} />
                    ) : (
                      <BookOpen size={19} />
                    )}
                  </span>
                  <span>
                    <strong>{record.question || "无问题文本"}</strong>
                    <small>
                      {record.source} ·{" "}
                      {domainLabels[record.domain] || record.domain}
                    </small>
                    <code>{record.id}</code>
                  </span>
                  <ChevronRight size={15} />
                </button>
              ))}
            </div>
            <div className="record-detail">
              {selected ? (
                <RecordDetail key={selected.id} record={selected} />
              ) : (
                <Empty icon={<Search size={25} />} title="选择一条样本">
                  查看图像、参考答案与分组信息。
                </Empty>
              )}
            </div>
          </div>
        ) : (
          <Empty
            icon={<Database size={26} />}
            title={
              recordsLoading ? "正在载入样本" : `${splitLabels[split]}暂无记录`
            }
          >
            {recordsLoading
              ? "正在读取数据清单。"
              : "运行数据下载与划分流程后，刷新即可审阅样本。"}
          </Empty>
        )}
      </section>
    </div>
  );
}

function RecordDetail({ record }: { record: DataRecord }) {
  const [imageError, setImageError] = useState(false);
  return (
    <article className="record-content">
      <div className="record-badges">
        <span className="tag">
          {domainLabels[record.domain] || record.domain}
        </span>
        <span className="tag tag-neutral">
          {annotationLabels[record.annotation_type] || record.annotation_type}
        </span>
      </div>
      {record.image_path &&
        (imageError ? (
          <Notice kind="error">无法载入此样本图像，请确认源文件已下载。</Notice>
        ) : (
          <div className="record-image">
            <img
              src={api.imageUrl(record.id)}
              alt={`数据样本 ${record.id}`}
              onError={() => setImageError(true)}
            />
          </div>
        ))}
      <h3>问题</h3>
      <p>{record.question || "无问题文本"}</p>
      <h3>参考答案</h3>
      <p className="reference-answer">{record.answer || "无参考答案"}</p>
      <dl className="record-metadata">
        <div>
          <dt>来源</dt>
          <dd>{record.source}</dd>
        </div>
        <div>
          <dt>所属集合</dt>
          <dd>{splitLabels[record.split] || record.split}</dd>
        </div>
        <div>
          <dt>分组 ID</dt>
          <dd>
            <code>{record.group_id}</code>
          </dd>
        </div>
        <div>
          <dt>记录 ID</dt>
          <dd>
            <code>{record.id}</code>
          </dd>
        </div>
      </dl>
    </article>
  );
}

const runStatuses: Record<Experiment["status"], string> = {
  queued: "排队中",
  running: "运行中",
  completed: "已完成",
  failed: "失败",
  interrupted: "已中断",
};

function loadSelection(): Selection | null {
  try {
    const value = JSON.parse(
      sessionStorage.getItem("puma-selection") || "null",
    ) as Selection | null;
    return value &&
      typeof value.selection_id === "string" &&
      STRATEGIES.some((item) => item.id === value.strategy) &&
      typeof value.model === "string" &&
      typeof value.manifest_version === "string"
      ? value
      : null;
  } catch {
    return null;
  }
}

function Experiments({ configured }: { configured: boolean }) {
  const [runs, setRuns] = useState<Experiment[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [active, setActive] = useState<Experiment | null>(null);
  const [strategies, setStrategies] = useState<Strategy[]>(
    STRATEGIES.map((item) => item.id),
  );
  const [limit, setLimit] = useState(12);
  const [selection, setSelection] = useState<Selection | null>(loadSelection);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState("");
  const [detailLoading, setDetailLoading] = useState(false);
  const [message, setMessage] = useState("");
  const loadRuns = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.experiments();
      setRuns(response);
      setPollError("");
      setActiveId((id) => id || response[0]?.id || null);
    } catch (cause) {
      setPollError(errorMessage(cause));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);
  useEffect(() => {
    if (!activeId) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setDetailLoading(true);
    setActive(null);
    const poll = async () => {
      try {
        const response = await api.experiment(activeId);
        if (!current) return;
        setActive(response);
        setPollError("");
        setRuns((items) =>
          items.map((item) => (item.id === response.id ? response : item)),
        );
        if (["queued", "running"].includes(response.status))
          timer = setTimeout(() => void poll(), 2500);
      } catch (cause) {
        if (current) {
          setPollError(errorMessage(cause));
          timer = setTimeout(() => void poll(), 5000);
        }
      } finally {
        if (current) setDetailLoading(false);
      }
    };
    void poll();
    return () => {
      current = false;
      if (timer) clearTimeout(timer);
    };
  }, [activeId]);
  const start = async (split: "validation" | "test") => {
    if (busy || !configured || (split === "test" && !selection)) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await api.start(
        split,
        split === "test" ? [selection!.strategy] : strategies,
        limit,
        split === "test" ? selection!.selection_id : undefined,
      );
      setRuns((items) => [response, ...items]);
      setActiveId(response.id);
      setMessage(`${splitLabels[split]}实验已提交。运行进度会自动更新。`);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  };
  const lock = async (strategy: Strategy) => {
    if (
      !active ||
      active.status !== "completed" ||
      active.split !== "validation"
    )
      return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await api.select(active.id, strategy);
      setSelection(response);
      try {
        sessionStorage.setItem("puma-selection", JSON.stringify(response));
      } catch {
        /* Selection remains available in this mounted session. */
      }
      setMessage(
        `已锁定 ${strategyName(response.strategy)}，最终测试将使用此数据版本与模型配置。`,
      );
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  };
  const toggle = (strategy: Strategy) =>
    setStrategies((items) =>
      items.includes(strategy)
        ? items.filter((item) => item !== strategy)
        : [...items, strategy],
    );
  return (
    <div className="experiments-workspace">
      <div className="evaluation-flow">
        <span className="flow-step">
          <span>1</span>
          <strong>验证集比较</strong>
          <small>评估不同策略</small>
        </span>
        <ArrowRight size={19} />
        <span className={`flow-step ${selection ? "flow-complete" : ""}`}>
          <span>{selection ? <Check size={15} /> : "2"}</span>
          <strong>锁定配置</strong>
          <small>冻结策略、模型与数据</small>
        </span>
        <ArrowRight size={19} />
        <span className="flow-step">
          <span>3</span>
          <strong>最终测试</strong>
          <small>只运行已选策略</small>
        </span>
      </div>
      <div className="experiment-setup">
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <FlaskConical size={18} />
              新建验证实验
            </h2>
            <span className="tag">VALIDATION</span>
          </div>
          <div className="panel-padding">
            <fieldset className="experiment-strategies" disabled={busy}>
              <legend>参与比较的策略</legend>
              {STRATEGIES.map((item) => (
                <label key={item.id}>
                  <input
                    type="checkbox"
                    checked={strategies.includes(item.id)}
                    onChange={() => toggle(item.id)}
                  />
                  <span>
                    <strong>{item.name}</strong>
                    <small>{item.short}</small>
                  </span>
                </label>
              ))}
            </fieldset>
            <div className="experiment-limit">
              <label htmlFor="experiment-limit">每次实验的样本上限</label>
              <input
                id="experiment-limit"
                type="number"
                min={1}
                max={200}
                step={1}
                value={limit}
                onChange={(event) => setLimit(Number(event.target.value))}
                disabled={busy}
              />
              <span>1–200 条</span>
            </div>
            <p className="field-hint">
              实验会调用模型 API。费用与样本量、策略和模型定价有关。
            </p>
            <button
              className="primary-button"
              disabled={
                !configured ||
                busy ||
                strategies.length === 0 ||
                !Number.isInteger(limit) ||
                limit < 1 ||
                limit > 200
              }
              onClick={() => void start("validation")}
            >
              {busy ? (
                <LoaderCircle size={17} className="spin" />
              ) : (
                <FlaskConical size={17} />
              )}
              开始验证实验
              <ArrowRight size={16} />
            </button>
          </div>
        </section>
        <section className="panel selection-panel">
          <div className="panel-heading">
            <h2>
              <LockKeyhole size={18} />
              最终测试配置
            </h2>
            <span className={`tag ${selection ? "" : "tag-neutral"}`}>
              {selection ? "已锁定" : "尚未锁定"}
            </span>
          </div>
          <div className="panel-padding">
            {selection ? (
              <>
                <div className="selected-strategy">
                  <CheckCircle2 size={23} />
                  <div>
                    <strong>{strategyName(selection.strategy)}</strong>
                    <span>来自已完成的验证实验</span>
                  </div>
                </div>
                <dl className="selection-details">
                  <div>
                    <dt>模型</dt>
                    <dd>{selection.model}</dd>
                  </div>
                  <div>
                    <dt>数据版本</dt>
                    <dd>
                      <code title={selection.manifest_version}>
                        {selection.manifest_version.slice(0, 16)}
                      </code>
                    </dd>
                  </div>
                  <div>
                    <dt>锁定 ID</dt>
                    <dd>
                      <code>{selection.selection_id}</code>
                    </dd>
                  </div>
                </dl>
                <p className="field-hint">
                  最终测试使用上述配置，样本上限为 {limit || "—"}{" "}
                  条。测试结果用于报告，不作为继续调参的依据。
                </p>
              </>
            ) : (
              <div className="selection-empty">
                <LockKeyhole size={28} strokeWidth={1.3} />
                <h3>先比较，再锁定</h3>
                <p>
                  验证实验完成后，在结果表中选择策略。系统将冻结策略、模型与数据版本。
                </p>
              </div>
            )}
            <button
              className="secondary-button test-button"
              disabled={
                !selection ||
                !configured ||
                busy ||
                !Number.isInteger(limit) ||
                limit < 1 ||
                limit > 200
              }
              onClick={() => void start("test")}
            >
              <LockKeyhole size={16} />
              运行最终测试
              <ArrowRight size={16} />
            </button>
          </div>
        </section>
      </div>
      {error && <Notice kind="error">{error}</Notice>}
      {pollError && <Notice kind="error">{pollError}</Notice>}
      {message && <Notice kind="success">{message}</Notice>}
      <section className="panel experiment-results">
        <div className="panel-heading">
          <h2>
            <Activity size={18} />
            实验记录<span className="count-badge">{runs.length}</span>
          </h2>
          <button
            className="text-button"
            disabled={loading}
            onClick={() => void loadRuns()}
          >
            <RefreshCw size={14} className={loading ? "spin" : ""} />
            刷新
          </button>
        </div>
        {runs.length ? (
          <>
            <div className="run-selector">
              <label htmlFor="experiment-run">当前实验</label>
              <select
                id="experiment-run"
                value={activeId || ""}
                onChange={(event) => {
                  setActiveId(event.target.value);
                  setMessage("");
                }}
              >
                {runs.map((run) => (
                  <option key={run.id} value={run.id}>
                    {formatDate(run.created_at)} · {splitLabels[run.split]} ·{" "}
                    {runStatuses[run.status]} · {run.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            </div>
            {detailLoading && !active ? (
              <Empty
                icon={<LoaderCircle className="spin" size={24} />}
                title="正在读取实验详情"
              >
                请稍候。
              </Empty>
            ) : (
              active && (
                <>
                  <div className="run-detail-heading">
                    <div>
                      <span
                        className={`tag ${["failed", "interrupted"].includes(active.status) ? "tag-amber" : ""}`}
                      >
                        {["queued", "running"].includes(active.status) && (
                          <LoaderCircle size={12} className="spin" />
                        )}
                        {runStatuses[active.status]}
                      </span>
                      <span>{splitLabels[active.split]}</span>
                      <code>{active.id}</code>
                    </div>
                    <span>
                      {active.progress
                        ? `${active.progress.completed} / ${active.progress.total} 已处理`
                        : `最多 ${active.limit} 条样本`}
                    </span>
                  </div>
                  {active.progress && active.progress.total > 0 && (
                    <progress
                      className="run-progress"
                      aria-label="实验进度"
                      value={active.progress.completed}
                      max={active.progress.total}
                    />
                  )}
                  {active.error && (
                    <div className="panel-padding">
                      <Notice kind="error">{active.error}</Notice>
                    </div>
                  )}
                  {active.results?.length ? (
                    <div className="table-scroll">
                      <table className="results-table">
                        <thead>
                          <tr>
                            <th>策略</th>
                            <th>样本 / 分组</th>
                            <th>Exact match</th>
                            <th>Token F1</th>
                            <th>覆盖率</th>
                            <th>平均耗时</th>
                            <th>Tokens / 调用</th>
                            <th>错误</th>
                            {active.split === "validation" && <th>选择策略</th>}
                          </tr>
                        </thead>
                        <tbody>
                          {active.results.map((result) => (
                            <tr key={result.strategy}>
                              <td>
                                <strong>{strategyName(result.strategy)}</strong>
                              </td>
                              <td>
                                {result.n} / {result.groups}
                              </td>
                              <td>{formatPercent(result.exact_match)}</td>
                              <td className="metric-emphasis">
                                {formatPercent(result.token_f1)}
                              </td>
                              <td>{formatPercent(result.coverage)}</td>
                              <td>{formatDuration(result.mean_latency_ms)}</td>
                              <td>
                                {formatNumber(result.total_tokens)}
                                <small>{result.calls} 次调用</small>
                              </td>
                              <td>
                                {result.errors}
                                {!!result.transport_errors && (
                                  <small>删失 {result.transport_errors}</small>
                                )}
                              </td>
                              {active.split === "validation" && (
                                <td>
                                  <button
                                    className="lock-button"
                                    disabled={
                                      busy ||
                                      active.status !== "completed" ||
                                      result.n === 0 ||
                                      result.errors > 0 ||
                                      result.groups < 2 ||
                                      (result.transport_errors ?? 0) >
                                        0.05 * (result.n + (result.transport_errors ?? 0))
                                    }
                                    title="需要无调用错误、删失不超过 5% 且至少两个独立数据组的完整验证结果"
                                    onClick={() => void lock(result.strategy)}
                                  >
                                    <LockKeyhole size={13} />
                                    锁定
                                  </button>
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Empty
                      icon={
                        ["queued", "running"].includes(active.status) ? (
                          <LoaderCircle size={24} className="spin" />
                        ) : (
                          <FlaskConical size={24} />
                        )
                      }
                      title={
                        ["queued", "running"].includes(active.status)
                          ? "实验进行中"
                          : "本次实验暂无结果"
                      }
                    >
                      {["queued", "running"].includes(active.status)
                        ? "等待真实评测结果，页面会自动更新。"
                        : "检查实验错误信息与数据清单后重新提交。"}
                    </Empty>
                  )}
                  {active.recommendation && (
                    <div className="recommendation">
                      <Sparkles size={16} />
                      <span>验证集推荐：{strategyName(active.recommendation)}</span>
                    </div>
                  )}
                  <div className="run-metadata">
                    <span>
                      模型 <code>{active.model || "等待返回"}</code>
                    </span>
                    <span>
                      数据版本{" "}
                      <code title={active.manifest_version}>
                        {active.manifest_version?.slice(0, 16) || "等待返回"}
                      </code>
                    </span>
                  </div>
                </>
              )
            )}
          </>
        ) : (
          <Empty
            icon={<FlaskConical size={27} />}
            title={
              loading ? "正在读取实验记录" : "你的第一次对比实验，从这里开始"
            }
          >
            {loading
              ? "请稍候。"
              : "准备好验证数据并连接模型后，选择策略，开始第一次评估。"}
          </Empty>
        )}
      </section>
      {active?.results?.length ? <ScoreDiagnostics run={active} /> : null}
      <div className="metric-guide">
        <Info size={17} />
        <p>
          自动文本评分，不代表临床正确率。Exact match 和 Token F1
          衡量参考答案的文本匹配；覆盖率反映有效回答比例。产前超声结果仍需专家审阅。
        </p>
      </div>
    </div>
  );
}

function ScoreDiagnostics({ run }: { run: Experiment }) {
  const results = run.results || [];
  const hasSlices = results.some(
    (result) =>
      result.by_annotation_type &&
      Object.keys(result.by_annotation_type).length > 0,
  );
  return (
    <section className="panel diagnostics-panel">
      <div className="panel-heading">
        <h2>
          <Layers3 size={18} />
          分层指标与不确定性
        </h2>
        <span className="muted-label">自动文本评分</span>
      </div>
      {hasSlices && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>策略</th>
                <th>标注类型</th>
                <th>样本数</th>
                <th>Exact match</th>
                <th>Token F1</th>
              </tr>
            </thead>
            <tbody>
              {results.flatMap((result) =>
                Object.entries(result.by_annotation_type || {}).map(
                  ([kind, scores]) => (
                    <tr key={`${result.strategy}-${kind}`}>
                      <td>
                        <strong>{strategyName(result.strategy)}</strong>
                      </td>
                      <td>
                        <span
                          className={`tag ${kind === "label_derived" ? "tag-amber" : "tag-neutral"}`}
                        >
                          {annotationLabels[kind] || kind}
                        </span>
                      </td>
                      <td>{scores.n}</td>
                      <td>{formatPercent(scores.exact_match)}</td>
                      <td>{formatPercent(scores.token_f1)}</td>
                    </tr>
                  ),
                ),
              )}
            </tbody>
          </table>
        </div>
      )}
      <div className="diagnostics-grid">
        {results.map((result) => (
          <article key={result.strategy}>
            <h3>{strategyName(result.strategy)}</h3>
            <dl>
              <div>
                <dt>Token F1 · 95% 分组置信区间</dt>
                <dd>
                  {result.token_f1_ci95
                    ? `${formatPercent(result.token_f1_ci95[0])} – ${formatPercent(result.token_f1_ci95[1])}`
                    : "暂无可用区间"}
                </dd>
              </div>
              {result.numeric_within_2mm != null && (
                <div>
                  <dt>数值误差 ≤ 2 mm · {result.numeric_n} 条</dt>
                  <dd>{formatPercent(result.numeric_within_2mm)}</dd>
                </div>
              )}
              {result.numeric_mae_mm != null && (
                <div>
                  <dt>平均绝对数值误差</dt>
                  <dd>{result.numeric_mae_mm.toFixed(2)} mm</dd>
                </div>
              )}
              <div>
                <dt>Token 用量统计</dt>
                <dd>
                  {result.usage_complete === false
                    ? "不完整，仅已知部分"
                    : result.usage_complete
                      ? "完整"
                      : "未返回完整性状态"}
                </dd>
              </div>
            </dl>
          </article>
        ))}
      </div>
      {run.comparisons && run.comparisons.length > 0 && (
        <div className="comparison-notes">
          {run.comparisons.map((item) => (
            <p key={item.strategy}>
              <strong>{strategyName(item.strategy)}</strong> 相对{" "}
              {strategyName(item.baseline)} 的 Token F1 差值：
              <code>
                {item.token_f1_delta >= 0 ? "+" : ""}
                {(item.token_f1_delta * 100).toFixed(1)} 个百分点
              </code>
              {item.paired_group_ci95 && (
                <span>
                  {" "}
                  · 配对分组 95% 区间 [
                  {(item.paired_group_ci95[0] * 100).toFixed(1)},{" "}
                  {(item.paired_group_ci95[1] * 100).toFixed(1)}]
                </span>
              )}
            </p>
          ))}
        </div>
      )}
      {run.recommendation_basis && (
        <div className="recommendation">
          <Info size={16} />
          <span>{run.recommendation_basis}</span>
        </div>
      )}
      <p className="diagnostics-note">
        原生问答与标签生成问答分别统计。标签生成结果只反映对应任务的代理指标；2
        mm 为数值评测容差，不是临床质量标准。
      </p>
    </section>
  );
}

export default App;
