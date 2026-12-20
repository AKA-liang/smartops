"use client";

import { useState, useEffect } from "react";
import { Card, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { getToken } from "@/lib/auth";

type Prompt = { id: number; name: string; content: string; isActive: boolean; updatedAt: string };

export function PromptEditorTab() {
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [showDialog, setShowDialog] = useState(false);
  const [editPrompt, setEditPrompt] = useState<Prompt | null>(null);
  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);

  const load = async () => {
    const r = await fetch("/api/admin/prompts", { headers: { Authorization: `Bearer ${getToken()}` } });
    setPrompts(await r.json());
  };

  useEffect(() => { load(); }, []);

  const openCreate = () => {
    setEditPrompt(null);
    setName("");
    setContent("");
    setShowDialog(true);
  };

  const openEdit = (p: Prompt) => {
    setEditPrompt(p);
    setName(p.name);
    setContent(p.content);
    setShowDialog(true);
  };

  const handleSave = async () => {
    setSaving(true);
    const method = editPrompt ? "PUT" : "POST";
    const url = editPrompt ? `/api/admin/prompts/${editPrompt.id}` : "/api/admin/prompts";
    await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
      body: JSON.stringify({ name, content }),
    });
    setSaving(false);
    setShowDialog(false);
    load();
  };

  const activate = async (id: number) => {
    await fetch(`/api/admin/prompts/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
      body: JSON.stringify({ isActive: true }),
    });
    load();
  };

  return (
    <div className="max-w-2xl space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-foreground">提示词版本列表</h3>
        <button onClick={openCreate} className="rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary/90">新建提示词</button>
      </div>

      {prompts.map((p) => (
        <Card key={p.id} className={p.isActive ? "ring-1 ring-primary/30" : ""}>
          <CardHeader className="flex flex-row items-start justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                {p.name}
                {p.isActive && <Badge variant="success">当前生效</Badge>}
              </CardTitle>
              <CardDescription>更新于 {new Date(p.updatedAt).toLocaleString("zh-CN")}</CardDescription>
            </div>
            <div className="flex gap-2">
              {!p.isActive && (
                <button onClick={() => activate(p.id)} className="text-xs text-primary hover:underline">启用</button>
              )}
              <button onClick={() => openEdit(p)} className="text-xs text-muted-foreground hover:text-foreground">编辑</button>
            </div>
          </CardHeader>
        </Card>
      ))}

      <Dialog open={showDialog} onClose={() => setShowDialog(false)} title={editPrompt ? "编辑提示词" : "新建提示词"}>
        <div className="space-y-4">
          <div>
            <label className="text-sm font-medium">名称</label>
            <Input value={name} onChange={(e) => setName(e.target.value)} className="mt-1.5" placeholder="default" />
          </div>
          <div>
            <label className="text-sm font-medium">内容</label>
            <textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              rows={12}
              className="mt-1.5 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono outline-none focus:ring-2 focus:ring-ring resize-y"
            />
            <p className="text-xs text-muted-foreground mt-1">可用变量: {"{{role}}"} {"{{tool_list}}"}</p>
          </div>
          <button onClick={handleSave} disabled={saving || !name || !content} className="w-full rounded-lg bg-primary py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50">
            {saving ? "保存中..." : "保存"}
          </button>
        </div>
      </Dialog>
    </div>
  );
}
