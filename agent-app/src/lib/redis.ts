import Redis from "ioredis";

let client: Redis | null = null;

export function getRedisClient(): Redis | null {
  if (client) return client;
  try {
    const url = process.env.REDIS_URL || "redis://127.0.0.1:6379";
    client = new Redis(url, { lazyConnect: true, maxRetriesPerRequest: 1, retryStrategy: () => null });
    return client;
  } catch {
    return null;
  }
}
