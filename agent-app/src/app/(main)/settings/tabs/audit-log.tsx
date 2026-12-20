"use client";

import { useState, useEffect } from "react";
import { Tabs } from "@/components/ui/tabs";
import { Table } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { getToken } from "@/lib/auth";
import { Download } from "lucide-react";

type ToolLog = { id: string; userId: string; toolName: string; latencyMs: number; responseStatus: string; createdAt: string };
type CostLog = { id: string; userId: string; model: string; totalTokens: number; costCny: number; createdAt: string };

function exportCSV(filename: string, rows: Record<string, unknown>[]) {
  if (rows.length === 0) return;
  const headers = Object.keys(rows[0]).join(",");
  const body = rows.map((r) => Object.values(r).map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
  const blob = new Blob(["\uFEFF" + headers + "\n" + body], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

export function AuditLogTab() {
  const [subTab, setSubTab] = useState("tools");
  const [toolLogs, setToolLogs] = useState<ToolLog[]>([]);
  const [costLogs, setCostLogs] = useState<CostLog[]>([]);
  const [days, setDays] = useState("7");

  useEffect(() => {
    const url = `/api/admin/logs?type=${subTab}&days=${days}`;
    fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => r.json())
      .then((data) => {
        if (subTab === "tools") setToolLogs(data);
        else setCostLogs(data);
      });
  }, [subTab, days]);

  const toolColumns = [
    { key: "createdAt", header: "时间", render: (r: ToolLog) => new Date(r.createdAt).toLocaleString("zh-CN") },
    { key: "userId", header: "用户ID" },
    { key: "toolName", header: "工具名" },
    { key: "latencyMs", header: "耗时", render: (r: ToolLog) => `${r.latencyMs}ms` },
    {
      key: "responseStatus",
      header: "状态",
      render: (r: ToolLog) => (
        <Badge variant={r.responseStatus === "success" ? "success" : "destructive"}>{r.responseStatus || "未知"}</Badge>
      ),
    },
  ];

  const costColumns = [
    { key: "createdAt", header: "时间", render: (r: CostLog) => new Date(r.createdAt).toLocaleString("zh-CN") },
    { key: "userId", header: "用户ID" },
    { key: "model", header: "模型" },
    { key: "totalTokens", header: "Token 数" },
    { key: "costCny", header: "费用 (元)", render: (r: CostLog) => r.costCny?.toFixed(6) },
  ];

  const data = subTab === "tools" ? toolLogs : costLogs;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <Tabs
          tabs={[
            { key: "tools", label: "工具调用日志" },
            { key: "costs", label: "API 费用日志" },
          ]}
          active={subTab}
          onChange={setSubTab}
        />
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
            onClick={() => exportCSV(`${subTab}_${new Date().toISOString().slice(0, 10)}.csv`, data)}
            disabled={data.length === 0}
            className="flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs hover:bg-muted disabled:opacity-30 transition-colors"
          >
            <Download className="size-3.5" />
            导出 CSV
          </button>
        </div>
      </div>

      {subTab === "tools" && <Table columns={toolColumns} data={toolLogs} />}
      {subTab === "costs" && <Table columns={costColumns} data={costLogs} />}
    </div>
  );
}
