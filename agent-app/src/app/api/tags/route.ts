import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

function serializeTag(tag: Record<string, unknown>) {
  return { ...tag, id: Number(tag.id), userId: Number(tag.userId) };
}

export async function GET(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const tags = await prisma.tag.findMany({ where: { userId }, orderBy: { name: "asc" } });
  return NextResponse.json(tags.map(serializeTag));
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const body = await req.json();
  const tag = await prisma.tag.create({
    data: { userId, name: body.name, color: body.color || "#6366f1" },
  });
  return NextResponse.json(serializeTag(tag));
}

export async function DELETE(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const url = new URL(req.url);
  const id = Number(url.searchParams.get("id"));
  await prisma.tag.deleteMany({ where: { id, userId } });
  return NextResponse.json({ ok: true });
}
