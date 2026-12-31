import { useEffect, useRef, useState } from "react";

import {
  AgentRequestError,
  deleteAgentConversation,
  createAgentConversationFolder,
  deleteAgentConversationFolder,
  ensureAgentConversation,
  generateWelcome,
  getAgentConversation,
  listAgentConversations,
  listAgentConversationFolders,
  streamAgentMessage,
  updateAgentConversationMetadata,
  type AgentConversationTurn,
  type AgentHistoryMessage,
} from "../../api/agent";
import { toUiProduct } from "../catalog/model";
import {
  createBlankChat,
  fallbackColdStartQuestions,
  newConversationId,
  WELCOME_PENDING,
} from "../conversations/model/chat";
import {
  loadStoredChats,
  saveStoredChats,
} from "../conversations/model/storage";
import type { Chat } from "../conversations/types";
import { stepFallbackLabel } from "./model";
import {
  loadStoredMessageSnapshots,
  saveStoredMessageSnapshots,
} from "./storage";
import type { AgentStep, Turn } from "./types";

type ConversationRemoval = {
  activeRemoved: boolean;
  nextChat: Chat;
};

function restoreTurn(turn: AgentConversationTurn): Turn {
  const status =
    turn.status === "completed"
      ? "done"
      : turn.status === "failed" || turn.status === "cancelled"
        ? "error"
        : "loading";
  return {
    id: turn.id,
    question: turn.question,
    analysis: turn.analysis,
    answer: turn.answer,
    products: turn.products
      .map(toUiProduct)
      .sort((left, right) => left.id - right.id),
    nextQuestions: (turn.next_questions || []).slice(0, 3),
    steps: [],
    status,
    ...(status === "error"
      ? {
          answer:
            turn.error_detail ||
            turn.answer ||
            "上次回复未完成，请重新发送。",
        }
      : {}),
  };
}

export default function useWorkspaceChat() {
  const [chats, setChats] = useState<Chat[]>(loadStoredChats);
  const [active, setActive] = useState(0);
  const [messages, setMessages] = useState<Record<string, Turn[]>>(
    loadStoredMessageSnapshots,
  );
  const [folders, setFolders] = useState<string[]>([]);
  const welcomeStarted = useRef(new Set<string>());
  const restoreStarted = useRef(false);
  const chatsRef = useRef(chats);
  chatsRef.current = chats;

  const chat = chats[active];
  const history: Turn[] = chat.conversationId
    ? messages[chat.conversationId] || []
    : [];
  const sending = history.some((turn) => turn.status === "loading");

  useEffect(() => {
    saveStoredChats(chats);
  }, [chats]);

  useEffect(() => {
    saveStoredMessageSnapshots(messages);
  }, [messages]);

  useEffect(() => {
    chats.forEach((item) => {
      if (
        item.answer !== WELCOME_PENDING ||
        welcomeStarted.current.has(item.clientId)
      ) {
        return;
      }
      welcomeStarted.current.add(item.clientId);
      const conversationId = item.conversationId || newConversationId();
      if (!item.conversationId) {
        setConversationId(item.clientId, conversationId);
      }
      void loadWelcome(item.clientId, conversationId);
    });
  }, []);

  useEffect(() => {
    if (restoreStarted.current) return;
    restoreStarted.current = true;
    const controller = new AbortController();

    async function restoreConversations() {
      const [summaryResult, folderResult] = await Promise.allSettled([
        listAgentConversations(1, controller.signal),
        listAgentConversationFolders(1, controller.signal),
      ]);
      if (controller.signal.aborted) return;
      if (summaryResult.status !== "fulfilled") return;
      const summaries = summaryResult.value;
      if (folderResult.status === "fulfilled") {
        setFolders(folderResult.value);
      }

      const usedIds = new Set(
        chatsRef.current
          .map((item) => item.conversationId)
          .filter((value): value is string => Boolean(value)),
      );
      const assignments = new Map<string, string>();
      for (const item of chatsRef.current) {
        if (item.conversationId) continue;
        const candidates = [item.title, item.ask].filter(Boolean);
        const match = summaries.find(
          (summary) =>
            !usedIds.has(summary.conversation_id) &&
            candidates.includes(summary.first_message),
        );
        if (!match) continue;
        assignments.set(item.clientId, match.conversation_id);
        usedIds.add(match.conversation_id);
      }
      const unmatchedLocal = chatsRef.current.filter(
        (item) =>
          !item.conversationId &&
          !assignments.has(item.clientId) &&
          (item.title !== "新会话" || item.name !== "新会话"),
      );
      const unmatchedServer = summaries.filter(
        (summary) => !usedIds.has(summary.conversation_id),
      );
      if (unmatchedLocal.length === 1 && unmatchedServer.length === 1) {
        assignments.set(
          unmatchedLocal[0].clientId,
          unmatchedServer[0].conversation_id,
        );
      }

      const summariesById = new Map(
        summaries.map((summary) => [summary.conversation_id, summary]),
      );
      if (assignments.size || summariesById.size) {
        setChats((current) =>
          current.map((item) => {
            const conversationId =
              item.conversationId || assignments.get(item.clientId);
            if (!conversationId) return item;
            const summary = summariesById.get(conversationId);
            if (!summary) {
              return assignments.has(item.clientId)
                ? { ...item, conversationId }
                : item;
            }
            const title = summary.title || item.title;
            return {
              ...item,
              conversationId,
              title,
              name: item.renamed ? item.name : title.slice(0, 14),
              group: summary.folder || undefined,
              pinned: summary.pinned,
              archived: summary.archived,
            };
          }),
        );
      }

      const conversationIds = chatsRef.current
        .map((item) => ({
          clientId: item.clientId,
          conversationId:
            item.conversationId || assignments.get(item.clientId),
        }))
        .filter(
          (
            item,
          ): item is { clientId: string; conversationId: string } =>
            Boolean(item.conversationId),
        );
      if (!conversationIds.length) return;

      const results = await Promise.all(
        conversationIds.map(async (item) => {
          try {
            return {
              clientId: item.clientId,
              conversation: await getAgentConversation(
                item.conversationId,
                1,
                controller.signal,
              ),
            };
          } catch {
            return null;
          }
        }),
      );
      if (controller.signal.aborted) return;

      setMessages((current) => {
        const next = { ...current };
        for (const result of results) {
          if (!result) continue;
          if (
            !chatsRef.current.some(
              (item) => item.clientId === result.clientId,
            )
          ) {
            continue;
          }
          const conversationId = result.conversation.conversation_id;
          const restored = result.conversation.turns.map(restoreTurn);
          if (!restored.length) continue;
          const existing = current[conversationId] || [];
          if (existing.length > restored.length) continue;
          next[conversationId] = restored;
        }
        return next;
      });
    }

    void restoreConversations();
    return () => controller.abort();
  }, []);

  function setConversationId(clientId: string, conversationId: string) {
    setChats((current) =>
      current.map((item) =>
        item.clientId === clientId
          ? { ...item, conversationId }
          : item,
      ),
    );
  }

  async function loadWelcome(clientId: string, conversationId: string) {
    try {
      const response = await generateWelcome(
        conversationId,
        newConversationId(),
      );
      setChats((current) =>
        current.map((item) =>
          item.clientId === clientId &&
          item.answer === WELCOME_PENDING
            ? {
                ...item,
                answer: response.greeting,
                nextQuestions: response.cold_start_questions,
              }
            : item,
        ),
      );
    } catch (error) {
      const fallback =
        error instanceof AgentRequestError && error.status === 503
          ? "你好，我是恩静。当前模型还没有完成配置，不过你可以先直接告诉我需求。"
          : "你好，我是恩静。先告诉我预算和用途吧，我来帮你慢慢挑。";
      setChats((current) =>
        current.map((item) =>
          item.clientId === clientId &&
          item.answer === WELCOME_PENDING
            ? {
                ...item,
                answer: fallback,
                nextQuestions: [...fallbackColdStartQuestions],
              }
            : item,
        ),
      );
    }
  }

  function switchChat(index: number) {
    setActive(index);
  }

  function startNewChat() {
    const chatIndex = chats.length;
    const conversationId = newConversationId();
    const nextChat = { ...createBlankChat(), conversationId };
    setChats([...chats, nextChat]);
    setActive(chatIndex);
    void ensureAgentConversation(conversationId, {
      title: "新会话",
    }).catch((error: unknown) => {
      console.error("创建服务端会话失败", error);
    });
    void loadWelcome(nextChat.clientId, conversationId);
    return chatIndex;
  }

  function openRecommendationChat() {
    const chatIndex = chats.findIndex(
      (item) => item.type === 0 && !item.archived && !item.removed,
    );
    if (chatIndex >= 0) {
      switchChat(chatIndex);
      return { chatIndex, created: false };
    }
    return { chatIndex: startNewChat(), created: true };
  }

  function clearFollowups() {
    const conversationId = chat.conversationId;
    if (!conversationId) return;
    const replacementId = newConversationId();
    setMessages((current) => {
      const next = { ...current };
      delete next[conversationId];
      return next;
    });
    setChats((current) =>
      current.map((item) =>
        item.clientId === chat.clientId
          ? { ...item, conversationId: replacementId }
          : item,
      ),
    );
    void deleteAgentConversation(conversationId).catch((error: unknown) => {
      console.error("清除服务端会话失败", error);
    });
  }

  function patchChats(ids: number[], fields: Partial<Chat>) {
    for (const index of ids) {
      const conversationId = chats[index]?.conversationId;
      if (!conversationId) continue;
      const changes: {
        title?: string;
        folder?: string | null;
        pinned?: boolean;
        archived?: boolean;
      } = {};
      if (typeof fields.title === "string") changes.title = fields.title;
      if ("group" in fields) changes.folder = fields.group || null;
      if (typeof fields.pinned === "boolean") changes.pinned = fields.pinned;
      if (typeof fields.archived === "boolean") {
        changes.archived = fields.archived;
      }
      if (Object.keys(changes).length) {
        void updateAgentConversationMetadata(
          conversationId,
          changes,
        ).catch((error: unknown) => {
          if (
            error instanceof AgentRequestError &&
            error.status === 404
          ) {
            void ensureAgentConversation(
              conversationId,
              changes,
            ).catch((retryError: unknown) => {
              console.error("创建并保存服务端会话失败", retryError);
            });
            return;
          }
          console.error("保存服务端会话信息失败", error);
        });
      }
    }
    setChats(
      chats.map((item, index) =>
        ids.includes(index) ? { ...item, ...fields } : item,
      ),
    );
  }

  function createFolder(rawName: string) {
    const name = rawName.trim().slice(0, 100);
    if (!name) return;
    setFolders((current) =>
      current.includes(name) ? current : [...current, name],
    );
    void createAgentConversationFolder(name).catch(
      (error: unknown) => {
        console.error("保存服务端会话分组失败", error);
      },
    );
  }

  function deleteFolder(name: string) {
    setFolders((current) =>
      current.filter((folder) => folder !== name),
    );
    void deleteAgentConversationFolder(name).catch(
      (error: unknown) => {
        console.error("删除服务端会话分组失败", error);
      },
    );
  }

  function removeChats(ids: number[]): ConversationRemoval {
    const removedIds = new Set(ids);
    const removedConversationIds = new Set(
      ids
        .map((index) => chats[index]?.conversationId)
        .filter((value): value is string => Boolean(value)),
    );
    for (const conversationId of removedConversationIds) {
      void deleteAgentConversation(conversationId).catch((error: unknown) => {
        console.error("删除服务端会话失败", error);
      });
    }
    const remainingEntries = chats
      .map((item, oldIndex) => ({ item, oldIndex }))
      .filter(
        ({ item, oldIndex }) => !removedIds.has(oldIndex) && !item.removed,
      );
    const remainingChats = remainingEntries.map(({ item }) => item);
    let replacementWelcome: { clientId: string; conversationId: string } | null =
      null;
    let nextActive = remainingEntries.findIndex(
      ({ oldIndex }) => oldIndex === active,
    );
    const activeRemoved = ids.includes(active);
    if (activeRemoved) {
      nextActive = remainingChats.findIndex((item) => !item.archived);
      if (nextActive < 0) {
        nextActive = remainingChats.length;
        const replacement = {
          ...createBlankChat(),
          conversationId: newConversationId(),
        };
        remainingChats.push(replacement);
        replacementWelcome = {
          clientId: replacement.clientId,
          conversationId: replacement.conversationId,
        };
        void ensureAgentConversation(replacement.conversationId, {
          title: "新会话",
        }).catch((error: unknown) => {
          console.error("创建替代服务端会话失败", error);
        });
      }
    }
    const safeActive = Math.max(0, nextActive);
    setActive(safeActive);
    setMessages((current) => {
      const next = { ...current };
      for (const conversationId of removedConversationIds) {
        delete next[conversationId];
      }
      return next;
    });
    setChats(remainingChats);
    if (replacementWelcome) {
      void loadWelcome(
        replacementWelcome.clientId,
        replacementWelcome.conversationId,
      );
    }
    return {
      activeRemoved,
      nextChat: remainingChats[safeActive],
    };
  }

  function historyForAgent(
    currentChat: Chat,
    currentHistory: Turn[],
  ): AgentHistoryMessage[] {
    const items: AgentHistoryMessage[] = [];
    if (currentChat.ask && currentChat.answer) {
      items.push(
        { role: "user", content: currentChat.ask },
        {
          role: "assistant",
          content: [currentChat.analysis, currentChat.answer]
            .filter(Boolean)
            .join("\n\n"),
        },
      );
    }
    currentHistory
      .filter((turn) => turn.status === "done")
      .forEach((turn) => {
        items.push(
          { role: "user", content: turn.question },
          {
            role: "assistant",
            content: [turn.analysis, turn.answer]
              .filter(Boolean)
              .join("\n\n"),
          },
        );
      });
    return items;
  }

  async function send(value: string, retryTurnId?: string) {
    const question = value.trim();
    if (!question || sending) return;
    const currentChat = chat;
    const currentHistory = history;
    const turnId = retryTurnId || newConversationId();
    const requestHistory = historyForAgent(currentChat, currentHistory).slice(
      -40,
    );
    const conversationId =
      currentChat.conversationId || newConversationId();
    if (!currentChat.conversationId) {
      setConversationId(currentChat.clientId, conversationId);
    }
    setMessages((current) => {
      const existing = current[conversationId] || [];
      if (retryTurnId && existing.some((turn) => turn.id === retryTurnId)) {
        return {
          ...current,
          [conversationId]: existing.map((turn) =>
            turn.id === retryTurnId
              ? {
                  ...turn,
                  analysis: "",
                  answer: "",
                  products: [],
                  nextQuestions: [],
                  steps: [],
                  status: "loading",
                }
              : turn,
          ),
        };
      }
      return {
        ...current,
        [conversationId]: [
          ...existing,
          {
            id: turnId,
            question,
            analysis: "",
            answer: "",
            products: [],
            nextQuestions: [],
            steps: [],
            status: "loading",
          },
        ],
      };
    });

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 90_000);
    function patchTurn(update: (turn: Turn) => Turn) {
      setMessages((current) => ({
        ...current,
        [conversationId]: (current[conversationId] || []).map((turn) =>
          turn.id === turnId ? update(turn) : turn,
        ),
      }));
    }
    try {
      await streamAgentMessage(
        {
          message: question,
          conversation_id: conversationId,
          turn_id: turnId,
          customer_id: 1,
          history: requestHistory,
        },
        (event) => {
          if (event.type === "meta") {
            if (event.conversation_id !== conversationId) {
              setConversationId(currentChat.clientId, event.conversation_id);
            }
            return;
          }
          if (event.type === "delta") {
            patchTurn((turn) => ({
              ...turn,
              analysis:
                event.channel === "analysis"
                  ? turn.analysis + event.delta
                  : turn.analysis,
              answer:
                event.channel === "answer"
                  ? turn.answer + event.delta
                  : turn.answer,
            }));
            return;
          }
          if (
            event.type === "step.started" ||
            event.type === "step.completed" ||
            event.type === "step.failed"
          ) {
            const status: AgentStep["status"] =
              event.type === "step.started"
                ? "running"
                : event.type === "step.completed"
                  ? "completed"
                  : "failed";
            patchTurn((turn) => {
              const index = turn.steps.findIndex(
                (step) => step.id === event.id,
              );
              if (index < 0) {
                return {
                  ...turn,
                  steps: [
                    ...turn.steps,
                    { id: event.id, label: event.label, status },
                  ],
                };
              }
              const steps = [...turn.steps];
              steps[index] = {
                ...steps[index],
                label: event.label,
                status,
              };
              return { ...turn, steps };
            });
            return;
          }
          if (event.type === "done") {
            const response = event.response;
            const recommended = response.products
              .map(toUiProduct)
              .sort((left, right) => left.id - right.id);
            if (response.conversation_id !== conversationId) {
              setConversationId(
                currentChat.clientId,
                response.conversation_id,
              );
            }
            patchTurn((turn) => ({
              ...turn,
              analysis:
                response.analysis || "明白了，我会结合你的需求继续梳理和筛选。",
              answer: response.answer,
              products: recommended,
              nextQuestions: (response.next_questions || []).slice(0, 3),
              steps: turn.steps.map((step) =>
                step.status === "running"
                  ? {
                      ...step,
                      label: stepFallbackLabel(step.label, true),
                      status: "completed",
                    }
                  : step,
              ),
              status: "done",
            }));
          }
        },
        controller.signal,
      );
      if (
        currentChat.type === 3 &&
        !currentChat.renamed &&
        !currentHistory.length
      ) {
        setChats((current) =>
          current.map((item) =>
            item.clientId === currentChat.clientId
              ? { ...item, title: question, name: question.slice(0, 14) }
              : item,
          ),
        );
        void updateAgentConversationMetadata(conversationId, {
          title: question,
        }).catch((error: unknown) => {
          console.error("保存服务端会话标题失败", error);
        });
      }
    } catch (error) {
      const message =
        error instanceof DOMException && error.name === "AbortError"
          ? "请求超过 90 秒，回复尚未完成。请稍后重试。"
          : error instanceof AgentRequestError
            ? error.message
            : "导购服务暂时不可用，请稍后重试。";
      patchTurn((turn) => {
        const partial = [turn.analysis.trim(), turn.answer.trim()]
          .filter(Boolean)
          .join("\n\n");
        return {
          ...turn,
          analysis: "",
          answer: partial ? `${partial}\n\n---\n\n${message}` : message,
          steps: turn.steps.map((step) =>
            step.status === "running"
              ? {
                  ...step,
                  label: stepFallbackLabel(step.label, false),
                  status: "failed",
                }
              : step,
          ),
          status: "error",
        };
      });
    } finally {
      window.clearTimeout(timeout);
    }
  }

  return {
    chats,
    active,
    chat,
    history,
    sending,
    folders,
    switchChat,
    startNewChat,
    openRecommendationChat,
    clearFollowups,
    patchChats,
    createFolder,
    deleteFolder,
    removeChats,
    send,
  };
}
