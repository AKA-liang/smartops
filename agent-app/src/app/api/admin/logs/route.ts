import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET(req: NextRequest) {
  const url = new URL(req.url);
  const type = url.searchParams.get("type") || "tools";
  const days = parseInt(url.searchParams.get("days") || "7");
  const since = new Date(Date.now() - days * 86400 * 1000);

  if (type === "costs") {
    const logs = await prisma.apiCostLog.findMany({
      where: { createdAt: { gte: since } },
      orderBy: { createdAt: "desc" },
      take: 200,
    });
    return NextResponse.json(logs.map((l) => ({
      ...l,
      id: String(l.id),
      userId: String(l.userId),
      sessionId: l.sessionId || "",
      costCny: Number(l.costCny),
    })));
  }

  const logs = await prisma.toolAuditLog.findMany({
    where: { createdAt: { gte: since } },
    orderBy: { createdAt: "desc" },
    take: 200,
  });
  return NextResponse.json(logs.map((l) => ({
    ...l,
    id: String(l.id),
    userId: String(l.userId),
    sessionId: l.sessionId || "",
    responseStatus: l.responseStatus || "",
  })));
}
