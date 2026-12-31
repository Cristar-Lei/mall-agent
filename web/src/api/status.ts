import type { ServiceCheck, ServiceId } from "../features/status/types";

type ServiceTarget = Omit<
  ServiceCheck,
  "state" | "latencyMs" | "message" | "detail"
>;

type HealthPayload = Record<string, unknown>;

const TARGETS: ServiceTarget[] = [
  {
    id: "web",
    name: "Web",
    role: "用户入口",
    description: "承载导购对话、商品面板与订单交互，并把请求转发给内部服务。",
    endpoint: "/healthz",
    stack: ["React", "Vite", "Nginx"],
  },
  {
    id: "agent",
    name: "Agent Service",
    role: "导购决策",
    description: "运行 OpenAI Agents SDK，根据用户需求组织推荐、比较与追问。",
    endpoint: "/api/agent/health",
    stack: ["Python", "FastAPI", "Agents SDK"],
  },
  {
    id: "mall",
    name: "Mall Service",
    role: "业务数据",
    description: "提供商品、收藏与订单等模拟业务能力，并把交易数据保存到 MySQL。",
    endpoint: "/api/mall/health",
    stack: ["Python", "FastAPI", "MySQL"],
  },
];

function detailFromHealth(id: ServiceId, payload: HealthPayload): string {
  if (id === "agent") {
    const model = typeof payload.model === "string" ? payload.model : "模型待配置";
    const provider =
      typeof payload.provider === "string" ? payload.provider : "模型供应商";
    const configured =
      typeof payload.model_configured === "boolean"
        ? payload.model_configured
        : payload.openai_configured;
    return configured
      ? `运行时就绪 · ${provider} / ${model} · 模型密钥已配置`
      : `运行时就绪 · ${provider} / ${model} · 未配置模型 API 密钥`;
  }
  if (id === "mall") {
    const detail = typeof payload.detail === "string" ? payload.detail : "";
    const version =
      typeof payload.database_version === "string"
        ? payload.database_version.split("-")[0]
        : "";
    if (detail && version) return `MySQL ${version} · ${detail}`;
    return detail || (version ? `MySQL ${version}` : "MySQL 已连接");
  }
  return "静态入口与反向代理正常";
}

async function fetchHealth(
  target: ServiceTarget,
  signal: AbortSignal,
): Promise<ServiceCheck> {
  const started = performance.now();
  try {
    const response = await fetch(target.endpoint, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    });
    const latencyMs = Math.round(performance.now() - started);
    const rawBody = await response.text();
    let payload: HealthPayload = {};
    try {
      payload = JSON.parse(rawBody) as HealthPayload;
    } catch {
      if (!response.ok) {
        throw new Error(
          [502, 503, 504].includes(response.status)
            ? "服务连接失败，请确认服务已启动"
            : `服务暂不可用（HTTP ${response.status}）`,
        );
      }
      throw new Error("健康接口返回了无效 JSON");
    }
    if (!response.ok || payload.status !== "ok") {
      throw new Error(
        typeof payload.detail === "string"
          ? payload.detail
          : `服务返回 HTTP ${response.status}`,
      );
    }
    return {
      ...target,
      state: "online",
      latencyMs,
      message: "服务响应正常",
      detail: detailFromHealth(target.id, payload),
    };
  } catch (error) {
    const latencyMs = Math.round(performance.now() - started);
    const message =
      error instanceof DOMException && error.name === "AbortError"
        ? "连接超时，请确认服务已启动"
        : error instanceof Error
          ? error.message
          : "无法连接服务";
    return {
      ...target,
      state: "offline",
      latencyMs,
      message,
      detail: "尚未取得健康信息",
    };
  }
}

export function initialChecks(): ServiceCheck[] {
  return TARGETS.map((target) => ({
    ...target,
    state: "checking",
    latencyMs: null,
    message: "正在探测",
    detail: "等待健康检查结果",
  }));
}

export async function runHealthChecks(
  timeoutMs = 5000,
): Promise<ServiceCheck[]> {
  return Promise.all(
    TARGETS.map(async (target) => {
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
      try {
        return await fetchHealth(target, controller.signal);
      } finally {
        window.clearTimeout(timeout);
      }
    }),
  );
}

