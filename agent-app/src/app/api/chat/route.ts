import { NextRequest } from "next/server";

const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const userId = req.headers.get("x-user-id") || "anonymous";
  const userRole = req.headers.get("x-user-role") || "purchaser";

  const resp = await fetch(`${LANGGRAPH_URL}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message: body.message,
      session_id: body.session_id || null,
      user_id: userId,
      user_role: userRole,
    }),
  });

  if (!resp.ok) {
    const text = await resp.text();
    return new Response(JSON.stringify({ error: text }), {
      status: resp.status,
      headers: { "Content-Type": "application/json" },
    });
  }

  return new Response(resp.body, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      Connection: "keep-alive",
    },
  });
}
