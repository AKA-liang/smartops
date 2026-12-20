import { NextRequest, NextResponse } from "next/server";
const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const op = req.nextUrl.pathname.split("/").pop();
  const resp = await fetch(`${LANGGRAPH_URL}/admin/dashboard/${op}`, { method: "POST" });
  if (!resp.ok) return NextResponse.json({ error: await resp.text() }, { status: resp.status });
  return NextResponse.json(await resp.json());
}
