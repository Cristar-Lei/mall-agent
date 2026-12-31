import type { RefObject } from "react";
import {
  ArrowLeft,
  ArrowUp,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Ellipsis,
  Heart,
  PanelLeft,
  PanelRight,
  Plus,
  Scale,
  Search,
  Share2,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  SquarePen,
  Trash2,
} from "lucide-react";

import type { UiProduct } from "../catalog/model";
import RecommendationRail from "../catalog/RecommendationRail";
import type { Chat } from "../conversations/types";
import type { ListPage, WorkspacePanel } from "../workspace/types";
import AnswerRenderer from "../../shared/ui/AnswerRenderer";
import Share, { type Line } from "../sharing/Share";
import StepTracker from "./StepTracker";
import type { Turn } from "./types";

function Avatar() {
  return (
    <img className="bot assistant-avatar" src="/assistant-avatar.webp" alt="恩静" />
  );
}

function User() {
  return (
    <svg className="user" viewBox="0 0 40 40" aria-label="我">
      <circle cx="20" cy="20" r="20" fill="#dce8fa" />
      <path fill="#334867" d="M3 42Q6 28 20 28T37 42" />
      <path fill="#ffcca2" d="M16 24v6q4 6 8 0v-6" />
      <rect x="10" y="8" width="20" height="21" rx="9" fill="#ffdbb8" />
      <path fill="#19233a" d="M10 21Q4 3 21 4Q34 4 30 21L27 14Q20 14 16 10L12 15Z" />
      <g stroke="#19233a" fill="none">
        <circle cx="15.6" cy="19" r="3.4" />
        <circle cx="24.4" cy="19" r="3.4" />
        <path d="M19 19h2M18 24q2 2 4 0" />
      </g>
    </svg>
  );
}

type ChatPanelProps = {
  active: number;
  mobile: boolean;
  left: boolean;
  right: WorkspacePanel | null;
  sharing: boolean;
  chat: Chat;
  history: Turn[];
  sending: boolean;
  menu: boolean;
  shopping: boolean;
  selected: number;
  detailOpen: boolean;
  dataNotice: string;
  isFreshConversation: boolean;
  tools: boolean;
  products: UiProduct[];
  favorites: number[];
  compareProducts: UiProduct[];
  draft: string;
  feedRef: RefObject<HTMLDivElement | null>;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  onShareMode: (active: boolean) => void;
  onNewChat: () => void;
  onToggleNav: () => void;
  onToggleMenu: () => void;
  onToggleTools: () => void;
  onInspect: (productIndex: number) => void;
  onShowList: (page: ListPage | "归档" | "文件夹") => void;
  onShowFavorites: () => void;
  onClearFollowups: () => void;
  onToggleFavorite: (productIndex: number) => void;
  onOpenCompare: () => void;
  onDraftChange: (value: string) => void;
  onSend: (value: string, retryTurnId?: string) => void;
  shareLines: () => Line[];
};

export default function ChatPanel({
  active,
  mobile,
  left,
  right,
  sharing,
  chat,
  history,
  sending,
  menu,
  shopping,
  selected,
  detailOpen,
  dataNotice,
  isFreshConversation,
  tools,
  products,
  favorites,
  compareProducts,
  draft,
  feedRef,
  inputRef,
  onShareMode,
  onNewChat,
  onToggleNav,
  onToggleMenu,
  onToggleTools,
  onInspect,
  onShowList,
  onShowFavorites,
  onClearFollowups,
  onToggleFavorite,
  onOpenCompare,
  onDraftChange,
  onSend,
  shareLines,
}: ChatPanelProps) {
  function nextQuestionBubbles(items: string[]) {
    if (!items.length) return null;
    return (
      <div className="next-question-list" aria-label="下一步可以这样问">
        {items.slice(0, 3).map((question) => (
          <button
            type="button"
            key={question}
            className="next-question-bubble"
            onClick={() => onSend(question)}
            disabled={sending}
          >
            <Sparkles size={15} />
            <span>{question}</span>
          </button>
        ))}
      </div>
    );
  }

  return (
    <main inert={mobile && (left || !!right)} className="flex min-w-0 flex-1 flex-col">
      <header>
        {mobile ? (
          sharing ? (
            <button aria-label="退出分享" onClick={() => onShareMode(false)}>
              <ArrowLeft />
            </button>
          ) : (
            <span className="mobile-logo">
              <ShoppingBag />
            </span>
          )
        ) : (
          <button title="切换导航" onClick={onToggleNav}>
            <PanelLeft />
          </button>
        )}
        <h1 className="truncate grow">
          {mobile && sharing ? "选择分享内容" : chat.title}
        </h1>
        {mobile && !sharing && (
          <button title="新建会话" onClick={onNewChat}>
            <SquarePen />
          </button>
        )}
        {!sharing && (
          <button title="更多" onClick={onToggleMenu}>
            <Ellipsis />
          </button>
        )}
        {!mobile && !right && !sharing && (
          <button
            title={shopping ? "商品详情" : "我的订单"}
            onClick={() =>
              shopping ? onInspect(selected) : onShowList("我的订单")
            }
          >
            <PanelRight />
          </button>
        )}
        {menu && (
          <div className="menu">
            {mobile ? (
              <button onClick={() => onShareMode(true)}>
                <Share2 />
                分享会话
              </button>
            ) : (
              <button onClick={onNewChat}>
                <Plus />
                新建会话
              </button>
            )}
            <button onClick={onClearFollowups}>
              <Trash2 />
              清除追问记录
            </button>
          </div>
        )}
      </header>
      {sharing ? (
        <Share
          key={active}
          lines={shareLines()}
          close={() => onShareMode(false)}
        />
      ) : (
        <>
          <div ref={feedRef} className="overflow-y-auto flex-1 chat-feed">
            <div className="wrap feed">
              {dataNotice && (
                <div className="service-notice" role="status">
                  {dataNotice}
                </div>
              )}
              <div className="date">今天 14:32</div>
              {chat.ask && (
                <div className="me">
                  <p>{chat.ask}</p>
                  <User />
                </div>
              )}
              <div className="flex gap-3">
                <Avatar />
                <div className="grow min-w-0">
                  <div className="agent">
                    恩静 <span>AI</span>
                  </div>
                  <div className="answer-stack">
                    {chat.analysis && (
                      <div className="answer-bubble analysis-bubble">
                        <div className="analysis-label">
                          <Sparkles size={14} />
                          分析
                        </div>
                        <AnswerRenderer content={chat.analysis} />
                      </div>
                    )}
                    <div className="answer-bubble result-bubble">
                      <AnswerRenderer content={chat.answer} />
                    </div>
                    {isFreshConversation &&
                      nextQuestionBubbles(chat.nextQuestions || [])}
                    {shopping && (
                      <>
                        <button className="tools" onClick={onToggleTools}>
                          <Search size={16} />
                          商品检索 <ChevronRight size={13} />
                          <SlidersHorizontal size={15} />
                          参数筛选 <span className="grow" />
                          <Check size={14} />
                          已完成{" "}
                          {tools ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                        </button>
                        {tools && (
                          <div className="extra">
                            商品目录：Mall Service 当前返回 {products.length} 款在售商品
                            <br />
                            参数筛选：来自 MySQL mock
                            商品库，价格与规格随服务实时更新
                          </div>
                        )}
                        <p className="rail-intro">
                          当前目录有 <strong>{products.length} 款</strong>
                          笔记本，可以先从这些候选开始：
                        </p>
                        <RecommendationRail
                          items={products}
                          catalog={products}
                          ariaLabel="当前推荐商品"
                          favoriteIndices={favorites}
                          detailOpen={detailOpen}
                          selectedIndex={selected}
                          onInspect={onInspect}
                          onFavorite={onToggleFavorite}
                        />
                        <p className="tip">
                          <Sparkles size={17} />
                          <span>
                            告诉我预算、用途和偏好，恩静会查询同一份商品目录并继续追问筛选。
                          </span>
                        </p>
                      </>
                    )}
                  </div>
                </div>
              </div>
              {history.map((turn) => (
                <div key={turn.id} className="mt-6">
                  <div className="me">
                    <p>{turn.question}</p>
                    <User />
                  </div>
                  <div className="flex gap-3">
                    <Avatar />
                    <div className="grow min-w-0">
                      <div className="agent">
                        恩静 <span>AI</span>
                      </div>
                      <div className="answer-stack">
                        <StepTracker steps={turn.steps} />
                        {turn.status !== "error" && turn.analysis && (
                          <div className="answer-bubble analysis-bubble">
                            <div className="analysis-label">
                              <Sparkles size={14} />
                              分析
                            </div>
                            <AnswerRenderer content={turn.analysis} />
                          </div>
                        )}
                        {turn.status === "loading" &&
                        !turn.analysis &&
                        !turn.answer &&
                        turn.steps.length === 0 ? (
                          <div
                            className="agent-thinking answer-bubble"
                            role="status"
                          >
                            <span />
                            <span />
                            <span />
                            正在分析需求并查询业务服务
                          </div>
                        ) : (
                          turn.status !== "error" &&
                          (turn.answer || turn.status === "done") && (
                            <div className="answer-bubble result-bubble">
                              <AnswerRenderer content={turn.answer} />
                            </div>
                          )
                        )}
                        {turn.status === "error" && (
                          <>
                            <div className="answer-bubble answer-error">
                              <AnswerRenderer content={turn.answer} />
                            </div>
                            <button
                              className="outline-action mt-2"
                              disabled={sending}
                              onClick={() =>
                                onSend(turn.question, turn.id)
                              }
                            >
                              重试这条消息
                            </button>
                          </>
                        )}
                        {turn.status === "done" &&
                          turn.products.length > 0 && (
                            <RecommendationRail
                              items={turn.products}
                              catalog={products}
                              ariaLabel="本轮推荐商品"
                              favoriteIndices={favorites}
                              detailOpen={detailOpen}
                              selectedIndex={selected}
                              onInspect={onInspect}
                              onFavorite={onToggleFavorite}
                            />
                          )}
                        {turn.status === "done" &&
                          nextQuestionBubbles(turn.nextQuestions)}
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
          <div className="wrap bottom">
            {compareProducts.length > 1 && (
              <div className="chips">
                <button key="compare-products" onClick={onOpenCompare}>
                  <Scale size={15} />
                  对比下
                </button>
              </div>
            )}
            <form
              onSubmit={(event) => {
                event.preventDefault();
                onSend(draft);
              }}
              aria-busy={sending}
            >
              <textarea
                rows={1}
                ref={inputRef}
                value={draft}
                disabled={sending}
                placeholder="继续提问，或告诉我更多需求..."
                onChange={(event) => onDraftChange(event.target.value)}
                onKeyDown={(event) => {
                  if (
                    event.key === "Enter" &&
                    !event.shiftKey &&
                    !event.nativeEvent.isComposing
                  ) {
                    event.preventDefault();
                    onSend(draft);
                  }
                }}
              />
              <div className="flex items-center justify-between">
                <button type="button" onClick={onShowFavorites}>
                  <Heart size={17} />
                  我的收藏
                </button>
                <button
                  aria-label="发送"
                  className="primary"
                  disabled={sending || !draft.trim()}
                >
                  <ArrowUp size={20} />
                </button>
              </div>
            </form>
            <div className="note">内容由 AI 生成，仅供参考</div>
          </div>
        </>
      )}
    </main>
  );
}
