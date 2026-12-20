"use client";

import { useEffect, useState } from "react";
import { Megaphone, Pencil, Plus, Trash2 } from "lucide-react";
import { getToken } from "@/lib/auth";

type Broadcast = {
  id: string;
  title: string;
  content: string;
  severity: "info" | "maintenance" | "critical";
  displayMode: "banner" | "modal" | "both";
  status: "draft" | "active" | "disabled";
  requireConfirm: boolean;
  startsAt: string | null;
  endsAt: string | null;
  createdAt: string | null;
  updatedAt: string | null;
};

const emptyForm = {
  id: "",
  title: "",
  content: "",
  severity: "maintenance" as Broadcast["severity"],
  displayMode: "banner" as Broadcast["displayMode"],
  status: "draft" as Broadcast["status"],
  requireConfirm: false,
  startsAt: "",
  endsAt: "",
};

function headers(json = false): HeadersInit {
  const token = getToken();
  return {
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

function toLocalInput(value: string | null) {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function fromLocalInput(value: string) {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export function BroadcastManagementTab() {
  const [items, setItems] = useState<Broadcast[]>([]);
  const [form, setForm] = useState(emptyForm);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  const load = async () => {
    const resp = await fetch("/api/admin/broadcasts", { headers: headers() });
    if (!resp.ok) return;
    const data = await resp.json();
    setItems(Array.isArray(data.items) ? data.items : []);
  };

  useEffect(() => {
    load();
  }, []);

  const reset = () => {
    setForm(emptyForm);
    setMessage("");
  };

  const edit = (item: Broadcast) => {
    setForm({
      id: item.id,
      title: item.title,
      content: item.content,
      severity: item.severity,
      displayMode: item.displayMode,
      status: item.status,
      requireConfirm: item.requireConfirm,
      startsAt: toLocalInput(item.startsAt),
      endsAt: toLocalInput(item.endsAt),
    });
    setMessage("");
  };

  const save = async () => {
    setLoading(true);
    setMessage("");
    const payload = {
      title: form.title,
      content: form.content,
      severity: form.severity,
      displayMode: form.displayMode,
      status: form.status,
      requireConfirm: form.requireConfirm,
      startsAt: fromLocalInput(form.startsAt),
      endsAt: fromLocalInput(form.endsAt),
    };
    const resp = await fetch(form.id ? `/api/admin/broadcasts/${form.id}` : "/api/admin/broadcasts", {
      method: form.id ? "PUT" : "POST",
      headers: headers(true),
      body: JSON.stringify(payload),
    });
    const data = await resp.json().catch(() => ({}));
    setLoading(false);
    if (!resp.ok) {
      setMessage(data.error || "保存失败");
      return;
    }
    setMessage("已保存");
    reset();
    load();
  };

  const remove = async (id: string) => {
    if (!confirm("确定删除这条广播吗？")) return;
    const resp = await fetch(`/api/admin/broadcasts/${id}`, { method: "DELETE", headers: headers() });
    if (!resp.ok) {
      setMessage("删除失败");
      return;
    }
    load();
  };

  return (
    <div className="grid gap-5 xl:grid-cols-[420px_minmax(0,1fr)]">
      <section className="rounded-xl border border-border bg-card p-4">
        <div className="mb-4 flex items-center gap-2">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <Megaphone className="size-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-foreground">{form.id ? "编辑广播" : "新建广播"}</h3>
            <p className="text-xs text-muted-foreground">用于服务升级、补丁发布和短暂停机提醒。</p>
          </div>
        </div>
        <div className="space-y-3">
          <input
            value={form.title}
            onChange={(e) => setForm((prev) => ({ ...prev, title: e.target.value }))}
            placeholder="标题，例如：今晚 23:00 服务升级"
            className="h-10 w-full rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary"
          />
          <textarea
            value={form.content}
            onChange={(e) => setForm((prev) => ({ ...prev, content: e.target.value }))}
            placeholder="通知内容，说明影响范围、预计恢复时间和员工需要注意的事。"
            rows={5}
            className="w-full resize-none rounded-lg border border-border bg-background px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-primary"
          />
          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1 text-xs text-muted-foreground">
              级别
              <select value={form.severity} onChange={(e) => setForm((prev) => ({ ...prev, severity: e.target.value as Broadcast["severity"] }))} className="h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground">
                <option value="info">普通通知</option>
                <option value="maintenance">维护提醒</option>
                <option value="critical">紧急通知</option>
              </select>
            </label>
            <label className="space-y-1 text-xs text-muted-foreground">
              展示方式
              <select value={form.displayMode} onChange={(e) => setForm((prev) => ({ ...prev, displayMode: e.target.value as Broadcast["displayMode"] }))} className="h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground">
                <option value="banner">顶部横幅</option>
                <option value="modal">弹窗提醒</option>
                <option value="both">横幅 + 弹窗</option>
              </select>
            </label>
            <label className="space-y-1 text-xs text-muted-foreground">
              状态
              <select value={form.status} onChange={(e) => setForm((prev) => ({ ...prev, status: e.target.value as Broadcast["status"] }))} className="h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground">
                <option value="draft">草稿</option>
                <option value="active">启用</option>
                <option value="disabled">停用</option>
              </select>
            </label>
            <label className="flex items-end gap-2 pb-2 text-sm text-foreground">
              <input type="checkbox" checked={form.requireConfirm} onChange={(e) => setForm((prev) => ({ ...prev, requireConfirm: e.target.checked }))} />
              必须确认后关闭
            </label>
            <label className="space-y-1 text-xs text-muted-foreground">
              生效时间
              <input type="datetime-local" value={form.startsAt} onChange={(e) => setForm((prev) => ({ ...prev, startsAt: e.target.value }))} className="h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground" />
            </label>
            <label className="space-y-1 text-xs text-muted-foreground">
              失效时间
              <input type="datetime-local" value={form.endsAt} onChange={(e) => setForm((prev) => ({ ...prev, endsAt: e.target.value }))} className="h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground" />
            </label>
          </div>
          {message && <p className={`text-xs ${message.includes("失败") ? "text-red-500" : "text-green-500"}`}>{message}</p>}
          <div className="flex gap-2">
            <button onClick={save} disabled={loading || !form.title.trim() || !form.content.trim()} className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground disabled:opacity-40">
              <Plus className="size-4" /> {loading ? "保存中..." : form.id ? "保存修改" : "发布广播"}
            </button>
            {form.id && <button onClick={reset} className="rounded-lg border border-border px-3 py-2 text-sm text-muted-foreground hover:text-foreground">取消</button>}
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-border bg-card">
        <div className="border-b border-border px-4 py-3">
          <h3 className="text-sm font-semibold text-foreground">广播列表</h3>
          <p className="text-xs text-muted-foreground">启用且处于生效时间内的广播会对全员展示。</p>
        </div>
        <div className="divide-y divide-border">
          {items.length === 0 && <p className="px-4 py-8 text-center text-sm text-muted-foreground">暂无广播</p>}
          {items.map((item) => (
            <div key={item.id} className="flex items-start gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-foreground">{item.title}</span>
                  <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] text-muted-foreground">{item.status}</span>
                  <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] text-primary">{item.displayMode}</span>
                  <span className="rounded-full bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-500">{item.severity}</span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">{item.content}</p>
                <p className="mt-2 text-[10px] text-muted-foreground">
                  {item.startsAt ? `生效 ${new Date(item.startsAt).toLocaleString("zh-CN", { hour12: false })}` : "立即生效"}
                  {" / "}
                  {item.endsAt ? `失效 ${new Date(item.endsAt).toLocaleString("zh-CN", { hour12: false })}` : "不自动失效"}
                </p>
              </div>
              <button onClick={() => edit(item)} className="rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground" title="编辑">
                <Pencil className="size-4" />
              </button>
              <button onClick={() => remove(item.id)} className="rounded-lg p-2 text-muted-foreground hover:bg-red-500/10 hover:text-red-500" title="删除">
                <Trash2 className="size-4" />
              </button>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
