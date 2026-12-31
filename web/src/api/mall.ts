export type ApiProductImage = {
  id: number;
  url: string;
  alt_text: string;
  sort_order: number;
  is_primary: boolean;
};

export type ApiProduct = {
  id: number;
  category_id: number;
  sku: string;
  name: string;
  brand: string;
  summary: string | null;
  price: string | number;
  currency: string;
  cpu: string | null;
  gpu: string | null;
  memory_gb: number | null;
  storage_gb: number | null;
  screen_description: string | null;
  recommendation_label: string | null;
  recommendation_reason: string | null;
  status: string;
  images: ApiProductImage[];
};

export type ApiOrderItem = {
  id: number;
  product_id: number;
  sku: string;
  product_name: string;
  unit_price: string | number;
  quantity: number;
  currency: string;
};

export type ApiOrder = {
  id: number;
  order_no: string;
  customer_id: number;
  status: string;
  currency: string;
  total_amount: string | number;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
  items: ApiOrderItem[];
};

export type ApiCartItem = {
  product: ApiProduct;
  quantity: number;
  is_selected: boolean;
  line_total: string | number;
};

export type ApiCart = {
  id: number | null;
  customer_id: number;
  currency: string;
  version: number;
  items: ApiCartItem[];
  item_count: number;
  total_amount: string | number;
  selected_item_count: number;
  selected_amount: string | number;
  updated_at: string | null;
};

export type ApiCheckoutCartResponse = {
  order: ApiOrder;
  cart: ApiCart;
};

type ProductFilters = {
  keyword?: string;
  maxPrice?: number;
  minMemoryGb?: number;
  sortBy?: "recommended" | "price_asc" | "price_desc";
};

const BASE_URL = "/api/mall";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function detailFromBody(body: unknown, fallback: string): string {
  if (!body || typeof body !== "object" || !("detail" in body)) return fallback;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: unknown } | undefined;
    if (typeof first?.msg === "string") return first.msg;
  }
  return fallback;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  fallbackError = "业务服务请求失败",
): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...init.headers,
    },
  });
  if (!response.ok) {
    let body: unknown;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    throw new ApiError(detailFromBody(body, fallbackError), response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function listProducts(
  filters: ProductFilters = {},
  signal?: AbortSignal,
): Promise<ApiProduct[]> {
  const params = new URLSearchParams();
  if (filters.keyword) params.set("keyword", filters.keyword);
  if (filters.maxPrice !== undefined) params.set("max_price", String(filters.maxPrice));
  if (filters.minMemoryGb !== undefined) {
    params.set("min_memory_gb", String(filters.minMemoryGb));
  }
  if (filters.sortBy) params.set("sort_by", filters.sortBy);
  const query = params.size ? `?${params}` : "";
  return request<ApiProduct[]>(`/v1/products${query}`, { signal }, "商品目录加载失败");
}

export function listFavorites(
  customerId = 1,
  signal?: AbortSignal,
): Promise<ApiProduct[]> {
  return request<ApiProduct[]>(
    `/v1/favorites?customer_id=${customerId}`,
    { signal },
    "收藏列表加载失败",
  );
}

export function addFavorite(productId: number, customerId = 1): Promise<void> {
  return request<void>(
    `/v1/favorites/${productId}?customer_id=${customerId}`,
    { method: "POST" },
    "收藏失败",
  );
}

export function removeFavorite(productId: number, customerId = 1): Promise<void> {
  return request<void>(
    `/v1/favorites/${productId}?customer_id=${customerId}`,
    { method: "DELETE" },
    "取消收藏失败",
  );
}

export function listOrders(customerId = 1, signal?: AbortSignal): Promise<ApiOrder[]> {
  return request<ApiOrder[]>(
    `/v1/orders?customer_id=${customerId}`,
    { signal },
    "订单列表加载失败",
  );
}

export function createOrder(productId: number, customerId = 1): Promise<ApiOrder> {
  return request<ApiOrder>(
    "/v1/orders",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        product_id: productId,
        quantity: 1,
        customer_id: customerId,
      }),
    },
    "创建订单失败",
  );
}

export function payOrder(orderId: number): Promise<ApiOrder> {
  return request<ApiOrder>(
    `/v1/orders/${orderId}/pay`,
    { method: "POST" },
    "模拟付款失败",
  );
}

export function deleteOrder(orderId: number): Promise<void> {
  return request<void>(
    `/v1/orders/${orderId}`,
    { method: "DELETE" },
    "删除订单失败",
  );
}

export function getCart(
  customerId = 1,
  signal?: AbortSignal,
): Promise<ApiCart> {
  return request<ApiCart>(
    `/v1/cart?customer_id=${customerId}`,
    { signal },
    "购物车加载失败",
  );
}

export function updateCartItem(
  productId: number,
  quantity: number,
  isSelected = true,
  customerId = 1,
): Promise<ApiCart> {
  return request<ApiCart>(
    `/v1/cart/items/${productId}?customer_id=${customerId}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        quantity,
        is_selected: isSelected,
      }),
    },
    "购物车更新失败",
  );
}

export function removeCartItem(
  productId: number,
  customerId = 1,
): Promise<ApiCart> {
  return request<ApiCart>(
    `/v1/cart/items/${productId}?customer_id=${customerId}`,
    { method: "DELETE" },
    "购物车删除失败",
  );
}

export function clearCart(customerId = 1): Promise<ApiCart> {
  return request<ApiCart>(
    `/v1/cart?customer_id=${customerId}`,
    { method: "DELETE" },
    "购物车清空失败",
  );
}

export function checkoutCart(
  idempotencyKey: string,
  customerId = 1,
): Promise<ApiCheckoutCartResponse> {
  return request<ApiCheckoutCartResponse>(
    `/v1/cart/checkout?customer_id=${customerId}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ idempotency_key: idempotencyKey }),
    },
    "购物车结算失败",
  );
}
