import { NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export const dynamic = "force-dynamic";

type BroadcastRow = {
  id: bigint;
  title: string;
  content: string;
  severity: string;
  displayMode: string;
  requireConfirm: number | boolean;
  startsAt: Date | null;
  endsAt: Date | null;
  updatedAt: Date;
};

function serialize(row: BroadcastRow) {
  return {
    id: String(row.id),
    title: row.title,
    content: row.content,
    severity: row.severity,
    displayMode: row.displayMode,
    requireConfirm: Boolean(row.requireConfirm),
    startsAt: row.startsAt?.toISOString() ?? null,
    endsAt: row.endsAt?.toISOString() ?? null,
    updatedAt: row.updatedAt?.toISOString() ?? null,
  };
}

export async function GET() {
  try {
    const rows = await prisma.$queryRaw<BroadcastRow[]>`
      SELECT id, title, content, severity, displayMode, requireConfirm, startsAt, endsAt, updatedAt
      FROM SystemBroadcast
      WHERE status = 'active'
        AND (startsAt IS NULL OR startsAt <= NOW())
        AND (endsAt IS NULL OR endsAt > NOW())
      ORDER BY severity = 'critical' DESC, updatedAt DESC
      LIMIT 3
    `;
    return NextResponse.json({ items: rows.map(serialize) });
  } catch {
    return NextResponse.json({ items: [] });
  }
}
