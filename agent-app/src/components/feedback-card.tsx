"use client";

import { useEffect, useMemo, useState } from "react";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { getToken } from "@/lib/auth";
import { ImagePlus, MessageSquare, Send, X } from "lucide-react";

type FeedbackAttachment = {
  id: string;
  originalName: string;
  mimeType: string;
  sizeBytes: number;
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

export function FeedbackCard() {
  const [showDialog, setShowDialog] = useState(false);
  const [content, setContent] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [myFeedbacks, setMyFeedbacks] = useState<FeedbackItem[]>([]);

  const previews = useMemo(
    () => files.map((file) => ({ file, url: URL.createObjectURL(file) })),
    [files],
  );

  useEffect(() => () => previews.forEach((item) => URL.revokeObjectURL(item.url)), [previews]);

  const load = async () => {
    const r = await fetch("/api/feedback", { headers: { Authorization: `Bearer ${getToken()}` } });
    if (r.ok) setMyFeedbacks(await r.json());
  };

  useEffect(() => { load(); }, []);

  const submit = async () => {
    if (!content.trim()) return;
    setSending(true);
    setError("");
    const form = new FormData();
    form.set("content", content);
    files.forEach((file) => form.append("images", file));
    const resp = await fetch("/api/feedback", {
      method: "POST",
      headers: { Authorization: `Bearer ${getToken()}` },
      body: form,
    });
    if (!resp.ok) {
      const data = await resp.json().catch(() => ({}));
      setError(data.error || "提交失败");
      setSending(false);
      return;
    }
    setSending(false);
    setContent("");
    setFiles([]);
    setShowDialog(false);
    load();
  };

  const statusLabel = (s: string) => {
    const map: Record<string, string> = { recorded: "已记录", inProgress: "正在解决", resolved: "已解决" };
    return map[s] || s;
  };

  const statusVariant = (s: string): "warning" | "default" | "success" => {
    if (s === "resolved") return "success";
    if (s === "inProgress") return "warning";
    return "default";
  };

  const handleFiles = (nextFiles: FileList | null) => {
    if (!nextFiles) return;
    setError("");
    const accepted = Array.from(nextFiles).filter((file) => file.type.startsWith("image/"));
    setFiles((prev) => [...prev, ...accepted].slice(0, 4));
  };

  return (
    <>
      <Card className="cursor-pointer transition-all hover:-translate-y-0.5 hover:shadow-md" onClick={() => setShowDialog(true)}>
        <CardHeader className="flex flex-row items-start justify-between">
          <div>
            <CardTitle className="flex items-center gap-2 text-sm">
              <MessageSquare className="size-4 text-primary" />
              问题反馈
            </CardTitle>
            <CardDescription>遇到问题时可以附图说明，管理员更容易复现。</CardDescription>
          </div>
        </CardHeader>

        {myFeedbacks.length > 0 && (
          <CardContent className="space-y-2 border-t pt-3">
            {myFeedbacks.slice(0, 3).map((f) => (
              <div key={f.id} className="flex items-center justify-between text-xs">
                <span className="max-w-[60%] truncate text-muted-foreground">{f.content}</span>
                <div className="flex items-center gap-1.5">
                  {(f.attachments?.length || 0) > 0 && <ImagePlus className="size-3 text-primary" />}
                  <Badge variant={statusVariant(f.status)}>{statusLabel(f.status)}</Badge>
                </div>
              </div>
            ))}
            {myFeedbacks.length > 3 && (
              <p className="text-xs text-muted-foreground">还有 {myFeedbacks.length - 3} 条反馈...</p>
            )}
          </CardContent>
        )}
      </Card>

      <Dialog open={showDialog} onClose={() => setShowDialog(false)} title="提交问题反馈">
        <div className="space-y-4">
          <div>
            <label className="text-sm font-medium">问题描述</label>
            <textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              rows={4}
              className="mt-1.5 w-full resize-y rounded-lg border border-border bg-background px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ring"
              placeholder="请描述你看到的问题、操作步骤、期望结果..."
            />
          </div>

          <div>
            <label className="text-sm font-medium">截图附件</label>
            <label className="mt-1.5 flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-border bg-muted/30 px-3 py-3 text-sm text-muted-foreground hover:text-foreground">
              <ImagePlus className="size-4" />
              上传图片，最多 4 张
              <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple className="hidden" onChange={(e) => handleFiles(e.target.files)} />
            </label>
            {previews.length > 0 && (
              <div className="mt-2 grid grid-cols-4 gap-2">
                {previews.map((item, index) => (
                  <div key={item.url} className="relative overflow-hidden rounded-lg border border-border">
                    <img src={item.url} alt="" className="aspect-square w-full object-cover" />
                    <button
                      type="button"
                      onClick={() => setFiles((prev) => prev.filter((_, i) => i !== index))}
                      className="absolute right-1 top-1 rounded-full bg-black/60 p-1 text-white"
                    >
                      <X className="size-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {error && <p className="text-xs text-red-500">{error}</p>}

          <button onClick={submit} disabled={sending || !content.trim()} className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50">
            <Send className="size-3.5" />
            {sending ? "提交中..." : "提交反馈"}
          </button>

          {myFeedbacks.length > 0 && (
            <div className="space-y-2 border-t pt-3">
              <p className="text-xs font-medium text-muted-foreground">反馈历史</p>
              {myFeedbacks.map((f) => (
                <div key={f.id} className="space-y-2 rounded-lg border border-border p-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">{new Date(f.createdAt).toLocaleString("zh-CN")}</span>
                    <Badge variant={statusVariant(f.status)}>{statusLabel(f.status)}</Badge>
                  </div>
                  <p className="text-foreground/80">{f.content}</p>
                  {(f.attachments?.length || 0) > 0 && (
                    <div className="flex gap-1.5">
                      {f.attachments!.map((attachment) => (
                        <a key={attachment.id} href={attachment.url} target="_blank" className="block size-12 overflow-hidden rounded border border-border" rel="noreferrer">
                          <img src={attachment.url} alt={attachment.originalName} className="size-full object-cover" />
                        </a>
                      ))}
                    </div>
                  )}
                  {f.adminReply && (
                    <p className="rounded bg-primary/5 px-2 py-1 text-primary/80">管理员回复：{f.adminReply}</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </Dialog>
    </>
  );
}
