import type { ListPage } from "../storefront/types";

export type { ListPage };

export type WorkspacePanel =
  | "归档"
  | "文件夹"
  | ListPage
  | "购物车"
  | "商品详情"
  | "订单详情"
  | "收银台";
