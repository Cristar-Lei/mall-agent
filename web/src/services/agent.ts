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
  analysis: string;
  answer: string;
  conversation_id: string;
  agent: string;
  provider: string;
  model: string;
  products: ApiProduct[];
  next_questions: string[];
  tool_calls: string[];
};

export type AgentStreamEvent =
  | {
      type: "meta";
      conversation_id: string;
      agent: string;
      provider: string;
      model: string;
    }
  | {
      type: "delta";
      channel: "analysis" | "answer";
      delta: string;
    }
  | {
      type: "step.started" | "step.completed" | "step.failed";
      id: string;
      label: string;
    }
  | {
      type: "done";
      response: AgentChatResponse;
    }
  | {
      type: "error";
      detail: string;
    };

export type WelcomeResponse = {
  greeting: string;
  cold_start_questions: string[];
  agent: string;
  provider: string;
  model: string;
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
          ? "模型配置尚未完成，导购对话暂时不可用。"
          : "导购服务暂时不可用，请稍后重试。";
    throw new AgentRequestError(detail, response.status);
  }
  if (!body || typeof body !== "object" || !("answer" in body)) {
    throw new AgentRequestError("导购服务返回了无法识别的数据。", response.status);
  }
  return body as AgentChatResponse;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object";
}

function decodeStreamEvent(
  eventName: string,
  data: unknown,
): AgentStreamEvent | null {
  if (!isRecord(data)) return null;

  if (eventName === "meta") {
    if (
      typeof data.conversation_id !== "string" ||
      typeof data.agent !== "string" ||
      typeof data.provider !== "string" ||
      typeof data.model !== "string"
    ) {
      return null;
    }
    return {
      type: "meta",
      conversation_id: data.conversation_id,
      agent: data.agent,
      provider: data.provider,
      model: data.model,
    };
  }

  if (
    eventName === "delta" &&
    (data.channel === "analysis" || data.channel === "answer") &&
    typeof data.delta === "string"
  ) {
    return {
      type: "delta",
      channel: data.channel,
      delta: data.delta,
    };
  }

  if (
    (eventName === "step.started" ||
      eventName === "step.completed" ||
      eventName === "step.failed") &&
    typeof data.id === "string" &&
    typeof data.label === "string"
  ) {
    return {
      type: eventName,
      id: data.id,
      label: data.label,
    };
  }

  if (
    eventName === "done" &&
    typeof data.answer === "string" &&
    typeof data.analysis === "string" &&
    typeof data.conversation_id === "string" &&
    typeof data.agent === "string" &&
    typeof data.provider === "string" &&
    typeof data.model === "string" &&
    Array.isArray(data.products) &&
    Array.isArray(data.next_questions) &&
    Array.isArray(data.tool_calls)
  ) {
    return { type: "done", response: data as AgentChatResponse };
  }

  if (eventName === "error") {
    return {
      type: "error",
      detail:
        typeof data.detail === "string"
          ? data.detail
          : "导购服务暂时不可用，请稍后重试。",
    };
  }

  return null;
}

export async function streamAgentMessage(
  payload: AgentChatRequest,
  onEvent: (event: AgentStreamEvent) => void | Promise<void>,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch("/api/agent/v1/chat/stream", {
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new AgentRequestError(
      "无法连接导购服务，请确认 Agent Service 已启动。",
      0,
    );
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    const detail =
      isRecord(body) && typeof body.detail === "string"
        ? body.detail
        : response.status === 503
          ? "模型配置尚未完成，导购对话暂时不可用。"
          : "导购服务暂时不可用，请稍后重试。";
    throw new AgentRequestError(detail, response.status);
  }

  if (
    !response.body ||
    !(response.headers.get("content-type") || "").startsWith(
      "text/event-stream",
    )
  ) {
    throw new AgentRequestError("导购服务未能建立 SSE 流式连接。", response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;

  async function dispatchBlock(block: string) {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split(/\r\n|\n|\r/)) {
      if (!line || line.startsWith(":")) continue;
      const separator = line.indexOf(":");
      const field = separator >= 0 ? line.slice(0, separator) : line;
      let value = separator >= 0 ? line.slice(separator + 1) : "";
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "event") eventName = value;
      if (field === "data") dataLines.push(value);
    }
    if (!dataLines.length) return;

    let data: unknown;
    try {
      data = JSON.parse(dataLines.join("\n"));
    } catch {
      throw new AgentRequestError("导购服务发送了无法解析的流式数据。", 502);
    }
    const event = decodeStreamEvent(eventName, data);
    if (!event) return;
    if (event.type === "error") {
      throw new AgentRequestError(event.detail, 502);
    }
    if (event.type === "done") completed = true;
    await onEvent(event);
  }

  async function drain(final: boolean) {
    while (true) {
      const boundary = /\r?\n\r?\n/.exec(buffer);
      if (!boundary) break;
      const block = buffer.slice(0, boundary.index);
      buffer = buffer.slice(boundary.index + boundary[0].length);
      await dispatchBlock(block);
    }
    if (final && buffer.trim()) {
      await dispatchBlock(buffer);
      buffer = "";
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      await drain(false);
    }
    buffer += decoder.decode();
    await drain(true);
  } catch (error) {
    try {
      await reader.cancel();
    } catch {
      // The connection may already be closed.
    }
    throw error;
  } finally {
    reader.releaseLock();
  }

  if (!completed) {
    throw new AgentRequestError("导购服务的流式连接提前结束，请重试。", 502);
  }
}

export async function generateWelcome(
  conversationId: string,
  variation: string,
  signal?: AbortSignal,
): Promise<WelcomeResponse> {
  let response: Response;
  try {
    response = await fetch("/api/agent/v1/welcome", {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        conversation_id: conversationId,
        variation,
      }),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new AgentRequestError("无法连接开场白服务。", 0);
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
        : "暂时无法生成开场白。";
    throw new AgentRequestError(detail, response.status);
  }
  if (
    !body ||
    typeof body !== "object" ||
    !("greeting" in body) ||
    typeof (body as { greeting?: unknown }).greeting !== "string" ||
    !("cold_start_questions" in body) ||
    !Array.isArray((body as { cold_start_questions?: unknown }).cold_start_questions) ||
    !(body as { cold_start_questions: unknown[] }).cold_start_questions.every(
      (question) => typeof question === "string",
    )
  ) {
    throw new AgentRequestError("开场白服务返回了无法识别的数据。", response.status);
  }
  return body as WelcomeResponse;
}

export async function deleteAgentConversation(
  conversationId: string,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(
      `/api/agent/v1/conversations/${encodeURIComponent(conversationId)}`,
      {
        method: "DELETE",
        headers: { Accept: "application/json" },
        keepalive: true,
      },
    );
  } catch {
    throw new AgentRequestError("无法连接会话服务，暂未删除服务端记录。", 0);
  }
  if (!response.ok) {
    throw new AgentRequestError(
      "服务端会话暂时无法删除，请稍后重试。",
      response.status,
    );
  }
}
