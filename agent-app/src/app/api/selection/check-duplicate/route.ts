import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { normalizeProductName, formatDuplicateCandidate, serializeSelectionItem } from "@/lib/selection";

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const body = await req.json();
  const { productId, productName, shopName } = body || {};

  const exact: unknown[] = [];
  const fuzzy: unknown[] = [];

  if (productId) {
    const exactMatches = await prisma.selectionItem.findMany({
      where: { platformProductId: String(productId) },
      include: { owner: { select: { displayName: true } } },
      orderBy: { createdAt: "desc" },
    });
    exact.push(
      ...exactMatches.map((m) =>
        formatDuplicateCandidate(serializeSelectionItem(m) as Record<string, unknown>)
      )
    );
  }

  if (productName && shopName) {
    const normalized = normalizeProductName(productName);
    const fuzzyMatches = await prisma.selectionItem.findMany({
      where: { shopName, normalizedName: normalized },
      include: { owner: { select: { displayName: true } } },
      orderBy: { createdAt: "desc" },
    });
    fuzzy.push(
      ...fuzzyMatches.map((m) =>
        formatDuplicateCandidate(serializeSelectionItem(m) as Record<string, unknown>)
      )
    );
  }

  return NextResponse.json({ exact, fuzzy });
}
