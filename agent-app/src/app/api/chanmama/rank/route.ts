import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

const ALLOWED_SORTS: Record<string, string> = {
  rank: "rank ASC",
  day30_amount: "day30_amount DESC",
  day30_volume: "day30_volume DESC",
  day_amount: "day_amount DESC",
  price: "price DESC",
  total_sales: "total_sales DESC",
  good_comment_rate: "good_comment_rate DESC",
};

type MetricAvailability = "available" | "masked" | "missing_field" | "actual_zero";

function parseRawJson(value: unknown): Record<string, any> {
  if (!value) return {};
  if (typeof value === "object") return value as Record<string, any>;
  if (typeof value !== "string") return {};
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function rawPayload(value: unknown): Record<string, any> {
  const parsed = parseRawJson(value);
  const raw = parsed.raw;
  return raw && typeof raw === "object" ? raw : parsed;
}

function isMaskedText(value: unknown): boolean {
  if (value === null || value === undefined) return false;
  const text = String(value).trim();
  return text === "-" || text === "--" || /^\*+$/.test(text);
}

function classifyMetric(raw: Record<string, any>, numeric: unknown, keys: string[]): MetricAvailability {
  const num = Number(numeric || 0);
  const values = keys.map((key) => raw[key]).filter((value) => value !== undefined && value !== null && value !== "");
  if (num > 0) return "available";
  if (values.some(isMaskedText)) return "masked";
  if (values.length === 0) return "missing_field";
  return "actual_zero";
}

function nullableIfUnavailable(value: unknown, availability: MetricAvailability): number | null {
  const num = Number(value || 0);
  if (availability === "available") return num;
  if (availability === "actual_zero") return 0;
  return null;
}

function boolParam(url: URL, name: string): boolean {
  const value = url.searchParams.get(name);
  return value === "1" || value === "true" || value === "yes";
}

export async function GET(req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:rank", req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const url = new URL(req.url);
    const date = url.searchParams.get("date");
    const dateScope = url.searchParams.get("date_scope") === "all" ? "all" : "selected";
    const includeHistory = boolParam(url, "include_history");
    const category = url.searchParams.get("category") || "";
    const sort = url.searchParams.get("sort") || "day30_amount";
    const search = url.searchParams.get("search") || "";
    const page = Math.max(1, parseInt(url.searchParams.get("page") || "1"));
    const size = Math.min(100, Math.max(1, parseInt(url.searchParams.get("size") || "20")));

    if (dateScope !== "all" && !date) {
      return NextResponse.json({ error: "date is required" }, { status: 400 });
    }

    const orderClause = ALLOWED_SORTS[sort] || "day30_amount DESC";
    const conditions: string[] = [];
    const params: any[] = [];

    if (dateScope !== "all") {
      conditions.push("r.rank_date = ?");
      params.push(date);
    }

    if (category) {
      conditions.push("r.category = ?");
      params.push(category);
    }

    if (search) {
      conditions.push("(r.title LIKE ? OR r.promotion_id LIKE ? OR r.shop_name LIKE ? OR r.category LIKE ? OR r.v11_category LIKE ?)");
      params.push(`%${search}%`, `%${search}%`, `%${search}%`, `%${search}%`, `%${search}%`);
    }

    if (boolParam(url, "has_day30_amount")) conditions.push("r.day30_amount > 0");
    if (boolParam(url, "has_day30_volume")) conditions.push("r.day30_volume > 0");
    if (boolParam(url, "has_day_amount")) conditions.push("r.day_amount > 0");
    if (boolParam(url, "price_available")) conditions.push("r.price > 0");
    if (boolParam(url, "has_shop")) conditions.push("NULLIF(r.shop_name, '') IS NOT NULL");
    if (boolParam(url, "top100")) conditions.push("r.rank BETWEEN 1 AND 100");
    if (boolParam(url, "complete_metrics")) {
      conditions.push("r.day30_amount > 0 AND r.day30_volume > 0 AND r.price > 0 AND NULLIF(r.shop_name, '') IS NOT NULL");
    }

    const where = conditions.length ? conditions.join(" AND ") : "1=1";
    const offset = (page - 1) * size;
    const baseSelect = `SELECT r.*, p.raw_json,
          DATE_FORMAT(r.rank_date, '%Y-%m-%d') AS rank_date_fmt,
          DATE_FORMAT(MAX(r.rank_date) OVER (PARTITION BY r.promotion_id), '%Y-%m-%d') AS latest_rank_date,
          COUNT(*) OVER (PARTITION BY r.promotion_id) AS date_count,
          ROW_NUMBER() OVER (PARTITION BY r.promotion_id ORDER BY r.rank_date DESC, r.rank ASC, r.promotion_id DESC) AS latest_row
       FROM chanmama_product_rank r
       LEFT JOIN chanmama_product p ON p.promotion_id = r.promotion_id
       WHERE ${where}`;
    const finalWhere = dateScope === "all" && !includeHistory ? "latest_row = 1" : "1=1";

    const [countRows] = (await chanmamaPool.query(
      `SELECT COUNT(*) AS total FROM (${baseSelect}) ranked WHERE ${finalWhere}`,
      params
    )) as any;
    const total = Number(countRows[0].total);

    const [rows] = (await chanmamaPool.query(
      `SELECT *
       FROM (${baseSelect}) ranked
       WHERE ${finalWhere}
       ORDER BY ${orderClause}
       LIMIT ? OFFSET ?`,
      [...params, size, offset]
    ));

    const items = (rows as any[]).map((r) => {
      const raw = rawPayload(r.raw_json);
      const metricAvailability = {
        price: classifyMetric(raw, r.price, ["price", "price_str", "trade_price", "trade_price_text", "sku_union_price", "sku_union_price_text", "coupon_price", "min_price", "max_price"]),
        day30_amount: classifyMetric(raw, r.day30_amount, ["day30_amount", "day30_amount_v2", "amount_text_cmm_ind", "amount_text", "amount", "total_amount_30", "gmv_30"]),
        day_amount: classifyMetric(raw, r.day_amount, ["day_amount", "day_amount_v2", "day_amount_text", "amount_1", "total_amount_1", "yesterday_amount"]),
        day30_volume: classifyMetric(raw, r.day30_volume, ["day30_volume", "order_count_text_cmm_ind", "order_count_text", "rank_volume_text_cmm_ind", "total_volume_text_cmm_ind"]),
        day_volume: classifyMetric(raw, r.day_volume, ["day_volume", "day_order_count_text_cmm_ind", "yesterday_volume_text_cmm_ind", "volume_1", "yesterday_volume"]),
      };

      return {
        rank_date: r.rank_date_fmt || date,
        latest_rank_date: r.latest_rank_date || r.rank_date_fmt || date,
        date_count: Number(r.date_count || 1),
        category: r.category,
        rank: r.rank,
        promotion_id: r.promotion_id,
        title: r.title,
        image_url: r.image_url,
        day30_amount: nullableIfUnavailable(r.day30_amount, metricAvailability.day30_amount),
        day30_volume: nullableIfUnavailable(r.day30_volume, metricAvailability.day30_volume),
        day_amount: nullableIfUnavailable(r.day_amount, metricAvailability.day_amount),
        day_volume: nullableIfUnavailable(r.day_volume, metricAvailability.day_volume),
        total_sales: r.total_sales,
        price: nullableIfUnavailable(r.price, metricAvailability.price),
        market_price: r.market_price,
        shop_name: r.shop_name,
        shop_id: r.shop_id,
        brand_name: r.brand_name,
        good_comment_rate: r.good_comment_rate,
        aweme_count_30: r.aweme_count_30,
        live_count_30: r.live_count_30,
        author_count_30: r.author_count_30,
        v11_category: r.v11_category,
        metric_availability: metricAvailability,
      };
    });

    const payload = { items, total, page, size };
    await setCachedJson(cacheKey, payload);
    return NextResponse.json(payload);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
