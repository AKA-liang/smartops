import { NextRequest, NextResponse } from "next/server";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET(req: NextRequest) {
  const q = req.nextUrl.searchParams.get("q") || "";
  const mode = req.nextUrl.searchParams.get("mode") || "name";
  const limit = req.nextUrl.searchParams.get("limit") || "20";
  const resp = await fetch(`${LANGGRAPH}/products/search?q=${encodeURIComponent(q)}&mode=${mode}&limit=${limit}`);
  const data = await resp.json();
  return NextResponse.json(data);
}
