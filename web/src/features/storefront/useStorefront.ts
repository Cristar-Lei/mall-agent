import { useEffect, useRef, useState } from "react";

import {
  addFavorite,
  checkoutCart,
  clearCart,
  createOrder,
  deleteOrder,
  getCart,
  listFavorites,
  listOrders,
  listProducts,
  payOrder,
  removeCartItem,
  removeFavorite,
  updateCartItem,
  type ApiCart,
} from "../../api/mall";
import { emptyCart, toUiCart, type UiCart } from "../cart/model";
import { demoProducts, toUiProduct, type UiProduct } from "../catalog/model";
import { toUiOrder, type UiOrder } from "../orders/model";

export default function useStorefront() {
  const [products, setProducts] = useState<UiProduct[]>(demoProducts);
  const [favorites, setFavorites] = useState<number[]>([]);
  const [orders, setOrders] = useState<UiOrder[]>([]);
  const [cart, setCart] = useState<UiCart>(() => emptyCart());
  const [dataNotice, setDataNotice] = useState("");
  const [checkedIds, setCheckedIds] = useState<number[]>([]);
  const [creatingOrder, setCreatingOrder] = useState(false);
  const [paying, setPaying] = useState(false);
  const [cartUpdating, setCartUpdating] = useState(false);
  const checkoutKey = useRef<string | null>(null);

  const checkedOrders = orders.filter((order) =>
    checkedIds.includes(order.id),
  );
  const checkedTotal = checkedOrders.reduce(
    (sum, order) => sum + order.totalAmount,
    0,
  );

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

      const [favoriteResult, orderResult, cartResult] = await Promise.allSettled([
        listFavorites(1, controller.signal),
        listOrders(1, controller.signal),
        getCart(1, controller.signal),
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
      if (cartResult.status === "fulfilled") {
        setCart(toUiCart(cartResult.value));
      } else {
        notices.push("购物车加载失败。");
      }
      setDataNotice(notices.join(" "));
    }
    void loadBusinessData();
    return () => controller.abort();
  }, []);

  async function toggleFavorite(productIndex: number) {
    const wasFavorite = favorites.includes(productIndex);
    setFavorites((current) =>
      wasFavorite
        ? current.filter((index) => index !== productIndex)
        : [...current, productIndex],
    );
    try {
      if (wasFavorite) {
        await removeFavorite(products[productIndex].id);
      } else {
        await addFavorite(products[productIndex].id);
      }
    } catch {
      setFavorites((current) =>
        wasFavorite
          ? current.includes(productIndex)
            ? current
            : [...current, productIndex]
          : current.filter((index) => index !== productIndex),
      );
      setDataNotice(
        wasFavorite ? "取消收藏失败，请稍后重试。" : "收藏失败，请稍后重试。",
      );
    }
  }

  async function createProductOrder(
    productIndex: number,
  ): Promise<UiOrder | null> {
    setCreatingOrder(true);
    setDataNotice("");
    try {
      const apiOrder = await createOrder(products[productIndex].id, 1);
      const created = toUiOrder(apiOrder, products);
      setOrders((current) => [
        created,
        ...current.filter((item) => item.id !== created.id),
      ]);
      return created;
    } catch (error) {
      setDataNotice(
        error instanceof Error ? error.message : "创建订单失败，请稍后重试。",
      );
      return null;
    } finally {
      setCreatingOrder(false);
    }
  }

  async function payOrders(targets: UiOrder[]) {
    if (!targets.length || paying) return;
    setPaying(true);
    setDataNotice("");
    try {
      const paid = await Promise.all(
        targets.map((item) => payOrder(item.id)),
      );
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

  async function removeFavorites(targets: number[]) {
    const results = await Promise.allSettled(
      targets.map((index) => removeFavorite(products[index].id)),
    );
    const removed = targets.filter(
      (_, index) => results[index].status === "fulfilled",
    );
    setFavorites((current) =>
      current.filter((index) => !removed.includes(index)),
    );
    if (removed.length !== targets.length) {
      setDataNotice("部分收藏未能从 Mall Service 移除，请稍后重试。");
    }
  }

  async function removeOrders(targets: UiOrder[]) {
    const results = await Promise.allSettled(
      targets.map((item) => deleteOrder(item.id)),
    );
    const removed = targets.filter(
      (_, index) => results[index].status === "fulfilled",
    );
    const removedIds = new Set(removed.map((item) => item.id));
    setOrders((current) =>
      current.filter((item) => !removedIds.has(item.id)),
    );
    setCheckedIds((current) =>
      current.filter((id) => !removedIds.has(id)),
    );
    if (removed.length !== targets.length) {
      setDataNotice("部分订单未能从 Mall Service 删除，请稍后重试。");
    }
  }

  async function performCartUpdate(
    action: () => Promise<ApiCart>,
  ) {
    if (cartUpdating) return;
    setCartUpdating(true);
    setDataNotice("");
    try {
      setCart(toUiCart(await action()));
    } catch (error) {
      setDataNotice(
        error instanceof Error
          ? error.message
          : "购物车更新失败，请稍后重试。",
      );
    } finally {
      setCartUpdating(false);
    }
  }

  async function addToCart(productIndex: number, quantity = 1) {
    const product = products[productIndex];
    if (!product) return;
    const existing = cart.items.find(
      (item) => item.product.id === product.id,
    );
    const nextQuantity = Math.min(99, (existing?.quantity || 0) + quantity);
    await performCartUpdate(() =>
      updateCartItem(
        product.id,
        nextQuantity,
        existing?.selected ?? true,
      ),
    );
  }

  async function setCartQuantity(
    productId: number,
    quantity: number,
    selected: boolean,
  ) {
    await performCartUpdate(() =>
      updateCartItem(
        productId,
        Math.max(1, Math.min(99, quantity)),
        selected,
      ),
    );
  }

  async function toggleCartSelection(
    productId: number,
    quantity: number,
    selected: boolean,
  ) {
    await performCartUpdate(() =>
      updateCartItem(productId, quantity, selected),
    );
  }

  async function removeFromCart(productId: number) {
    await performCartUpdate(() => removeCartItem(productId));
  }

  async function clearUserCart() {
    await performCartUpdate(() => clearCart());
  }

  async function checkoutSelectedCart(): Promise<UiOrder | null> {
    if (cartUpdating || cart.selectedItemCount === 0) return null;
    setCartUpdating(true);
    setDataNotice("");
    try {
      const key =
        checkoutKey.current ||
        globalThis.crypto?.randomUUID?.() ||
        `checkout-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      checkoutKey.current = key;
      const result = await checkoutCart(key);
      const created = toUiOrder(result.order, products);
      setOrders((current) => [
        created,
        ...current.filter((item) => item.id !== created.id),
      ]);
      setCart(toUiCart(result.cart));
      checkoutKey.current = null;
      return created;
    } catch (error) {
      setDataNotice(
        error instanceof Error
          ? error.message
          : "购物车结算失败，请稍后重试。",
      );
      return null;
    } finally {
      setCartUpdating(false);
    }
  }

  return {
    products,
    favorites,
    orders,
    cart,
    dataNotice,
    setDataNotice,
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
  };
}
