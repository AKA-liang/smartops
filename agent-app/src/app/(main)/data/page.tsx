"use client";

import { useState, useEffect, useCallback } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getToken, getUserRole } from "@/lib/auth";
import {
  Database, HardDrive, Server, RefreshCw, AlertCircle,
  CheckCircle2, XCircle, Clock, Zap, Activity, BarChart3,
  RotateCcw, SearchCheck, Wifi, WifiOff, TrendingUp, Layers,
  BellRing, ShieldAlert,
} from "lucide-react";

// ── Types ──
interface CloudDbInfo {
  status: string;
  error?: string;
  total: number;
  online: number;
  offline: number;
  deleted: number;
  changes_1h: number;
  changes_24h: number;
  latest_update: string | null;
}

interface LocalMysqlInfo {
  status: string;
  error?: string;
  users: number;
  conversations: number;
  messages: number;
}

interface MilvusInfo {
  status: string;
  error?: string;
  total_vectors: number;
  active_count?: number;
  logical_count?: number;
  physical_row_count?: number;
  storage_bloat_ratio?: number;
}

interface SyncWorkerInfo {
  status: string;
  error?: string;
  stats: Record<string, any>;
  cursor: Record<string, any>;
  last_reconcile: string | null;
  desc_hash_count: number;
}

interface DashboardData {
  cloud_db: CloudDbInfo;
  local_mysql: LocalMysqlInfo;
  milvus: MilvusInfo;
  sync_worker: SyncWorkerInfo;
  timestamp: number;
}

interface SyncCheckResult {
  cloud_online: number;
  milvus_total: number;
  milvus_active?: number;
  milvus_logical?: number;
  milvus_physical?: number;
  storage_bloat_ratio?: number;
  gap: number;
  coverage_pct: number;
  status: string;
}

interface SyncLogItem {
  id: number; module: string; operationType: string; latencyMs: number;
  rowCount: number | null; success: boolean; errorMsg: string | null; createdAt: string;
}

interface AdminAlert {
  name: string;
  severity: string;
  status: string;
  activeAt: string | null;
  summary: string;
  description: string;
  labels: Record<string, string>;
  value: string | null;
  action: string;
}

interface AlertResponse {
  status: string;
  count: number;
  alerts: AdminAlert[];
  error?: string;
}

// ── Helpers ──
function fmt(n: number | undefined | null): string {
  if (n == null) return "—";
  return n.toLocaleString();
}

function ago(ts: number): string {
  const s = Math.floor((Date.now() / 1000) - ts);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  return `${Math.floor(s / 3600)}h ago`;
}

function timeAgo(isoStr: string | null): string {
  if (!isoStr) return "Never";
  try {
    const d = new Date(isoStr + (isoStr.endsWith("Z") ? "" : "Z"));
    const s = Math.floor((Date.now() - d.getTime()) / 1000);
    if (s < 60) return `${s}s ago`;
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    return `${Math.floor(s / 86400)}d ago`;
  } catch {
    return isoStr;
  }
}

function StatusIcon({ ok }: { ok: boolean }) {
  return ok
    ? <CheckCircle2 className="size-4 text-emerald-500" />
    : <XCircle className="size-4 text-red-500" />;
}

function alertBadgeVariant(alert: AdminAlert): "destructive" | "warning" | "outline" {
  if (alert.status === "firing" || alert.severity === "critical") return "destructive";
  if (alert.status === "pending" || alert.severity === "warning") return "warning";
  return "outline";
}

function formatAlertTime(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString("zh-CN", { hour12: false });
  } catch {
    return value;
  }
}

// ── Stat Card ──
function StatCard({
  icon: Icon, title, value, subtitle, ok, badge,
}: {
  icon: any; title: string; value: string; subtitle?: string; ok?: boolean; badge?: string;
}) {
  return (
    <Card className="relative overflow-hidden">
      <CardHeader className="flex flex-row items-center justify-between pb-2 space-y-0">
        <CardTitle className="text-sm font-medium text-muted-foreground">{title}</CardTitle>
        <Icon className="size-4 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-2">
          <div className="text-2xl font-bold">{value}</div>
          {ok !== undefined && <StatusIcon ok={ok} />}
        </div>
        <div className="flex items-center gap-2 mt-1">
          {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
          {badge && <Badge variant="secondary" className="text-[10px] px-1.5 py-0">{badge}</Badge>}
        </div>
      </CardContent>
    </Card>
  );
}

// ── Main Page ──
export default function DataDashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [reconcileStatus, setReconcileStatus] = useState<string | null>(null);
  const [syncCheck, setSyncCheck] = useState<SyncCheckResult | null>(null);
  const [syncLogs, setSyncLogs] = useState<SyncLogItem[]>([]);
  const [isAdmin, setIsAdmin] = useState(false);
  const [alerts, setAlerts] = useState<AlertResponse | null>(null);
  const [alertsError, setAlertsError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const token = getToken();
      const resp = await fetch("/api/admin/dashboard", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) throw new Error(await resp.text());
      setData(await resp.json());
      setError(null);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchAlerts = useCallback(async () => {
    const role = getUserRole();
    const allowed = role === "admin" || role === "superadmin";
    setIsAdmin(allowed);
    if (!allowed) {
      setAlerts(null);
      setAlertsError(null);
      return;
    }
    try {
      const token = getToken();
      const resp = await fetch("/api/admin/alerts", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      const payload = await resp.json().catch(() => null);
      if (!resp.ok) throw new Error(payload?.error || "监控服务不可用");
      setAlerts(payload);
      setAlertsError(null);
    } catch (e: any) {
      setAlerts(null);
      setAlertsError(e.message || "监控服务不可用");
    }
  }, []);

  const refreshData = useCallback(async () => {
    setRefreshing(true);
    await Promise.all([fetchData(), fetchAlerts()]);
    setRefreshing(false);
  }, [fetchData, fetchAlerts]);

  useEffect(() => {
    fetchData();
    fetchAlerts();
    if (!autoRefresh) return;
    const iv = setInterval(() => {
      fetchData();
      fetchAlerts();
    }, 15000);
    return () => clearInterval(iv);
  }, [fetchData, fetchAlerts, autoRefresh]);

  useEffect(() => {
    fetch("/api/admin/dashboard/logs?limit=20")
      .then((r) => r.ok ? r.json() : [])
      .then((data) => setSyncLogs(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, []);

  const pollReconcileStatus = async () => {
    const check = async () => {
      try {
        const r = await fetch("/api/admin/dashboard/reconcile-status");
        if (r.ok) {
          const data = await r.json();
          if (data.in_progress) {
            setReconcileStatus("对账中...");
            setTimeout(check, 3000);
          } else {
            setReconcileStatus(data.last_reconcile ? "对账完成" : "等待执行");
          }
        }
      } catch { setReconcileStatus(null); }
    };
    check();
  };

  const doAction = async (op: string) => {
    setSyncing(true);
    try {
      const token = getToken();
      const resp = await fetch(`/api/admin/dashboard/${op}`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      const result = await resp.json();
      if (op === "check-sync") setSyncCheck(result);
      if (op === "trigger-reconcile") {
        setReconcileStatus("已触发，等待执行...");
        pollReconcileStatus();
      }
      await fetchData();
    } catch (e: any) {
      console.error(e);
    } finally {
      setSyncing(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <RefreshCw className="size-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-4 p-6">
        <AlertCircle className="size-12 text-red-400" />
        <p className="text-muted-foreground text-sm">Failed to load dashboard</p>
        <p className="text-xs text-red-400 max-w-md text-center">{error}</p>
        <Button variant="outline" size="sm" onClick={refreshData} disabled={refreshing}>
          <RefreshCw className={`size-3 mr-2 ${refreshing ? "animate-spin" : ""}`} /> Retry
        </Button>
      </div>
    );
  }

  if (!data) return null;

  const { cloud_db, local_mysql, milvus, sync_worker, timestamp } = data;
  const cloudOk = cloud_db.status === "connected";
  const localOk = local_mysql.status === "connected";
  const milvusOk = milvus.status === "connected";
  const syncOk = sync_worker.status === "active" || sync_worker.status === "no_data";
  const allOk = cloudOk && localOk && milvusOk && syncOk;
  const activeAlertCount = alerts?.count || 0;

  return (
    <div className="h-full overflow-y-auto p-4 md:p-6 space-y-6">
      {/* ── Header ── */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">数据分析</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            系统状态监控 · 数据源概览 · 同步运维
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={allOk ? "default" : "destructive"} className="gap-1">
            {allOk ? <Wifi className="size-3" /> : <WifiOff className="size-3" />}
            {allOk ? "All Systems OK" : "Issues Detected"}
          </Badge>
          {isAdmin && activeAlertCount > 0 && (
            <Badge variant="destructive" className="gap-1">
              <BellRing className="size-3" />
              {activeAlertCount} Alerts
            </Badge>
          )}
          <Button variant="ghost" size="icon" onClick={() => setAutoRefresh(!autoRefresh)} title={autoRefresh ? "Auto-refresh ON" : "Auto-refresh OFF"}>
            <RefreshCw className={`size-4 ${autoRefresh ? "text-emerald-500 animate-spin" : "text-muted-foreground"}`} />
          </Button>
          <Button variant="outline" size="sm" onClick={refreshData} disabled={refreshing}>
            <RefreshCw className={`size-3 mr-1 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Refreshing..." : "Refresh"}
          </Button>
          <span className="text-[10px] text-muted-foreground">{ago(timestamp)}</span>
        </div>
      </div>

      {isAdmin && (
        <div>
          <div className="flex items-center gap-2 mb-3">
            <ShieldAlert className="size-4 text-muted-foreground" />
            <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider">管理员告警</h2>
            {activeAlertCount > 0 && (
              <Badge variant="destructive" className="text-[10px] px-1.5 py-0">{activeAlertCount}</Badge>
            )}
          </div>
          <Card className={activeAlertCount > 0 ? "border-red-200 bg-red-50/40" : ""}>
            <CardContent className="py-4">
              {alertsError ? (
                <div className="flex items-start gap-3 text-sm">
                  <AlertCircle className="size-4 text-amber-500 mt-0.5" />
                  <div>
                    <div className="font-medium text-amber-700">监控服务不可用</div>
                    <div className="text-xs text-muted-foreground mt-1">{alertsError}</div>
                  </div>
                </div>
              ) : activeAlertCount === 0 ? (
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <CheckCircle2 className="size-4 text-emerald-500" />
                  当前没有 pending/firing 告警
                </div>
              ) : (
                <div className="space-y-3">
                  {alerts?.alerts.map((alert) => (
                    <div key={`${alert.name}-${alert.activeAt}`} className="rounded-md border border-border bg-background/80 p-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium text-sm">{alert.summary}</span>
                            <Badge variant={alertBadgeVariant(alert)} className="text-[10px] px-1.5 py-0">
                              {alert.status}
                            </Badge>
                            <Badge variant="outline" className="text-[10px] px-1.5 py-0">
                              {alert.severity}
                            </Badge>
                          </div>
                          {alert.description && (
                            <p className="text-xs text-muted-foreground mt-1">{alert.description}</p>
                          )}
                          <p className="text-xs text-foreground/80 mt-2">
                            建议处理：{alert.action}
                          </p>
                        </div>
                        <div className="text-right text-[10px] text-muted-foreground whitespace-nowrap">
                          {formatAlertTime(alert.activeAt)}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* ── Data Sources Grid ── */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <Database className="size-4 text-muted-foreground" />
          <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider">数据源</h2>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard
            icon={Database} title="商品云库" value={fmt(cloud_db.total)}
            subtitle={`上架 ${fmt(cloud_db.online)} · 下架 ${fmt(cloud_db.offline)} · 已删 ${fmt(cloud_db.deleted)}`}
            ok={cloudOk} badge={cloudOk ? "Connected" : "Error"}
          />
          <StatCard
            icon={Server} title="SmartOps 业务库" value={fmt(local_mysql.users)}
            subtitle={`用户 ${fmt(local_mysql.users)} · 会话 ${fmt(local_mysql.conversations)} · 消息 ${fmt(local_mysql.messages)}`}
            ok={localOk} badge={localOk ? "Connected" : "Error"}
          />
          <StatCard
            icon={HardDrive} title="Milvus 向量库" value={fmt(milvus.active_count ?? milvus.total_vectors)}
            subtitle={`有效上架 · 逻辑 ${fmt(milvus.logical_count)} · 物理 ${fmt(milvus.physical_row_count)}`}
            ok={milvusOk} badge={milvusOk ? "Connected" : "Error"}
          />
          <StatCard
            icon={Activity} title="云端变更频率" value={`${fmt(cloud_db.changes_1h)}/h`}
            subtitle={`24h: ${fmt(cloud_db.changes_24h)} · 最新: ${cloud_db.latest_update ? new Date(cloud_db.latest_update).toLocaleTimeString() : "—"}`}
            ok={cloudOk}
          />
        </div>
      </div>

      {/* ── Sync Worker ── */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <RefreshCw className="size-4 text-muted-foreground" />
          <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider">增量同步</h2>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <StatCard
            icon={Zap} title="已 Upsert" value={fmt(sync_worker.stats?.upserted)}
            ok={syncOk}
          />
          <StatCard
            icon={XCircle} title="已删除" value={fmt(sync_worker.stats?.deleted)}
          />
          <StatCard
            icon={Clock} title="已下架标记" value={fmt(sync_worker.stats?.offlined)}
          />
          <StatCard
            icon={AlertCircle} title="错误数" value={fmt(sync_worker.stats?.errors)}
            ok={sync_worker.stats?.errors === 0 || sync_worker.stats?.errors == null}
            badge={sync_worker.stats?.errors > 0 ? "Needs Attention" : undefined}
          />
          <StatCard
            icon={Layers} title="描述缓存" value={fmt(sync_worker.desc_hash_count)}
            subtitle="MD5 哈希命中数"
          />
        </div>
        {/* Cursor & Reconcile info */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-xs font-medium text-muted-foreground flex items-center gap-1">
                <Clock className="size-3" /> 增量游标
              </CardTitle>
            </CardHeader>
            <CardContent>
              {sync_worker.cursor?.ts ? (
                <div className="space-y-1 text-sm">
                  <div><span className="text-muted-foreground">时间:</span> {sync_worker.cursor.ts}</div>
                  <div><span className="text-muted-foreground">最后ID:</span> {fmt(parseInt(sync_worker.cursor.id))}</div>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">No cursor data</p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-xs font-medium text-muted-foreground flex items-center gap-1">
                <RotateCcw className="size-3" /> 上次对账
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-sm">
                {sync_worker.last_reconcile ? timeAgo(sync_worker.last_reconcile) : "Never"}
              </div>
              {syncCheck && (
                <div className="mt-2 space-y-1 text-xs">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">云端上架:</span>
                    <span>{fmt(syncCheck.cloud_online)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Milvus 上架:</span>
                    <span>{fmt(syncCheck.milvus_active ?? syncCheck.milvus_total)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">逻辑/物理:</span>
                    <span>{fmt(syncCheck.milvus_logical)} / {fmt(syncCheck.milvus_physical)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">偏差:</span>
                    <span className={syncCheck.gap > 500 ? "text-amber-500" : "text-emerald-500"}>
                      {syncCheck.gap > 0 ? "+" : ""}{fmt(syncCheck.gap)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">覆盖度:</span>
                    <span>{syncCheck.coverage_pct}%</span>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* ── Operations ── */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <BarChart3 className="size-4 text-muted-foreground" />
          <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider">运维操作</h2>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline" size="sm"
            onClick={() => doAction("trigger-reconcile")}
            disabled={syncing || reconcileStatus === "对账中..."}
          >
            <RotateCcw className={`size-3 mr-1.5 ${reconcileStatus === "对账中..." ? "animate-spin" : ""}`} />
            触发全量对账
          </Button>
          {reconcileStatus && (
            <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${reconcileStatus === "对账中..." ? "text-amber-500 border-amber-300" : "text-green-500 border-green-300"}`}>
              {reconcileStatus}
            </Badge>
          )}
          <Button
            variant="outline" size="sm"
            onClick={() => doAction("check-sync")}
            disabled={syncing}
          >
            <SearchCheck className="size-3 mr-1.5" />
            检查同步偏差
          </Button>
          <Button
            variant="outline" size="sm"
            onClick={() => doAction("reset-cursor")}
            disabled={syncing}
            className="text-amber-600 border-amber-300 hover:bg-amber-50"
          >
            <TrendingUp className="size-3 mr-1.5" />
            重置游标到最新
          </Button>
          {syncing && <RefreshCw className="size-4 animate-spin text-muted-foreground self-center ml-2" />}
        </div>
        <p className="text-[10px] text-muted-foreground mt-2">
          · 触发对账：立即扫描 Milvus vs 商品云库，清理脏数据 · 检查偏差：对比云库上架数与 Milvus 覆盖数量 ·
          重置游标：跳过历史积压，从最新时间开始追
        </p>
      </div>

      {/* ── Error Panels ── */}
      {(cloud_db.error || local_mysql.error || milvus.error || sync_worker.error) && (
        <div>
          <h2 className="text-sm font-semibold text-red-500 uppercase tracking-wider mb-2">错误详情</h2>
          <div className="space-y-2">
            {cloud_db.error && (
              <Card className="border-red-200 bg-red-50">
                <CardContent className="py-3 text-xs text-red-700">
                  <strong>商品云库:</strong> {cloud_db.error}
                </CardContent>
              </Card>
            )}
            {local_mysql.error && (
              <Card className="border-red-200 bg-red-50">
                <CardContent className="py-3 text-xs text-red-700">
                  <strong>SmartOps 业务库:</strong> {local_mysql.error}
                </CardContent>
              </Card>
            )}
            {milvus.error && (
              <Card className="border-red-200 bg-red-50">
                <CardContent className="py-3 text-xs text-red-700">
                  <strong>Milvus:</strong> {milvus.error}
                </CardContent>
              </Card>
            )}
            {sync_worker.error && (
              <Card className="border-red-200 bg-red-50">
                <CardContent className="py-3 text-xs text-red-700">
                  <strong>Sync Worker:</strong> {sync_worker.error}
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}

      {/* Sync & Reconcilation Logs */}
      {syncLogs.length > 0 && (
        <div className="glass-card rounded-xl p-4">
          <h3 className="text-sm font-medium mb-3">最近操作</h3>
          <div className="grid grid-cols-5 gap-2 text-[10px] uppercase tracking-wider text-muted-foreground pb-2 border-b border-border/30">
            <span>时间</span><span>类型</span><span>结果</span><span>耗时</span><span>详情</span>
          </div>
          {syncLogs.map((l) => (
            <div key={l.id} className="grid grid-cols-5 gap-2 py-1.5 text-xs border-b border-border/10 last:border-0">
              <span className="text-muted-foreground">{l.createdAt?.split(".")[0]?.replace("T", " ") || "-"}</span>
              <span>
                <Badge className="text-[10px] px-1 py-0" variant="outline">{l.module}{l.operationType ? "/" + l.operationType : ""}</Badge>
              </span>
              <span className={l.success ? "text-green-500" : "text-red-500"}>
                {l.success ? <><CheckCircle2 className="size-3 inline mr-0.5" />成功</> : <><XCircle className="size-3 inline mr-0.5" />{l.errorMsg || "失败"}</>}
              </span>
              <span className="text-muted-foreground">{(l.latencyMs / 1000).toFixed(1)}s</span>
              <span className="text-muted-foreground">{l.rowCount != null ? `${l.rowCount}行` : "-"}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
