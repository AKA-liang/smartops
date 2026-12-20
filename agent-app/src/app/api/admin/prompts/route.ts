import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET() {
  const prompts = await prisma.systemPrompt.findMany({ orderBy: { createdAt: "desc" } });
  return NextResponse.json(prompts.map((p) => ({ ...p, id: String(p.id) })));
}

export async function POST(req: NextRequest) {
  const { name, content } = await req.json();
  await prisma.systemPrompt.updateMany({ data: { isActive: false } });
  const prompt = await prisma.systemPrompt.create({ data: { name, content, isActive: true } });
  return NextResponse.json({ ...prompt, id: String(prompt.id) });
}
