import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";

const OFFICIAL_CATEGORY_EXPR =
  "COALESCE(NULLIF(official_category_name, ''), NULLIF(official_category_id, ''), '-')";

export async function GET(req: NextRequest) {
  try {
    const url = new URL(req.url);
    let date = url.searchParams.get("date") || "";
    if (!date) {
      const [dateRows] = (await chanmamaPool.query(
        "SELECT DATE_FORMAT(MAX(rank_date), '%Y-%m-%d') AS d FROM chanmama_shop_clean_rank"
      )) as any;
      date = dateRows[0]?.d || "";
    }

    if (!date) return NextResponse.json({ total_shops: 0, total_groups: 0, total_amount_30: 0, total_volume_30: 0, top_group: "" });

    const [rows] = (await chanmamaPool.query(
      `SELECT COUNT(*) AS total_shops,
              COUNT(DISTINCT ${OFFICIAL_CATEGORY_EXPR}) AS total_groups,
              COALESCE(SUM(amount_30_cmm), 0) AS total_amount_30,
              COALESCE(SUM(volume_30_cmm), 0) AS total_volume_30
       FROM chanmama_shop_clean_rank
       WHERE rank_date = ?`,
      [date]
    )) as any;
    const [top] = (await chanmamaPool.query(
      `SELECT ${OFFICIAL_CATEGORY_EXPR} AS official_category, COALESCE(SUM(amount_30_cmm), 0) AS amount
       FROM chanmama_shop_clean_rank
       WHERE rank_date = ?
       GROUP BY official_category
       ORDER BY amount DESC
       LIMIT 1`,
      [date]
    )) as any;
    return NextResponse.json({
      total_shops: Number(rows[0].total_shops),
      total_groups: Number(rows[0].total_groups),
      total_amount_30: Number(rows[0].total_amount_30),
      total_volume_30: Number(rows[0].total_volume_30),
      top_group: top[0]?.official_category || "",
    });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
