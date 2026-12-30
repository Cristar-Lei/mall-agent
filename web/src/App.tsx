import Share, { SharedView, type Line } from "./Share";
import useConversations, { type Chat, type ChatPage } from "./Conversations";
import { useState, useRef, useEffect } from "react";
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

const products = [
  {
    name: "联想 拯救者 Y7000P",
    cpu: "i7-14650HX",
    gpu: "RTX 4060",
    price: 7999,
    label: "综合首选",
    screen: "16 英寸 2.5K 165Hz",
    reason: "多核性能强，编译和多任务处理更快，兼顾大型游戏。",
  },
  {
    name: "华硕 天选 5 Pro",
    cpu: "R9-7940HX",
    gpu: "RTX 4060",
    price: 7499,
    label: "高性价比",
    screen: "16 英寸 2.5K 165Hz",
    reason: "同样配备 32GB 内存和 RTX 4060，比首选省 500 元。",
  },
  {
    name: "惠普 暗影精灵 10",
    cpu: "i7-14650HX",
    gpu: "RTX 4070",
    price: 8499,
    label: "游戏优选",
    screen: "16.1 英寸 2.5K 240Hz",
    reason: "显卡性能更强，适合高画质 3A 游戏和高刷新率竞技游戏。",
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
    name: "给父母买空调",
    title: "给父母买空调",
    ask: "给父母的卧室买空调，15 平米左右，想要安静省电。",
    answer: "建议选 1.5 匹新一级能效变频挂机，优先考虑有防直吹模式、低噪音和大字遥控器的机型。",
    type: 1,
  },
  {
    name: "订单物流咨询",
    title: "订单物流咨询",
    ask: "如何查看订单物流？",
    answer: "请先打开「我的订单」查看订单状态。草稿还未提交，商品发货后才会有物流单号。",
    type: 2,
  },
];
const currency = (amount: number) => "¥" + amount.toLocaleString("en-US");
const money = (i: number) => currency(products[i].price);
const questions = ["对比这三款", "哪款更适合开发？", "有更便宜的吗？"];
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
    [messages, setMessages] = useState<Record<number, string[][]>>({});
  const [selected, select] = useState(0),
    [favorites, fav] = useState<number[]>([]),
    [orders, order] = useState<{ id: number; item: number }[]>([]);
  const [comparison, compare] = useState(0);
  const [checkedIds, setCheckedIds] = useState<number[]>([]);
  const [removeId, setRemoveId] = useState<number | null>(null);
  const [fromSelection, setFromSelection] = useState(false);
  const checkedOrders = orders.filter((o) => checkedIds.includes(o.id));
  const checkedTotal = checkedOrders.reduce((sum, o) => sum + products[o.item].price, 0);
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
    history = messages[active] || [],
    product = products[selected],
    result = orders.find((o) => o.item === selected);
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
            .map((p, i) => `${p.name} · ${p.cpu} · ${p.gpu} · 32GB · 1TB SSD · ${money(i)}`)
            .join("\n"),
      ]);
      lines.push([
        "智选助手",
        "更推荐联想拯救者 Y7000P，多核性能强、散热稳定，开发和游戏体验更均衡。",
      ]);
    }
    history.forEach(([q, a]) => lines.push(["我", q], ["智选助手", a]));
    return lines;
  }
  function send(q: string) {
    q = q.trim();
    if (!q) return;
    write("");
    let reply = "你想买什么商品？告诉我预算和使用场景，我可以帮你挑选合适的型号。";
    if (/订单|物流/.test(q))
      reply = orders.length
        ? `最近一笔订单是${products[orders[0].item].name}，金额为 ${money(orders[0].item)}。这笔订单仍是草稿，暂无物流信息。`
        : "你还没有订单。可以先在商品详情页选择心仪的商品。";
    else if (/空调/.test(q) || chat.type === 1) reply = threads[1].answer;
    else if (shopping || /笔记本|电脑/.test(q)) {
      if (!shopping) {
        recommendations();
        return;
      }
      reply = /便宜|预算|省钱/.test(q)
        ? "推荐华硕天选 5 Pro，¥7,499 是三款中最低价。" + products[1].reason
        : /游戏|显卡/.test(q)
          ? "游戏优先选惠普暗影精灵 10。" + products[2].reason
          : /对比|区别/.test(q)
            ? "三款都配备 32GB 内存和 1TB 固态。联想适合开发与游戏兼顾；华硕便宜 500 元；惠普贵 500 元，升级到 RTX 4070 和 240Hz 屏幕。"
            : "开发首选联想拯救者 Y7000P，i7-14650HX 配合 32GB 内存，适合同时运行 IDE、Docker 和多个浏览器窗口。";
    }
    setMessages({ ...messages, [active]: [...history, [q, reply]] });
    if (chat.type === 3 && !chat.renamed && !history.length)
      setChats(chats.map((c, i) => (i === active ? { ...c, title: q, name: q.slice(0, 14) } : c)));
  }
  function checkout(i: number) {
    setFromSelection(false);
    select(i);
    open("");
    panel("收银台");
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
  function confirmRemoval() {
    if (right === "我的收藏") {
      fav(removeId === null ? [] : favorites.filter((i) => i !== removeId));
    } else if (right === "我的订单") {
      order(removeId === null ? [] : orders.filter((o) => o.id !== removeId));
      setCheckedIds(removeId === null ? [] : checkedIds.filter((id) => id !== removeId));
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
        <img className="w-16 rounded-xl" src={`/${i}.webp`} alt="" />
        <span className="grow font-medium">
          {products[i].name}
          <span className="block text-xs text-slate-500 my-1">{products[i].gpu} · 32GB · 1TB</span>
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
  function heart(i: number) {
    return (
      <button
        aria-label="收藏商品"
        aria-pressed={favorites.includes(i)}
        onClick={() =>
          fav(favorites.includes(i) ? favorites.filter((n) => n !== i) : [...favorites, i])
        }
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
        <img src={`/${i}.webp`} alt="" />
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
              <button onClick={() => setMessages({ ...messages, [active]: [] })}>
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
                            商品检索：找到 26 款预算范围内的游戏本
                            <br />
                            参数筛选：按 32GB 内存、独显和性能筛选，保留 3 款
                          </div>
                        )}
                        <p>
                          为你筛选出 <strong>3 款</strong>符合需求的笔记本，推荐如下：
                        </p>
                        <div className="cards">
                          {products.map((p, i) => (
                            <article
                              key={i}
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
                                <img src={`/${i}.webp`} alt={p.name} />
                                <h3>{p.name}</h3>
                                <div className="spec">
                                  {p.cpu} · {p.gpu}
                                  <br />
                                  32GB · 1TB SSD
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
                            更推荐{" "}
                            <button
                              className="inline font-semibold text-blue-600"
                              onClick={() => inspect(0)}
                            >
                              联想拯救者 Y7000P
                            </button>
                            ，多核性能强、散热稳定，开发和游戏体验更均衡。
                          </span>
                        </p>
                      </>
                    )}
                  </div>
                </div>
                {history.map(([q, a], i) => (
                  <div key={i} className="mt-6">
                    <div className="me">
                      <p>{q}</p>
                      <User />
                    </div>
                    <div className="flex gap-3">
                      <Avatar />
                      <p>{a}</p>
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
                  send(draft);
                }}
              >
                <textarea
                  rows={1}
                  ref={input}
                  value={draft}
                  placeholder="继续提问，或告诉我更多需求..."
                  onChange={(e) => write(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      send(draft);
                    }
                  }}
                />
                <div className="flex items-center justify-between">
                  <button type="button" onClick={() => showList("我的收藏")}>
                    <Heart size={17} />
                    我的收藏
                  </button>
                  <button aria-label="发送" className="primary">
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
                      <span className="tag ml-auto">未付款</span>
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
                        onClick={() => checkout(o.item)}
                      >
                        去付款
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
                    <span>支付状态</span>未付款
                  </div>
                  <div role="status" className="my-5 rounded-xl bg-orange-50 p-3 text-orange-800">
                    暂无可用的支付方式，订单仍为草稿。
                  </div>
                  <button className="primary" onClick={returnFromCheckout}>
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
                        未付款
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
                    <button className="primary mt-4" onClick={() => checkout(selected)}>
                      去付款 {money(selected)}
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
                      <span>订单状态</span>草稿
                    </div>
                    <div className="field">
                      <span>订单编号</span>
                      {result.id}
                    </div>
                    <div className="field">
                      <span>创建时间</span>
                      {new Date(result.id).toLocaleString("zh-CN", { hour12: false })}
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
                      src={`/${selected}.webp`}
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
                      ["内存", "32GB"],
                      ["硬盘", "1TB SSD"],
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
                <button
                  className="primary"
                  onClick={() => {
                    order([{ id: Date.now(), item: selected }, ...orders]);
                    checkout(selected);
                  }}
                >
                  去付款 {money(selected)}
                </button>
                <button
                  className="mx-auto mt-4 text-slate-500"
                  onClick={() => {
                    order([{ id: Date.now(), item: selected }, ...orders]);
                    showList("我的订单");
                  }}
                >
                  加入购物车
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
