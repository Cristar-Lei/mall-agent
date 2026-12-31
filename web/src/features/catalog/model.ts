import type { ApiProduct } from "../../api/mall";

export type UiProduct = {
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

export const demoProducts: UiProduct[] = [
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

export const currency = (amount: number) =>
  "¥" + amount.toLocaleString("en-US");

export function compareButtonLabel(count: number) {
  return count > 1 ? "对比下" : "";
}

export function toUiProduct(product: ApiProduct): UiProduct {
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

export function storageLabel(product: UiProduct) {
  if (product.storageGb >= 1024 && product.storageGb % 1024 === 0) {
    return `${product.storageGb / 1024}TB`;
  }
  return `${product.storageGb}GB`;
}
