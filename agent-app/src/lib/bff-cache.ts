import { NextRequest, NextResponse } from "next/server";
import { getRedisClient } from "@/lib/redis";

export const DEFAULT_PAGE_CACHE_TTL_SECONDS = 900;
export const SAMPLE_REALTIME_CACHE_TTL_SECONDS = 10800;

type CacheOptions = {
  ttlSeconds?: number;
  keyParts?: Array<string | number | null | undefined>;
  ignoreSearchParams?: string[];
};

function normalizeSearch(req: NextRequest, ignore: string[] = []) {
  const params = new URLSearchParams(req.nextUrl.searchParams);
  for (const key of ignore) params.delete(key);
  params.sort();
  const query = params.toString();
  return query ? `?${query}` : "";
}

function safeKeyPart(value: string | number | null | undefined) {
  return encodeURIComponent(String(value ?? ""));
}

export function buildBffCacheKey(prefix: string, req: NextRequest, options: CacheOptions = {}) {
  const path = req.nextUrl.pathname.replace(/^\/api/, "");
  const query = normalizeSearch(req, options.ignoreSearchParams);
  const extra = (options.keyParts || []).map(safeKeyPart).join(":");
  return `bff:${prefix}:${extra ? `${extra}:` : ""}${path}${query}`;
}

export async function getCachedJsonResponse(cacheKey: string, ttlSeconds = DEFAULT_PAGE_CACHE_TTL_SECONDS) {
  const redis = getRedisClient();
  if (!redis) return null;
  try {
    const cached = await redis.get(cacheKey);
    if (!cached) return null;
    await redis.expire(cacheKey, ttlSeconds);
    const response = NextResponse.json(JSON.parse(cached));
    response.headers.set("X-SmartOps-Cache", "HIT");
    response.headers.set("X-SmartOps-Cache-TTL", String(ttlSeconds));
    return response;
  } catch {
    return null;
  }
}

export async function setCachedJson(cacheKey: string, data: unknown, ttlSeconds = DEFAULT_PAGE_CACHE_TTL_SECONDS) {
  const redis = getRedisClient();
  if (!redis) return;
  try {
    await redis.set(cacheKey, JSON.stringify(data), "EX", ttlSeconds);
  } catch {
    // Redis is an acceleration layer only.
  }
}

export async function deleteCacheByPattern(pattern: string) {
  const redis = getRedisClient();
  if (!redis) return;
  try {
    const keys = await redis.keys(pattern);
    if (keys.length > 0) await redis.del(...keys);
  } catch {
    // Best effort invalidation.
  }
}

export async function cachedJson<T>(
  req: NextRequest,
  prefix: string,
  fetcher: () => Promise<{ data: T; status?: number }>,
  options: CacheOptions = {},
) {
  const ttl = options.ttlSeconds ?? DEFAULT_PAGE_CACHE_TTL_SECONDS;
  const cacheKey = buildBffCacheKey(prefix, req, options);
  const forceRefresh = req.nextUrl.searchParams.get("refresh") === "1";

  if (!forceRefresh) {
    const cached = await getCachedJsonResponse(cacheKey, ttl);
    if (cached) return cached;
  }

  const result = await fetcher();
  const status = result.status ?? 200;
  if (status >= 200 && status < 300) {
    await setCachedJson(cacheKey, result.data, ttl);
  }
  const response = NextResponse.json(result.data, { status });
  response.headers.set("X-SmartOps-Cache", forceRefresh ? "REFRESH" : "MISS");
  response.headers.set("X-SmartOps-Cache-TTL", String(ttl));
  return response;
}
