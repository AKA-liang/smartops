import { NextResponse } from "next/server";

const CHANMAMA_SYNC_URL = process.env.CHANMAMA_SYNC_URL || "http://localhost:8900";

export async function GET() {
  try {
    const resp = await fetch(`${CHANMAMA_SYNC_URL}/sync/status?limit=20`, {
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (!resp.ok) {
      return NextResponse.json({ error: `chanmama sync returned ${resp.status}` }, { status: 502 });
    }
    const data = await resp.json();
    return NextResponse.json(data);
  } catch (e: any) {
    return NextResponse.json({ error: e?.message || "chanmama sync unavailable" }, { status: 503 });
  }
}
