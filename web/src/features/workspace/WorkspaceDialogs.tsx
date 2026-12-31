import { Check, X } from "lucide-react";

import { currency, type UiProduct } from "../catalog/model";
import type { UiOrder } from "../orders/model";
import type { WorkspacePanel } from "./types";

type WorkspaceDialogsProps = {
  modal: string;
  right: WorkspacePanel | null;
  removeId: number | null;
  products: UiProduct[];
  favoritesCount: number;
  orders: UiOrder[];
  compareProducts: UiProduct[];
  selected: number;
  productDetailOpen: boolean;
  dataNotice: string;
  creatingOrder: boolean;
  onClose: () => void;
  onConfirmRemoval: () => void;
  onPreviewComparedProduct: (product: UiProduct) => void;
  onPlaceOrder: (openCheckout: boolean) => void;
};

export default function WorkspaceDialogs({
  modal,
  right,
  removeId,
  products,
  favoritesCount,
  orders,
  compareProducts,
  selected,
  productDetailOpen,
  dataNotice,
  creatingOrder,
  onClose,
  onConfirmRemoval,
  onPreviewComparedProduct,
  onPlaceOrder,
}: WorkspaceDialogsProps) {
  if (!modal) return null;
  const selectedProduct = products[selected];

  return (
    <div
      className={
        "overlay " + (modal === "商品对比" ? "compare-overlay" : "")
      }
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={
          "dialog " + (modal === "商品对比" ? "compare-dialog" : "")
        }
        onClick={(event) => event.stopPropagation()}
      >
        <h2>
          {modal}
          <button aria-label="关闭" onClick={onClose}>
            <X />
          </button>
        </h2>
        {(modal.startsWith("清空") || modal.startsWith("删除")) && (
          <>
            <p>
              {removeId === null
                ? right === "我的收藏"
                  ? `确定清空全部 ${favoritesCount} 件收藏商品吗？`
                  : `确定清空全部 ${orders.length} 笔订单吗？未勾选的订单也会被删除。`
                : right === "我的收藏"
                  ? `确定将「${products[removeId].name}」移出收藏吗？`
                  : `确定删除订单 #${removeId} 吗？`}
              {right === "我的订单" && "删除后无法恢复。"}
            </p>
            <div className="mt-5 flex justify-end gap-3">
              <button
                autoFocus
                className="outline-action"
                onClick={onClose}
              >
                取消
              </button>
              <button
                className="rounded-full bg-red-600 px-5 py-2 text-white hover:bg-red-700 hover:text-white"
                onClick={onConfirmRemoval}
              >
                {removeId === null ? "确认清空" : "确认删除"}
              </button>
            </div>
          </>
        )}
        {modal === "商品对比" &&
          compareProducts.map((product) => {
            const productIndex = products.findIndex(
              (item) => item.id === product.id,
            );
            const viewing =
              productIndex >= 0 &&
              productDetailOpen &&
              selected === productIndex;
            return (
              <div
                key={product.id}
                className={
                  "compare-product-card " + (viewing ? "chosen" : "")
                }
              >
                <button
                  className="item compare-item"
                  onClick={() => onPreviewComparedProduct(product)}
                >
                  <img src={product.image} alt="" />
                  <span className="grow text-left">
                    {product.name}
                    <b>{currency(product.price)}</b>
                  </span>
                  <i>
                    {viewing && <Check size={12} strokeWidth={3} />}
                  </i>
                </button>
                <p>
                  {product.cpu} · {product.gpu} · {product.screen}
                  <br />
                  {product.reason}
                </p>
              </div>
            );
          })}
        {modal === "确认订单" && (
          <>
            <button className="item chosen" onClick={() => undefined}>
              <img src={selectedProduct.image} alt="" />
              <span className="grow text-left">
                {selectedProduct.name}
                <b>{currency(selectedProduct.price)}</b>
              </span>
              <i>
                <Check size={12} strokeWidth={3} />
              </i>
            </button>
            <p>
              数量：1 件　商品合计：{currency(selectedProduct.price)}
            </p>
            {dataNotice && (
              <div role="alert" className="service-notice">
                {dataNotice}
              </div>
            )}
            <button
              className="primary"
              disabled={creatingOrder}
              onClick={() => onPlaceOrder(true)}
            >
              {creatingOrder
                ? "正在创建订单..."
                : `创建订单并去付款 ${currency(selectedProduct.price)}`}
            </button>
            <button
              className="mx-auto mt-4 text-slate-500"
              disabled={creatingOrder}
              onClick={() => onPlaceOrder(false)}
            >
              仅创建 mock 订单
            </button>
          </>
        )}
      </div>
    </div>
  );
}
