"use client";

import { useState, useEffect, useRef } from "react";
import { Search, X, Check } from "lucide-react";
import { Dialog } from "@/components/ui/dialog";

interface FavItem {
  id: number; productId: string; productName: string; categoryName: string; priceAtTime: number | null;
}

interface FavoritePickerProps {
  open: boolean;
  onClose: () => void;
  onSelect: (productIds: string[]) => void;
  multiple?: boolean;
  maxSelect?: number;
}

export function FavoritePicker({ open, onClose, onSelect, multiple, maxSelect = 5 }: FavoritePickerProps) {
  const [items, setItems] = useState<FavItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const abortRef = useRef<AbortController | null>(null);

  const fetchItems = (searchTerm?: string) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    const params = new URLSearchParams();
    if (searchTerm) params.set("search", searchTerm);
    fetch(`/api/favorites?${params}`, { signal: controller.signal })
      .then((r) => r.ok ? r.json() : null)
      .then((data) => setItems(data?.items || []))
      .catch((e) => { if (e.name !== "AbortError") setItems([]); })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (open) {
      setSearch("");
      setSelected(new Set());
      fetchItems();
    }
    return () => abortRef.current?.abort();
  }, [open]);

  useEffect(() => {
    const timer = setTimeout(() => fetchItems(search), 300);
    return () => clearTimeout(timer);
  }, [search]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (id: number) => {
    setSelected((prev) => {
      const n = new Set(prev);
      if (n.has(id)) { n.delete(id); return n; }
      if (!multiple) return new Set([id]);
      if (n.size < maxSelect) { n.add(id); return n; }
      return prev;
    });
  };

  const confirm = () => {
    const ids = items.filter((i) => selected.has(i.id)).map((i) => i.productId);
    onSelect(ids);
    onClose();
  };

  const resetAndClose = () => {
    setSearch("");
    setSelected(new Set());
    onClose();
  };

  return (
    <Dialog open={open} onClose={resetAndClose} title="从收藏夹选择商品" className="max-w-lg">
      <div className="space-y-3">
        <div className="relative">
          <Search className="size-3 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input
            placeholder="搜索商品名..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full h-8 pl-7 pr-8 rounded-lg border border-border/50 bg-muted/30 text-xs focus:outline-none focus:ring-1 focus:ring-primary/50"
          />
          {search && (
            <button onClick={() => setSearch("")} className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"><X className="size-3" /></button>
          )}
        </div>

        <div className="max-h-64 overflow-y-auto space-y-0.5">
          {loading ? (
            <p className="text-xs text-muted-foreground py-4 text-center">加载中...</p>
          ) : items.length === 0 ? (
            <div className="text-center py-6 text-muted-foreground text-xs">
              <p>{search ? "无匹配结果" : "暂无收藏"}</p>
            </div>
          ) : multiple ? (
            items.map((item) => {
              const checked = selected.has(item.id);
              const atLimit = !checked && selected.size >= maxSelect;
              return (
                <label key={item.id} className={`flex items-center gap-2.5 px-2 py-1.5 rounded-lg text-xs transition-colors ${atLimit ? "opacity-40" : "cursor-pointer hover:bg-muted/30"}`}>
                  <input type="checkbox" checked={checked} disabled={atLimit} onChange={() => toggle(item.id)} className="rounded" />
                  <span className="flex-1 truncate">{item.productName}</span>
                  <span className="text-[10px] text-muted-foreground">{item.categoryName}</span>
                  <span className="text-[10px] text-muted-foreground w-16 text-right">{item.priceAtTime != null ? "¥" + item.priceAtTime.toFixed(2) : "-"}</span>
                </label>
              );
            })
          ) : (
            items.map((item) => {
              const checked = selected.has(item.id);
              return (
                <div key={item.id} onClick={() => toggle(item.id)} className={`flex items-center gap-2.5 px-2 py-1.5 rounded-lg text-xs cursor-pointer transition-colors ${checked ? "bg-primary/10 ring-1 ring-primary/20" : "hover:bg-muted/30"}`}>
                  <div className={`size-3.5 rounded-full border-2 flex items-center justify-center shrink-0 transition-colors ${checked ? "border-primary bg-primary" : "border-muted-foreground/30"}`}>
                    {checked && <Check className="size-2.5 text-white" />}
                  </div>
                  <span className="flex-1 truncate">{item.productName}</span>
                  <span className="text-[10px] text-muted-foreground">{item.categoryName}</span>
                  <span className="text-[10px] text-muted-foreground w-16 text-right">{item.priceAtTime != null ? "¥" + item.priceAtTime.toFixed(2) : "-"}</span>
                </div>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-border/30">
          <span className="text-[10px] text-muted-foreground">
            {multiple ? `已选 ${selected.size} 个` : "选择一个商品"}
          </span>
          <div className="flex gap-2">
            <button onClick={resetAndClose} className="rounded-lg px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors">取消</button>
            <button onClick={confirm} disabled={selected.size === 0} className="rounded-lg bg-primary text-primary-foreground px-4 py-1.5 text-xs font-medium disabled:opacity-40">
              确认 {selected.size > 0 ? `(${selected.size})` : ""}
            </button>
          </div>
        </div>
      </div>
    </Dialog>
  );
}
