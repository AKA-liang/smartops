import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

export const dynamic = "force-dynamic";

const SEVERITIES = new Set(["info", "maintenance", "critical"]);
const DISPLAY_MODES = new Set(["banner", "modal", "both"]);
const STATUSES = new Set(["draft", "active", "disabled"]);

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

export async function PUT(req: NextRequest, { params }: { params: { id: string } }) {
  try {
    const id = BigInt(params.id);
    const data = normalizeBody(await req.json());
    const affected = await prisma.$executeRaw`
      UPDATE SystemBroadcast
      SET title = ${data.title},
          content = ${data.content},
          severity = ${data.severity},
          displayMode = ${data.displayMode},
          status = ${data.status},
          requireConfirm = ${data.requireConfirm ? 1 : 0},
          startsAt = ${data.startsAt},
          endsAt = ${data.endsAt}
      WHERE id = ${id}
    `;
    return NextResponse.json({ ok: true, affected });
  } catch (e) {
    return NextResponse.json({ error: e instanceof Error ? e.message : "更新广播失败" }, { status: 400 });
  }
}

export async function DELETE(_req: NextRequest, { params }: { params: { id: string } }) {
  try {
    const id = BigInt(params.id);
    const affected = await prisma.$executeRaw`DELETE FROM SystemBroadcast WHERE id = ${id}`;
    return NextResponse.json({ ok: true, affected });
  } catch (e) {
    return NextResponse.json({ error: e instanceof Error ? e.message : "删除广播失败" }, { status: 400 });
  }
}
