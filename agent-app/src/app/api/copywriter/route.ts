import { NextRequest } from "next/server";

const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const userId = req.headers.get("x-user-id") || "anonymous";
  const userRole = req.headers.get("x-user-role") || "purchaser";

  const resp = await fetch(`${LANGGRAPH_URL}/copywriter`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-user-id": userId,
      "x-user-role": userRole,
    },
    body: JSON.stringify({
      product_data: body.product_data,
      platform: body.platform || "小红书",
      style: body.style || "简洁种草",
      word_count: body.word_count || "中",
      focus: body.focus || "性价比",
      emoji: body.emoji !== false,
      hashtag: body.hashtag || "auto",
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
