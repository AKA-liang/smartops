import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { SELECTION_STATUSES } from "@/lib/selection";

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

function getUserRole(req: NextRequest): string {
  return req.headers.get("x-user-role") || "purchaser";
}

export async function PATCH(
  req: NextRequest,
  { params }: { params: { id: string } }
) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  const userRole = getUserRole(req);
  const id = BigInt(params.id);
  const body = await req.json();

  const item = await prisma.selectionItem.findUnique({ where: { id } });
  if (!item) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }
  if (item.ownerUserId !== userId && userRole !== "admin" && userRole !== "superadmin") {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  const data: Record<string, unknown> = {};
  if (body.status !== undefined) {
    if (!SELECTION_STATUSES.includes(body.status)) {
      return NextResponse.json({ error: "Invalid status" }, { status: 400 });
    }
    data.status = body.status;
  }
  if (body.ownerUserId !== undefined) data.ownerUserId = BigInt(body.ownerUserId);
  if (body.notes !== undefined) data.notes = body.notes;

  await prisma.selectionItem.update({
    where: { id },
    data,
  });

  return NextResponse.json({ ok: true });
}
