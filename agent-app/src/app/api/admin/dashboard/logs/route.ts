import { NextRequest, NextResponse } from "next/server";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET(req: NextRequest) {
  const url = new URL(req.url);
  const type = url.searchParams.get("type") || "sync";
  const limit = url.searchParams.get("limit") || "20";
  const resp = await fetch(`${LANGGRAPH}/admin/dashboard/logs?type=${type}&limit=${limit}`);
  const data = await resp.json();
  return NextResponse.json(data);
}
