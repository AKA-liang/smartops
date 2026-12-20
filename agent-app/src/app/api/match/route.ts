import { NextRequest } from "next/server";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const userId = req.headers.get("x-user-id") || "anonymous";
  const userRole = req.headers.get("x-user-role") || "purchaser";
  const resp = await fetch(`${process.env.LANGGRAPH_URL || "http://localhost:8000"}/match`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-user-id": userId,
      "x-user-role": userRole,
    },
    body: JSON.stringify(body),
  });
  return new Response(resp.body, {
    status: resp.status,
    headers: { "Content-Type": "application/json" },
  });
}