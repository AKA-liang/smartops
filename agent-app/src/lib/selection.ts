export const SELECTION_STATUS_LABELS: Record<string, string> = {
  pending: "待评估",
  contacting: "联系中",
  sampled: "已寄样",
  listed: "已上架",
  abandoned: "放弃",
};

export const SELECTION_STATUSES = Object.keys(SELECTION_STATUS_LABELS);

export const SELECTION_SOURCE_LABELS: Record<string, string> = {
  manual: "手动添加",
  product_sheet: "商品详情",
  sample_rank: "样品榜",
  sales_rank: "出单榜",
  chanmama: "蝉妈妈",
  daren_recommend: "达人推荐",
};

export const SELECTION_SOURCES = Object.keys(SELECTION_SOURCE_LABELS);

export function normalizeProductName(name: string): string {
  return name
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\p{P}\p{S}\s]+/gu, "")
    .slice(0, 255);
}

export interface SelectionItemData {
  id: number;
  productId: string;
  platformProductId: string | null;
  productName: string;
  normalizedName: string;
  shopName: string;
  categoryName: string;
  priceAtTime: number | null;
  commissionAtTime: number | null;
  salesAtTime: number | null;
  imageUrl: string | null;
  ownerUserId: number;
  owner: { displayName: string } | null;
  status: string;
  source: string;
  notes: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface DuplicateCandidate {
  id: number;
  productName: string;
  productId: string;
  shopName: string;
  ownerName: string;
  status: string;
  createdAt: string;
  notes: string;
}

export function formatDuplicateCandidate(item: Record<string, unknown>): DuplicateCandidate {
  const owner = item.owner as { displayName: string } | null | undefined;
  return {
    id: Number(item.id),
    productName: String(item.productName || ""),
    productId: String(item.platformProductId || item.productId || ""),
    shopName: String(item.shopName || ""),
    ownerName: owner?.displayName || "未知",
    status: SELECTION_STATUS_LABELS[String(item.status || "")] || String(item.status || ""),
    createdAt: String(item.createdAt || ""),
    notes: String(item.notes || "").slice(0, 100),
  };
}

export function serializeSelectionItem(item: Record<string, unknown>) {
  return {
    ...item,
    id: Number(item.id),
    productId: String(item.platformProductId || item.productId || ""),
    ownerUserId: Number(item.ownerUserId),
    priceAtTime: item.priceAtTime != null ? Number(item.priceAtTime) : null,
    commissionAtTime: item.commissionAtTime != null ? Number(item.commissionAtTime) : null,
    createdAt: item.createdAt instanceof Date ? item.createdAt.toISOString() : item.createdAt,
    updatedAt: item.updatedAt instanceof Date ? item.updatedAt.toISOString() : item.updatedAt,
  };
}

export const SAMPLE_STATUS_LABELS: Record<number, string> = {
  1: "待审核",
  2: "待发货",
  3: "已发货",
  4: "样品已寄回",
  5: "已关闭",
  6: "有补样商品",
};

export const SAMPLE_ACTIVE_STATUSES = [2, 3, 4, 6];
