import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";

export async function GET(req: NextRequest) {
  try {
    const url = new URL(req.url);
    let date = url.searchParams.get("date") || "";
    if (!date) {
      const [dateRows] = (await chanmamaPool.query(
        "SELECT DATE_FORMAT(MAX(rank_date), '%Y-%m-%d') AS d FROM chanmama_aweme_rank"
      )) as any;
      date = dateRows[0]?.d || "";
    }

    if (!date) {
      return NextResponse.json({ total_awemes: 0, total_groups: 0, total_likes: 0, total_plays: 0, top_group: "", top_group_likes: 0 });
    }

    const [rows] = (await chanmamaPool.query(
      `SELECT
        COUNT(*) AS total_awemes,
        COUNT(DISTINCT category_group) AS total_groups,
        COALESCE(SUM(like_count), 0) AS total_likes,
        COALESCE(SUM(play_count), 0) AS total_plays
       FROM chanmama_aweme_rank
       WHERE rank_date = ?`,
      [date]
    )) as any;

    const [top] = (await chanmamaPool.query(
      `SELECT category_group, COALESCE(SUM(like_count), 0) AS likes
       FROM chanmama_aweme_rank
       WHERE rank_date = ?
       GROUP BY category_group
       ORDER BY likes DESC
       LIMIT 1`,
      [date]
    )) as any;

    return NextResponse.json({
      total_awemes: Number(rows[0].total_awemes),
      total_groups: Number(rows[0].total_groups),
      total_likes: Number(rows[0].total_likes),
      total_plays: Number(rows[0].total_plays),
      top_group: top[0]?.category_group || "",
      top_group_likes: Number(top[0]?.likes || 0),
    });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
