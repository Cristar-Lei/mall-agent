import type { Dispatch, ReactNode, SetStateAction } from "react";
import {
  ArrowLeft,
  ChevronRight,
  Cpu,
  CreditCard,
  Heart,
  Package,
  PanelRight,
  ReceiptText,
  ShoppingCart,
  Sparkles,
  Trash2,
  Truck,
} from "lucide-react";

import {
  currency,
  storageLabel,
  type UiProduct,
} from "../catalog/model";
import type { UiCart } from "../cart/model";
import type { ChatPage } from "../conversations/types";
import { orderStatusLabel, type UiOrder } from "../orders/model";
import type { ListPage, SidePanelPage } from "./types";

type StorefrontSidePanelProps = {
  mobile: boolean;
  right: SidePanelPage;
  back: ListPage | null;
  selected: number;
  products: UiProduct[];
  favorites: number[];
  orders: UiOrder[];
  cart: UiCart;
  checkedIds: number[];
  checkedOrders: UiOrder[];
  checkedTotal: number;
  fromSelection: boolean;
  paying: boolean;
  cartUpdating: boolean;
  conversationsContent: ReactNode;
  conversationsActions: ReactNode;
  onClose: () => void;
  onShowList: (page: ListPage | ChatPage) => void;
  onSwitchTab: (tab: string) => void;
  onInspect: (productIndex: number, from?: ListPage | null) => void;
  onRequestRemoval: (id: number | null) => void;
  onChangeCheckedIds: Dispatch<SetStateAction<number[]>>;
  onCheckout: (productIndex: number) => void;
  onReturnFromCheckout: () => void;
  onPayOrders: () => void;
  onToggleFavorite: (productIndex: number) => void;
  onAddToCart: (productIndex: number) => void;
  onSetCartQuantity: (
    productId: number,
    quantity: number,
    selected: boolean,
  ) => void;
  onToggleCartSelection: (
    productId: number,
    quantity: number,
    selected: boolean,
  ) => void;
  onRemoveCartItem: (productId: number) => void;
  onClearCart: () => void;
  onCheckoutCart: () => void;
  onOpenOrderConfirmation: () => void;
  onBrowseRecommendations: () => void;
  onShowOrders: () => void;
  onStartCheckedCheckout: () => void;
};

export default function StorefrontSidePanel({
  mobile,
  right,
  back,
  selected,
  products,
  favorites,
  orders,
  cart,
  checkedIds,
  checkedOrders,
  checkedTotal,
  fromSelection,
  paying,
  cartUpdating,
  conversationsContent,
  conversationsActions,
  onClose,
  onShowList,
  onSwitchTab,
  onInspect,
  onRequestRemoval,
  onChangeCheckedIds,
  onCheckout,
  onReturnFromCheckout,
  onPayOrders,
  onToggleFavorite,
  onAddToCart,
  onSetCartQuantity,
  onToggleCartSelection,
  onRemoveCartItem,
  onClearCart,
  onCheckoutCart,
  onOpenOrderConfirmation,
  onBrowseRecommendations,
  onShowOrders,
  onStartCheckedCheckout,
}: StorefrontSidePanelProps) {
  const product = products[selected] || products[0];
  const selectedProductId = products[selected]?.id;
  const result = orders.find((order) =>
    order.items.some((item) => item.productId === selectedProductId),
  );
  const checkoutOrders = fromSelection
    ? checkedOrders
    : result
      ? [result]
      : [];
  const returnLabel = fromSelection ? "返回我的订单" : "返回订单详情";

  function money(productIndex: number) {
    return currency(products[productIndex]?.price || 0);
  }

  function deleteButton(id: number, name: string) {
    return (
      <button
        className="rounded-full p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"
        title={`删除${name}`}
        onClick={() => onRequestRemoval(id)}
      >
        <Trash2 size={16} />
      </button>
    );
  }

  function productInfo(productIndex: number) {
    const item = products[productIndex];
    return (
      <>
        <img className="w-16 rounded-xl" src={item.image} alt="" />
        <span className="grow font-medium">
          {item.name}
          <span className="block text-xs text-slate-500 my-1">
            {item.gpu} · {item.memoryGb}GB · {storageLabel(item)}
          </span>
          <b className="text-base">{money(productIndex)}</b>
        </span>
      </>
    );
  }

  function orderItemInfo(item: UiOrder["items"][number]) {
    const product = products[item.productIndex];
    return (
      <>
        <img
          className="w-16 rounded-xl"
          src={product?.image || "/0.webp"}
          alt=""
        />
        <span className="grow font-medium">
          {item.productName}
          <span className="block text-xs text-slate-500 my-1">
            {item.sku} · {item.currency} {item.unitPrice.toFixed(2)}
          </span>
          <b className="text-base">
            {currency(item.unitPrice * item.quantity)} × {item.quantity}
          </b>
        </span>
      </>
    );
  }

  function listProduct(productIndex: number, page: ListPage) {
    return (
      <div className="flex items-center gap-3">
        <button
          className="flex-1 text-left gap-3"
          onClick={() => onInspect(productIndex, page)}
        >
          {productInfo(productIndex)}
          {page === "我的订单" && <ChevronRight size={15} />}
        </button>
        {page === "我的收藏" &&
          deleteButton(productIndex, products[productIndex].name)}
      </div>
    );
  }

  function listOrder(order: UiOrder) {
    const first = order.items[0];
    if (!first) return null;
    return (
      <div className="flex items-center gap-3">
        <button
          className="flex-1 text-left gap-3"
          onClick={() => onInspect(first.productIndex, "我的订单")}
        >
          {orderItemInfo(first)}
          {order.items.length > 1 && (
            <small>另有 {order.items.length - 1} 件</small>
          )}
          <ChevronRight size={15} />
        </button>
      </div>
    );
  }

  function favoriteButton() {
    const isFavorite = favorites.includes(selected);
    return (
      <button
        aria-label="收藏商品"
        aria-pressed={isFavorite}
        onClick={() => onToggleFavorite(selected)}
      >
        <Heart size={17} fill={isFavorite ? "#fa6578" : "none"} />
      </button>
    );
  }

  return (
    <aside>
      <header>
        {mobile &&
          (right === "归档" ||
            right === "文件夹" ||
            (right === "商品详情" && !back)) && (
            <button
              aria-label="返回"
              onClick={() =>
                onSwitchTab(right === "商品详情" ? "导购" : "会话")
              }
            >
              <ArrowLeft />
            </button>
          )}
        {right === "收银台" && (
          <button title={returnLabel} onClick={onReturnFromCheckout}>
            <ArrowLeft />
          </button>
        )}
        {(right === "商品详情" || right === "订单详情") && back && (
          <button title={`返回${back}`} onClick={() => onShowList(back)}>
            <ArrowLeft />
          </button>
        )}
        <h1 className="grow">{right}</h1>
        {((right === "我的收藏" && favorites.length > 0) ||
          (right === "我的订单" && orders.length > 0)) && (
          <button
            className="text-sm hover:text-red-600"
            onClick={() => onRequestRemoval(null)}
          >
            清空
          </button>
        )}
        {right === "购物车" && cart.items.length > 0 && (
          <button
            className="text-sm hover:text-red-600"
            disabled={cartUpdating}
            onClick={onClearCart}
          >
            清空
          </button>
        )}
        {!mobile && (
          <button title="收起面板" onClick={onClose}>
            <PanelRight />
          </button>
        )}
      </header>
      <div
        className="panels grow"
        key={right === "商品详情" ? selected : right}
        aria-live="polite"
      >
        {conversationsContent}
        {right === "购物车" &&
          cart.items.map((item) => (
            <section key={item.product.id} className="cart-item">
              <div className="flex items-center gap-3">
                <input
                  type="checkbox"
                  aria-label={`选择 ${item.product.name}`}
                  checked={item.selected}
                  disabled={cartUpdating}
                  onChange={(event) =>
                    onToggleCartSelection(
                      item.product.id,
                      item.quantity,
                      event.target.checked,
                    )
                  }
                />
                <button
                  className="flex flex-1 items-center gap-3 text-left"
                  onClick={() => {
                    const productIndex = products.findIndex(
                      (product) => product.id === item.product.id,
                    );
                    if (productIndex >= 0) onInspect(productIndex);
                  }}
                >
                  <img
                    className="w-16 rounded-xl"
                    src={item.product.image}
                    alt=""
                  />
                  <span className="grow font-medium">
                    {item.product.name}
                    <span className="block text-xs text-slate-500 my-1">
                      {item.product.cpu} · {item.product.memoryGb}GB ·{" "}
                      {storageLabel(item.product)}
                    </span>
                    <b>{currency(item.product.price)}</b>
                  </span>
                </button>
                <button
                  className="rounded-full p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  title={`移除${item.product.name}`}
                  disabled={cartUpdating}
                  onClick={() => onRemoveCartItem(item.product.id)}
                >
                  <Trash2 size={16} />
                </button>
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
                <span className="text-slate-500">数量</span>
                <div className="cart-quantity">
                  <button
                    aria-label="减少数量"
                    disabled={cartUpdating || item.quantity <= 1}
                    onClick={() =>
                      onSetCartQuantity(
                        item.product.id,
                        item.quantity - 1,
                        item.selected,
                      )
                    }
                  >
                    −
                  </button>
                  <span>{item.quantity}</span>
                  <button
                    aria-label="增加数量"
                    disabled={cartUpdating || item.quantity >= 99}
                    onClick={() =>
                      onSetCartQuantity(
                        item.product.id,
                        item.quantity + 1,
                        item.selected,
                      )
                    }
                  >
                    +
                  </button>
                </div>
                <b>{currency(item.lineTotal)}</b>
              </div>
            </section>
          ))}
        {right === "购物车" && cart.items.length > 0 && (
          <div className="cart-summary">
            <span>已选 {cart.selectedItemCount} 件</span>
            <b>小计 {currency(cart.selectedAmount)}</b>
            <button
              className="primary"
              disabled={cartUpdating || cart.selectedItemCount === 0}
              onClick={onCheckoutCart}
            >
              去结算（{cart.selectedItemCount}）
            </button>
            <button className="outline-action" onClick={onBrowseRecommendations}>
              继续选购
            </button>
          </div>
        )}
        {right === "我的收藏" &&
          favorites.map((index) => (
            <section key={index}>{listProduct(index, "我的收藏")}</section>
          ))}
        {right === "我的订单" &&
          orders.map((order) => (
            <section
              key={order.id}
              className={
                checkedIds.includes(order.id) ? "order-checked" : ""
              }
            >
              <div className="flex items-center justify-between text-slate-500 mb-4 border-b border-slate-100 pb-3">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={checkedIds.includes(order.id)}
                    onChange={() =>
                      onChangeCheckedIds((ids) =>
                        ids.includes(order.id)
                          ? ids.filter((id) => id !== order.id)
                          : [...ids, order.id],
                      )
                    }
                  />
                  订单 #{order.id}
                </label>
                <span className="tag ml-auto">
                  {orderStatusLabel(order.status)}
                </span>
                {deleteButton(
                  order.id,
                  `${order.items[0]?.productName || "商品"}的订单`,
                )}
              </div>
              {listOrder(order)}
              <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-3">
                <span className="text-slate-500 mr-auto">未发货</span>
                <button
                  className="outline-action"
                  onClick={() =>
                    onInspect(
                      order.items[0]?.productIndex || 0,
                      "我的订单",
                    )
                  }
                >
                  订单详情
                </button>
                <button
                  className="rounded-full bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 hover:text-white"
                  onClick={() =>
                    order.status === "unpaid"
                      ? onCheckout(order.items[0]?.productIndex || 0)
                      : onInspect(
                          order.items[0]?.productIndex || 0,
                          "我的订单",
                        )
                  }
                >
                  {order.status === "unpaid" ? "去付款" : "查看"}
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
                {fromSelection
                  ? currency(checkedTotal)
                  : currency(result?.totalAmount ?? products[selected]?.price ?? 0)}
              </b>
            </div>
            {checkoutOrders.map((order) => (
              <div key={order.id} className="border-t border-slate-100 py-4">
                <div className="mb-3 text-slate-500">
                  订单 #{order.id}
                </div>
                {order.items.map((item) => (
                  <div key={item.id} className="flex items-center gap-3 py-2">
                    {orderItemInfo(item)}
                  </div>
                ))}
              </div>
            ))}
            <div className="field">
              <span>支付状态</span>
              {checkoutOrders.every((item) => item.status !== "unpaid")
                ? "已付款"
                : "未付款"}
            </div>
            <div
              role="status"
              className="my-5 rounded-xl bg-blue-50 p-3 text-blue-800"
            >
              这是 mock
              收银台。点击「模拟付款」会把订单状态写入 MySQL，不会发生真实扣款。
            </div>
            <button
              className="primary"
              disabled={
                paying ||
                checkoutOrders.every((item) => item.status !== "unpaid")
              }
              onClick={onPayOrders}
            >
              {paying ? "正在处理模拟付款..." : "模拟付款"}
            </button>
            <button
              className="outline-action mx-auto mt-3"
              onClick={onReturnFromCheckout}
            >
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
              {result.items.map((item) => (
                <div key={item.id} className="flex items-center gap-3 py-2">
                  {orderItemInfo(item)}
                </div>
              ))}
              <div className="mt-4 border-t border-slate-100 pt-3 flex justify-between">
                <span className="text-slate-500">
                  共{" "}
                  {result.items.reduce(
                    (total, item) => total + item.quantity,
                    0,
                  )}{" "}
                  件商品
                </span>
                <span>
                  合计 <b>{currency(result.totalAmount)}</b>
                </span>
              </div>
              <div className="flex justify-between mt-2">
                <span className="text-slate-500">实付金额</span>¥0.00
              </div>
              <button
                className="primary mt-4"
                onClick={() =>
                  result.status === "unpaid"
                    ? onCheckout(
                        result.items[0]?.productIndex || selected,
                      )
                    : onShowOrders()
                }
              >
                {result.status === "unpaid"
                  ? `去付款 ${currency(result.totalAmount)}`
                  : "返回订单列表"}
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
                {new Date(result.createdAt).toLocaleString("zh-CN", {
                  hour12: false,
                })}
              </div>
            </section>
          </>
        )}
        {((right === "我的收藏" && !favorites.length) ||
          (right === "我的订单" && !orders.length) ||
          (right === "购物车" && !cart.items.length)) && (
          <div className="flex h-2/3 flex-col items-center justify-center text-center">
            <div className="grid place-items-center bg-blue-100/70 text-blue-600 rounded-full size-16 mb-4">
              {right === "我的收藏" ? (
                <Heart size={28} />
              ) : right === "购物车" ? (
                <ShoppingCart size={28} />
              ) : (
                <Package size={28} />
              )}
            </div>
            <h3 className="text-base">
              {right === "我的收藏"
                ? "还没有收藏商品"
                : right === "购物车"
                  ? "购物车还是空的"
                  : "暂无订单"}
            </h3>
            <p className="mt-2 text-sm text-slate-500">
              {right === "我的收藏"
                ? "点击商品上的爱心，就能在这里找到它。"
                : right === "购物车"
                  ? "在商品详情中加入购物车，之后会自动保存在这里。"
                  : "创建订单后，你可以在这里查看订单详情。"}
            </p>
            <button
              className="mt-5 text-blue-600"
              onClick={onBrowseRecommendations}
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
                {favoriteButton()}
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
            {result ? (
              <button
                className="primary"
                onClick={() => onInspect(selected, "我的订单")}
              >
                <Package />
                查看订单
              </button>
            ) : (
              <div className="product-actions">
                <button
                  className="outline-action"
                  disabled={cartUpdating}
                  onClick={() => onAddToCart(selected)}
                >
                  <ShoppingCart />
                  加入购物车
                </button>
                <button
                  className="primary"
                  onClick={onOpenOrderConfirmation}
                >
                  立即购买
                </button>
              </div>
            )}
          </>
        )}
      </div>
      {conversationsActions}
      {right === "我的订单" && orders.length > 0 && (
        <div className="shrink-0 border-t border-slate-200 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={checkedOrders.length === orders.length}
                ref={(node) => {
                  if (node) {
                    node.indeterminate =
                      checkedOrders.length > 0 &&
                      checkedOrders.length < orders.length;
                  }
                }}
                onChange={(event) =>
                  onChangeCheckedIds(
                    event.target.checked
                      ? orders.map((order) => order.id)
                      : [],
                  )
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
            onClick={onStartCheckedCheckout}
          >
            {checkedOrders.length === 1 ? "去付款" : "合并付款"}（{checkedOrders.length}）
          </button>
        </div>
      )}
    </aside>
  );
}
