import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

const ALLOWED_SORTS: Record<string, string> = {
  follower_count: "follower_count DESC",
  gmv_30_num: "CASE WHEN gmv_30_num > 0 THEN 0 ELSE 1 END, gmv_30_num DESC",
  live_count_30: "live_count_30 DESC",
  aweme_avg_play: "aweme_avg_play DESC",
  product_count: "product_count DESC",
  shop_count: "shop_count DESC",
  updated_at: "updated_at DESC",
};

function cleanMetric(text: string | null | undefined, value: unknown): number | null {
  const num = Number(value || 0);
  if ((text || "").trim() === "-" || num <= 0) return null;
  return num;
}

function boolParam(url: URL, name: string): boolean {
  const value = url.searchParams.get(name);
  return value === "1" || value === "true" || value === "yes";
}

const GOODS_RECORD_CONDITION = "(gmv_30_num > 0 OR volume_30_num > 0 OR product_count > 0 OR bring_products > 0)";

export async function GET(req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:daren", req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const url = new URL(req.url);
    const sort = url.searchParams.get("sort") || "follower_count";
    const search = url.searchParams.get("search") || "";
    const category = url.searchParams.get("category") || "";
    const page = Math.max(1, parseInt(url.searchParams.get("page") || "1"));
    const size = Math.min(100, Math.max(1, parseInt(url.searchParams.get("size") || "20")));

    const orderClause = ALLOWED_SORTS[sort] || "follower_count DESC";
    const conditions: string[] = ["1=1"];
    const params: any[] = [];

    if (search) {
      conditions.push("nickname LIKE ?");
      params.push(`%${search}%`);
    }

    if (category) {
      conditions.push("(v6_category = ? OR v7_category = ? OR v11_category = ?)");
      params.push(category, category, category);
    }

    if (boolParam(url, "has_live")) conditions.push("live_count_30 > 0");
    if (boolParam(url, "has_aweme")) conditions.push("aweme_count_30 > 0");
    if (boolParam(url, "has_product")) conditions.push("product_count > 0");
    if (boolParam(url, "has_goods")) conditions.push(GOODS_RECORD_CONDITION);
    if (boolParam(url, "has_shop")) conditions.push("shop_count > 0");
    if (boolParam(url, "has_gmv")) conditions.push("gmv_30_num > 0");
    if (boolParam(url, "has_sales")) conditions.push("volume_30_num > 0");
    if (boolParam(url, "follower_under_500w")) conditions.push("follower_count < 5000000");
    if (boolParam(url, "business_fit")) {
      conditions.push("follower_count < 5000000");
      conditions.push("live_count_30 > 0");
      conditions.push(GOODS_RECORD_CONDITION);
    }

    const where = conditions.join(" AND ");
    const offset = (page - 1) * size;

    const [countRows] = (await chanmamaPool.query(
      `SELECT COUNT(*) AS total FROM chanmama_daren WHERE ${where}`,
      params
    )) as any;
    const total = Number(countRows[0].total);

    const [rows] = (await chanmamaPool.query(
      `SELECT * FROM chanmama_daren WHERE ${where} ORDER BY ${orderClause} LIMIT ? OFFSET ?`,
      [...params, size, offset]
    ));

    const items = (rows as any[]).map((r) => ({
      author_id: r.author_id,
      nickname: r.nickname,
      avatar: r.avatar,
      follower_count: r.follower_count,
      follower_incr: r.follower_incr,
      gmv_30_text: r.gmv_30_text,
      gmv_30_num: cleanMetric(r.gmv_30_text, r.gmv_30_num),
      volume_30_text: r.volume_30_text,
      volume_30_num: cleanMetric(r.volume_30_text, r.volume_30_num),
      live_count_30: r.live_count_30,
      live_avg_uv: r.live_avg_uv,
      live_pv_medium: r.live_pv_medium,
      live_room_id: r.live_room_id,
      live_rate_text: r.live_rate_text,
      aweme_count_30: r.aweme_count_30,
      aweme_avg_play: r.aweme_avg_play,
      aweme_avg_like: r.aweme_avg_like,
      bring_products: r.bring_products,
      product_count: r.product_count,
      shop_count: r.shop_count,
      bring_price_min: Number(r.bring_price_min),
      bring_price_max: Number(r.bring_price_max),
      v6_category: r.v6_category,
      v7_category: r.v7_category,
      v11_category: r.v11_category,
      city: r.city,
      province: r.province,
      updated_at: r.updated_at,
    }));

    const payload = { items, total, page, size };
    await setCachedJson(cacheKey, payload);
    return NextResponse.json(payload);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
