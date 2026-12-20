import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

export async function GET(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const convs = await prisma.conversation.findMany({
    where: { userId, module: "chat", status: "active" },
    orderBy: { createdAt: "desc" },
    select: { id: true, sessionId: true, title: true, createdAt: true },
    take: 50,
  });
  return NextResponse.json(convs.map((c) => ({ ...c, id: String(c.id) })));
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const { title, session_id } = await req.json();
  const sessionId = session_id || crypto.randomUUID();
  const conv = await prisma.conversation.create({
    data: { userId, sessionId, title: title || "新对话" },
  });
  return NextResponse.json({ ...conv, id: String(conv.id), userId: String(conv.userId) });
}
