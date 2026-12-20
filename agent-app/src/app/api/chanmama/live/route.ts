import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

const ALLOWED_SORTS: Record<string, string> = {
  rank: "`rank` ASC",
  sales_amount: "sales_amount DESC",
  sales_volume: "sales_volume DESC",
  online_count: "online_count DESC",
  created_at: "created_at DESC",
};

function boolParam(url: URL, name: string): boolean {
  const value = url.searchParams.get(name);
  return value === "1" || value === "true" || value === "yes";
}

export async function GET(req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:live", req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const url = new URL(req.url);
    let date = url.searchParams.get("date") || "";
    const dateScope = url.searchParams.get("date_scope") === "all" ? "all" : "selected";
    const includeHistory = boolParam(url, "include_history");
    const categoryGroup = url.searchParams.get("category_group") || url.searchParams.get("category") || "";
    const sort = url.searchParams.get("sort") || "rank";
    const search = url.searchParams.get("search") || "";
    const page = Math.max(1, parseInt(url.searchParams.get("page") || "1"));
    const size = Math.min(100, Math.max(1, parseInt(url.searchParams.get("size") || "20")));

    if (dateScope !== "all" && !date) {
      const [dateRows] = (await chanmamaPool.query(
        "SELECT DATE_FORMAT(MAX(rank_date), '%Y-%m-%d') AS d FROM chanmama_live_rank"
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
    if (categoryGroup) {
      conditions.push("category_group = ?");
      params.push(categoryGroup);
    }
    if (search) {
      conditions.push("(title LIKE ? OR author_nickname LIKE ? OR shop_name LIKE ?)");
      params.push(`%${search}%`, `%${search}%`, `%${search}%`);
    }
    if (boolParam(url, "has_amount")) conditions.push("sales_amount > 0");
    if (boolParam(url, "has_volume")) conditions.push("sales_volume > 0");
    if (boolParam(url, "has_online")) conditions.push("online_count > 0");
    if (boolParam(url, "has_shop")) conditions.push("NULLIF(shop_id, '') IS NOT NULL");
    if (boolParam(url, "has_author")) conditions.push("NULLIF(author_id, '') IS NOT NULL");
    if (boolParam(url, "top100")) conditions.push("`rank` BETWEEN 1 AND 100");

    const where = conditions.length ? conditions.join(" AND ") : "1=1";
    const offset = (page - 1) * size;
    const baseSelect = `SELECT *,
          DATE_FORMAT(rank_date, '%Y-%m-%d') AS rank_date_fmt,
          DATE_FORMAT(MAX(rank_date) OVER (PARTITION BY room_id), '%Y-%m-%d') AS latest_rank_date,
          COUNT(*) OVER (PARTITION BY room_id) AS date_count,
          ROW_NUMBER() OVER (PARTITION BY room_id ORDER BY rank_date DESC, \`rank\` ASC, room_id DESC) AS latest_row
       FROM chanmama_live_rank
       WHERE ${where}`;
    const finalWhere = dateScope === "all" && !includeHistory ? "latest_row = 1" : "1=1";
    const [countRows] = (await chanmamaPool.query(`SELECT COUNT(*) AS total FROM (${baseSelect}) ranked WHERE ${finalWhere}`, params)) as any;
    const [rows] = await chanmamaPool.query(
      `SELECT * FROM (${baseSelect}) ranked WHERE ${finalWhere} ORDER BY ${orderClause} LIMIT ? OFFSET ?`,
      [...params, size, offset]
    );

    const items = (rows as any[]).map((row) => ({
      ...row,
      rank_date: row.rank_date_fmt || row.rank_date,
      date_count: Number(row.date_count || 1),
    }));
    const payload = { items, total: Number(countRows[0].total), page, size, date };
    await setCachedJson(cacheKey, payload);
    return NextResponse.json(payload);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
