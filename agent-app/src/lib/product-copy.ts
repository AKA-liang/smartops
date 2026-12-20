export interface ProductData {
  product_id: string;
  source_row_id?: number;
  basic: Record<string, unknown>;
  price: Record<string, unknown>;
  commission: Record<string, unknown>;
  sales: Record<string, unknown>;
  supplier: Record<string, unknown>;
  logistics: Record<string, unknown>;
  promotion: Record<string, unknown>;
  images: string[];
  sku: unknown[];
  has_detail: boolean;
  has_sku: boolean;
}

export interface ModuleDef {
  key: string;
  label: string;
  icon: string;
}

export const MODULES: ModuleDef[] = [
  { key: "basic", label: "基本信息", icon: "📦" },
  { key: "price", label: "价格库存", icon: "💰" },
  { key: "commission", label: "佣金", icon: "💸" },
  { key: "sales", label: "销量评价", icon: "📊" },
  { key: "supplier", label: "供应商", icon: "🏭" },
  { key: "logistics", label: "物流", icon: "🚚" },
  { key: "promotion", label: "活动", icon: "🎁" },
  { key: "images", label: "商品图", icon: "🖼" },
  { key: "sku", label: "SKU规格", icon: "📐" },
];

export const ALL_MODULES = new Set(MODULES.map((m) => m.key));

export function fmtNum(n: unknown): string {
  if (n == null || n === "") return "-";
  const num = Number(n);
  if (isNaN(num)) return String(n);
  if (num >= 10000) return (num / 10000).toFixed(1) + "万";
  return num.toLocaleString();
}

export function fmtPrice(n: unknown): string {
  if (n == null || n === "") return "-";
  const num = Number(n);
  if (isNaN(num)) return String(n);
  return "¥" + num.toFixed(2);
}

export function fmtPercent(n: unknown): string {
  if (n == null || n === "") return "-";
  const num = Number(n);
  if (isNaN(num)) return String(n);
  return num + "%";
}

export function fmtScore5(n: unknown): string {
  if (n == null || n === "") return "-";
  const num = Number(n);
  if (isNaN(num)) return String(n);
  return num.toFixed(num % 1 === 0 ? 0 : 1) + " / 5";
}

export function buildCopyText(data: ProductData, selected: Set<string>): string {
  const lines: string[] = [];
  if (data.basic.status === "下架") lines.push("⚠️ 该商品已下架");

  if (selected.has("basic")) {
    lines.push("");
    lines.push("【商品名】" + (data.basic.product_name || ""));
    lines.push("ID: " + data.product_id + " | 平台: " + (data.basic.platform || "-") + " | 类目: " + (data.basic.category_name || "-"));
    if (data.basic.sub_product_name) lines.push("子名称: " + data.basic.sub_product_name);
    lines.push("状态: " + data.basic.status);
  }
  if (selected.has("price")) {
    lines.push("");
    lines.push("【价格库存】");
    lines.push("售价: " + fmtPrice(data.price.price) + " | 最高: " + fmtPrice(data.price.highest_price) + " | 最低: " + fmtPrice(data.price.lowest_price));
    if (Number(data.price.cost_price) > 0) lines.push("成本价: " + fmtPrice(data.price.cost_price));
    if (data.price.stock != null) lines.push("库存: " + fmtNum(data.price.stock));
  }
  if (selected.has("commission")) {
    lines.push("");
    lines.push("【佣金】");
    lines.push("团长佣金率: " + fmtPercent(data.commission.captain_rate));
    if (data.commission.common_rate != null) lines.push("普通佣金率: " + fmtPercent(data.commission.common_rate));
    if (data.commission.service_rate != null) lines.push("服务费率: " + data.commission.service_rate + "%");
  }
  if (selected.has("sales")) {
    lines.push("");
    lines.push("【销量评价】");
    if (data.sales.sales_30d != null) lines.push("近30天销量: " + fmtNum(data.sales.sales_30d));
    if (data.sales.comment_score != null) lines.push("评价分: " + fmtScore5(data.sales.comment_score));
    if (data.sales.comment_num != null) lines.push("评价数: " + fmtNum(data.sales.comment_num));
    if (data.sales.month_orders != null) lines.push("月销量: " + fmtNum(data.sales.month_orders));
  }
  if (selected.has("supplier")) {
    lines.push("");
    lines.push("【供应商】");
    lines.push("店铺: " + (data.supplier.shop_name || "-"));
    if (data.supplier.brand_name) lines.push("品牌: " + data.supplier.brand_name);
    if (data.supplier.dsr != null) lines.push("店铺体验分: " + data.supplier.dsr);
  }
  if (selected.has("logistics")) {
    lines.push("");
    lines.push("【物流】");
    if (data.logistics.text) lines.push(String(data.logistics.text || ""));
  }
  if (selected.has("promotion")) {
    lines.push("");
    lines.push("【活动】");
    if (data.promotion.activity_name) lines.push("活动: " + data.promotion.activity_name);
    if (data.promotion.free_sample) lines.push("支持领样");
  }
  if (selected.has("images") && data.images.length > 0) {
    lines.push("");
    lines.push("【商品图】");
    data.images.forEach((url, i) => lines.push((i + 1) + ". " + url));
  }
  if (selected.has("sku") && data.sku.length > 0) {
    lines.push("");
    lines.push("【SKU规格】");
    for (const specGroup of data.sku as Array<{name: string; specItems: Array<{name: string}>}>) {
      const items = (specGroup.specItems || []).map((it: {name: string}) => it.name).join(" / ");
      lines.push(specGroup.name + ": " + items);
    }
  }
  return lines.join("\n").trim();
}
