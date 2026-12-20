import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function PUT(req: NextRequest, { params }: { params: { id: string } }) {
  const data = await req.json();
  const id = BigInt(params.id);

  if (data.isActive) {
    await prisma.systemPrompt.updateMany({ data: { isActive: false } });
  }

  const updateData: Record<string, unknown> = {};
  if (data.name) updateData.name = data.name;
  if (data.content) updateData.content = data.content;
  if (data.isActive !== undefined) updateData.isActive = data.isActive;

  const prompt = await prisma.systemPrompt.update({ where: { id }, data: updateData });
  return NextResponse.json({ ...prompt, id: String(prompt.id) });
}
