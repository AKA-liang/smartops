import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function POST(req: NextRequest) {
  const userId = req.headers.get("x-user-id");
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const { module, action, detail } = await req.json();
  await prisma.userActivityLog.create({
    data: { userId: BigInt(userId), module: module || "", action: action || "", detail: (detail || "").slice(0, 500) },
  });
  return NextResponse.json({ ok: true });
}
