import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { normalizeProductName, formatDuplicateCandidate, serializeSelectionItem, SELECTION_STATUSES, SELECTION_SOURCES } from "@/lib/selection";

const LANGGRAPH = process.env.LANGGRAPH_URL || "http://localhost:8000";

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

function getUserRole(req: NextRequest): string {
  return req.headers.get("x-user-role") || "purchaser";
}

async function resolveProductIdentity(productId: string, sourceRowId: number | null) {
  if (!productId || sourceRowId) return { platformProductId: productId || null, sourceRowId };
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

export async function GET(req: NextRequest) {
  const url = new URL(req.url);
  const search = url.searchParams.get("search") || "";
  const status = url.searchParams.get("status") || "";
  const ownerUserId = url.searchParams.get("ownerUserId") || "";
  const category = url.searchParams.get("category") || "";
  const limit = Math.min(parseInt(url.searchParams.get("limit") || "20"), 100);
  const offset = Math.max(0, parseInt(url.searchParams.get("offset") || "0"));

  const where: Record<string, unknown> = {};
  if (status) where.status = status;
  if (ownerUserId) where.ownerUserId = BigInt(ownerUserId);
  if (category) where.categoryName = { contains: category };
  if (search) {
    where.OR = [
      { productName: { contains: search } },
      { shopName: { contains: search } },
    ];
  }

  const candidates = await prisma.selectionItem.findMany({
    where,
    select: {
      id: true,
      productId: true,
      platformProductId: true,
      shopName: true,
      normalizedName: true,
    },
    orderBy: [{ createdAt: "desc" }, { id: "desc" }],
  });
  const seen = new Set<string>();
  const dedupedIds: bigint[] = [];
  for (const candidate of candidates) {
    const key =
      candidate.platformProductId
        ? `platform:${candidate.platformProductId}`
        : candidate.productId > 0
          ? `source:${candidate.productId}`
        : candidate.shopName && candidate.normalizedName
          ? `fallback:${candidate.shopName}:${candidate.normalizedName}`
          : `record:${candidate.id}`;
    if (seen.has(key)) continue;
    seen.add(key);
    dedupedIds.push(candidate.id);
  }

  const pageIds = dedupedIds.slice(offset, offset + limit);
  const pageItems = pageIds.length
    ? await prisma.selectionItem.findMany({
        where: { id: { in: pageIds } },
        include: { owner: { select: { displayName: true } } },
      })
    : [];
  const itemById = new Map(pageItems.map((item) => [String(item.id), item]));
  const items = pageIds
    .map((id) => itemById.get(String(id)))
    .filter((item): item is NonNullable<typeof item> => Boolean(item));

  return NextResponse.json({
    items: items.map(serializeSelectionItem),
    total: dedupedIds.length,
    limit,
    offset,
  });
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const body = await req.json();

  if (body.status && !SELECTION_STATUSES.includes(body.status)) {
    return NextResponse.json({ error: "Invalid status" }, { status: 400 });
  }
  if (body.source && !SELECTION_SOURCES.includes(body.source)) {
    return NextResponse.json({ error: "Invalid source" }, { status: 400 });
  }

  let platformProductId = String(body.platformProductId || body.productId || "").trim() || null;
  let sourceRowId = Number(body.sourceRowId || body.source_row_id || 0) || null;
  if (platformProductId && !sourceRowId) {
    try {
      const resolved = await resolveProductIdentity(platformProductId, sourceRowId);
      platformProductId = resolved.platformProductId;
      sourceRowId = resolved.sourceRowId;
    } catch (e) {
      return NextResponse.json({ error: e instanceof Error ? e.message : "商品 ID 无法解析" }, { status: 422 });
    }
  }
  if (platformProductId && !sourceRowId) {
    return NextResponse.json({ error: "商品 ID 无法解析到云库记录" }, { status: 422 });
  }
  const productId = sourceRowId || 0;
  const normalizedName = normalizeProductName(body.productName || "");
  const requestedSource = body.source || "manual";

  // Check duplicates (return hints, not block)
  const duplicates: { exact: unknown[]; fuzzy: unknown[] } = { exact: [], fuzzy: [] };
  if (platformProductId) {
    const exactMatches = await prisma.selectionItem.findMany({
      where: { platformProductId },
      include: { owner: { select: { displayName: true } } },
      orderBy: [{ createdAt: "desc" }, { id: "desc" }],
    });
    duplicates.exact = exactMatches.map((m) => formatDuplicateCandidate(serializeSelectionItem(m) as Record<string, unknown>));
    if (exactMatches.length > 0) {
      return NextResponse.json({
        item: serializeSelectionItem(exactMatches[0]),
        duplicate: true,
        duplicates,
      });
    }
  }
  if (body.shopName && normalizedName) {
    const fuzzyMatches = await prisma.selectionItem.findMany({
      where: { shopName: body.shopName, normalizedName },
      include: { owner: { select: { displayName: true } } },
      orderBy: [{ createdAt: "desc" }, { id: "desc" }],
    });
    duplicates.fuzzy = fuzzyMatches.map((m) => formatDuplicateCandidate(serializeSelectionItem(m) as Record<string, unknown>));
    if (productId <= 0 && requestedSource === "manual" && fuzzyMatches.length > 0) {
      return NextResponse.json({
        item: serializeSelectionItem(fuzzyMatches[0]),
        duplicate: true,
        duplicates,
      });
    }
  }

  const item = await prisma.selectionItem.create({
    data: {
      productId,
      platformProductId,
      productName: body.productName || "",
      normalizedName,
      shopName: body.shopName || "",
      categoryName: body.categoryName || "",
      priceAtTime: body.priceAtTime ?? undefined,
      commissionAtTime: body.commissionAtTime ?? undefined,
      salesAtTime: body.salesAtTime ?? undefined,
      imageUrl: body.imageUrl || null,
      ownerUserId: userId,
      status: body.status || "pending",
      source: requestedSource,
      notes: body.notes || null,
    },
    include: { owner: { select: { displayName: true } } },
  });

  return NextResponse.json({
    item: serializeSelectionItem(item),
    duplicate: false,
    duplicates,
  }, { status: 201 });
}

export async function DELETE(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const userRole = getUserRole(req);
  const url = new URL(req.url);
  const idParam = url.searchParams.get("id");
  if (!idParam) {
    return NextResponse.json({ error: "id required" }, { status: 400 });
  }

  const id = BigInt(idParam);
  const item = await prisma.selectionItem.findUnique({ where: { id } });
  if (!item) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }
  if (item.ownerUserId !== userId && userRole !== "admin" && userRole !== "superadmin") {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  await prisma.selectionItem.delete({ where: { id } });
  return NextResponse.json({ ok: true });
}
