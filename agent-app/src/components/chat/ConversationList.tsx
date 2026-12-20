"use client";

import { useState, useEffect, useCallback } from "react";
import { cn } from "@/lib/utils";
import { Plus, Trash2, MessageCircle, ChevronRight } from "lucide-react";
import { getToken } from "@/lib/auth";

type ConvItem = { id: string; sessionId: string; title: string; createdAt: string };

type Props = {
  apiPrefix?: string;
  activeId: string | null;
  onSelect: (conv: ConvItem) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  collapsed: boolean;
  onToggle: () => void;
};

export function ConversationList({ activeId, onSelect, onNew, onDelete, collapsed, onToggle, apiPrefix }: Props) {
  const [convs, setConvs] = useState<ConvItem[]>([]);

  const load = useCallback(async () => {
    const r = await fetch(`${apiPrefix || "/api"}/conversations`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    if (r.ok) setConvs(await r.json());
  }, [apiPrefix]);

  useEffect(() => { load(); }, [load]);

  const handleDelete = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    await fetch(`${apiPrefix || "/api"}/conversations/${id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    onDelete(id);
    load();
  };

  return (
    <div className={cn("flex flex-col border-r border-border bg-sidebar/30 transition-all duration-200 overflow-hidden", collapsed ? "w-0" : "w-60")}>
      <div className="flex items-center justify-between px-3 h-10 border-b border-border">
        <span className="text-xs font-medium text-muted-foreground">会话历史</span>
        <div className="flex items-center gap-0.5">
          <button onClick={onNew} className="p-1 rounded hover:bg-muted transition-colors" title="新建会话">
            <Plus className="size-3.5 text-muted-foreground" />
          </button>
          <button onClick={onToggle} className="p-1 rounded hover:bg-muted transition-colors" title="收起">
            <ChevronRight className="size-3.5 text-muted-foreground" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto py-1">
        {convs.length === 0 && (
          <p className="px-3 py-4 text-xs text-muted-foreground text-center">暂无历史会话</p>
        )}
        {convs.map((c) => (
          <button
            key={c.id}
            onClick={() => onSelect(c)}
            className={cn(
              "w-full text-left px-3 py-2 text-sm transition-colors flex items-center gap-2 group",
              activeId === c.id
                ? "bg-primary/10 text-primary"
                : "text-foreground/70 hover:bg-muted/50",
            )}
          >
            <MessageCircle className="size-3.5 shrink-0" />
            <span className="flex-1 truncate">{c.title}</span>
            <button
              onClick={(e) => handleDelete(e, c.id)}
              className="shrink-0 p-0.5 rounded opacity-0 group-hover:opacity-100 hover:bg-destructive/10 text-muted-foreground hover:text-destructive transition-all"
              title="删除"
            >
              <Trash2 className="size-3" />
            </button>
          </button>
        ))}
      </div>
    </div>
  );
}
