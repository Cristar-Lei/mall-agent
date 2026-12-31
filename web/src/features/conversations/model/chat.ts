import type { Chat } from "../types";

export const WELCOME_PENDING = "稍等会，恩静马上为您服务";
export const fallbackColdStartQuestions = [
  "帮我挑一台适合写代码的笔记本",
  "预算 8000 元，偶尔玩 3A 游戏，怎么选？",
];

export function newConversationId() {
  return (
    globalThis.crypto?.randomUUID?.() ||
    `conv-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  );
}

export function createBlankChat(): Chat {
  return {
    clientId: newConversationId(),
    name: "新会话",
    title: "新会话",
    ask: "",
    answer: WELCOME_PENDING,
    type: 3,
  };
}
