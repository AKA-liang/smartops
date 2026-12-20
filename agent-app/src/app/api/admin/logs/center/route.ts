import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";

const CHANMAMA_SYNC_URL = process.env.CHANMAMA_SYNC_URL || "http://localhost:8900";

export async function GET(req: NextRequest) {
  const url = new URL(req.url);
  const type = url.searchParams.get("type") || "module";
  const days = parseInt(url.searchParams.get("days") || "7");
  const since = new Date(Date.now() - days * 86400 * 1000);

  let data: unknown[] = [];

  if (type === "chanmama") {
    try {
      const [statusResp, logsResp] = await Promise.all([
        fetch(`${CHANMAMA_SYNC_URL}/sync/status?limit=5`, { cache: "no-store", signal: AbortSignal.timeout(8000) }),
        fetch(`${CHANMAMA_SYNC_URL}/sync/logs?days=${days}&limit=200`, { cache: "no-store", signal: AbortSignal.timeout(8000) }),
      ]);
      const statusJson = statusResp.ok ? await statusResp.json() : null;
      const logsJson = logsResp.ok ? await logsResp.json() : null;
      const now = new Date().toISOString();
      const session = statusJson?.session || {};
      const cooldown = statusJson?.cooldown || {};
      const pipeline = statusJson?.pipeline || {};
      const coverage = statusJson?.coverage || {};
      const latest = pipeline?.latest || {};

      data = [
        {
          id: "session",
          createdAt: now,
          module: "session",
          action: session.expiring ? "token_expiring" : "token_status",
          targetDate: coverage.target_date || logsJson?.target_date || "",
          category: "",
          keyword: "",
          fetched: "",
          saved: "",
          success: Boolean(session.has_token) && !session.expiring,
          status: session.expiring ? "warning" : session.has_token ? "ok" : "missing",
          errorMsg: session.has_token
            ? `expires_at=${session.expires_at || "-"}, seconds_remaining=${session.seconds_remaining ?? "-"}, has_credentials=${Boolean(session.has_credentials)}`
            : "missing LOGIN-TOKEN-FORSNS",
        },
        {
          id: "cooldown",
          createdAt: now,
          module: "cooldown",
          action: cooldown.active ? "active" : "idle",
          targetDate: coverage.target_date || logsJson?.target_date || "",
          category: "",
          keyword: "",
          fetched: "",
          saved: "",
          success: !cooldown.active,
          status: cooldown.active ? "cooldown" : "ok",
          errorMsg: cooldown.active
            ? `${cooldown.reason || "cooldown"} until=${cooldown.next_allowed_at || cooldown.until || "-"}`
            : `consecutive_rate_limits=${cooldown.consecutive_rate_limits || 0}, backoff_level=${cooldown.backoff_level || 0}`,
        },
        {
          id: "pipeline",
          createdAt: latest.started_at || now,
          module: "pipeline",
          action: latest.current_step || latest.trigger_type || "status",
          targetDate: latest.target_date || coverage.target_date || logsJson?.target_date || "",
          category: "",
          keyword: "",
          fetched: "",
          saved: "",
          success: latest.status === "success" || latest.status === "partial",
          status: latest.status || (pipeline.running ? "running" : "idle"),
          errorMsg: latest.error_msg || `running=${Boolean(pipeline.running)}`,
        },
        ...((logsJson?.logs || []) as any[]).map((row) => ({
          id: String(row.id || ""),
          createdAt: row.started_at,
          module: row.task,
          action: row.status,
          targetDate: logsJson?.target_date || coverage.target_date || "",
          category: row.category || "",
          keyword: row.keyword || "",
          fetched: row.items_fetched,
          saved: row.items_saved,
          durationMs: row.duration_ms,
          success: row.status === "success",
          status: row.status,
          errorMsg: row.error_msg || "",
        })),
      ];
    } catch (e: any) {
      data = [{
        id: "chanmama-unavailable",
        createdAt: new Date().toISOString(),
        module: "chanmama",
        action: "status",
        targetDate: "",
        category: "",
        keyword: "",
        fetched: "",
        saved: "",
        durationMs: "",
        success: false,
        status: "unavailable",
        errorMsg: e?.message || "chanmama sync service unavailable",
      }];
    }
  } else if (type === "sql") {
    data = await prisma.sqlQueryLog.findMany({ where: { createdAt: { gte: since } }, orderBy: { createdAt: "desc" }, take: 200 });
  } else if (type === "milvus") {
    data = await prisma.milvusOpLog.findMany({ where: { createdAt: { gte: since } }, orderBy: { createdAt: "desc" }, take: 200 });
  } else if (type === "module") {
    data = await prisma.moduleCallLog.findMany({ where: { createdAt: { gte: since } }, orderBy: { createdAt: "desc" }, take: 200 });
  } else if (type === "user") {
    data = await prisma.userActivityLog.findMany({ where: { createdAt: { gte: since } }, orderBy: { createdAt: "desc" }, take: 200 });
  } else if (type === "cost") {
    data = await prisma.apiCostLog.findMany({ where: { createdAt: { gte: since } }, orderBy: { createdAt: "desc" }, take: 200 });
  }

  return NextResponse.json(
    data.map((d: any) => ({
      ...d,
      id: String(d.id || ""),
      userId: d.userId != null ? String(d.userId) : null,
      costCny: d.costCny != null ? Number(d.costCny) : undefined,
    }))
  );
}
