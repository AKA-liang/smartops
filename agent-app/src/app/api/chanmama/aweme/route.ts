import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

const ALLOWED_SORTS: Record<string, string> = {
  rank: "`rank` ASC",
  like_count: "like_count DESC",
  play_count: "play_count DESC",
  comment_count: "comment_count DESC",
  share_count: "share_count DESC",
  collect_count: "collect_count DESC",
  created_at: "created_at DESC",
};

function boolParam(url: URL, name: string): boolean {
  const value = url.searchParams.get(name);
  return value === "1" || value === "true" || value === "yes";
}

export async function GET(req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:aweme", req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const url = new URL(req.url);
    const date = url.searchParams.get("date") || "";
    const dateScope = url.searchParams.get("date_scope") === "all" ? "all" : "selected";
    const includeHistory = boolParam(url, "include_history");
    const categoryGroup = url.searchParams.get("category_group") || url.searchParams.get("category") || "";
    const sort = url.searchParams.get("sort") || "rank";
    const search = url.searchParams.get("search") || "";
    const authorId = url.searchParams.get("author_id") || "";
    const promotionId = url.searchParams.get("promotion_id") || "";
    const page = Math.max(1, parseInt(url.searchParams.get("page") || "1"));
    const size = Math.min(100, Math.max(1, parseInt(url.searchParams.get("size") || "20")));

    let rankDate = date;
    if (dateScope !== "all" && !rankDate) {
      const [dateRows] = (await chanmamaPool.query(
        "SELECT DATE_FORMAT(MAX(rank_date), '%Y-%m-%d') AS d FROM chanmama_aweme_rank"
      )) as any;
      rankDate = dateRows[0]?.d || "";
    }

    if (dateScope !== "all" && !rankDate) {
      const payload = { items: [], total: 0, page, size, date: "" };
      await setCachedJson(cacheKey, payload);
      return NextResponse.json(payload);
    }

    const orderClause = ALLOWED_SORTS[sort] || ALLOWED_SORTS.rank;
    const conditions: string[] = [];
    const params: any[] = [];

    if (dateScope !== "all") {
      conditions.push("rank_date = ?");
      params.push(rankDate);
    }

    if (categoryGroup) {
      conditions.push("category_group = ?");
      params.push(categoryGroup);
    }

    if (search) {
      conditions.push("(title LIKE ? OR author_nickname LIKE ? OR product_title LIKE ?)");
      params.push(`%${search}%`, `%${search}%`, `%${search}%`);
    }

    if (authorId) {
      conditions.push("author_id = ?");
      params.push(authorId);
    }

    if (promotionId) {
      conditions.push("product_promotion_id = ?");
      params.push(promotionId);
    }

    if (boolParam(url, "has_play")) conditions.push("play_count > 0");
    if (boolParam(url, "has_product")) conditions.push("NULLIF(product_promotion_id, '') IS NOT NULL");
    if (boolParam(url, "has_author")) conditions.push("NULLIF(author_id, '') IS NOT NULL");
    if (boolParam(url, "has_like")) conditions.push("like_count > 0");
    if (boolParam(url, "top100")) conditions.push("`rank` BETWEEN 1 AND 100");

    const where = conditions.length ? conditions.join(" AND ") : "1=1";
    const offset = (page - 1) * size;
    const baseSelect = `SELECT *,
          DATE_FORMAT(rank_date, '%Y-%m-%d') AS rank_date_fmt,
          DATE_FORMAT(MAX(rank_date) OVER (PARTITION BY aweme_id), '%Y-%m-%d') AS latest_rank_date,
          COUNT(*) OVER (PARTITION BY aweme_id) AS date_count,
          ROW_NUMBER() OVER (PARTITION BY aweme_id ORDER BY rank_date DESC, \`rank\` ASC, aweme_id DESC) AS latest_row
       FROM chanmama_aweme_rank
       WHERE ${where}`;
    const finalWhere = dateScope === "all" && !includeHistory ? "latest_row = 1" : "1=1";

    const [countRows] = (await chanmamaPool.query(
      `SELECT COUNT(*) AS total FROM (${baseSelect}) ranked WHERE ${finalWhere}`,
      params
    )) as any;
    const total = Number(countRows[0].total);

    const [rows] = (await chanmamaPool.query(
      `SELECT * FROM (${baseSelect}) ranked WHERE ${finalWhere} ORDER BY ${orderClause} LIMIT ? OFFSET ?`,
      [...params, size, offset]
    ));

    const items = (rows as any[]).map((r) => ({
      rank_date: r.rank_date_fmt || rankDate,
      latest_rank_date: r.latest_rank_date || r.rank_date_fmt || rankDate,
      date_count: Number(r.date_count || 1),
      category_group: r.category_group,
      category_source: r.category_source,
      category_confidence: Number(r.category_confidence),
      category_version: r.category_version,
      rank: r.rank,
      aweme_id: r.aweme_id,
      title: r.title,
      cover: r.cover,
      author_id: r.author_id,
      author_nickname: r.author_nickname,
      like_count: r.like_count,
      comment_count: r.comment_count,
      share_count: r.share_count,
      collect_count: r.collect_count,
      play_count: r.play_count,
      duration: r.duration,
      product_promotion_id: r.product_promotion_id,
      product_title: r.product_title,
      created_at: r.created_at,
    }));

    const payload = { items, total, page, size, date: rankDate };
    await setCachedJson(cacheKey, payload);
    return NextResponse.json(payload);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
