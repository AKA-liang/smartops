import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

export async function GET(req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:stats", req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const url = new URL(req.url);
    const date = url.searchParams.get("date");
    if (!date) {
      return NextResponse.json({ error: "date is required" }, { status: 400 });
    }

    const [rows] = (await chanmamaPool.query(
      `SELECT
        COUNT(*) AS total_products,
        COUNT(DISTINCT category) AS total_categories,
        COALESCE(SUM(day_amount), 0) AS total_day_sales,
        AVG(NULLIF(price, 0)) AS avg_price,
        SUM(CASE WHEN price > 0 THEN 1 ELSE 0 END) AS price_available_count,
        SUM(CASE WHEN day30_amount > 0 THEN 1 ELSE 0 END) AS day30_amount_available_count,
        SUM(CASE WHEN day_amount > 0 THEN 1 ELSE 0 END) AS day_amount_available_count,
        COALESCE(SUM(day30_volume), 0) AS total_day30_volume
      FROM chanmama_product_rank
      WHERE rank_date = ? AND \`rank\` <= 100`,
      [date]
    )) as any;

    const [top] = (await chanmamaPool.query(
      `SELECT category, COALESCE(SUM(day30_amount), 0) AS cat_total
       FROM chanmama_product_rank
       WHERE rank_date = ? AND \`rank\` <= 100
       GROUP BY category
       ORDER BY cat_total DESC
       LIMIT 1`,
      [date]
    )) as any;

    const stats = {
      total_products: Number(rows[0].total_products),
      total_categories: Number(rows[0].total_categories),
      total_day_sales: Number(rows[0].total_day_sales),
      avg_price: rows[0].avg_price == null ? null : Number(rows[0].avg_price),
      price_available_count: Number(rows[0].price_available_count || 0),
      day30_amount_available_count: Number(rows[0].day30_amount_available_count || 0),
      day_amount_available_count: Number(rows[0].day_amount_available_count || 0),
      total_day30_volume: Number(rows[0].total_day30_volume),
      top_category: top[0]?.category || "",
      top_category_amount: Number(top[0]?.cat_total || 0),
    };

    await setCachedJson(cacheKey, stats);
    return NextResponse.json(stats);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
