import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET(req: NextRequest) {
  const userId = req.headers.get("x-user-id");
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const url = new URL(req.url);
  const module = url.searchParams.get("module") || "";
  const q = (url.searchParams.get("q") || "").slice(0, 50);
  const page = Math.max(1, parseInt(url.searchParams.get("page") || "1"));
  const pageSize = Math.min(50, Math.max(1, parseInt(url.searchParams.get("pageSize") || "20")));

  if (!module || !["script", "copywriter", "compare"].includes(module)) {
    return NextResponse.json({ error: "module is required (script/copywriter/compare)" }, { status: 400 });
  }

  const where: Record<string, unknown> = {
    userId: BigInt(userId),
    module: module as any,
  };
  if (q) {
    where.productName = { contains: q };
  }

  const [items, total] = await Promise.all([
    prisma.generationHistory.findMany({
      where,
      orderBy: { createdAt: "desc" },
      skip: (page - 1) * pageSize,
      take: pageSize,
      select: {
        id: true, module: true, productId: true, productName: true,
        params: true, durationMs: true, priceAtTime: true, status: true, createdAt: true,
      },
    }),
    prisma.generationHistory.count({ where }),
  ]);

  return NextResponse.json({
    items: items.map((i) => ({
      id: String(i.id),
      module: i.module,
      productId: i.productId,
      productName: i.productName,
      params: i.params,
      durationMs: i.durationMs,
      priceAtTime: i.priceAtTime ? Number(i.priceAtTime) : null,
      status: i.status,
      createdAt: i.createdAt,
    })),
    total,
    page,
    pageSize,
  });
}

export async function DELETE(req: NextRequest) {
  const userId = req.headers.get("x-user-id");
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const url = new URL(req.url);
  const id = url.searchParams.get("id");
  if (!id) return NextResponse.json({ error: "id is required" }, { status: 400 });

  const result = await prisma.generationHistory.deleteMany({
    where: { id: BigInt(id), userId: BigInt(userId) },
  });

  return NextResponse.json({ ok: true, deleted: result.count });
}
