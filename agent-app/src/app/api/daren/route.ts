import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

function isAdmin(req: NextRequest): boolean {
  const role = req.headers.get("x-user-role");
  return role === "admin" || role === "superadmin";
}

function parseJson<T>(value: unknown, fallback: T): T {
  if (value == null) return fallback;
  if (typeof value !== "string") return value as T;
  try {
    return JSON.parse(value) as T;
  } catch {
    return fallback;
  }
}

function normalizeProductIds(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const raw of value) {
    const text = String(raw || "").trim();
    if (!text || seen.has(text)) continue;
    seen.add(text);
    result.push(text);
  }
  return result;
}

function normalizeCategories(value: unknown) {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === "string") return { category: item.trim(), weight: 1 };
      if (item && typeof item === "object" && "category" in item) {
        return { category: String((item as { category?: unknown }).category || "").trim(), weight: 1 };
      }
      return null;
    })
    .filter((item): item is { category: string; weight: number } => Boolean(item?.category));
}

export async function GET(req: NextRequest) {
  const userId = getUserId(req);
  const admin = isAdmin(req);
  const url = new URL(req.url);
  const q = url.searchParams.get("q") || "";
  const where: Record<string, unknown> = { status: 1 };
  if (q) {
    where.OR = [
      { name: { contains: q } },
      { douyinId: { contains: q } },
    ];
  }
  const items = await prisma.darenProfile.findMany({ where, orderBy: { updatedAt: "desc" } });
  return NextResponse.json(items.map((i) => ({
    id: Number(i.id),
    name: i.name,
    platform: i.platform,
    followerCount: Number(i.followerCount),
    minCommissionRate: Number(i.minCommissionRate),
    preferredCategories: parseJson(i.preferredCategories, []),
    priceRange: parseJson(i.priceRange, {}),
    historicalProductIds: parseJson(i.historicalProductIds, []),
    notes: i.notes,
    createdAt: i.createdAt,
    updatedAt: i.updatedAt,
    ownerUserId: i.ownerUserId != null ? Number(i.ownerUserId) : null,
    douyinId: i.douyinId,
    contactPhone: i.contactPhone,
    contactWechat: i.contactWechat,
    contactSource: i.contactSource,
    contactNote: i.contactNote,
    lastContactedAt: i.lastContactedAt,
    canEdit: admin || i.ownerUserId === userId,
  })));
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const body = await req.json();
  const name = String(body.name || "").trim();
  if (!name) return NextResponse.json({ error: "达人名称不能为空" }, { status: 400 });
  try {
    const item = await prisma.darenProfile.create({
      data: {
        name,
        platform: body.platform || "抖音",
        followerCount: BigInt(body.followerCount || 0),
        minCommissionRate: body.minCommissionRate || 5,
        preferredCategories: JSON.stringify(normalizeCategories(body.preferredCategories)),
        priceRange: JSON.stringify(body.priceRange || {}),
        historicalProductIds: JSON.stringify(normalizeProductIds(body.historicalProductIds)),
        notes: body.notes || "",
        ownerUserId: userId,
        douyinId: body.douyinId || null,
        contactPhone: body.contactPhone || null,
        contactWechat: body.contactWechat || null,
        contactSource: body.contactSource || null,
        contactNote: body.contactNote || null,
      },
    });
    return NextResponse.json({ id: Number(item.id), name: item.name });
  } catch (e) {
    return NextResponse.json({ error: e instanceof Error ? e.message : "创建失败" }, { status: 500 });
  }
}

export async function PUT(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const admin = isAdmin(req);
  const body = await req.json();

  const existing = await prisma.darenProfile.findFirst({
    where: { id: BigInt(body.id), status: 1 },
  });
  if (!existing) {
    return NextResponse.json({ error: "达人不存在或已删除" }, { status: 404 });
  }
  if (!admin && existing.ownerUserId !== userId) {
    return NextResponse.json({ error: "只能修改自己维护的达人" }, { status: 403 });
  }

  const data: Record<string, unknown> = {};
  if (body.name !== undefined) data.name = String(body.name || "").trim();
  if (body.platform !== undefined) data.platform = body.platform || "抖音";
  if (body.followerCount !== undefined) data.followerCount = BigInt(body.followerCount);
  if (body.minCommissionRate !== undefined) data.minCommissionRate = body.minCommissionRate;
  if (body.preferredCategories !== undefined) data.preferredCategories = JSON.stringify(normalizeCategories(body.preferredCategories));
  if (body.priceRange !== undefined) data.priceRange = JSON.stringify(body.priceRange || {});
  if (body.historicalProductIds !== undefined) data.historicalProductIds = JSON.stringify(normalizeProductIds(body.historicalProductIds));
  if (body.notes !== undefined) data.notes = body.notes || "";
  if (body.douyinId !== undefined) data.douyinId = body.douyinId || null;
  if (body.contactPhone !== undefined) data.contactPhone = body.contactPhone || null;
  if (body.contactWechat !== undefined) data.contactWechat = body.contactWechat || null;
  if (body.contactSource !== undefined) data.contactSource = body.contactSource || null;
  if (body.contactNote !== undefined) data.contactNote = body.contactNote || null;
  if (body.lastContactedAt !== undefined) data.lastContactedAt = body.lastContactedAt ? new Date(body.lastContactedAt) : null;
  if (existing.ownerUserId == null && admin) data.ownerUserId = userId;

  await prisma.darenProfile.updateMany({ where: { id: BigInt(body.id) }, data });
  return NextResponse.json({ ok: true });
}

export async function DELETE(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const admin = isAdmin(req);
  const url = new URL(req.url);
  const id = url.searchParams.get("id");
  if (!id) return NextResponse.json({ error: "缺少达人 ID" }, { status: 400 });

  const existing = await prisma.darenProfile.findFirst({
    where: { id: BigInt(id), status: 1 },
  });
  if (!existing) {
    return NextResponse.json({ error: "达人不存在或已删除" }, { status: 404 });
  }
  if (!admin && existing.ownerUserId !== userId) {
    return NextResponse.json({ error: "只能删除自己维护的达人" }, { status: 403 });
  }

  await prisma.darenProfile.update({
    where: { id: BigInt(id) },
    data: { status: 0 },
  });
  return NextResponse.json({ ok: true });
}
