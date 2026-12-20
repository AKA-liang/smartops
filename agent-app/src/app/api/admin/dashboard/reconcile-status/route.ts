export const dynamic = 'force-dynamic';

import { NextResponse } from "next/server";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET() {
  const resp = await fetch(`${LANGGRAPH}/admin/dashboard/reconcile-status`);
  const data = await resp.json();
  return NextResponse.json(data);
}
