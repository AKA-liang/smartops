import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  const userId = req.headers.get("x-user-id");
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const record = await prisma.generationHistory.findUnique({
    where: { id: BigInt(params.id) },
  });

  if (!record || String(record.userId) !== userId) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  return NextResponse.json({
    id: String(record.id),
    userId: String(record.userId),
    module: record.module,
    productId: record.productId,
    productName: record.productName,
    params: record.params,
    content: record.content,
    priceAtTime: record.priceAtTime ? Number(record.priceAtTime) : null,
    durationMs: record.durationMs,
    status: record.status,
    createdAt: record.createdAt,
  });
}
