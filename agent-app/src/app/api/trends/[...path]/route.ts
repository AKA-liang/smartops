import { NextRequest, NextResponse } from "next/server";
import { getRedisClient } from "@/lib/redis";
import { DEFAULT_PAGE_CACHE_TTL_SECONDS, deleteCacheByPattern, getCachedJsonResponse, setCachedJson } from "@/lib/bff-cache";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";
const TREND_VERSION_KEY = "trends:cache:version";

async function getTrendCacheVersion(redis: ReturnType<typeof getRedisClient>) {
  if (!redis) return null;
  try {
    return (await redis.get(TREND_VERSION_KEY)) || "bootstrap";
  } catch {
    return "bootstrap";
  }
}

export async function GET(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/trends", "");
  const query = req.nextUrl.search;
  const url = `${LANGGRAPH}/trends${path}${query}`;

  const redis = getRedisClient();
  const cacheVersion = await getTrendCacheVersion(redis);
  const cacheKey = cacheVersion ? `bff:trends:${cacheVersion}:${path}${query}` : null;

  if (redis && cacheKey) {
    const cached = await getCachedJsonResponse(cacheKey, DEFAULT_PAGE_CACHE_TTL_SECONDS);
    if (cached) return cached;
  }

  try {
    const resp = await fetch(url);
    const data = await resp.json();

    if (redis && cacheKey && resp.ok) {
      await setCachedJson(cacheKey, data, DEFAULT_PAGE_CACHE_TTL_SECONDS);
    } else if (redis && !resp.ok) {
      try {
        const errorKey = cacheKey || `bff:trends:error:${path}${query}`;
        await redis.set(errorKey, JSON.stringify(data), "EX", 30);
      } catch { /* ignore */ }
    }

    return NextResponse.json(data, { status: resp.status });
  } catch {
    return NextResponse.json({ error: "Service unavailable" }, { status: 503 });
  }
}

export async function POST(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/trends", "");
  const query = req.nextUrl.search;
  const url = `${LANGGRAPH}/trends${path}${query}`;
  const body = await req.json().catch(() => ({}));
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (path === "/collect" && resp.ok) {
    await deleteCacheByPattern("bff:trends:*");
  }

  return NextResponse.json(await resp.json(), { status: resp.status });
}
