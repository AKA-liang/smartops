import { NextRequest } from "next/server";

const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const userId = req.headers.get("x-user-id") || "anonymous";

  const resp = await fetch(`${LANGGRAPH_URL}/censor`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      text: body.text,
      mode: body.mode || "full",
      user_id: userId,
    }),
  });

  if (!resp.ok) {
    const text = await resp.text();
    return new Response(JSON.stringify({ error: text }), {
      status: resp.status,
      headers: { "Content-Type": "application/json" },
    });
  }

  const data = await resp.json();
  return new Response(JSON.stringify(data), {
    headers: { "Content-Type": "application/json" },
  });
}
