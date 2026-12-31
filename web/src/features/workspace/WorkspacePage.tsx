import type { ChatPage } from "../conversations/types";
import useConversations from "../conversations/useConversations";
import type { Line } from "../sharing/Share";
import useStorefront from "../storefront/useStorefront";
import StorefrontSidePanel from "../storefront/StorefrontSidePanel";
import ChatPanel from "../chat/ChatPanel";
import useWorkspaceChat from "../chat/useWorkspaceChat";
import {
  currency,
  storageLabel,
  type UiProduct,
} from "../catalog/model";
import type { ListPage, WorkspacePanel } from "./types";
import WorkspaceDialogs from "./WorkspaceDialogs";
import {
  useState,
  useRef,
  useEffect,
} from "react";
import {
  ShoppingBag,
  Sparkles,
  Plus,
  MessagesSquare,
  History,
  Heart,
  Package,
  ShoppingCart,
  Archive,
  ChevronRight,
} from "lucide-react";

export default function WorkspacePage() {
  const [sharing, shareMode] = useState(false);
  const {
    chats,
    active,
    chat,
    history,
    sending,
    folders,
    switchChat: switchAgentChat,
    startNewChat,
    openRecommendationChat,
    clearFollowups: clearAgentFollowups,
    patchChats,
    createFolder,
    deleteFolder,
    removeChats,
    send: sendAgentMessage,
  } = useWorkspaceChat();
  const {
    products,
    favorites,
    orders,
    cart,
    dataNotice,
    checkedIds,
    setCheckedIds,
    checkedOrders,
    checkedTotal,
    creatingOrder,
    paying,
    cartUpdating,
    toggleFavorite,
    createProductOrder,
    payOrders,
    removeFavorites,
    removeOrders,
    addToCart,
    setCartQuantity,
    toggleCartSelection,
    removeFromCart,
    clearUserCart,
    checkoutSelectedCart,
  } = useStorefront();
  const [selected, select] = useState(0);
  const [removeId, setRemoveId] = useState<number | null>(null);
  const [fromSelection, setFromSelection] = useState(false);
  const [modal, open] = useState(""),
    [draft, write] = useState(""),
    [tools, expand] = useState(false),
    [menu, toggle] = useState(false);
  const [mobile, setMobile] = useState(window.innerWidth <= 800);
  const [left, nav] = useState(window.innerWidth > 1080),
    [right, panel] = useState<WorkspacePanel | null>(null),
    [back, setBack] = useState<ListPage | null>(null);
  const currentList =
    right === "收银台"
      ? "我的订单"
      : right === "商品详情" || right === "订单详情"
        ? back
        : right;
  const feed = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null);
  const shopping = chat.type === 0,
    selectedProductId = products[selected]?.id,
    result = orders.find((order) =>
      order.items.some((item) => item.productId === selectedProductId),
    );
  const streamedContentSize = history.reduce(
    (total, turn) =>
      total +
      turn.analysis.length +
      turn.answer.length +
      turn.steps.reduce(
        (stepTotal, step) =>
          stepTotal + step.label.length + step.status.length,
        0,
      ) +
      turn.products.length +
      turn.nextQuestions.length +
      turn.status.length,
    0,
  );
  const latestDone = [...history].reverse().find((turn) => turn.status === "done");
  const isFreshConversation = !chat.ask && history.length === 0;
  const compareProducts = latestDone
    ? latestDone.products
    : shopping
      ? products
      : [];
  function money(i: number) {
    return currency(products[i]?.price || 0);
  }
  const mobileTab =
    left || right === "归档" || right === "文件夹"
      ? "会话"
      : right === "我的收藏"
        ? "收藏"
        : right === "我的订单"
          ? "订单"
        : right === "购物车"
          ? "购物车"
          : "导购";
  const detailPage = right === "商品详情" || right === "订单详情" || right === "收银台";
  function switchTab(tab: string) {
    setBack(null);
    nav(tab === "会话");
    panel(
      tab === "收藏"
        ? "我的收藏"
        : tab === "订单"
          ? "我的订单"
          : tab === "购物车"
            ? "购物车"
            : null,
    );
  }
  useEffect(() => {
    const phone = matchMedia("(max-width: 800px)");
    const desktop = matchMedia("(min-width: 1081px)");
    function resizeNav() {
      nav(desktop.matches);
    }
    function resizeLayout() {
      setMobile(phone.matches);
      resizeNav();
      if (phone.matches) panel(null);
    }
    phone.addEventListener("change", resizeLayout);
    desktop.addEventListener("change", resizeNav);
    return () => {
      phone.removeEventListener("change", resizeLayout);
      desktop.removeEventListener("change", resizeNav);
    };
  }, []);
  function returnFromCheckout() {
    if (fromSelection) showList("我的订单");
    else inspect(selected, "我的订单");
  }
  useEffect(() => {
    if (feed.current) feed.current.scrollTop = history.length ? feed.current.scrollHeight : 0;
  }, [active, history.length, streamedContentSize]);
  useEffect(() => {
    function close(e: KeyboardEvent) {
      if (e.key === "Escape") {
        open("");
        toggle(false);
      }
    }
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  function switchChat(i: number, keepPanel = false) {
    if (!keepPanel || innerWidth <= 800)
      panel(chats[i]?.type === 0 && innerWidth > 800 ? "商品详情" : null);
    shareMode(false);
    setBack(null);
    switchAgentChat(i);
    write("");
    toggle(false);
    open("");
    if (innerWidth <= 1080) nav(false);
  }
  function newChat() {
    startNewChat();
    shareMode(false);
    setBack(null);
    write("");
    toggle(false);
    open("");
    panel(null);
    if (innerWidth <= 1080) nav(false);
    input.current?.focus();
  }
  function clearFollowups() {
    clearAgentFollowups();
    toggle(false);
  }
  function recommendations() {
    const opened = openRecommendationChat();
    if (!opened.created) {
      switchChat(opened.chatIndex);
      return;
    }
    shareMode(false);
    setBack(null);
    write("");
    toggle(false);
    open("");
    if (innerWidth <= 1080) nav(false);
    if (innerWidth > 800) panel("商品详情");
  }
  const sessions = useConversations({
    chats,
    folders,
    active,
    page: right === "归档" || right === "文件夹" ? right : null,
    choose: switchChat,
    showPage: showList,
    share(i) {
      switchChat(i);
      panel(null);
      shareMode(true);
    },
    patch: patchChats,
    createFolder,
    deleteFolder,
    remove(ids) {
      const removal = removeChats(ids);
      if (removal.activeRemoved) {
        shareMode(false);
        setBack(null);
        write("");
        toggle(false);
        open("");
        panel(
          removal.nextChat.type === 0 && innerWidth > 800
            ? "商品详情"
            : null,
        );
        if (innerWidth <= 1080) nav(false);
      }
    },
  });
  function shareLines() {
    const lines: Line[] = [];
    if (chat.ask) lines.push(["我", chat.ask]);
    lines.push(["恩静", chat.answer]);
    if (shopping) {
      lines.push([
        "恩静",
        `为你筛选出 ${products.length} 款符合需求的笔记本，推荐如下：\n` +
          products
            .map(
              (p, i) =>
                `${p.name} · ${p.cpu} · ${p.gpu} · ${p.memoryGb}GB · ${storageLabel(p)} SSD · ${money(i)}`,
            )
            .join("\n"),
      ]);
      lines.push([
        "恩静",
        "以上为 Mall Service 当前返回的候选商品，可在会话中继续追问比较。",
      ]);
    }
    history
      .filter((turn) => turn.status === "done")
      .forEach((turn) => lines.push(["我", turn.question], ["恩静", turn.answer]));
    return lines;
  }

  async function send(value: string, retryTurnId?: string) {
    if (!value.trim() || sending) return;
    write("");
    await sendAgentMessage(value, retryTurnId);
  }

  function checkout(i: number) {
    setFromSelection(false);
    select(i);
    open("");
    panel("收银台");
  }
  async function placeOrder(openCheckout: boolean) {
    const productIndex = selected;
    const created = await createProductOrder(productIndex);
    if (!created) return;
    open("");
    if (openCheckout) checkout(productIndex);
    else showList("我的订单");
  }
  async function payCurrentOrders() {
    const targets = (fromSelection ? checkedOrders : result ? [result] : []).filter(
      (item) => item.status === "unpaid",
    );
    await payOrders(targets);
  }
  function showList(page: ListPage | ChatPage | "购物车") {
    open("");
    if (innerWidth <= 1080) nav(false);
    setBack(null);
    panel(page);
  }
  function requestRemoval(id: number | null) {
    setRemoveId(id);
    open(`${id === null ? "清空" : "删除"}${right === "我的收藏" ? "收藏" : "订单"}`);
  }
  async function confirmRemoval() {
    if (right === "我的收藏") {
      const targets = removeId === null ? favorites : favorites.filter((i) => i === removeId);
      await removeFavorites(targets);
    } else if (right === "我的订单") {
      const targets = removeId === null ? orders : orders.filter((o) => o.id === removeId);
      await removeOrders(targets);
    }
    open("");
  }
  function inspect(i: number, from: ListPage | null = null) {
    select(i);
    setBack(from);
    open("");
    panel(from === "我的订单" ? "订单详情" : "商品详情");
  }
  function previewComparedProduct(item: UiProduct) {
    const productIndex = products.findIndex((product) => product.id === item.id);
    if (productIndex < 0) return;
    select(productIndex);
    setBack(null);
    panel("商品详情");
  }
  return (
    <div
      className={"workspace flex h-dvh " + (modal === "商品对比" ? "comparing" : "")}
      onClick={() => menu && toggle(false)}
    >
      {left && (
        <>
          {!mobile && <div className="shade min-[1081px]:hidden" onClick={() => nav(false)} />}
          <nav className={sessions.batch ? "batch-nav" : ""}>
            {sessions.batch ||
              (mobile ? (
                <>
                  <header>
                    <h1 className="grow">我的会话</h1>
                    <button className="mobile-new" onClick={newChat}>
                      <Plus />
                      新建会话
                    </button>
                  </header>
                  <button className="archive-link" onClick={() => showList("归档")}>
                    <Archive />
                    归档会话
                    <ChevronRight className="ml-auto" />
                  </button>
                  <small>最近会话</small>
                  {sessions.list}
                </>
              ) : (
                <>
                  <div className="brand">
                    <span>
                      <ShoppingBag size={23} />
                      <Sparkles size={13} />
                    </span>
                    智选<span className="font-medium">Agent</span>
                  </div>
                  <button className="primary new" onClick={newChat}>
                    <Plus size={19} />
                    新建会话
                  </button>
                  <small>工作台</small>
                  <button
                    className={!currentList ? "current" : ""}
                    onClick={() => {
                      panel(shopping && innerWidth > 800 ? "商品详情" : null);
                      setBack(null);
                      if (innerWidth <= 1080) nav(false);
                    }}
                  >
                    <MessagesSquare />
                    导购对话
                  </button>
                  <button
                    className={currentList === "我的收藏" ? "current" : ""}
                    onClick={() => showList("我的收藏")}
                  >
                    <Heart />
                    我的收藏
                  </button>
                  <button
                    className={currentList === "我的订单" ? "current" : ""}
                    onClick={() => showList("我的订单")}
                  >
                    <Package />
                    我的订单
                  </button>
                  <button
                    className={currentList === "购物车" ? "current" : ""}
                    onClick={() => showList("购物车")}
                  >
                    <ShoppingCart />
                    购物车
                    {cart.itemCount > 0 && <span className="cart-count">{cart.itemCount}</span>}
                  </button>
                  <button
                    className={right === "归档" ? "current" : ""}
                    onClick={() => showList("归档")}
                  >
                    <Archive />
                    归档
                  </button>
                  <hr />
                  <small>最近会话</small>
                  {sessions.list}
                </>
              ))}
          </nav>
        </>
      )}
      {sessions.popup}
      <ChatPanel
        active={active}
        mobile={mobile}
        left={left}
        right={right}
        sharing={sharing}
        chat={chat}
        history={history}
        sending={sending}
        menu={menu}
        shopping={shopping}
        selected={selected}
        detailOpen={right === "商品详情" && !back}
        dataNotice={dataNotice}
        isFreshConversation={isFreshConversation}
        tools={tools}
        products={products}
        favorites={favorites}
        compareProducts={compareProducts}
        draft={draft}
        feedRef={feed}
        inputRef={input}
        onShareMode={shareMode}
        onNewChat={newChat}
        onToggleNav={() => nav(!left)}
        onToggleMenu={() => toggle(!menu)}
        onToggleTools={() => expand(!tools)}
        onInspect={inspect}
        onShowList={showList}
        onShowFavorites={() => showList("我的收藏")}
        onClearFollowups={clearFollowups}
        onToggleFavorite={(productIndex) => void toggleFavorite(productIndex)}
        onOpenCompare={() => open("商品对比")}
        onDraftChange={write}
        onSend={(value, retryTurnId) =>
          void send(value, retryTurnId)
        }
        shareLines={shareLines}
      />
      {right && (
        <StorefrontSidePanel
          mobile={mobile}
          right={right}
          back={back}
          selected={selected}
          products={products}
          favorites={favorites}
          orders={orders}
          cart={cart}
          checkedIds={checkedIds}
          checkedOrders={checkedOrders}
          checkedTotal={checkedTotal}
          fromSelection={fromSelection}
          paying={paying}
          cartUpdating={cartUpdating}
          conversationsContent={sessions.content}
          conversationsActions={sessions.actions}
          onClose={() => panel(null)}
          onShowList={showList}
          onSwitchTab={switchTab}
          onInspect={inspect}
          onRequestRemoval={requestRemoval}
          onChangeCheckedIds={setCheckedIds}
          onCheckout={checkout}
          onReturnFromCheckout={returnFromCheckout}
          onPayOrders={() => void payCurrentOrders()}
          onToggleFavorite={(productIndex) =>
            void toggleFavorite(productIndex)
          }
          onAddToCart={(productIndex) => void addToCart(productIndex)}
          onSetCartQuantity={(productId, quantity, selected) =>
            void setCartQuantity(productId, quantity, selected)
          }
          onToggleCartSelection={(productId, quantity, selected) =>
            void toggleCartSelection(productId, quantity, selected)
          }
          onRemoveCartItem={(productId) => void removeFromCart(productId)}
          onClearCart={() => void clearUserCart()}
          onCheckoutCart={() => {
            void checkoutSelectedCart().then((created) => {
              if (created) showList("我的订单");
            });
          }}
          onOpenOrderConfirmation={() => open("确认订单")}
          onBrowseRecommendations={() => {
            if (!shopping) recommendations();
            else panel(null);
          }}
          onShowOrders={() => panel("我的订单")}
          onStartCheckedCheckout={() => {
            setFromSelection(true);
            panel("收银台");
          }}
        />
      )}
      {mobile && !detailPage && !sharing && !(left && sessions.batch) && (
        <div role="navigation" aria-label="主导航" className="mobile-tabs">
          {["导购", "会话", "收藏", "订单", "购物车"].map((tab, i) => {
            const Icon = [
              MessagesSquare,
              History,
              Heart,
              Package,
              ShoppingCart,
            ][i];
            return (
              <button
                key={tab}
                aria-current={mobileTab === tab ? "page" : undefined}
                onClick={() => switchTab(tab)}
              >
                <Icon size={21} strokeWidth={mobileTab === tab ? 2.3 : 1.8} />
                {tab}
              </button>
            );
          })}
        </div>
      )}
      <WorkspaceDialogs
        modal={modal}
        right={right}
        removeId={removeId}
        products={products}
        favoritesCount={favorites.length}
        orders={orders}
        compareProducts={compareProducts}
        selected={selected}
        productDetailOpen={right === "商品详情" && !back}
        dataNotice={dataNotice}
        creatingOrder={creatingOrder}
        onClose={() => open("")}
        onConfirmRemoval={() => void confirmRemoval()}
        onPreviewComparedProduct={previewComparedProduct}
        onPlaceOrder={(openCheckout) => void placeOrder(openCheckout)}
      />
    </div>
  );
}
