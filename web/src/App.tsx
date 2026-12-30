import Share, { SharedView, type Line } from "./Share";
import useConversations, { type Chat, type ChatPage } from "./Conversations";
import { useState, useRef, useEffect } from "react";
import {
  AgentRequestError,
  sendAgentMessage,
  type AgentHistoryMessage,
} from "./services/agent";
import {
  addFavorite,
  createOrder,
  deleteOrder,
  listFavorites,
  listOrders,
  listProducts,
  payOrder,
  removeFavorite,
  type ApiOrder,
  type ApiProduct,
} from "./services/mall";
import {
  ShoppingBag,
  Sparkles,
  Plus,
  MessagesSquare,
  History,
  SquarePen,
  Share2,
  Heart,
  Package,
  Archive,
  PanelLeft,
  PanelRight,
  Ellipsis,
  Bot,
  ChevronDown,
  ChevronRight,
  ArrowLeft,
  Check,
  Search,
  SlidersHorizontal,
  Cpu,
  ArrowUp,
  Scale,
  X,
  ChevronUp,
  ShoppingCart,
  Truck,
  CreditCard,
  ReceiptText,
  Trash2,
} from "lucide-react";

type UiProduct = {
  id: number;
  name: string;
  brand: string;
  summary: string;
  cpu: string;
  gpu: string;
  memoryGb: number;
  storageGb: number;
  price: number;
  label: string;
  screen: string;
  reason: string;
  image: string;
};

type Turn = {
  id: string;
  question: string;
  answer: string;
  products: UiProduct[];
  tools: string[];
  status: "loading" | "done" | "error";
};

type UiOrder = {
  id: number;
  orderNo: string;
  item: number;
  status: string;
  totalAmount: number;
  createdAt: string;
};

const demoProducts: UiProduct[] = [
  {
    id: 1,
    name: "联想 拯救者 Y7000P",
    brand: "联想",
    summary: "兼顾代码编译、Docker 多任务与 3A 游戏体验。",
    cpu: "i7-14650HX",
    gpu: "RTX 4060",
    memoryGb: 32,
    storageGb: 1024,
    price: 7999,
    label: "综合首选",
    screen: "16 英寸 2.5K 165Hz",
    reason: "多核性能强，编译和多任务处理更快，兼顾大型游戏。",
    image: "/0.webp",
  },
  {
    id: 2,
    name: "华硕 天选 5 Pro",
    brand: "华硕",
    summary: "与首选相近的核心配置，价格更低。",
    cpu: "R9-7940HX",
    gpu: "RTX 4060",
    memoryGb: 32,
    storageGb: 1024,
    price: 7499,
    label: "高性价比",
    screen: "16 英寸 2.5K 165Hz",
    reason: "同样配备 32GB 内存和 RTX 4060，比首选省 500 元。",
    image: "/1.webp",
  },
  {
    id: 3,
    name: "惠普 暗影精灵 10",
    brand: "惠普",
    summary: "更高规格独显与高刷新率屏幕，面向游戏优先用户。",
    cpu: "i7-14650HX",
    gpu: "RTX 4070",
    memoryGb: 32,
    storageGb: 1024,
    price: 8499,
    label: "游戏优选",
    screen: "16.1 英寸 2.5K 240Hz",
    reason: "显卡性能更强，适合高画质 3A 游戏和高刷新率竞技游戏。",
    image: "/2.webp",
  },
];
const threads = [
  {
    name: "开发 + 游戏笔记本",
    title: "挑一台适合开发和游戏的笔记本",
    ask: "想买一台笔记本，平时写代码、跑 Docker，偶尔玩 3A 游戏，预算 8000 元左右，有什么推荐？",
    answer:
      "明白了！开发和游戏都要兼顾，我会重点关注 CPU 多核性能、内存容量和独显性能，帮你筛选合适的机型。",
    type: 0,
  },
  {
    name: "性价比笔记本",
    title: "挑一台性价比更高的笔记本",
    ask: "预算 7500 元左右，想找一台性价比高、性能均衡的笔记本。",
    answer: "这个预算可以优先比较华硕 天选 5 Pro，也可以告诉我主要用途来继续筛选。",
    type: 1,
  },
  {
    name: "订单状态咨询",
    title: "查询我的订单状态",
    ask: "可以帮我看看最近的订单状态吗？",
    answer:
      "可以。继续发消息后，我会读取当前演示用户的 mock 订单；你也可以同时打开「我的订单」查看本地列表。",
    type: 2,
  },
];
const currency = (amount: number) => "¥" + amount.toLocaleString("en-US");
const questions = ["对比这三款", "哪款更适合开发？", "有更便宜的吗？"];

function toUiProduct(product: ApiProduct): UiProduct {
  const image =
    product.images.find((item) => item.is_primary)?.url ||
    product.images[0]?.url ||
    `/${Math.max(0, product.id - 1)}.webp`;
  return {
    id: product.id,
    name: product.name,
    brand: product.brand,
    summary: product.summary || "",
    cpu: product.cpu || "参数待确认",
    gpu: product.gpu || "参数待确认",
    memoryGb: product.memory_gb || 0,
    storageGb: product.storage_gb || 0,
    price: Number(product.price),
    label: product.recommendation_label || "推荐",
    screen: product.screen_description || "屏幕参数待确认",
    reason:
      product.recommendation_reason ||
      product.summary ||
      "当前商品暂未提供推荐说明。",
    image,
  };
}

function toUiOrder(order: ApiOrder, catalog: UiProduct[]): UiOrder {
  const item = order.items[0];
  const productIndex = item
    ? catalog.findIndex((product) => product.id === item.product_id)
    : -1;
  return {
    id: order.id,
    orderNo: order.order_no,
    item: Math.max(0, productIndex),
    status: order.status,
    totalAmount: Number(order.total_amount),
    createdAt: order.created_at,
  };
}

function storageLabel(product: UiProduct) {
  if (product.storageGb >= 1024 && product.storageGb % 1024 === 0) {
    return `${product.storageGb / 1024}TB`;
  }
  return `${product.storageGb}GB`;
}

function toolName(name: string) {
  return (
    {
      search_products: "商品目录检索",
      get_product_details: "读取商品详情",
      list_orders: "订单状态查询",
    }[name] || "业务工具"
  );
}

function orderStatusLabel(status: string) {
  return (
    {
      draft: "草稿",
      unpaid: "未付款",
      paid: "已付款",
      shipped: "已发货",
      completed: "已完成",
      cancelled: "已取消",
      refunded: "已退款",
    }[status] || status
  );
}

function newConversationId() {
  return (
    globalThis.crypto?.randomUUID?.() ||
    `conv-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  );
}
function Avatar() {
  return (
    <div className="bot">
      <Bot size={22} />
    </div>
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
type ListPage = "我的收藏" | "我的订单";

const blank: Chat = {
  name: "新会话",
  title: "新会话",
  ask: "",
  answer: "你好，我是智选助手。你想选购什么商品？可以告诉我用途和预算。",
  type: 3,
};
export default function App() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => setHash(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash.startsWith("#share=") ? <SharedView key={hash} /> : <Workspace />;
}
function Workspace() {
  const [sharing, shareMode] = useState(false);
  const [chats, setChats] = useState<Chat[]>(threads),
    [active, change] = useState(0),
    [messages, setMessages] = useState<Record<number, Turn[]>>({}),
    [conversationIds, setConversationIds] = useState<Record<number, string>>({});
  const [products, setProducts] = useState<UiProduct[]>(demoProducts);
  const [selected, select] = useState(0),
    [favorites, setFavorites] = useState<number[]>([]),
    [orders, setOrders] = useState<UiOrder[]>([]);
  const [dataNotice, setDataNotice] = useState("");
  const [comparison, compare] = useState(0);
  const [checkedIds, setCheckedIds] = useState<number[]>([]);
  const [removeId, setRemoveId] = useState<number | null>(null);
  const [fromSelection, setFromSelection] = useState(false);
  const [creatingOrder, setCreatingOrder] = useState(false);
  const [paying, setPaying] = useState(false);
  const checkedOrders = orders.filter((o) => checkedIds.includes(o.id));
  const checkedTotal = checkedOrders.reduce(
    (sum, o) => sum + (products[o.item]?.price || o.totalAmount),
    0,
  );
  const [modal, open] = useState(""),
    [draft, write] = useState(""),
    [tools, expand] = useState(false),
    [menu, toggle] = useState(false);
  const [mobile, setMobile] = useState(window.innerWidth <= 800);
  const [left, nav] = useState(window.innerWidth > 1080),
    [right, panel] = useState<ChatPage | ListPage | "商品详情" | "订单详情" | "收银台" | null>(
      window.innerWidth > 800 ? "商品详情" : null,
    ),
    [back, setBack] = useState<ListPage | null>(null);
  const currentList =
    right === "收银台" ? "我的订单" : right === "商品详情" || right === "订单详情" ? back : right;
  const feed = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null);
  const chat = chats[active],
    shopping = chat.type === 0,
    history: Turn[] = messages[active] || [],
    product = products[selected] || products[0],
    result = orders.find((o) => o.item === selected);
  const sending = history.some((turn) => turn.status === "loading");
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
          : "导购";
  const detailPage = right === "商品详情" || right === "订单详情" || right === "收银台";
  function switchTab(tab: string) {
    setBack(null);
    nav(tab === "会话");
    panel(tab === "收藏" ? "我的收藏" : tab === "订单" ? "我的订单" : null);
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
  useEffect(() => {
    const controller = new AbortController();
    async function loadBusinessData() {
      let catalog = demoProducts;
      const notices: string[] = [];
      try {
        const remoteProducts = await listProducts({}, controller.signal);
        if (remoteProducts.length) {
          catalog = remoteProducts.map(toUiProduct).sort((a, b) => a.id - b.id);
          setProducts(catalog);
        }
      } catch {
        if (!controller.signal.aborted) {
          notices.push("Mall Service 暂不可用，当前先显示内置演示商品。");
        }
      }
      if (controller.signal.aborted) return;

      const [favoriteResult, orderResult] = await Promise.allSettled([
        listFavorites(1, controller.signal),
        listOrders(1, controller.signal),
      ]);
      if (controller.signal.aborted) return;
      if (favoriteResult.status === "fulfilled") {
        setFavorites(
          favoriteResult.value
            .map((item) => catalog.findIndex((product) => product.id === item.id))
            .filter((index) => index >= 0),
        );
      } else {
        notices.push("收藏列表加载失败。");
      }
      if (orderResult.status === "fulfilled") {
        setOrders(orderResult.value.map((item) => toUiOrder(item, catalog)));
      } else {
        notices.push("订单列表加载失败。");
      }
      setDataNotice(notices.join(" "));
    }
    void loadBusinessData();
    return () => controller.abort();
  }, []);
  const checkoutOrders = fromSelection ? checkedOrders : result ? [result] : [];
  const returnLabel = fromSelection ? "返回我的订单" : "返回订单详情";
  function returnFromCheckout() {
    if (fromSelection) showList("我的订单");
    else inspect(selected, "我的订单");
  }
  useEffect(() => {
    if (feed.current) feed.current.scrollTop = history.length ? feed.current.scrollHeight : 0;
  }, [active, history.length]);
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
    change(i);
    write("");
    toggle(false);
    open("");
    if (innerWidth <= 1080) nav(false);
  }
  function newChat() {
    setChats([...chats, blank]);
    switchChat(chats.length);
    input.current?.focus();
  }
  function clearFollowups() {
    setMessages((current) => ({ ...current, [active]: [] }));
    setConversationIds((current) => {
      const next = { ...current };
      delete next[active];
      return next;
    });
    toggle(false);
  }
  function recommendations() {
    const i = chats.findIndex((c) => c.type === 0 && !c.archived && !c.removed);
    if (i >= 0) {
      switchChat(i);
      return;
    }
    setChats([...chats, threads[0]]);
    switchChat(chats.length);
    if (innerWidth > 800) panel("商品详情");
  }
  const sessions = useConversations({
    chats,
    active,
    page: right === "归档" || right === "文件夹" ? right : null,
    choose: switchChat,
    showPage: showList,
    share(i) {
      switchChat(i);
      panel(null);
      shareMode(true);
    },
    patch(ids, fields) {
      setChats(chats.map((c, i) => (ids.includes(i) ? { ...c, ...fields } : c)));
    },
    remove(ids) {
      // Keep stable indices for the remaining conversations and their message histories.
      const next = chats.map((c, i) => (ids.includes(i) ? { ...blank, removed: true } : c));
      const remaining = { ...messages };
      ids.forEach((i) => delete remaining[i]);
      setMessages(remaining);
      setConversationIds((current) => {
        const next = { ...current };
        ids.forEach((i) => delete next[i]);
        return next;
      });
      if (ids.includes(active)) {
        let replacement = next.findIndex((c) => !c.removed && !c.archived);
        if (replacement < 0) {
          replacement = next.length;
          next.push(blank);
        }
        switchChat(replacement, true);
      }
      setChats(next);
    },
  });
  function shareLines() {
    const lines: Line[] = [];
    if (chat.ask) lines.push(["我", chat.ask]);
    lines.push(["智选助手", chat.answer]);
    if (shopping) {
      lines.push([
        "智选助手",
        "为你筛选出 3 款符合需求的笔记本，推荐如下：\n" +
          products
            .map(
              (p, i) =>
                `${p.name} · ${p.cpu} · ${p.gpu} · ${p.memoryGb}GB · ${storageLabel(p)} SSD · ${money(i)}`,
            )
            .join("\n"),
      ]);
      lines.push([
        "智选助手",
        "以上为 Mall Service 当前返回的候选商品，可在会话中继续追问比较。",
      ]);
    }
    history
      .filter((turn) => turn.status === "done")
      .forEach((turn) => lines.push(["我", turn.question], ["智选助手", turn.answer]));
    return lines;
  }

  function historyForAgent(): AgentHistoryMessage[] {
    const items: AgentHistoryMessage[] = [];
    if (chat.ask && chat.answer) {
      items.push(
        { role: "user", content: chat.ask },
        { role: "assistant", content: chat.answer },
      );
    }
    history
      .filter((turn) => turn.status === "done")
      .forEach((turn) => {
        items.push(
          { role: "user", content: turn.question },
          { role: "assistant", content: turn.answer },
        );
      });
    return items;
  }

  async function send(value: string) {
    const question = value.trim();
    if (!question || sending) return;
    const chatIndex = active;
    const turnId = newConversationId();
    const requestHistory = historyForAgent().slice(-40);
    const conversationId = conversationIds[chatIndex] || newConversationId();
    write("");
    setMessages((current) => ({
      ...current,
      [chatIndex]: [
        ...(current[chatIndex] || []),
        {
          id: turnId,
          question,
          answer: "",
          products: [],
          tools: [],
          status: "loading",
        },
      ],
    }));

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 90_000);
    try {
      const response = await sendAgentMessage(
        {
          message: question,
          conversation_id: conversationId,
          customer_id: 1,
          history: requestHistory,
        },
        controller.signal,
      );
      const recommended = response.products
        .map(toUiProduct)
        .sort((a, b) => a.id - b.id);
      setConversationIds((current) => ({
        ...current,
        [chatIndex]: response.conversation_id,
      }));
      setMessages((current) => ({
        ...current,
        [chatIndex]: (current[chatIndex] || []).map((turn) =>
          turn.id === turnId
            ? {
                ...turn,
                answer: response.answer,
                products: recommended,
                tools: response.tool_calls,
                status: "done",
              }
            : turn,
        ),
      }));
      if (chat.type === 3 && !chat.renamed && !history.length) {
        setChats((current) =>
          current.map((item, index) =>
            index === chatIndex
              ? { ...item, title: question, name: question.slice(0, 14) }
              : item,
          ),
        );
      }
    } catch (error) {
      const message =
        error instanceof DOMException && error.name === "AbortError"
          ? "请求超过 90 秒，尚未收到模型回复。请稍后重试。"
          : error instanceof AgentRequestError
            ? error.message
            : "导购服务暂时不可用，请稍后重试。";
      setMessages((current) => ({
        ...current,
        [chatIndex]: (current[chatIndex] || []).map((turn) =>
          turn.id === turnId
            ? { ...turn, answer: message, status: "error" }
            : turn,
        ),
      }));
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function checkout(i: number) {
    setFromSelection(false);
    select(i);
    open("");
    panel("收银台");
  }
  async function placeOrder(openCheckout: boolean) {
    const productIndex = selected;
    setCreatingOrder(true);
    setDataNotice("");
    try {
      const apiOrder = await createOrder(products[productIndex].id, 1);
      const created = toUiOrder(apiOrder, products);
      setOrders((current) => [created, ...current.filter((item) => item.id !== created.id)]);
      open("");
      if (openCheckout) checkout(productIndex);
      else showList("我的订单");
    } catch (error) {
      setDataNotice(
        error instanceof Error ? error.message : "创建订单失败，请稍后重试。",
      );
    } finally {
      setCreatingOrder(false);
    }
  }
  async function payCurrentOrders() {
    const targets = (fromSelection ? checkedOrders : result ? [result] : []).filter(
      (item) => item.status === "unpaid",
    );
    if (!targets.length || paying) return;
    setPaying(true);
    setDataNotice("");
    try {
      const paid = await Promise.all(targets.map((item) => payOrder(item.id)));
      const paidById = new Map(
        paid.map((item) => [item.id, toUiOrder(item, products)]),
      );
      setOrders((current) =>
        current.map((item) => paidById.get(item.id) || item),
      );
    } catch (error) {
      setDataNotice(
        error instanceof Error ? error.message : "模拟付款失败，请稍后重试。",
      );
    } finally {
      setPaying(false);
    }
  }
  function showList(page: ListPage | ChatPage) {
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
      const results = await Promise.allSettled(
        targets.map((index) => removeFavorite(products[index].id)),
      );
      const removed = targets.filter((_, index) => results[index].status === "fulfilled");
      setFavorites((current) => current.filter((index) => !removed.includes(index)));
      if (removed.length !== targets.length) {
        setDataNotice("部分收藏未能从 Mall Service 移除，请稍后重试。");
      }
    } else if (right === "我的订单") {
      const targets = removeId === null ? orders : orders.filter((o) => o.id === removeId);
      const results = await Promise.allSettled(
        targets.map((item) => deleteOrder(item.id)),
      );
      const removed = targets.filter((_, index) => results[index].status === "fulfilled");
      const removedIds = new Set(removed.map((item) => item.id));
      setOrders((current) => current.filter((item) => !removedIds.has(item.id)));
      setCheckedIds((current) => current.filter((id) => !removedIds.has(id)));
      if (removed.length !== targets.length) {
        setDataNotice("部分订单未能从 Mall Service 删除，请稍后重试。");
      }
    }
    open("");
  }
  function deleteButton(id: number, name: string) {
    return (
      <button
        className="rounded-full p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"
        title={`删除${name}`}
        onClick={() => requestRemoval(id)}
      >
        <Trash2 size={16} />
      </button>
    );
  }
  function inspect(i: number, from: ListPage | null = null) {
    select(i);
    setBack(from);
    open("");
    panel(from === "我的订单" ? "订单详情" : "商品详情");
  }
  function productInfo(i: number) {
    return (
      <>
        <img className="w-16 rounded-xl" src={products[i].image} alt="" />
        <span className="grow font-medium">
          {products[i].name}
          <span className="block text-xs text-slate-500 my-1">
            {products[i].gpu} · {products[i].memoryGb}GB · {storageLabel(products[i])}
          </span>
          <b className="text-base">{money(i)}</b>
        </span>
      </>
    );
  }
  function listProduct(i: number, page: ListPage) {
    return (
      <div className="flex items-center gap-3">
        <button className="flex-1 text-left gap-3" onClick={() => inspect(i, page)}>
          {productInfo(i)}
          {page === "我的订单" && <ChevronRight size={15} />}
        </button>
        {page === "我的收藏" && deleteButton(i, products[i].name)}
      </div>
    );
  }
  async function toggleFavorite(i: number) {
    const wasFavorite = favorites.includes(i);
    setFavorites((current) =>
      wasFavorite ? current.filter((n) => n !== i) : [...current, i],
    );
    try {
      if (wasFavorite) await removeFavorite(products[i].id);
      else await addFavorite(products[i].id);
    } catch {
      setFavorites((current) =>
        wasFavorite
          ? current.includes(i)
            ? current
            : [...current, i]
          : current.filter((n) => n !== i),
      );
      setDataNotice(wasFavorite ? "取消收藏失败，请稍后重试。" : "收藏失败，请稍后重试。");
    }
  }
  function heart(i: number) {
    return (
      <button
        aria-label="收藏商品"
        aria-pressed={favorites.includes(i)}
        onClick={() => void toggleFavorite(i)}
      >
        <Heart size={17} fill={favorites.includes(i) ? "#fa6578" : "none"} />
      </button>
    );
  }
  function row(i: number) {
    const chosen = modal === "商品对比" ? comparison : selected;
    return (
      <button
        key={i}
        className={"item " + (i === chosen ? "chosen" : "")}
        onClick={() => compare(i)}
      >
        <img src={products[i].image} alt="" />
        <span className="grow text-left">
          {products[i].name}
          <b>{money(i)}</b>
        </span>
        <i>{chosen === i && <Check size={12} strokeWidth={3} />}</i>
      </button>
    );
  }
  return (
    <div className="workspace flex h-dvh" onClick={() => menu && toggle(false)}>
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
      <main inert={mobile && (left || !!right)} className="flex min-w-0 flex-1 flex-col">
        <header>
          {mobile ? (
            sharing ? (
              <button aria-label="退出分享" onClick={() => shareMode(false)}>
                <ArrowLeft />
              </button>
            ) : (
              <span className="mobile-logo">
                <ShoppingBag />
              </span>
            )
          ) : (
            <button title="切换导航" onClick={() => nav(!left)}>
              <PanelLeft />
            </button>
          )}
          <h1 className="truncate grow">{mobile && sharing ? "选择分享内容" : chat.title}</h1>
          {mobile && !sharing && (
            <button title="新建会话" onClick={newChat}>
              <SquarePen />
            </button>
          )}
          {!sharing && (
            <button title="更多" onClick={() => toggle(!menu)}>
              <Ellipsis />
            </button>
          )}
          {!mobile && !right && !sharing && (
            <button
              title={shopping ? "商品详情" : "我的订单"}
              onClick={() => (shopping ? inspect(selected) : showList("我的订单"))}
            >
              <PanelRight />
            </button>
          )}
          {menu && (
            <div className="menu">
              {mobile ? (
                <button onClick={() => shareMode(true)}>
                  <Share2 />
                  分享会话
                </button>
              ) : (
                <button onClick={newChat}>
                  <Plus />
                  新建会话
                </button>
              )}
              <button onClick={clearFollowups}>
                <Trash2 />
                清除追问记录
              </button>
            </div>
          )}
        </header>
        {sharing ? (
          <Share key={active} lines={shareLines()} close={() => shareMode(false)} />
        ) : (
          <>
            <div ref={feed} className="overflow-y-auto flex-1">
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
                      智选助手 <span>AI</span>
                    </div>
                    <p>{chat.answer}</p>
                    {shopping && (
                      <>
                        <button className="tools" onClick={() => expand(!tools)}>
                          <Search size={16} />
                          商品检索 <ChevronRight size={13} />
                          <SlidersHorizontal size={15} />
                          参数筛选 <span className="grow" />
                          <Check size={14} />
                          已完成 {tools ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                        </button>
                        {tools && (
                          <div className="extra">
                            商品目录：Mall Service 当前返回 {products.length} 款在售商品
                            <br />
                            参数筛选：来自 MySQL mock 商品库，价格与规格随服务实时更新
                          </div>
                        )}
                        <p>
                          当前目录有 <strong>{products.length} 款</strong>笔记本，可以先从这些候选开始：
                        </p>
                        <div className="cards">
                          {products.map((p, i) => (
                            <article
                              key={p.id}
                              className={
                                right === "商品详情" && !back && selected === i ? "viewing" : ""
                              }
                            >
                              <div className="flex items-center justify-between">
                                <small>{p.label}</small>
                                {heart(i)}
                              </div>
                              <button
                                onClick={() => inspect(i)}
                                className="product-link block w-full text-left"
                              >
                                <img src={p.image} alt={p.name} />
                                <h3>{p.name}</h3>
                                <div className="spec">
                                  {p.cpu} · {p.gpu}
                                  <br />
                                  {p.memoryGb}GB · {storageLabel(p)} SSD
                                </div>
                                <div className="flex justify-between items-center">
                                  <b>{money(i)}</b>
                                  <ChevronRight size={16} />
                                </div>
                              </button>
                            </article>
                          ))}
                        </div>
                        <p className="tip">
                          <Sparkles size={17} />
                          <span>
                            告诉我预算、用途和偏好，智选 Agent 会查询同一份商品目录并继续追问筛选。
                          </span>
                        </p>
                      </>
                    )}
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
                          智选助手 <span>AI</span>
                        </div>
                        {turn.status === "loading" ? (
                          <div className="agent-thinking" role="status">
                            <span />
                            <span />
                            <span />
                            正在查询商品与订单服务
                          </div>
                        ) : (
                          <p className={turn.status === "error" ? "agent-error" : ""}>
                            {turn.answer}
                          </p>
                        )}
                        {turn.status === "done" && turn.tools.length > 0 && (
                          <div className="tool-trace">
                            <Check size={13} />
                            已通过 {turn.tools.map(toolName).join("、")} 获取业务数据
                          </div>
                        )}
                        {turn.status === "done" && turn.products.length > 0 && (
                          <div className="reply-picks" aria-label="本轮推荐商品">
                            {turn.products.map((item) => {
                              const productIndex = products.findIndex(
                                (product) => product.id === item.id,
                              );
                              return (
                                <button
                                  type="button"
                                  key={item.id}
                                  className="reply-pick"
                                  onClick={() => {
                                    if (productIndex >= 0) inspect(productIndex);
                                  }}
                                >
                                  <img src={item.image} alt="" />
                                  <span>
                                    <strong>{item.name}</strong>
                                    <small>
                                      {item.gpu} · {item.memoryGb}GB
                                    </small>
                                    <b>{currency(item.price)}</b>
                                  </span>
                                  <ChevronRight size={15} />
                                </button>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div className="wrap bottom">
              {shopping && (
                <div className="chips">
                  {questions.map((q, i) => (
                    <button
                      key={q}
                      onClick={() => {
                        if (i) send(q);
                        else {
                          compare(selected);
                          open("商品对比");
                        }
                      }}
                    >
                      {i === 0 && <Scale size={15} />}
                      {q}
                    </button>
                  ))}
                </div>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                    void send(draft);
                }}
                  aria-busy={sending}
              >
                <textarea
                  rows={1}
                  ref={input}
                  value={draft}
                  disabled={sending}
                  placeholder="继续提问，或告诉我更多需求..."
                  onChange={(e) => write(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      void send(draft);
                    }
                  }}
                />
                <div className="flex items-center justify-between">
                  <button type="button" onClick={() => showList("我的收藏")}>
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
      {right && (
        <>
          <aside>
            <header>
              {mobile &&
                (right === "归档" || right === "文件夹" || (right === "商品详情" && !back)) && (
                  <button
                    aria-label="返回"
                    onClick={() => switchTab(right === "商品详情" ? "导购" : "会话")}
                  >
                    <ArrowLeft />
                  </button>
                )}
              {right === "收银台" && (
                <button title={returnLabel} onClick={returnFromCheckout}>
                  <ArrowLeft />
                </button>
              )}
              {(right === "商品详情" || right === "订单详情") && back && (
                <button title={`返回${back}`} onClick={() => showList(back)}>
                  <ArrowLeft />
                </button>
              )}
              <h1 className="grow">{right}</h1>
              {((right === "我的收藏" && favorites.length > 0) ||
                (right === "我的订单" && orders.length > 0)) && (
                <button className="text-sm hover:text-red-600" onClick={() => requestRemoval(null)}>
                  清空
                </button>
              )}
              {!mobile && (
                <button title="收起面板" onClick={() => panel(null)}>
                  <PanelRight />
                </button>
              )}
            </header>
            <div
              className="panels grow"
              key={right === "商品详情" ? selected : right}
              aria-live="polite"
            >
              {sessions.content}
              {right === "我的收藏" &&
                favorites.map((i) => <section key={i}>{listProduct(i, "我的收藏")}</section>)}
              {right === "我的订单" &&
                orders.map((o) => (
                  <section key={o.id} className={checkedIds.includes(o.id) ? "order-checked" : ""}>
                    <div className="flex items-center justify-between text-slate-500 mb-4 border-b border-slate-100 pb-3">
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checkedIds.includes(o.id)}
                          onChange={() =>
                            setCheckedIds((ids) =>
                              ids.includes(o.id) ? ids.filter((id) => id !== o.id) : [...ids, o.id],
                            )
                          }
                        />
                        订单 #{o.id}
                      </label>
                      <span className="tag ml-auto">{orderStatusLabel(o.status)}</span>
                      {deleteButton(o.id, `${products[o.item].name}的订单`)}
                    </div>
                    {listProduct(o.item, "我的订单")}
                    <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-3">
                      <span className="text-slate-500 mr-auto">未发货</span>
                      <button
                        className="outline-action"
                        onClick={() => inspect(o.item, "我的订单")}
                      >
                        订单详情
                      </button>
                      <button
                        className="rounded-full bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 hover:text-white"
                        onClick={() =>
                          o.status === "unpaid"
                            ? checkout(o.item)
                            : inspect(o.item, "我的订单")
                        }
                      >
                        {o.status === "unpaid" ? "去付款" : "查看"}
                      </button>
                    </div>
                  </section>
                ))}
              {right === "收银台" && checkoutOrders.length > 0 && (
                <section>
                  <div className="text-center py-5">
                    <div className="text-slate-500 mb-2">
                      {checkoutOrders.length > 1
                        ? `合并付款 · 共 ${checkoutOrders.length} 笔订单`
                        : "应付金额"}
                    </div>
                    <b className="text-3xl">
                      {fromSelection ? currency(checkedTotal) : money(selected)}
                    </b>
                  </div>
                  {checkoutOrders.map((o) => (
                    <div key={o.id} className="border-t border-slate-100 py-4">
                      <div className="mb-3 text-slate-500">订单 #{o.id}</div>
                      <div className="flex items-center gap-3">{productInfo(o.item)} × 1</div>
                    </div>
                  ))}
                  <div className="field">
                    <span>支付状态</span>
                    {checkoutOrders.every((item) => item.status !== "unpaid")
                      ? "已付款"
                      : "未付款"}
                  </div>
                  <div role="status" className="my-5 rounded-xl bg-blue-50 p-3 text-blue-800">
                    这是 mock 收银台。点击「模拟付款」会把订单状态写入 MySQL，不会发生真实扣款。
                  </div>
                  <button
                    className="primary"
                    disabled={paying || checkoutOrders.every((item) => item.status !== "unpaid")}
                    onClick={() => void payCurrentOrders()}
                  >
                    {paying ? "正在处理模拟付款..." : "模拟付款"}
                  </button>
                  <button className="outline-action mx-auto mt-3" onClick={returnFromCheckout}>
                    {returnLabel}
                  </button>
                </section>
              )}
              {right === "订单详情" && result && (
                <>
                  <section>
                    <h2>
                      <CreditCard />
                      付款信息
                      <span className="ml-auto rounded-full bg-orange-50 px-3 py-1 text-xs text-orange-600">
                        {orderStatusLabel(result.status)}
                      </span>
                    </h2>
                    <div className="flex items-center gap-3">{productInfo(result.item)}</div>
                    <div className="mt-4 border-t border-slate-100 pt-3 flex justify-between">
                      <span className="text-slate-500">共 1 件商品</span>
                      <span>
                        合计 <b>{money(result.item)}</b>
                      </span>
                    </div>
                    <div className="flex justify-between mt-2">
                      <span className="text-slate-500">实付金额</span>¥0.00
                    </div>
                    <button
                      className="primary mt-4"
                      onClick={() =>
                        result.status === "unpaid"
                          ? checkout(selected)
                          : panel("我的订单")
                      }
                    >
                      {result.status === "unpaid" ? `去付款 ${money(selected)}` : "返回订单列表"}
                    </button>
                  </section>
                  <section>
                    <h2>
                      <Truck />
                      物流信息<span className="tag ml-auto">未发货</span>
                    </h2>
                    <div className="rounded-xl bg-slate-50 p-3 text-slate-500">
                      订单尚未提交，暂无物流单号。
                    </div>
                  </section>
                  <section>
                    <h2>
                      <ReceiptText />
                      订单信息
                    </h2>
                    <div className="field">
                      <span>订单状态</span>
                      {orderStatusLabel(result.status)}
                    </div>
                    <div className="field">
                      <span>订单编号</span>
                      {result.orderNo}
                    </div>
                    <div className="field">
                      <span>创建时间</span>
                      {new Date(result.createdAt).toLocaleString("zh-CN", { hour12: false })}
                    </div>
                  </section>
                </>
              )}
              {((right === "我的收藏" && !favorites.length) ||
                (right === "我的订单" && !orders.length)) && (
                <div className="flex h-2/3 flex-col items-center justify-center text-center">
                  <div className="grid place-items-center bg-blue-100/70 text-blue-600 rounded-full size-16 mb-4">
                    {right === "我的收藏" ? <Heart size={28} /> : <Package size={28} />}
                  </div>
                  <h3 className="text-base">
                    {right === "我的收藏" ? "还没有收藏商品" : "暂无订单"}
                  </h3>
                  <p className="mt-2 text-sm text-slate-500">
                    {right === "我的收藏"
                      ? "点击商品上的爱心，就能在这里找到它。"
                      : "创建订单后，你可以在这里查看订单详情。"}
                  </p>
                  <button
                    className="mt-5 text-blue-600"
                    onClick={() => {
                      if (!shopping) recommendations();
                      else panel(null);
                    }}
                  >
                    浏览推荐商品
                    <ChevronRight size={15} />
                  </button>
                </div>
              )}
              {right === "商品详情" && (
                <>
                  <section>
                    <div className="flex items-center justify-between">
                      <span className="tag">{product.label}</span>
                      {heart(selected)}
                    </div>
                    <img
                      className="mx-auto my-4 h-[clamp(145px,21vh,210px)] w-full object-contain"
                      src={product.image}
                      alt={product.name}
                    />
                    <h2 className="mb-1 text-lg">{product.name}</h2>
                    <b className="text-2xl">{money(selected)}</b>
                  </section>
                  <section>
                    <h2>
                      <Cpu />
                      规格参数
                    </h2>
                    {[
                      ["处理器", product.cpu],
                      ["显卡", product.gpu],
                      ["内存", `${product.memoryGb}GB`],
                      ["硬盘", `${storageLabel(product)} SSD`],
                      ["屏幕", product.screen],
                    ].map(([label, value]) => (
                      <div className="field" key={label}>
                        <span>{label}</span>
                        {value}
                      </div>
                    ))}
                  </section>
                  <section>
                    <h2>
                      <Sparkles />
                      推荐理由
                    </h2>
                    <p className="text-sm text-slate-600">{product.reason}</p>
                  </section>
                  <button
                    className="primary"
                    onClick={() => (result ? inspect(selected, "我的订单") : open("确认订单"))}
                  >
                    {result ? <Package /> : <ShoppingCart />}
                    {result ? "查看订单" : "立即购买"}
                  </button>
                </>
              )}
            </div>
            {sessions.actions}
            {right === "我的订单" && orders.length > 0 && (
              <div className="shrink-0 border-t border-slate-200 bg-white p-4">
                <div className="mb-3 flex items-center justify-between">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={checkedOrders.length === orders.length}
                      ref={(node) => {
                        if (node)
                          node.indeterminate =
                            checkedOrders.length > 0 && checkedOrders.length < orders.length;
                      }}
                      onChange={(e) =>
                        setCheckedIds(e.target.checked ? orders.map((o) => o.id) : [])
                      }
                    />
                    全选
                  </label>
                  <span aria-live="polite">
                    合计 <b>{currency(checkedTotal)}</b>
                  </span>
                </div>
                <button
                  className="primary"
                  disabled={!checkedOrders.length}
                  onClick={() => {
                    setFromSelection(true);
                    panel("收银台");
                  }}
                >
                  {checkedOrders.length === 1 ? "去付款" : "合并付款"}（{checkedOrders.length}）
                </button>
              </div>
            )}
          </aside>
        </>
      )}
      {mobile && !detailPage && !sharing && !(left && sessions.batch) && (
        <div role="navigation" aria-label="主导航" className="mobile-tabs">
          {["导购", "会话", "收藏", "订单"].map((tab, i) => {
            const Icon = [MessagesSquare, History, Heart, Package][i];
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
      {modal && (
        <div className="overlay" onClick={() => open("")}>
          <div
            role="dialog"
            aria-modal="true"
            className="dialog"
            onClick={(e) => e.stopPropagation()}
          >
            <h2>
              {modal}
              <button aria-label="关闭" onClick={() => open("")}>
                <X />
              </button>
            </h2>
            {(modal.startsWith("清空") || modal.startsWith("删除")) && (
              <>
                <p>
                  {removeId === null
                    ? right === "我的收藏"
                      ? `确定清空全部 ${favorites.length} 件收藏商品吗？`
                      : `确定清空全部 ${orders.length} 笔订单吗？未勾选的订单也会被删除。`
                    : right === "我的收藏"
                      ? `确定将「${products[removeId].name}」移出收藏吗？`
                      : `确定删除订单 #${removeId} 吗？`}
                  {right === "我的订单" && "删除后无法恢复。"}
                </p>
                <div className="mt-5 flex justify-end gap-3">
                  <button autoFocus className="outline-action" onClick={() => open("")}>
                    取消
                  </button>
                  <button
                    className="rounded-full bg-red-600 px-5 py-2 text-white hover:bg-red-700 hover:text-white"
                    onClick={confirmRemoval}
                  >
                    {removeId === null ? "确认清空" : "确认删除"}
                  </button>
                </div>
              </>
            )}
            {modal === "商品对比" &&
              products.map((p, i) => (
                <div key={i} className="mb-4">
                  {row(i)}
                  <p>
                    {p.cpu} · {p.gpu} · {p.screen}
                    <br />
                    {p.reason}
                  </p>
                </div>
              ))}
            {modal === "商品对比" && (
              <button className="primary" onClick={() => inspect(comparison)}>
                查看所选商品详情
              </button>
            )}
            {modal === "确认订单" && (
              <>
                {row(selected)}
                <p>数量：1 件　商品合计：{money(selected)}</p>
                {dataNotice && (
                  <div role="alert" className="service-notice">
                    {dataNotice}
                  </div>
                )}
                <button
                  className="primary"
                  disabled={creatingOrder}
                  onClick={() => void placeOrder(true)}
                >
                  {creatingOrder ? "正在创建订单..." : `创建订单并去付款 ${money(selected)}`}
                </button>
                <button
                  className="mx-auto mt-4 text-slate-500"
                  disabled={creatingOrder}
                  onClick={() => void placeOrder(false)}
                >
                  仅创建 mock 订单
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
