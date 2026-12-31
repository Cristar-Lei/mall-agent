import type { Turn } from "./types";

const MESSAGE_STORAGE_KEY = "my-mall-conversation-messages-v1";
const MAX_STORED_TURNS = 50;

function isTurn(value: unknown): value is Turn {
  if (!value || typeof value !== "object") return false;
  const turn = value as Partial<Turn>;
  return (
    typeof turn.id === "string" &&
    typeof turn.question === "string" &&
    typeof turn.analysis === "string" &&
    typeof turn.answer === "string" &&
    Array.isArray(turn.products) &&
    Array.isArray(turn.nextQuestions) &&
    Array.isArray(turn.steps) &&
    (turn.status === "loading" ||
      turn.status === "done" ||
      turn.status === "error")
  );
}

function restoreInterruptedTurn(turn: Turn): Turn {
  if (turn.status !== "loading") return turn;
  return {
    ...turn,
    answer:
      turn.answer ||
      "上次回复因页面重新加载而中断，请重新发送这条问题。",
    steps: turn.steps.map((step) =>
      step.status === "running"
        ? { ...step, status: "failed" as const }
        : step,
    ),
    status: "error",
  };
}

export function loadStoredMessageSnapshots(): Record<string, Turn[]> {
  try {
    const raw = localStorage.getItem(MESSAGE_STORAGE_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return {};
    }
    const snapshots: Record<string, Turn[]> = {};
    for (const [conversationId, value] of Object.entries(parsed)) {
      if (!conversationId || !Array.isArray(value)) continue;
      const turns = value
        .filter(isTurn)
        .slice(-MAX_STORED_TURNS)
        .map(restoreInterruptedTurn);
      if (turns.length) snapshots[conversationId] = turns;
    }
    return snapshots;
  } catch {
    return {};
  }
}

export function saveStoredMessageSnapshots(
  snapshots: Record<string, Turn[]>,
) {
  try {
    const compact = Object.fromEntries(
      Object.entries(snapshots)
        .filter(([, turns]) => turns.length > 0)
        .map(([conversationId, turns]) => [
          conversationId,
          turns.slice(-MAX_STORED_TURNS),
        ]),
    );
    localStorage.setItem(MESSAGE_STORAGE_KEY, JSON.stringify(compact));
  } catch {
    // Local storage may be unavailable or full. The server archive remains
    // authoritative and will restore the transcript when available.
  }
}
