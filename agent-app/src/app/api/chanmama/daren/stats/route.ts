import { NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";

export async function GET() {
  try {
    const [rows] = (await chanmamaPool.query(
      `SELECT
        COUNT(*) AS total_daren,
        COALESCE(SUM(CASE WHEN gmv_30_num > 0 THEN 1 ELSE 0 END), 0) AS valid_gmv_daren,
        COALESCE(AVG(CASE WHEN gmv_30_num > 0 THEN gmv_30_num ELSE NULL END), 0) AS avg_gmv_30,
        COALESCE(SUM(CASE WHEN live_count_30 > 0 THEN 1 ELSE 0 END), 0) AS live_active_daren,
        DATE_FORMAT(MAX(updated_at), '%Y-%m-%d %H:%i:%s') AS latest_updated_at
       FROM chanmama_daren`
    )) as any;

    const [validGmvRows] = (await chanmamaPool.query(
      `SELECT gmv_30_num
       FROM chanmama_daren
       WHERE gmv_30_num > 0
       ORDER BY gmv_30_num ASC`
    )) as any;
    const validGmvs = (validGmvRows as any[]).map((r) => Number(r.gmv_30_num)).filter((v) => v > 0);
    let medianGmv30 = 0;
    if (validGmvs.length) {
      const mid = Math.floor(validGmvs.length / 2);
      medianGmv30 = validGmvs.length % 2
        ? validGmvs[mid]
        : (validGmvs[mid - 1] + validGmvs[mid]) / 2;
    }

    return NextResponse.json({
      total_daren: Number(rows[0].total_daren),
      valid_gmv_daren: Number(rows[0].valid_gmv_daren),
      median_gmv_30: medianGmv30,
      avg_gmv_30: Number(rows[0].avg_gmv_30),
      live_active_daren: Number(rows[0].live_active_daren),
      latest_updated_at: rows[0].latest_updated_at || null,
    });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
