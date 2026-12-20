import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

async function checkOwnership(req: NextRequest, convId: string) {
  const userId = req.headers.get("x-user-id");
  if (!userId) return null;
  const conv = await prisma.conversation.findUnique({ where: { id: BigInt(convId) }, select: { userId: true } });
  if (!conv || String(conv.userId) !== userId) return null;
  return userId;
}

export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  const owner = await checkOwnership(req, params.id);
  if (!owner) return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  const messages = await prisma.message.findMany({
    where: { conversationId: BigInt(params.id) },
    orderBy: { createdAt: "asc" },
    select: { role: true, content: true, toolCalls: true, createdAt: true },
  });
  return NextResponse.json(messages);
}

export async function POST(req: NextRequest, { params }: { params: { id: string } }) {
  const owner = await checkOwnership(req, params.id);
  if (!owner) return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  const { messages } = await req.json();
  if (!messages || !messages.length) {
    return NextResponse.json({ success: true, count: 0 });
  }
  const data = messages.map((m: { role: string; content: string }) => ({
    conversationId: BigInt(params.id),
    role: m.role,
    content: m.content,
  }));
  await prisma.message.createMany({ data });
  return NextResponse.json({ success: true, count: messages.length });
}

export async function DELETE(req: NextRequest, { params }: { params: { id: string } }) {
  const owner = await checkOwnership(req, params.id);
  if (!owner) return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  await prisma.conversation.update({
    where: { id: BigInt(params.id) },
    data: { status: "archived" },
  });
  return NextResponse.json({ success: true });
}
