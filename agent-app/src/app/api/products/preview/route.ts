import { NextRequest, NextResponse } from "next/server";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  try {
    const body = await req.json().catch(() => ({}));
    const productIds = Array.isArray(body.product_ids)
      ? body.product_ids.map((id: unknown) => String(id).trim()).filter(Boolean)
      : [];

    const resp = await fetch(`${LANGGRAPH}/products/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_ids: productIds }),
    });
    const data = await resp.json().catch(() => ({}));
    return NextResponse.json(data, { status: resp.status });
  } catch (e: any) {
    return NextResponse.json({ error: e?.message || "preview failed" }, { status: 500 });
  }
}
