"use client";

import { useState, useEffect, useCallback } from "react";
import { ListTodo, Search, Plus, Trash2, ExternalLink, Check, X, Info } from "lucide-react";
import Link from "next/link";
import { getToken } from "@/lib/auth";
import {
  SELECTION_STATUS_LABELS,
  SELECTION_SOURCE_LABELS,
  SelectionItemData,
  DuplicateCandidate,
} from "@/lib/selection";

const STATUSES = Object.keys(SELECTION_STATUS_LABELS);
const EMPTY_CREATE_FORM = {
  productId: "",
  productName: "",
  shopName: "",
  categoryName: "",
  notes: "",
};

export default function SelectionPage() {
  const [items, setItems] = useState<SelectionItemData[]>([]);
  const [loading, setLoading] = useState(true);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editNotes, setEditNotes] = useState("");

  // Create modal
  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createForm, setCreateForm] = useState(EMPTY_CREATE_FORM);

  // Duplicate hint
  const [duplicates, setDuplicates] = useState<{
    exact: DuplicateCandidate[];
    fuzzy: DuplicateCandidate[];
  } | null>(null);
  const [showDupHint, setShowDupHint] = useState(false);
  const [duplicateNotice, setDuplicateNotice] = useState("");

  const limit = 20;

  const load = useCallback(async () => {
    const token = getToken();
    if (!token) return;
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);
    if (categoryFilter) params.set("category", categoryFilter);
    params.set("limit", String(limit));
    params.set("offset", String(page * limit));

    const r = await fetch(`/api/selection?${params}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (r.ok) {
      const data = await r.json();
      setItems(data.items || []);
      setTotal(data.total || 0);
    }
    setLoading(false);
  }, [search, statusFilter, categoryFilter, page]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDelete = async (id: number) => {
    const token = getToken();
    if (!token) return;
    await fetch(`/api/selection?id=${id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    setItems((p) => p.filter((i) => i.id !== id));
    setTotal((t) => t - 1);
  };

  const handleStatusChange = async (id: number, status: string) => {
    const token = getToken();
    if (!token) return;
    await fetch(`/api/selection/${id}`, {
      method: "PATCH",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ status }),
    });
    setItems((p) => p.map((i) => (i.id === id ? { ...i, status } : i)));
  };

  const handleNotesSave = async (id: number) => {
    const token = getToken();
    if (!token) return;
    await fetch(`/api/selection/${id}`, {
      method: "PATCH",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ notes: editNotes }),
    });
    setItems((p) =>
      p.map((i) => (i.id === id ? { ...i, notes: editNotes } : i))
    );
    setEditingId(null);
  };

  const handleCreate = async () => {
    if (!createForm.productName) return;
    setCreating(true);
    const token = getToken();
    if (!token) {
      setCreating(false);
      return;
    }
    const r = await fetch("/api/selection", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        productId: createForm.productId.trim(),
        platformProductId: createForm.productId.trim() || null,
        productName: createForm.productName,
        shopName: createForm.shopName,
        categoryName: createForm.categoryName,
        notes: createForm.notes || null,
        source: "manual",
      }),
    });
    const data = await r.json();
    setCreating(false);

    if (data.duplicate) {
      setDuplicates(data.duplicates || { exact: [], fuzzy: [] });
      setDuplicateNotice("该商品已在选品池中，未重复创建。");
      setShowDupHint(true);
      setShowCreate(false);
      setCreateForm(EMPTY_CREATE_FORM);
      return;
    }

    if (data.duplicates) {
      const dup = data.duplicates as {
        exact: DuplicateCandidate[];
        fuzzy: DuplicateCandidate[];
      };
      if (dup.exact.length > 0 || dup.fuzzy.length > 0) {
        setDuplicates(dup);
        setDuplicateNotice("");
        setShowDupHint(true);
      }
    }

    if (data.item) {
      setItems((p) => [data.item, ...p]);
      setTotal((t) => t + 1);
    }
    setShowCreate(false);
    setCreateForm(EMPTY_CREATE_FORM);
  };

  const getStatusColor = (s: string) => {
    switch (s) {
      case "pending":
        return "bg-yellow-500/10 text-yellow-600";
      case "contacting":
        return "bg-blue-500/10 text-blue-600";
      case "sampled":
        return "bg-purple-500/10 text-purple-600";
      case "listed":
        return "bg-green-500/10 text-green-600";
      case "abandoned":
        return "bg-muted/30 text-muted-foreground";
      default:
        return "bg-muted/30 text-muted-foreground";
    }
  };

  const totalPages = Math.ceil(total / limit);

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="size-8 rounded-lg bg-gradient-to-br from-emerald-400 to-teal-500 flex items-center justify-center">
          <ListTodo className="size-4 text-white" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-foreground">选品池</h2>
          <p className="text-xs text-muted-foreground">{total} 条记录</p>
        </div>
        <button
          onClick={() => {
            setDuplicates(null);
            setShowDupHint(false);
            setDuplicateNotice("");
            setShowCreate(true);
          }}
          className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
        >
          <Plus className="size-4" /> 创建选品
        </button>
      </div>

      {/* Filters */}
      <div className="flex gap-2 flex-wrap">
        <div className="flex-1 min-w-[200px] relative">
          <Search className="size-3 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input
            placeholder="搜索商品名或店铺..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(0);
            }}
            className="w-full h-8 pl-7 pr-2 rounded-lg border border-border/50 bg-muted/30 text-xs focus:outline-none focus:ring-1 focus:ring-primary/50"
          />
        </div>
        <input
          placeholder="类目筛选..."
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setPage(0);
          }}
          className="w-32 h-8 px-2 rounded-lg border border-border/50 bg-muted/30 text-xs focus:outline-none focus:ring-1 focus:ring-primary/50"
        />
        {STATUSES.map((s) => (
          <button
            key={s}
            onClick={() => {
              setStatusFilter(statusFilter === s ? "" : s);
              setPage(0);
            }}
            className={`px-2.5 py-1 rounded-md text-xs transition-colors ${
              statusFilter === s
                ? "bg-primary/10 text-primary font-medium"
                : "bg-muted/30 text-muted-foreground hover:text-foreground"
            }`}
          >
            {SELECTION_STATUS_LABELS[s]}
          </button>
        ))}
      </div>

      {/* Duplicate Hint Banner */}
      {showDupHint && duplicates && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 space-y-2">
          <div className="flex items-center gap-2">
            <Info className="size-4 text-amber-500" />
            <span className="text-sm font-medium text-amber-600">发现可能的重复记录</span>
            <button
              onClick={() => setShowDupHint(false)}
              className="ml-auto text-muted-foreground hover:text-foreground"
            >
              <X className="size-3" />
            </button>
          </div>
          {(duplicates.exact.length > 0 || duplicates.fuzzy.length > 0) && (
            <div className="space-y-1 text-xs text-muted-foreground">
              {duplicateNotice && (
                <div className="text-amber-600 font-medium">{duplicateNotice}</div>
              )}
              {duplicates.exact.map((d) => (
                <div key={d.id} className="flex items-center gap-2">
                  <span className="text-amber-500 font-medium">[同商品ID]</span>
                  <span>{d.productName.slice(0, 30)}</span>
                  <span>· {d.ownerName}</span>
                  <span>· {SELECTION_STATUS_LABELS[d.status]}</span>
                  <span className="text-muted-foreground/50">{d.createdAt?.slice(0, 10)}</span>
                  {d.notes && <span className="italic">"{d.notes}"</span>}
                </div>
              ))}
              {duplicates.fuzzy.map((d) => (
                <div key={d.id} className="flex items-center gap-2">
                  <span className="text-amber-500 font-medium">[同店铺同品名]</span>
                  <span>{d.productName.slice(0, 30)}</span>
                  <span>· {d.ownerName}</span>
                  <span>· {SELECTION_STATUS_LABELS[d.status]}</span>
                  <span className="text-muted-foreground/50">{d.createdAt?.slice(0, 10)}</span>
                  {d.notes && <span className="italic">"{d.notes}"</span>}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Items */}
      {loading ? (
        <div className="text-center py-16 text-muted-foreground text-sm">加载中...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground text-sm">
          <ListTodo className="size-8 mx-auto mb-3 opacity-20" />
          <p>暂无选品记录</p>
          <p className="text-xs mt-1">点击"创建选品"开始记录团队选品</p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-2">
            {items.map((item) => (
              <div
                key={item.id}
                className="glass-card rounded-xl p-4 flex items-start gap-3 transition-colors"
              >
                {item.imageUrl ? (
                  <img
                    src={item.imageUrl}
                    alt=""
                    className="size-12 rounded-lg object-cover border border-border/30 shrink-0"
                    loading="lazy"
                  />
                ) : (
                  <div className="size-12 rounded-lg bg-muted/30 border border-border/30 flex items-center justify-center shrink-0">
                    <ListTodo className="size-4 text-muted-foreground/20" />
                  </div>
                )}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Link
                      href={`/products?id=${item.productId}`}
                      className="text-sm font-medium text-foreground truncate hover:text-primary transition-colors inline-flex items-center gap-1"
                    >
                      {item.productName}
                      <ExternalLink className="size-3 text-muted-foreground/40" />
                    </Link>
                    <span className="text-[10px] text-muted-foreground bg-muted/30 px-1.5 py-0.5 rounded">
                      ID: {item.productId || "-"}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 mt-1 flex-wrap">
                    <span className="text-[10px] text-muted-foreground">
                      {item.shopName}
                    </span>
                    <span className="text-[10px] text-muted-foreground">
                      {item.categoryName}
                    </span>
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded-full ${getStatusColor(
                        item.status
                      )}`}
                    >
                      {SELECTION_STATUS_LABELS[item.status] || item.status}
                    </span>
                    <span className="text-[10px] text-muted-foreground/50">
                      {SELECTION_SOURCE_LABELS[item.source] || item.source}
                    </span>
                    <span className="text-[10px] text-muted-foreground/50">
                      {item.owner?.displayName || "未知"}
                    </span>
                  </div>
                  {editingId === item.id ? (
                    <div className="flex gap-1 mt-2">
                      <input
                        value={editNotes}
                        onChange={(e) => setEditNotes(e.target.value)}
                        placeholder="备注..."
                        className="flex-1 h-7 text-xs rounded border border-border/50 bg-muted/20 px-2"
                      />
                      <button
                        onClick={() => handleNotesSave(item.id)}
                        className="p-1 text-green-500"
                      >
                        <Check className="size-3" />
                      </button>
                      <button
                        onClick={() => setEditingId(null)}
                        className="p-1 text-muted-foreground"
                      >
                        <X className="size-3" />
                      </button>
                    </div>
                  ) : item.notes ? (
                    <p className="text-xs text-muted-foreground mt-1.5 italic">
                      {item.notes}
                    </p>
                  ) : null}
                </div>
                <div className="flex items-center gap-0.5 shrink-0">
                  <select
                    value={item.status}
                    onChange={(e) => handleStatusChange(item.id, e.target.value)}
                    className="h-7 text-[10px] rounded border border-border/50 bg-muted/20 px-1 focus:outline-none"
                  >
                    {STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {SELECTION_STATUS_LABELS[s]}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => {
                      setEditingId(item.id);
                      setEditNotes(item.notes || "");
                    }}
                    className="p-1 text-muted-foreground hover:text-foreground"
                    title="编辑备注"
                  >
                    <Info className="size-3" />
                  </button>
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="p-1 text-muted-foreground hover:text-red-500"
                  >
                    <Trash2 className="size-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-2 pt-4">
              <button
                onClick={() => setPage(Math.max(0, page - 1))}
                disabled={page === 0}
                className="px-3 py-1 text-xs rounded-lg bg-muted/30 hover:bg-muted/50 disabled:opacity-30 transition-colors"
              >
                上一页
              </button>
              <span className="text-xs text-muted-foreground">
                {page + 1} / {totalPages}
              </span>
              <button
                onClick={() => setPage(Math.min(totalPages - 1, page + 1))}
                disabled={page >= totalPages - 1}
                className="px-3 py-1 text-xs rounded-lg bg-muted/30 hover:bg-muted/50 disabled:opacity-30 transition-colors"
              >
                下一页
              </button>
            </div>
          )}
        </>
      )}

      {/* Create Modal */}
      {showCreate && (
        <div
          className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowCreate(false);
          }}
        >
          <div className="glass-card rounded-xl p-6 w-full max-w-md space-y-4">
            <h3 className="text-base font-semibold text-foreground">创建选品记录</h3>
            <div className="space-y-3">
              <input
                value={createForm.productId}
                onChange={(e) =>
                  setCreateForm((p) => ({ ...p, productId: e.target.value }))
                }
                placeholder="商品 ID（选填）"
                className="w-full h-9 px-3 rounded-lg border border-border/50 bg-muted/30 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50"
              />
              <input
                value={createForm.productName}
                onChange={(e) =>
                  setCreateForm((p) => ({ ...p, productName: e.target.value }))
                }
                placeholder="商品名称 *"
                className="w-full h-9 px-3 rounded-lg border border-border/50 bg-muted/30 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50"
              />
              <input
                value={createForm.shopName}
                onChange={(e) =>
                  setCreateForm((p) => ({ ...p, shopName: e.target.value }))
                }
                placeholder="店铺名称"
                className="w-full h-9 px-3 rounded-lg border border-border/50 bg-muted/30 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50"
              />
              <input
                value={createForm.categoryName}
                onChange={(e) =>
                  setCreateForm((p) => ({ ...p, categoryName: e.target.value }))
                }
                placeholder="类目名称"
                className="w-full h-9 px-3 rounded-lg border border-border/50 bg-muted/30 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50"
              />
              <textarea
                value={createForm.notes}
                onChange={(e) =>
                  setCreateForm((p) => ({ ...p, notes: e.target.value }))
                }
                placeholder="备注（选填）"
                rows={2}
                className="w-full px-3 py-2 rounded-lg border border-border/50 bg-muted/30 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50 resize-none"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setShowCreate(false)}
                className="px-4 py-2 text-sm rounded-lg bg-muted/30 hover:bg-muted/50 transition-colors"
              >
                取消
              </button>
              <button
                onClick={handleCreate}
                disabled={creating || !createForm.productName}
                className="px-4 py-2 text-sm rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50 transition-colors"
              >
                {creating ? "创建中..." : "创建"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
