import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET(req: NextRequest) {
  const userId = req.headers.get("x-user-id");
  if (!userId) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const user = await prisma.user.findUnique({
    where: { id: BigInt(userId) },
    select: { id: true, username: true, displayName: true, role: true, deleted: true },
  });

  if (!user || (user as any).deleted) {
    return NextResponse.json({ error: "User not found" }, { status: 401 });
  }

  return NextResponse.json({
    id: String(user.id),
    username: user.username,
    displayName: user.displayName,
    role: user.role,
  });
}
