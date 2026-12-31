import type { ApiOrder } from "../../api/mall";
import type { UiProduct } from "../catalog/model";

export type UiOrder = {
  id: number;
  orderNo: string;
  items: UiOrderItem[];
  status: string;
  totalAmount: number;
  createdAt: string;
};

export type UiOrderItem = {
  id: number;
  productId: number;
  productIndex: number;
  sku: string;
  productName: string;
  unitPrice: number;
  quantity: number;
  currency: string;
};

export function toUiOrder(
  order: ApiOrder,
  catalog: UiProduct[],
): UiOrder {
  return {
    id: order.id,
    orderNo: order.order_no,
    items: order.items.map((item) => ({
      id: item.id,
      productId: item.product_id,
      productIndex: Math.max(
        0,
        catalog.findIndex((product) => product.id === item.product_id),
      ),
      sku: item.sku,
      productName: item.product_name,
      unitPrice: Number(item.unit_price),
      quantity: item.quantity,
      currency: item.currency,
    })),
    status: order.status,
    totalAmount: Number(order.total_amount),
    createdAt: order.created_at,
  };
}

export function orderStatusLabel(status: string) {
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
