import { NextRequest, NextResponse } from "next/server";
import { hash } from "bcryptjs";
import { prisma } from "@/lib/prisma";

export async function PUT(req: NextRequest, { params }: { params: { id: string } }) {
  const data = await req.json();
  const id = BigInt(params.id);

  const updateData: Record<string, unknown> = {};
  if (data.displayName) updateData.displayName = data.displayName;
  if (data.role) updateData.role = data.role;
  if (data.password) {
    updateData.passwordHash = await hash(data.password, 12);
  }

  const user = await prisma.user.update({ where: { id }, data: updateData });
  return NextResponse.json({ id: String(user.id), username: user.username, displayName: user.displayName, role: user.role });
}

export async function DELETE(_req: NextRequest, { params }: { params: { id: string } }) {
  await prisma.user.update({
    where: { id: BigInt(params.id) },
    data: { deleted: true },
  });
  return NextResponse.json({ success: true });
}
