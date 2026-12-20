import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

function getUserId(req: NextRequest): bigint {
  return BigInt(req.headers.get("x-user-id") || "0");
}

export async function GET(req: NextRequest) {
  const userId = getUserId(req);
  const favs = await prisma.favorite.findMany({
    where: { userId },
    select: { id: true, productId: true, platformProductId: true },
  });
  const map: Record<string, number> = {};
  for (const f of favs) {
    map[String(f.platformProductId || f.productId)] = Number(f.id);
  }
  return NextResponse.json({ map });
}
