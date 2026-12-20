import { NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";

const OFFICIAL_CATEGORY_EXPR =
  "COALESCE(NULLIF(v11_category, ''), NULLIF(v7_category, ''), NULLIF(v6_category, ''))";

export async function GET() {
  try {
    const [rows] = await chanmamaPool.query(
      `SELECT ${OFFICIAL_CATEGORY_EXPR} AS category
       FROM chanmama_daren
       WHERE ${OFFICIAL_CATEGORY_EXPR} IS NOT NULL
       GROUP BY category
       ORDER BY category`
    );
    return NextResponse.json({ categories: (rows as any[]).map((r) => r.category).filter(Boolean) });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
