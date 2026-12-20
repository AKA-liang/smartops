import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";
import { buildBffCacheKey, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

function yesterdayCst() {
  const cst = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Shanghai" }));
  cst.setDate(cst.getDate() - 1);
  const y = cst.getFullYear();
  const m = String(cst.getMonth() + 1).padStart(2, "0");
  const d = String(cst.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export async function GET(_req: NextRequest) {
  const cacheKey = buildBffCacheKey("chanmama:dates", _req);
  const cached = await getCachedJsonResponse(cacheKey);
  if (cached) return cached;

  try {
    const [rows] = await chanmamaPool.query(
      `SELECT DISTINCT d
       FROM (
         SELECT DATE_FORMAT(rank_date, '%Y-%m-%d') AS d FROM chanmama_product_rank
         UNION
         SELECT DATE_FORMAT(rank_date, '%Y-%m-%d') AS d FROM chanmama_aweme_rank
         UNION
         SELECT DATE_FORMAT(rank_date, '%Y-%m-%d') AS d FROM chanmama_shop_rank
         UNION
         SELECT DATE_FORMAT(rank_date, '%Y-%m-%d') AS d FROM chanmama_shop_clean_rank
         UNION
         SELECT DATE_FORMAT(rank_date, '%Y-%m-%d') AS d FROM chanmama_daren_snapshot
         UNION
         SELECT DATE_FORMAT(rank_date, '%Y-%m-%d') AS d FROM chanmama_live_rank
         UNION
         SELECT DATE_FORMAT(target_date, '%Y-%m-%d') AS d FROM chanmama_pipeline_run
       ) dates
       WHERE d IS NOT NULL
       ORDER BY d DESC
       LIMIT 30`
    );
    const targetDate = yesterdayCst();
    const dates = Array.from(new Set([targetDate, ...(rows as any[]).map((r) => r.d).filter(Boolean)])).sort().reverse();
    const payload = { dates, targetDate };
    await setCachedJson(cacheKey, payload);
    return NextResponse.json(payload);
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
