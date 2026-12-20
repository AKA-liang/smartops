"use client";

import { useState, useEffect, useCallback } from "react";
import { Star, Trash2, Tag, Search, X, Edit3, Check, ExternalLink, ArrowLeftRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getToken } from "@/lib/auth";
import { TagSelector } from "@/components/daily-report/tag-selector";

interface FavoriteItem {
  id: number;
  productId: string;
  productName: string;
  categoryName: string;
  priceAtTime: number | null;
  commissionAtTime: number | null;
  salesAtTime: number | null;
  imageUrl: string | null;
  tags: string;
  status: string;
  notes: string;
  createdAt: string;
}

const STATUSES = ["待联系", "已推荐", "已签约", "暂不考虑"];

export default function FavoritesPage() {
  const router = useRouter();
  const [items, setItems] = useState<FavoriteItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editNotes, setEditNotes] = useState("");
  const [editingTagsId, setEditingTagsId] = useState<number | null>(null);

  const load = useCallback(async () => {
    const token = getToken();
    if (!token) return;
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);
    const r = await fetch(`/api/favorites?${params}`, { headers: { Authorization: `Bearer ${token}` } });
    if (r.ok) setItems((await r.json()).items || []);
    setLoading(false);
  }, [search, statusFilter]);

  useEffect(() => { load(); }, [load]);

  const handleDelete = async (ids: number[]) => {
    const token = getToken();
    if (!token) return;
    await fetch(`/api/favorites`, { method: "DELETE", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ ids }) });
    setItems((p) => p.filter((i) => !ids.includes(i.id)));
    setSelected(new Set());
  };

  const handleStatusChange = async (id: number, status: string) => {
    const token = getToken();
    if (!token) return;
    await fetch("/api/favorites", { method: "PUT", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ id, status }) });
    setItems((p) => p.map((i) => (i.id === id ? { ...i, status } : i)));
  };

  const handleNotesSave = async (id: number) => {
    const token = getToken();
    if (!token) return;
    await fetch("/api/favorites", { method: "PUT", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ id, notes: editNotes }) });
    setItems((p) => p.map((i) => (i.id === id ? { ...i, notes: editNotes } : i)));
    setEditingId(null);
  };

  const handleTagsSave = async (id: number, tags: string[]) => {
    const token = getToken();
    if (!token) return;
    await fetch("/api/favorites", { method: "PUT", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ id, tags }) });
    setItems((p) => p.map((i) => (i.id === id ? { ...i, tags: JSON.stringify(tags) } : i)));
  };

  const toggleSelect = (id: number) => {
    setSelected((prev) => { const n = new Set(prev); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  };

  const getStatusColor = (s: string) => {
    switch (s) {
      case "待联系": return "bg-yellow-500/10 text-yellow-600";
      case "已推荐": return "bg-blue-500/10 text-blue-600";
      case "已签约": return "bg-green-500/10 text-green-600";
      default: return "bg-muted/30 text-muted-foreground";
    }
  };

  const parseTags = (tags: string): string[] => {
    try { return JSON.parse(tags || "[]"); } catch (e) { console.error("tags parse:", e); return []; }
  };

  const fmtPrice = (n: number | null) => n != null ? "¥" + n.toFixed(2) : null;
  const fmtCommission = (n: number | null) => n != null ? n + "%" : null;
  const fmtSales = (n: number | null) => {
    if (n == null) return null;
    return n >= 10000 ? (n / 10000).toFixed(1) + "万" : n.toLocaleString();
  };

  if (loading) return <div className="max-w-4xl mx-auto p-8 text-muted-foreground text-sm">加载中...</div>;

  const selectedProductIds = items.filter(i => selected.has(i.id)).map(i => i.productId);

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-4">
      <div className="flex items-center gap-3">
        <div className="size-8 rounded-lg bg-gradient-to-br from-amber-400 to-orange-500 flex items-center justify-center">
          <Star className="size-4 text-white" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-foreground">商品收藏夹</h2>
          <p className="text-xs text-muted-foreground">{items.length} 件商品</p>
        </div>
        {selected.size > 0 && (
          <div className="ml-auto flex items-center gap-1.5">
            {selected.size >= 2 && (
              <button onClick={() => router.push(`/compare?ids=${selectedProductIds.slice(0, 5).join(",")}`)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-3 py-1.5 text-xs font-medium text-primary transition-colors">
                <ArrowLeftRight className="size-3" /> 对比 ({Math.min(selected.size, 5)})
              </button>
            )}
            <button onClick={() => handleDelete(Array.from(selected))} className="inline-flex items-center gap-1.5 rounded-lg bg-red-500/10 hover:bg-red-500/20 px-3 py-1.5 text-xs font-medium text-red-500 transition-colors">
              <Trash2 className="size-3" /> 删除 ({selected.size})
            </button>
          </div>
        )}
      </div>

      {/* Filters */}
      <div className="flex gap-2 flex-wrap">
        <div className="flex-1 min-w-[200px] relative">
          <Search className="size-3 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input placeholder="搜索商品名..." value={search} onChange={(e) => setSearch(e.target.value)}
            className="w-full h-8 pl-7 pr-2 rounded-lg border border-border/50 bg-muted/30 text-xs focus:outline-none focus:ring-1 focus:ring-primary/50" />
        </div>
        {STATUSES.map((s) => (
          <button key={s} onClick={() => setStatusFilter(statusFilter === s ? "" : s)}
            className={`px-2.5 py-1 rounded-md text-xs transition-colors ${statusFilter === s ? "bg-primary/10 text-primary font-medium" : "bg-muted/30 text-muted-foreground hover:text-foreground"}`}>{s}</button>
        ))}
      </div>

      {items.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground text-sm">
          <Star className="size-8 mx-auto mb-3 opacity-20" />
          <p>暂无收藏</p>
          <p className="text-xs mt-1">在商品详情页或推荐结果中点击星标收藏</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-2">
          {items.map((item) => (
            <div key={item.id} className={`glass-card rounded-xl p-4 flex items-start gap-3 transition-colors ${selected.has(item.id) ? "ring-2 ring-primary/30" : ""}`}>
              <input type="checkbox" checked={selected.has(item.id)} onChange={() => toggleSelect(item.id)} className="mt-1 rounded" />
              {item.imageUrl ? (
                <img src={item.imageUrl} alt="" className="size-12 rounded-lg object-cover border border-border/30 shrink-0" loading="lazy" />
              ) : (
                <div className="size-12 rounded-lg bg-muted/30 border border-border/30 flex items-center justify-center shrink-0">
                  <Star className="size-4 text-muted-foreground/20" />
                </div>
              )}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <Link href={`/products?id=${item.productId}`} className="text-sm font-medium text-foreground truncate hover:text-primary transition-colors inline-flex items-center gap-1">
                    {item.productName}
                    <ExternalLink className="size-3 text-muted-foreground/40" />
                  </Link>
                  <span className="text-[10px] text-muted-foreground bg-muted/30 px-1.5 py-0.5 rounded">ID: {item.productId}</span>
                </div>
                <div className="flex items-center gap-2 mt-1 flex-wrap">
                  <span className="text-[10px] text-muted-foreground">{item.categoryName}</span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded-full ${getStatusColor(item.status)}`}>{item.status}</span>
                  {fmtPrice(item.priceAtTime) && <span className="text-[10px] text-foreground/70 font-mono">{fmtPrice(item.priceAtTime)}</span>}
                  {fmtCommission(item.commissionAtTime) && <span className="text-[10px] text-foreground/70">佣金 {fmtCommission(item.commissionAtTime)}</span>}
                  {fmtSales(item.salesAtTime) && <span className="text-[10px] text-foreground/70">销量 {fmtSales(item.salesAtTime)}</span>}
                  {editingTagsId === item.id ? (
                    <div className="flex items-center gap-1 mt-1">
                      <TagSelector selected={parseTags(item.tags)} onChange={(tags) => handleTagsSave(item.id, tags)} compact />
                    </div>
                  ) : (
                    parseTags(item.tags).map((t, i) => (
                      <span key={i} className="text-[10px] px-1.5 py-0.5 rounded-full bg-muted/40 text-muted-foreground"><Tag className="size-2.5 inline mr-0.5" />{t}</span>
                    ))
                  )}
                </div>
                {editingId === item.id ? (
                  <div className="flex gap-1 mt-2">
                    <input value={editNotes} onChange={(e) => setEditNotes(e.target.value)} placeholder="备注..." className="flex-1 h-7 text-xs rounded border border-border/50 bg-muted/20 px-2" />
                    <button onClick={() => handleNotesSave(item.id)} className="p-1 text-green-500"><Check className="size-3" /></button>
                    <button onClick={() => setEditingId(null)} className="p-1 text-muted-foreground"><X className="size-3" /></button>
                  </div>
                ) : item.notes ? (
                  <p className="text-xs text-muted-foreground mt-1.5 italic">{item.notes}</p>
                ) : null}
              </div>
              <div className="flex items-center gap-0.5 shrink-0">
                <select value={item.status} onChange={(e) => handleStatusChange(item.id, e.target.value)}
                  className="h-7 text-[10px] rounded border border-border/50 bg-muted/20 px-1 focus:outline-none">
                  {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <button onClick={() => { setEditingId(item.id); setEditNotes(item.notes || ""); }} className="p-1 text-muted-foreground hover:text-foreground"><Edit3 className="size-3" /></button>
                <button onClick={() => setEditingTagsId(editingTagsId === item.id ? null : item.id)} className={`p-1 ${editingTagsId === item.id ? "text-primary" : "text-muted-foreground"} hover:text-foreground`} title="编辑标签"><Tag className="size-3" /></button>
                <button onClick={() => handleDelete([item.id])} className="p-1 text-muted-foreground hover:text-red-500"><Trash2 className="size-3" /></button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
