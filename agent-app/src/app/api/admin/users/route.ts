import { NextRequest, NextResponse } from "next/server";
import { hash } from "bcryptjs";
import { prisma } from "@/lib/prisma";

export async function GET() {
  const users = await prisma.user.findMany({
    where: { deleted: false },
    select: { id: true, username: true, displayName: true, role: true, createdAt: true },
    orderBy: { createdAt: "desc" },
  });
  return NextResponse.json(users.map((u) => ({ ...u, id: String(u.id) })));
}

export async function POST(req: NextRequest) {
  const { username, displayName, password, role } = await req.json();
  const passwordHash = await hash(password, 12);
  const user = await prisma.user.create({
    data: { username, displayName, passwordHash, role: role || "purchaser" },
  });
  return NextResponse.json({ id: String(user.id), username: user.username, displayName: user.displayName, role: user.role });
}
