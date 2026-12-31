import type { Chat } from "../types";
import {
  createBlankChat,
  fallbackColdStartQuestions,
  newConversationId,
  WELCOME_PENDING,
} from "./chat";

const CHAT_STORAGE_KEY = "my-mall-conversations-v2";
const LEGACY_CHAT_STORAGE_KEY = "my-mall-conversations-v1";
const legacySampleAsks = new Set([
  "想买一台笔记本，平时写代码、跑 Docker，偶尔玩 3A 游戏，预算 8000 元左右，有什么推荐？",
  "预算 7500 元左右，想找一台性价比高、性能均衡的笔记本。",
  "可以帮我看看最近的订单状态吗？",
]);

export function loadStoredChats(): Chat[] {
  try {
    const raw =
      localStorage.getItem(CHAT_STORAGE_KEY) ||
      localStorage.getItem(LEGACY_CHAT_STORAGE_KEY);
    if (!raw) return [createBlankChat()];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [createBlankChat()];
    const valid = parsed.filter(
      (item): item is Chat =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as Chat).name === "string" &&
        typeof (item as Chat).title === "string" &&
        typeof (item as Chat).answer === "string" &&
        typeof (item as Chat).type === "number" &&
        !(item as Chat).removed &&
        !legacySampleAsks.has((item as Chat).ask),
    );
    const restored = valid.map((item) => {
      const next: Chat = {
        ...item,
        clientId:
          typeof item.clientId === "string" && item.clientId
            ? item.clientId
            : newConversationId(),
        conversationId:
          typeof item.conversationId === "string" &&
          /^[A-Za-z0-9_-]{8,80}$/.test(item.conversationId)
            ? item.conversationId
            : undefined,
      };
      return !item.ask &&
        item.answer !== WELCOME_PENDING &&
        !item.nextQuestions
        ? { ...next, nextQuestions: [...fallbackColdStartQuestions] }
        : next;
    });
    return restored.length ? restored : [createBlankChat()];
  } catch {
    return [createBlankChat()];
  }
}

export function saveStoredChats(chats: Chat[]) {
  try {
    localStorage.setItem(
      CHAT_STORAGE_KEY,
      JSON.stringify(chats.filter((item) => !item.removed)),
    );
  } catch {
    // Local storage may be unavailable in private or restricted contexts.
  }
}
