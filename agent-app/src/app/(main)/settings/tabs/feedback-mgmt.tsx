"use client";

import { useEffect, useState } from "react";
import { Table } from "@/components/ui/table";
import { Dialog } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { getToken } from "@/lib/auth";
import { MessageSquare, Trash2 } from "lucide-react";

type FeedbackAttachment = {
  id: string;
  originalName: string;
  url: string;
};

type FeedbackItem = {
  id: string;
  userId: string;
  content: string;
  status: string;
  adminReply: string | null;
  createdAt: string;
  attachments?: FeedbackAttachment[];
};

export function FeedbackManagementTab() {
  const [list, setList] = useState<FeedbackItem[]>([]);
  const [editItem, setEditItem] = useState<FeedbackItem | null>(null);
  const [reply, setReply] = useState("");
  const [status, setStatus] = useState("recorded");
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState<FeedbackAttachment | null>(null);

  const load = async () => {
    const r = await fetch("/api/admin/feedback", { headers: { Authorization: `Bearer ${getToken()}` } });
    if (r.ok) setList(await r.json());
  };

  useEffect(() => { load(); }, []);

  const openEdit = (f: FeedbackItem) => {
    setEditItem(f);
    setReply(f.adminReply || "");
    setStatus(f.status);
  };

  const handleSave = async () => {
    if (!editItem) return;
    setSaving(true);
    await fetch(`/api/admin/feedback/${editItem.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
      body: JSON.stringify({ status, adminReply: reply }),
    });
    setSaving(false);
    setEditItem(null);
    load();
  };

  const handleDelete = async (item: FeedbackItem) => {
    if (!window.confirm("确定删除这条反馈吗？图片附件也会一起删除。")) return;
    await fetch(`/api/admin/feedback/${item.id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    load();
  };

  const statusLabel = (s: string) => ({ recorded: "已记录", inProgress: "正在解决", resolved: "已解决" }[s] || s);

  const statusVariant = (s: string): "default" | "warning" | "success" => {
    if (s === "resolved") return "success";
    if (s === "inProgress") return "warning";
    return "default";
  };

  const columns = [
    { key: "createdAt", header: "时间", render: (r: FeedbackItem) => new Date(r.createdAt).toLocaleString("zh-CN"), className: "whitespace-nowrap" },
    { key: "userId", header: "用户ID", className: "whitespace-nowrap" },
    { key: "content", header: "内容", render: (r: FeedbackItem) => <span className="line-clamp-2">{r.content}</span> },
    {
      key: "attachments",
      header: "图片",
      render: (r: FeedbackItem) => (r.attachments?.length ? (
        <div className="flex gap-1.5">
          {r.attachments.slice(0, 4).map((attachment) => (
            <button key={attachment.id} onClick={() => setPreview(attachment)} className="size-10 overflow-hidden rounded-md border border-border">
              <img src={attachment.url} alt={attachment.originalName} className="size-full object-cover" />
            </button>
          ))}
        </div>
      ) : <span className="text-xs text-muted-foreground">无</span>),
    },
    { key: "status", header: "状态", render: (r: FeedbackItem) => <Badge variant={statusVariant(r.status)}>{statusLabel(r.status)}</Badge>, className: "whitespace-nowrap" },
    { key: "adminReply", header: "回复", render: (r: FeedbackItem) => r.adminReply ? <span className="text-xs text-primary/80">{r.adminReply.slice(0, 30)}...</span> : <span className="text-xs text-muted-foreground">未回复</span> },
    { key: "actions", header: "操作", render: (r: FeedbackItem) => (
      <div className="flex items-center gap-3">
        <button onClick={() => openEdit(r)} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
          <MessageSquare className="size-3" /> 回复
        </button>
        <button onClick={() => handleDelete(r)} className="flex items-center gap-1 text-xs text-red-500 hover:text-red-400">
          <Trash2 className="size-3" /> 删除
        </button>
      </div>
    ), className: "whitespace-nowrap" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-foreground">反馈列表（共 {list.length} 条）</h3>
      </div>

      <Table columns={columns} data={list} />

      <Dialog open={!!editItem} onClose={() => setEditItem(null)} title="回复反馈">
        <div className="space-y-4">
          <div>
            <label className="text-sm font-medium">反馈内容</label>
            <p className="mt-1.5 rounded-lg bg-muted p-3 text-sm text-muted-foreground">{editItem?.content}</p>
          </div>
          {(editItem?.attachments?.length || 0) > 0 && (
            <div>
              <label className="text-sm font-medium">图片附件</label>
              <div className="mt-1.5 flex gap-2">
                {editItem!.attachments!.map((attachment) => (
                  <button key={attachment.id} onClick={() => setPreview(attachment)} className="size-16 overflow-hidden rounded-lg border border-border">
                    <img src={attachment.url} alt={attachment.originalName} className="size-full object-cover" />
                  </button>
                ))}
              </div>
            </div>
          )}
          <div>
            <label className="text-sm font-medium">状态</label>
            <Select
              value={status}
              onChange={setStatus}
              options={[
                { value: "recorded", label: "已记录" },
                { value: "inProgress", label: "正在解决" },
                { value: "resolved", label: "已解决" },
              ]}
              className="mt-1.5"
            />
          </div>
          <div>
            <label className="text-sm font-medium">管理员回复</label>
            <textarea
              value={reply}
              onChange={(e) => setReply(e.target.value)}
              rows={3}
              className="mt-1.5 w-full resize-y rounded-lg border border-border bg-background px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ring"
              placeholder="输入回复内容..."
            />
          </div>
          <button onClick={handleSave} disabled={saving} className="w-full rounded-lg bg-primary py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50">
            {saving ? "保存中..." : "保存"}
          </button>
        </div>
      </Dialog>

      <Dialog open={!!preview} onClose={() => setPreview(null)} title={preview?.originalName || "图片预览"} className="max-w-3xl">
        {preview && <img src={preview.url} alt={preview.originalName} className="max-h-[70vh] w-full rounded-lg object-contain" />}
      </Dialog>
    </div>
  );
}
