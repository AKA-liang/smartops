import { NextRequest } from "next/server";
import { cachedJson, DEFAULT_PAGE_CACHE_TTL_SECONDS, SAMPLE_REALTIME_CACHE_TTL_SECONDS } from "@/lib/bff-cache";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

function getTTL(pathname: string, req: NextRequest): number {
  if (pathname.startsWith("/sample") && req.nextUrl.searchParams.get("period") === "today") {
    return SAMPLE_REALTIME_CACHE_TTL_SECONDS;
  }
  return DEFAULT_PAGE_CACHE_TTL_SECONDS;
}

export async function GET(req: NextRequest) {
  const path = req.nextUrl.pathname.replace("/api/insights", "");
  const ttl = getTTL(path, req);

  return cachedJson(
    req,
    "insights",
    async () => {
      try {
        const upstreamUrl = new URL(`${LANGGRAPH}/insights${path}`);
        for (const [key, value] of req.nextUrl.searchParams.entries()) {
          if (key !== "refresh") upstreamUrl.searchParams.append(key, value);
        }
        const resp = await fetch(upstreamUrl, { signal: AbortSignal.timeout(15000) });
        const data = await resp.json();
        return { data, status: resp.status };
      } catch {
        return { data: { error: "Service unavailable" }, status: 503 };
      }
    },
    { ttlSeconds: ttl, ignoreSearchParams: ["refresh"] },
  );
}
