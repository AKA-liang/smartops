import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

const ALLOWED_SORTS: Record<string, string> = {
  rank: "`rank` ASC",
  amount_30_cmm: "amount_30_cmm DESC",
  volume_30_cmm: "volume_30_cmm DESC",
  product_num: "product_num DESC",
  author_count_30: "author_count_30 DESC",
  aweme_count_30: "aweme_count_30 DESC",
  live_count_30: "live_count_30 DESC",
};

const OFFICIAL_CATEGORY_EXPR =
  "COALESCE(NULLIF(official_category_name, ''), NULLIF(official_category_id, ''), '-')";

function boolParam(url: URL, name: string): boolean {
  const value = url.searchParams.get(name);
  return value === "1" || value === "true" || value === "yes";
}

export async function GET(req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:shop", req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const url = new URL(req.url);
    let date = url.searchParams.get("date") || "";
    const dateScope = url.searchParams.get("date_scope") === "all" ? "all" : "selected";
    const includeHistory = boolParam(url, "include_history");
    const officialCategory = url.searchParams.get("category") || url.searchParams.get("official_category") || "";
    const sort = url.searchParams.get("sort") || "rank";
    const search = url.searchParams.get("search") || "";
    const page = Math.max(1, parseInt(url.searchParams.get("page") || "1"));
    const size = Math.min(100, Math.max(1, parseInt(url.searchParams.get("size") || "20")));

    if (dateScope !== "all" && !date) {
      const [dateRows] = (await chanmamaPool.query(
        "SELECT DATE_FORMAT(MAX(rank_date), '%Y-%m-%d') AS d FROM chanmama_shop_clean_rank"
      )) as any;
      date = dateRows[0]?.d || "";
    }

    if (dateScope !== "all" && !date) {
      const payload = { items: [], total: 0, page, size, date: "" };
      await setCachedJson(cacheKey, payload);
      return NextResponse.json(payload);
    }

    const orderClause = ALLOWED_SORTS[sort] || ALLOWED_SORTS.rank;
    const conditions: string[] = [];
    const params: any[] = [];
    if (dateScope !== "all") {
      conditions.push("rank_date = ?");
      params.push(date);
    }
    if (officialCategory) {
      conditions.push(`${OFFICIAL_CATEGORY_EXPR} = ?`);
      params.push(officialCategory);
    }
    if (search) {
      conditions.push("(shop_name LIKE ? OR shop_id LIKE ?)");
      params.push(`%${search}%`, `%${search}%`);
    }
    if (boolParam(url, "has_amount")) conditions.push("amount_30_cmm > 0");
    if (boolParam(url, "has_volume")) conditions.push("volume_30_cmm > 0");
    if (boolParam(url, "has_product")) conditions.push("product_num > 0");
    if (boolParam(url, "has_author")) conditions.push("author_count_30 > 0");
    if (boolParam(url, "has_live")) conditions.push("live_count_30 > 0");
    if (boolParam(url, "top100")) conditions.push("`rank` BETWEEN 1 AND 100");

    const where = conditions.length ? conditions.join(" AND ") : "1=1";
    const offset = (page - 1) * size;
    const baseSelect = `SELECT id, DATE_FORMAT(rank_date, '%Y-%m-%d') AS rank_date, \`rank\`, shop_id, shop_name, shop_icon,
              official_category_id, official_category_name, official_category_share, matched_business_groups,
              category_source, category_confidence, category_version,
              amount_30_cmm, volume_30_cmm, product_num, author_count_30, aweme_count_30, live_count_30, created_at,
              DATE_FORMAT(MAX(rank_date) OVER (PARTITION BY shop_id), '%Y-%m-%d') AS latest_rank_date,
              COUNT(*) OVER (PARTITION BY shop_id) AS date_count,
              ROW_NUMBER() OVER (PARTITION BY shop_id ORDER BY rank_date DESC, \`rank\` ASC, id DESC) AS latest_row
       FROM chanmama_shop_clean_rank
       WHERE ${where}`;
    const finalWhere = dateScope === "all" && !includeHistory ? "latest_row = 1" : "1=1";
    const [countRows] = (await chanmamaPool.query(`SELECT COUNT(*) AS total FROM (${baseSelect}) ranked WHERE ${finalWhere}`, params)) as any;
    const [rows] = await chanmamaPool.query(
      `SELECT *
       FROM (${baseSelect}) ranked
       WHERE ${finalWhere}
       ORDER BY ${orderClause}
       LIMIT ? OFFSET ?`,
      [...params, size, offset]
    );

    const payload = { items: rows, total: Number(countRows[0].total), page, size, date };
    await setCachedJson(cacheKey, payload);
    return NextResponse.json(payload);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
