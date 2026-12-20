import { NextRequest, NextResponse } from "next/server";
import { cachedJson } from "@/lib/bff-cache";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/shops", "");
  const query = req.nextUrl.search;
  const url = `${LANGGRAPH}/shops${path}${query}`;

  return cachedJson(req, "shops", async () => {
    try {
      const resp = await fetch(url, { signal: AbortSignal.timeout(15000) });
      const data = await resp.json();
      return { data, status: resp.status };
    } catch {
      return { data: { error: "Service unavailable" }, status: 503 };
    }
  });
}

export async function POST(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/shops", "");
  const url = `${LANGGRAPH}/shops${path}`;

  try {
    const body = await req.json();
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(30000),
    });
    const data = await resp.json();
    return NextResponse.json(data, { status: resp.status });
  } catch {
    return NextResponse.json({ error: "Service unavailable" }, { status: 503 });
  }
}
