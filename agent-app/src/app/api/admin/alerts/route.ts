import { NextRequest, NextResponse } from "next/server";

const PROMETHEUS_URL = process.env.PROMETHEUS_URL || "http://localhost:9090";

type PromAlert = {
  labels?: Record<string, string>;
  annotations?: Record<string, string>;
  state?: string;
  activeAt?: string;
  value?: string;
};

function isAdminRole(role: string | null) {
  return role === "admin" || role === "superadmin";
}

function severityRank(severity: string) {
  if (severity === "critical") return 0;
  if (severity === "warning") return 1;
  if (severity === "info") return 2;
  return 3;
}

function stateRank(state: string) {
  if (state === "firing") return 0;
  if (state === "pending") return 1;
  return 2;
}

function actionFor(alertName: string) {
  if (alertName.includes("CursorLag")) return "检查 sync-worker 日志、商品云库连接和 sync_cursor 游标。";
  if (alertName.includes("Heartbeat")) return "检查 sync-worker 容器是否运行，确认 Redis 心跳是否更新。";
  if (alertName.includes("CloudGap") || alertName.includes("SourceGap")) return "在数据页执行同步偏差检查，确认商品云库与 Milvus 覆盖数是否一致。";
  if (alertName.includes("Bloat")) return "观察低峰 compaction 是否执行，必要时安排手动 compaction。";
  if (alertName.includes("Errors")) return "查看 sync-worker 最近日志和 dashboard 最近操作。";
  return "查看 Prometheus 告警详情和相关服务日志。";
}

export async function GET(req: NextRequest) {
  const role = req.headers.get("x-user-role");
  if (!isAdminRole(role)) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  try {
    const resp = await fetch(`${PROMETHEUS_URL}/api/v1/alerts`, { cache: "no-store" });
    if (!resp.ok) {
      return NextResponse.json(
        {
          status: "unavailable",
          alerts: [],
          error: `Prometheus returned ${resp.status}: ${await resp.text()}`,
        },
        { status: 502 },
      );
    }

    const payload = await resp.json();
    const rawAlerts: PromAlert[] = payload?.data?.alerts || [];
    const alerts = rawAlerts
      .filter((a) => a.state === "firing" || a.state === "pending")
      .map((a) => {
        const labels = a.labels || {};
        const annotations = a.annotations || {};
        const name = labels.alertname || "UnknownAlert";
        return {
          name,
          severity: labels.severity || "unknown",
          status: a.state || "unknown",
          activeAt: a.activeAt || null,
          summary: annotations.summary || name,
          description: annotations.description || "",
          labels,
          value: a.value || null,
          action: actionFor(name),
        };
      })
      .sort((a, b) => {
        const byState = stateRank(a.status) - stateRank(b.status);
        if (byState !== 0) return byState;
        const bySeverity = severityRank(a.severity) - severityRank(b.severity);
        if (bySeverity !== 0) return bySeverity;
        return a.name.localeCompare(b.name);
      });

    return NextResponse.json({
      status: "ok",
      prometheusUrl: PROMETHEUS_URL,
      count: alerts.length,
      alerts,
    });
  } catch (e: any) {
    return NextResponse.json(
      {
        status: "unavailable",
        alerts: [],
        error: e?.message || "Prometheus unavailable",
      },
      { status: 502 },
    );
  }
}
