import { NextRequest, NextResponse } from "next/server";
import { cachedJson, deleteCacheByPattern, DEFAULT_PAGE_CACHE_TTL_SECONDS } from "@/lib/bff-cache";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/daily-report", "");
  return cachedJson(
    req,
    "daily-report",
    async () => {
      try {
        const resp = await fetch(`${LANGGRAPH}/daily-report${path}${req.nextUrl.search}`);
        const data = await resp.json();
        return { data, status: resp.status };
      } catch {
        return { data: { error: "Service unavailable" }, status: 503 };
      }
    },
    { ttlSeconds: DEFAULT_PAGE_CACHE_TTL_SECONDS },
  );
}

export async function POST(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/daily-report", "");
  const userId = req.headers.get("x-user-id") || "anonymous";
  const userRole = req.headers.get("x-user-role") || "purchaser";
  const body = await req.text();
  const resp = await fetch(`${LANGGRAPH}/daily-report${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-user-id": userId,
      "x-user-role": userRole,
    },
    body: body || undefined,
  });

  if (path === "/generate" && resp.ok) {
    await deleteCacheByPattern("bff:daily-report:*");
  }

  return NextResponse.json(await resp.json(), { status: resp.status });
}
