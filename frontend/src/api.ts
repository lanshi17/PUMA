export const STRATEGIES = [
  {
    id: "direct_vqa",
    name: "直接视觉问答",
    short: "Direct VQA",
    description: "直接结合图像与问题回答，作为基线。",
  },
  {
    id: "rag_vqa",
    name: "检索增强问答",
    short: "RAG VQA",
    description: "检索医学文本，为图像问答补充依据。",
  },
  {
    id: "staged_agent",
    name: "多阶段 Agent",
    short: "Staged Agent",
    description: "按阶段观察图像、检索资料并复核答案。",
  },
  {
    id: "tool_vqa",
    name: "CV 测量工具问答",
    short: "Tool VQA",
    description: "先调用头围分割测量工具，再由模型对照图像核验收尾。",
  },
] as const;

export type Strategy = (typeof STRATEGIES)[number]["id"];
export type Split = "train" | "validation" | "test";
export interface Health {
  status: string;
  service: string;
  pipeline: {
    status: string;
    provider_configured: boolean;
    model: string;
    strategies: Strategy[];
  };
}
export interface Answer {
  id: string;
  question: string;
  image_name: string;
  created_at: string;
  answer: string;
  abstained: boolean;
  limitations: string[];
  evidence: { id: string; source: string; text: string; score: number }[];
  stages: {
    name: string;
    status: string;
    summary: string;
    latency_ms: number;
  }[];
  metrics: {
    latency_ms: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    calls: number;
    usage_complete?: boolean;
  };
  strategy: Strategy;
  model: string;
}
export interface Source {
  id: string;
  name: string;
  modality: string;
  role: string;
  url: string;
  license: string;
  status: string;
  notes: string;
  downloaded_bytes: number;
}
export interface DatasetSummary {
  sources: Source[];
  summary: {
    total: number;
    train: number;
    validation: number;
    test: number;
    groups: number;
    by_domain: Record<string, number>;
  };
  manifest_version: string | null;
  warnings: string[];
}
export interface DataRecord {
  id: string;
  source: string;
  question: string;
  answer: string;
  domain: string;
  split: string;
  group_id: string;
  image_path: string | null;
  annotation_type: string;
}
export interface ExperimentResult {
  strategy: Strategy;
  n: number;
  groups: number;
  exact_match: number;
  token_f1: number;
  coverage: number;
  mean_latency_ms: number;
  total_tokens: number;
  calls: number;
  errors: number;
  transport_errors?: number;
  usage_complete?: boolean;
  token_f1_ci95?: [number, number] | null;
  by_annotation_type?: Record<
    string,
    { n: number; exact_match: number; token_f1: number }
  >;
  numeric_n?: number;
  numeric_within_2mm?: number | null;
  numeric_mae_mm?: number | null;
}
export interface Experiment {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "interrupted";
  split: "validation" | "test";
  created_at: string;
  strategies: Strategy[];
  limit: number;
  progress?: { completed: number; total: number };
  results?: ExperimentResult[];
  error?: string;
  recommendation?: string;
  recommendation_basis?: string;
  manifest_version?: string;
  model?: string;
  comparisons?: {
    strategy: Strategy;
    baseline: Strategy;
    token_f1_delta: number;
    paired_group_ci95: [number, number] | null;
  }[];
}
export interface Selection {
  selection_id: string;
  strategy: Strategy;
  manifest_version: string;
  model: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function request<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new ApiError(
      "无法连接业务服务。请确认 Spring Boot 服务已启动后重试。",
      0,
    );
  }
  if (!response.ok) {
    let detail = "";
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* The proxy may return a non-JSON gateway error. */
    }
    throw new ApiError(
      detail ||
        (response.status >= 500
          ? "服务暂时不可用。请检查业务服务与 Python 服务后重试。"
          : `请求未完成（HTTP ${response.status}），请检查输入后重试。`),
      response.status,
    );
  }
  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(
      "服务返回了无法读取的响应。请检查 /api 代理配置。",
      response.status,
    );
  }
}

export function validateImage(
  file: Pick<File, "type" | "size">,
): string | null {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type))
    return "请选择 PNG、JPEG 或 WebP 图像。";
  if (file.size > 10 * 1024 * 1024)
    return "图像不能超过 10 MiB，请压缩图像后重试。";
  if (file.size === 0) return "图像文件为空，请重新选择。";
  return null;
}

export const api = {
  health: () => request<Health>("/health"),
  history: () => request<Answer[]>("/questions"),
  ask: (image: File, question: string, strategy: Strategy) => {
    const data = new FormData();
    data.set("image", image);
    data.set("question", question);
    data.set("strategy", strategy);
    return request<Answer>("/questions", { method: "POST", body: data });
  },
  datasets: () => request<DatasetSummary>("/datasets"),
  records: (split: Split, limit = 20) =>
    request<{ records: DataRecord[]; total: number }>(
      `/datasets/records?split=${split}&limit=${limit}`,
    ),
  imageUrl: (id: string) =>
    `/api/datasets/image?record_id=${encodeURIComponent(id)}`,
  experiments: () => request<Experiment[]>("/experiments"),
  experiment: (id: string) =>
    request<Experiment>(`/experiments/${encodeURIComponent(id)}`),
  start: (
    split: "validation" | "test",
    strategies: Strategy[],
    limit: number,
    selection_id?: string,
  ) =>
    request<Experiment>("/experiments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        split,
        strategies,
        limit,
        ...(selection_id ? { selection_id } : {}),
      }),
    }),
  select: (id: string, strategy: Strategy) =>
    request<Selection>(`/experiments/${encodeURIComponent(id)}/select`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strategy }),
    }),
};

export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "请求未完成，请重试。";
export const strategyName = (id: string) =>
  STRATEGIES.find((item) => item.id === id)?.short ?? id;
export const formatNumber = (number: number | undefined) =>
  number === undefined ? "—" : new Intl.NumberFormat("zh-CN").format(number);
export const formatPercent = (number: number) =>
  Number.isFinite(number) ? `${(number * 100).toFixed(1)}%` : "—";
export const formatDuration = (ms: number) =>
  Number.isFinite(ms) ? `${(ms / 1000).toFixed(1)} s` : "—";
export const formatDate = (date: string) =>
  new Date(date).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
