"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Info, Megaphone, X } from "lucide-react";
import { getToken } from "@/lib/auth";

type Broadcast = {
  id: string;
  title: string;
  content: string;
  severity: "info" | "maintenance" | "critical";
  displayMode: "banner" | "modal" | "both";
  requireConfirm: boolean;
  endsAt: string | null;
};

const severityStyle = {
  info: {
    icon: Info,
    banner: "border-sky-500/30 bg-sky-500/10 text-sky-100",
    badge: "bg-sky-500/15 text-sky-300",
    label: "通知",
  },
  maintenance: {
    icon: Megaphone,
    banner: "border-amber-500/30 bg-amber-500/10 text-amber-100",
    badge: "bg-amber-500/15 text-amber-300",
    label: "维护",
  },
  critical: {
    icon: AlertTriangle,
    banner: "border-red-500/35 bg-red-500/10 text-red-100",
    badge: "bg-red-500/15 text-red-300",
    label: "紧急",
  },
};

export function GlobalBroadcast() {
  const [items, setItems] = useState<Broadcast[]>([]);
  const [dismissed, setDismissed] = useState<Set<string>>(() => new Set());
  const [modalId, setModalId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const token = getToken();
    fetch("/api/broadcasts/active", {
      cache: "no-store",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    })
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((data) => {
        if (cancelled) return;
        const next = Array.isArray(data?.items) ? data.items : [];
        setItems(next);
        const firstModal = next.find((item: Broadcast) => item.displayMode === "modal" || item.displayMode === "both");
        if (firstModal) {
          const dismissedKey = window.localStorage.getItem(`broadcast:dismissed:${firstModal.id}`);
          if (!dismissedKey || firstModal.requireConfirm) setModalId(firstModal.id);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const visibleBanners = useMemo(
    () => items.filter((item) => (item.displayMode === "banner" || item.displayMode === "both") && !dismissed.has(item.id)),
    [dismissed, items],
  );
  const modal = items.find((item) => item.id === modalId) || null;

  const dismiss = (id: string) => {
    setDismissed((prev) => new Set(prev).add(id));
    window.localStorage.setItem(`broadcast:dismissed:${id}`, String(Date.now()));
    if (modalId === id) setModalId(null);
  };

  if (items.length === 0) return null;

  return (
    <>
      {visibleBanners.length > 0 && (
        <div className="space-y-2 border-b border-border bg-background/95 px-4 py-2 md:px-6">
          {visibleBanners.map((item) => {
            const style = severityStyle[item.severity] || severityStyle.info;
            const Icon = style.icon;
            return (
              <div key={item.id} className={`flex items-start gap-3 rounded-lg border px-3 py-2 text-sm ${style.banner}`}>
                <Icon className="mt-0.5 size-4 shrink-0" />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${style.badge}`}>{style.label}</span>
                    <span className="font-medium text-foreground">{item.title}</span>
                  </div>
                  <p className="mt-1 break-words text-xs text-muted-foreground">{item.content}</p>
                </div>
                {!item.requireConfirm && (
                  <button onClick={() => dismiss(item.id)} className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground" aria-label="关闭广播">
                    <X className="size-4" />
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}

      {modal && (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/55 px-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-xl border border-border bg-background p-5 shadow-2xl">
            <div className="flex items-start gap-3">
              {(() => {
                const style = severityStyle[modal.severity] || severityStyle.info;
                const Icon = style.icon;
                return <Icon className="mt-1 size-5 shrink-0 text-primary" />;
              })()}
              <div className="min-w-0 flex-1">
                <h3 className="text-base font-semibold text-foreground">{modal.title}</h3>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{modal.content}</p>
                {modal.endsAt && (
                  <p className="mt-3 text-xs text-muted-foreground">预计结束：{new Date(modal.endsAt).toLocaleString("zh-CN", { hour12: false })}</p>
                )}
              </div>
            </div>
            <button onClick={() => dismiss(modal.id)} className="mt-5 w-full rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
              我知道了
            </button>
          </div>
        </div>
      )}
    </>
  );
}
