import { NextResponse } from "next/server";

const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET() {
  try {
    const resp = await fetch(`${LANGGRAPH_URL}/admin/dashboard`, { cache: "no-store" });
    if (!resp.ok) {
      return NextResponse.json(
        { error: await resp.text() },
        { status: resp.status }
      );
    }
    return NextResponse.json(await resp.json());
  } catch (e: any) {
    return NextResponse.json({ error: e.message }, { status: 502 });
  }
}
