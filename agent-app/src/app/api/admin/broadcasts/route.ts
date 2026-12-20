import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export const dynamic = "force-dynamic";

const SEVERITIES = new Set(["info", "maintenance", "critical"]);
const DISPLAY_MODES = new Set(["banner", "modal", "both"]);
const STATUSES = new Set(["draft", "active", "disabled"]);

type BroadcastRow = {
  id: bigint;
  title: string;
  content: string;
  severity: string;
  displayMode: string;
  status: string;
  requireConfirm: number | boolean;
  startsAt: Date | null;
  endsAt: Date | null;
  createdBy: bigint | null;
  createdAt: Date;
  updatedAt: Date;
};

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

function serialize(row: BroadcastRow) {
  return {
    id: String(row.id),
    title: row.title,
    content: row.content,
    severity: row.severity,
    displayMode: row.displayMode,
    status: row.status,
    requireConfirm: Boolean(row.requireConfirm),
    startsAt: row.startsAt?.toISOString() ?? null,
    endsAt: row.endsAt?.toISOString() ?? null,
    createdBy: row.createdBy != null ? String(row.createdBy) : null,
    createdAt: row.createdAt?.toISOString() ?? null,
    updatedAt: row.updatedAt?.toISOString() ?? null,
  };
}

function normalizeBody(body: Record<string, unknown>) {
  const title = String(body.title || "").trim();
  const content = String(body.content || "").trim();
  const severity = SEVERITIES.has(String(body.severity)) ? String(body.severity) : "info";
  const displayMode = DISPLAY_MODES.has(String(body.displayMode)) ? String(body.displayMode) : "banner";
  const status = STATUSES.has(String(body.status)) ? String(body.status) : "draft";
  const startsAt = body.startsAt ? new Date(String(body.startsAt)) : null;
  const endsAt = body.endsAt ? new Date(String(body.endsAt)) : null;
  const requireConfirm = Boolean(body.requireConfirm);
  if (!title) throw new Error("标题不能为空");
  if (!content) throw new Error("内容不能为空");
  if (startsAt && Number.isNaN(startsAt.getTime())) throw new Error("生效时间格式不正确");
  if (endsAt && Number.isNaN(endsAt.getTime())) throw new Error("失效时间格式不正确");
  if (startsAt && endsAt && endsAt <= startsAt) throw new Error("失效时间必须晚于生效时间");
  return { title, content, severity, displayMode, status, startsAt, endsAt, requireConfirm };
}

export async function GET() {
  const rows = await prisma.$queryRaw<BroadcastRow[]>`
    SELECT id, title, content, severity, displayMode, status, requireConfirm, startsAt, endsAt, createdBy, createdAt, updatedAt
    FROM SystemBroadcast
    ORDER BY createdAt DESC
    LIMIT 100
  `;
  return NextResponse.json({ items: rows.map(serialize) });
}

export async function POST(req: NextRequest) {
  try {
    const userId = getUserId(req);
    const data = normalizeBody(await req.json());
    const result = await prisma.$executeRaw`
      INSERT INTO SystemBroadcast
        (title, content, severity, displayMode, status, requireConfirm, startsAt, endsAt, createdBy)
      VALUES
        (${data.title}, ${data.content}, ${data.severity}, ${data.displayMode}, ${data.status},
         ${data.requireConfirm ? 1 : 0}, ${data.startsAt}, ${data.endsAt}, ${userId})
    `;
    return NextResponse.json({ ok: true, affected: result });
  } catch (e) {
    return NextResponse.json({ error: e instanceof Error ? e.message : "创建广播失败" }, { status: 400 });
  }
}
