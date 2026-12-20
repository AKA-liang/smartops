import { NextRequest, NextResponse } from "next/server";
import { chanmamaPool } from "@/lib/chanmama-db";

export async function GET(req: NextRequest) {
  try {
    const url = new URL(req.url);
    const date = url.searchParams.get("date");
    if (!date) {
      return NextResponse.json({ error: "date is required" }, { status: 400 });
    }

    const [rows] = await chanmamaPool.query(
      "SELECT DISTINCT category FROM chanmama_product_rank WHERE rank_date = ? ORDER BY category",
      [date]
    );
    const categories = (rows as any[]).map((r) => r.category);
    return NextResponse.json({ categories });
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 500 });
  }
}
