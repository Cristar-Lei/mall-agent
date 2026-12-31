import type { ApiCart } from "../../api/mall";
import { toUiProduct, type UiProduct } from "../catalog/model";

export type UiCartItem = {
  product: UiProduct;
  quantity: number;
  selected: boolean;
  lineTotal: number;
};

export type UiCart = {
  id: number | null;
  customerId: number;
  currency: string;
  version: number;
  items: UiCartItem[];
  itemCount: number;
  totalAmount: number;
  selectedItemCount: number;
  selectedAmount: number;
  updatedAt: string | null;
};

export function emptyCart(customerId = 1): UiCart {
  return {
    id: null,
    customerId,
    currency: "CNY",
    version: 0,
    items: [],
    itemCount: 0,
    totalAmount: 0,
    selectedItemCount: 0,
    selectedAmount: 0,
    updatedAt: null,
  };
}

export function toUiCart(cart: ApiCart): UiCart {
  return {
    id: cart.id,
    customerId: cart.customer_id,
    currency: cart.currency,
    version: cart.version,
    items: cart.items.map((item) => ({
      product: toUiProduct(item.product),
      quantity: item.quantity,
      selected: item.is_selected,
      lineTotal: Number(item.line_total),
    })),
    itemCount: cart.item_count,
    totalAmount: Number(cart.total_amount),
    selectedItemCount: cart.selected_item_count,
    selectedAmount: Number(cart.selected_amount),
    updatedAt: cart.updated_at,
  };
}
