import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";

export async function GET(req: NextRequest) {
  try {
    const url = new URL(req.url);
    let date = url.searchParams.get("date") || "";
    if (!date) {
      const [dateRows] = (await chanmamaPool.query(
        "SELECT DATE_FORMAT(MAX(rank_date), '%Y-%m-%d') AS d FROM chanmama_live_rank"
      )) as any;
      date = dateRows[0]?.d || "";
    }

    if (!date) return NextResponse.json({ total_lives: 0, total_groups: 0, total_amount: 0, total_volume: 0, top_group: "" });

    const [rows] = (await chanmamaPool.query(
      `SELECT COUNT(*) AS total_lives,
              COUNT(DISTINCT category_group) AS total_groups,
              COALESCE(SUM(sales_amount), 0) AS total_amount,
              COALESCE(SUM(sales_volume), 0) AS total_volume
       FROM chanmama_live_rank
       WHERE rank_date = ?`,
      [date]
    )) as any;
    const [top] = (await chanmamaPool.query(
      `SELECT category_group, COALESCE(SUM(sales_amount), 0) AS amount
       FROM chanmama_live_rank
       WHERE rank_date = ?
       GROUP BY category_group
       ORDER BY amount DESC
       LIMIT 1`,
      [date]
    )) as any;
    return NextResponse.json({
      total_lives: Number(rows[0].total_lives),
      total_groups: Number(rows[0].total_groups),
      total_amount: Number(rows[0].total_amount),
      total_volume: Number(rows[0].total_volume),
      top_group: top[0]?.category_group || "",
    });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
