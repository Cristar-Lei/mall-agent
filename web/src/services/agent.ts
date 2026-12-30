import type { ApiProduct } from "./mall";

export type AgentHistoryMessage = {
  role: "user" | "assistant";
  content: string;
};

export type AgentChatRequest = {
  message: string;
  conversation_id: string;
  customer_id?: number;
  history?: AgentHistoryMessage[];
};

export type AgentChatResponse = {
  answer: string;
  conversation_id: string;
  agent: string;
  provider: string;
  model: string;
  products: ApiProduct[];
  tool_calls: string[];
};

export class AgentRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "AgentRequestError";
  }
}

export async function sendAgentMessage(
  payload: AgentChatRequest,
  signal?: AbortSignal,
): Promise<AgentChatResponse> {
  let response: Response;
  try {
    response = await fetch("/api/agent/v1/chat", {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new AgentRequestError("无法连接导购服务，请确认 Agent Service 已启动。", 0);
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (!response.ok) {
    const detail =
      body &&
      typeof body === "object" &&
      "detail" in body &&
      typeof (body as { detail?: unknown }).detail === "string"
        ? (body as { detail: string }).detail
        : response.status === 503
          ? "DeepSeek 密钥尚未配置，导购模型暂时不可用。"
          : "导购服务暂时不可用，请稍后重试。";
    throw new AgentRequestError(detail, response.status);
  }
  if (!body || typeof body !== "object" || !("answer" in body)) {
    throw new AgentRequestError("导购服务返回了无法识别的数据。", response.status);
  }
  return body as AgentChatResponse;
}
