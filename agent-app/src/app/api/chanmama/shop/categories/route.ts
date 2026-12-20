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
    if (!date) return NextResponse.json({ categories: [] });

    const [rows] = await chanmamaPool.query(
      `SELECT ${OFFICIAL_CATEGORY_EXPR} AS category
       FROM chanmama_shop_clean_rank
       WHERE rank_date = ?
       GROUP BY category
       ORDER BY category`,
      [date]
    );
    return NextResponse.json({ categories: (rows as any[]).map((r) => r.category).filter(Boolean) });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
