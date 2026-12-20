"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Tabs } from "@/components/ui/tabs";
import { Table } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { getToken } from "@/lib/auth";
import { Download } from "lucide-react";

type LogRow = Record<string, unknown>;
type LogColumn = {
  key: string;
  header: string;
  render?: (r: LogRow) => ReactNode;
  className?: string;
};

function exportCSV(filename: string, rows: LogRow[]) {
  if (rows.length === 0) return;
  const headers = Object.keys(rows[0]).join(",");
  const body = rows.map((r) =>
    Object.values(r).map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")
  ).join("\n");
  const blob = new Blob(["\uFEFF" + headers + "\n" + body], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

function asTime(value: unknown) {
  return String(value || "").replace("T", " ").slice(0, 19);
}

function statusBadge(row: LogRow) {
  const status = String(row.status ?? (row.success ? "success" : "failed"));
  const success = Boolean(row.success) || status === "ok" || status === "success" || status === "partial";
  const warning = status === "warning" || status === "cooldown" || status === "running" || status === "empty";
  return (
    <Badge variant={success ? "success" : warning ? "warning" : "destructive"}>
      {status}
    </Badge>
  );
}

export function LogCenterTab() {
  const [subTab, setSubTab] = useState("module");
  const [data, setData] = useState<LogRow[]>([]);
  const [days, setDays] = useState("7");

  useEffect(() => {
    const url = `/api/admin/logs/center?type=${subTab}&days=${days}`;
    fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => r.json())
      .then((rows) => setData(Array.isArray(rows) ? rows : []))
      .catch(() => setData([]));
  }, [subTab, days]);

  const colTime: LogColumn = {
    key: "createdAt",
    header: "时间",
    render: (r) => asTime(r.createdAt),
    className: "whitespace-nowrap",
  };

  const columnsMap: Record<string, LogColumn[]> = {
    sql: [
      colTime,
      { key: "module", header: "模块", className: "whitespace-nowrap" },
      { key: "operationType", header: "操作", className: "whitespace-nowrap" },
      { key: "tableName", header: "表名", className: "whitespace-nowrap" },
      { key: "latencyMs", header: "耗时", render: (r) => `${r.latencyMs}ms`, className: "whitespace-nowrap" },
      { key: "success", header: "结果", render: statusBadge, className: "whitespace-nowrap" },
    ],
    milvus: [
      colTime,
      { key: "operationType", header: "操作", className: "whitespace-nowrap" },
      { key: "collectionName", header: "集合", className: "whitespace-nowrap" },
      { key: "resultCount", header: "结果条数", className: "whitespace-nowrap" },
      { key: "latencyMs", header: "耗时", render: (r) => `${r.latencyMs}ms`, className: "whitespace-nowrap" },
      { key: "success", header: "结果", render: statusBadge, className: "whitespace-nowrap" },
    ],
    module: [
      colTime,
      { key: "userId", header: "用户ID", className: "whitespace-nowrap" },
      { key: "module", header: "模块", className: "whitespace-nowrap" },
      { key: "action", header: "动作", className: "whitespace-nowrap" },
      { key: "toolName", header: "工具", className: "whitespace-nowrap" },
      { key: "success", header: "结果", render: statusBadge, className: "whitespace-nowrap" },
    ],
    user: [
      colTime,
      { key: "userId", header: "用户ID", className: "whitespace-nowrap" },
      { key: "module", header: "模块", className: "whitespace-nowrap" },
      { key: "action", header: "动作", className: "whitespace-nowrap" },
      { key: "detail", header: "详情" },
    ],
    cost: [
      colTime,
      { key: "userId", header: "用户ID", className: "whitespace-nowrap" },
      { key: "model", header: "模型", className: "whitespace-nowrap" },
      { key: "totalTokens", header: "Token数", className: "whitespace-nowrap" },
      { key: "costCny", header: "费用", render: (r) => `¥${Number(r.costCny || 0).toFixed(6)}`, className: "whitespace-nowrap" },
    ],
    chanmama: [
      colTime,
      { key: "targetDate", header: "目标日期", className: "whitespace-nowrap" },
      { key: "module", header: "模块", className: "whitespace-nowrap" },
      { key: "action", header: "动作", className: "whitespace-nowrap" },
      { key: "category", header: "类目", className: "whitespace-nowrap" },
      { key: "keyword", header: "关键词", className: "whitespace-nowrap" },
      { key: "fetched", header: "获取", className: "whitespace-nowrap" },
      { key: "saved", header: "保存", className: "whitespace-nowrap" },
      { key: "durationMs", header: "耗时", render: (r) => r.durationMs ? `${r.durationMs}ms` : "-", className: "whitespace-nowrap" },
      { key: "status", header: "结果", render: statusBadge, className: "whitespace-nowrap" },
      { key: "errorMsg", header: "说明", render: (r) => <span className="line-clamp-2 max-w-xl text-xs">{String(r.errorMsg || "-")}</span> },
    ],
  };

  const tabs = [
    { key: "module", label: "模块调用" },
    { key: "user", label: "用户活动" },
    { key: "sql", label: "SQL 查询" },
    { key: "milvus", label: "Milvus" },
    { key: "cost", label: "API 费用" },
    { key: "chanmama", label: "蝉妈妈" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <Tabs tabs={tabs} active={subTab} onChange={setSubTab} />
        <div className="flex items-center gap-3">
          <select
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className="rounded-lg border border-border bg-background px-3 py-1.5 text-xs outline-none"
          >
            <option value="1">最近 1 天</option>
            <option value="7">最近 7 天</option>
            <option value="30">最近 30 天</option>
            <option value="90">最近 90 天</option>
          </select>
          <button
            onClick={() => exportCSV(`log_${subTab}_${new Date().toISOString().slice(0, 10)}.csv`, data)}
            disabled={data.length === 0}
            className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs transition-colors hover:bg-muted disabled:opacity-30"
          >
            <Download className="size-3.5" /> 导出
          </button>
        </div>
      </div>
      <Table columns={columnsMap[subTab] || []} data={data} />
    </div>
  );
}
