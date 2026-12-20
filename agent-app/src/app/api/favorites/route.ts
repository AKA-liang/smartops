import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

function getUserId(req: NextRequest): bigint {
  return BigInt(req.headers.get("x-user-id") || "0");
}

async function resolveProductIdentity(productId: string, sourceRowId: number | null) {
  if (!productId || sourceRowId) return { platformProductId: productId, sourceRowId };
  const resp = await fetch(`${LANGGRAPH}/product/${encodeURIComponent(productId)}`, {
    method: "GET",
    headers: { "Content-Type": "application/json" },
    signal: AbortSignal.timeout(15000),
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const detail = data?.detail;
    const message = typeof detail === "string" ? detail : detail?.message || data?.error || "商品 ID 无法解析";
    throw new Error(message);
  }
  return {
    platformProductId: String(data?.product_id || productId),
    sourceRowId: Number(data?.source_row_id || 0) || null,
  };
}

function serializeFav(fav: Record<string, unknown>) {
  const platformProductId = fav.platformProductId ? String(fav.platformProductId) : null;
  return {
    ...fav,
    id: Number(fav.id),
    userId: Number(fav.userId),
    productId: platformProductId || String(fav.productId || ""),
    platformProductId,
    sourceRowId: fav.sourceRowId != null ? Number(fav.sourceRowId) : (fav.productId != null ? Number(fav.productId) : null),
    priceAtTime: fav.priceAtTime != null ? Number(fav.priceAtTime) : null,
    commissionAtTime: fav.commissionAtTime != null ? Number(fav.commissionAtTime) : null,
  };
}

export async function GET(req: NextRequest) {
  const userId = getUserId(req);
  const url = new URL(req.url);
  const search = url.searchParams.get("search") || "";
  const status = url.searchParams.get("status") || "";
  const tag = url.searchParams.get("tag") || "";

  const where: Record<string, unknown> = { userId };
  if (status) where.status = status;
  if (search) {
    where.OR = [
      { productName: { contains: search } },
      { platformProductId: { contains: search } },
    ];
  }
  if (tag) where.tags = { contains: tag };

  const [items, total] = await Promise.all([
    prisma.favorite.findMany({ where, orderBy: { createdAt: "desc" }, take: 100 }),
    prisma.favorite.count({ where }),
  ]);

  return NextResponse.json({ items: items.map(serializeFav), total });
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  const body = await req.json();

  let platformProductId = String(body.product_id || "").trim();
  let sourceRowId = Number(body.source_row_id || 0) || null;

  const existing = await prisma.favorite.findFirst({
    where: platformProductId
      ? { userId, platformProductId }
      : { userId, productId: sourceRowId || 0 },
  });
  if (existing) {
    return NextResponse.json(serializeFav(existing));
  }

  if (platformProductId && !sourceRowId) {
    try {
      const resolved = await resolveProductIdentity(platformProductId, sourceRowId);
      platformProductId = resolved.platformProductId;
      sourceRowId = resolved.sourceRowId;
      const resolvedExisting = await prisma.favorite.findFirst({ where: { userId, platformProductId } });
      if (resolvedExisting) return NextResponse.json(serializeFav(resolvedExisting));
    } catch (e) {
      return NextResponse.json({ error: e instanceof Error ? e.message : "商品 ID 无法解析" }, { status: 422 });
    }
  }

  if (platformProductId && !sourceRowId) {
    return NextResponse.json({ error: "商品 ID 无法解析到云库记录" }, { status: 422 });
  }

  const legacyProductId = sourceRowId || 0;

  const fav = await prisma.favorite.create({
    data: {
      userId,
      productId: legacyProductId,
      platformProductId: platformProductId || undefined,
      sourceRowId: sourceRowId || undefined,
      productName: body.product_name || "",
      categoryName: body.category_name || "",
      priceAtTime: body.price != null ? body.price : undefined,
      commissionAtTime: body.commission != null ? body.commission : undefined,
      salesAtTime: body.sales != null ? body.sales : undefined,
      imageUrl: body.image_url || undefined,
      tags: JSON.stringify(body.tags || []),
      status: body.status || "待联系",
      notes: body.notes || "",
    },
  });
  return NextResponse.json(serializeFav(fav));
}

export async function DELETE(req: NextRequest) {
  const userId = getUserId(req);

  const url = new URL(req.url);
  const idParam = url.searchParams.get("id");
  if (idParam) {
    await prisma.favorite.deleteMany({ where: { id: Number(idParam), userId } });
    return NextResponse.json({ ok: true });
  }

  const body = await req.json();
  if (body.ids?.length) {
    await prisma.favorite.deleteMany({ where: { id: { in: body.ids }, userId } });
    return NextResponse.json({ ok: true, deleted: body.ids.length });
  }
  return NextResponse.json({ error: "No ids provided" }, { status: 400 });
}

export async function PUT(req: NextRequest) {
  const userId = getUserId(req);
  const body = await req.json();

  const data: Record<string, unknown> = {};
  if (body.tags !== undefined) data.tags = JSON.stringify(body.tags);
  if (body.status) data.status = body.status;
  if (body.notes !== undefined) data.notes = body.notes;

  const fav = await prisma.favorite.updateMany({
    where: { id: body.id, userId },
    data,
  });
  return NextResponse.json({ ok: true, updated: fav.count });
}
