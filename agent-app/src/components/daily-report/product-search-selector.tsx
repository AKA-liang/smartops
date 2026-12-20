"use client";

import { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";
import { FavoritePicker } from "@/components/daily-report/favorite-picker";

interface ProductPreview {
  id: string;
  product_id?: string;
  source_row_id?: number;
  product_name: string;
  category_name: string;
  price: number | null;
  commission: number | null;
  image_url?: string;
}

interface ProductSearchSelectorProps {
  selectedIds: string[];
  selectedItems: ProductPreview[];
  onChange: (ids: string[], items: ProductPreview[]) => void;
  showFavorites?: boolean;
  maxSelect?: number;
}

function uniqueIds(ids: string[]) {
  const seen = new Set<string>();
  return ids.filter((id) => {
    const text = String(id || "").trim();
    if (!text || seen.has(text)) return false;
    seen.add(text);
    return true;
  });
}

export function ProductSearchSelector({ selectedIds, selectedItems, onChange, showFavorites, maxSelect }: ProductSearchSelectorProps) {
  const [search, setSearch] = useState("");
  const [mode, setMode] = useState<"name" | "id">("name");
  const [results, setResults] = useState<ProductPreview[]>([]);
  const [loading, setLoading] = useState(false);
  const [hydrating, setHydrating] = useState(false);
  const [showPicker, setShowPicker] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const selectedIdsKey = selectedIds.join("|");

  const previewProducts = async (ids: string[]) => {
    const productIds = uniqueIds(ids);
    if (productIds.length === 0) return [];
    const resp = await fetch("/api/products/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_ids: productIds }),
    });
    if (!resp.ok) return [];
    const data = await resp.json();
    return Array.isArray(data?.items) ? (data.items as ProductPreview[]) : [];
  };

  useEffect(() => {
    const missingIds = selectedIds.filter((id) => !selectedItems.some((item) => item.id === id || item.product_id === id));
    if (missingIds.length === 0) return;
    let cancelled = false;
    setHydrating(true);
    previewProducts(missingIds)
      .then((items) => {
        if (cancelled || items.length === 0) return;
        const itemMap = new Map<string, ProductPreview>();
        for (const item of selectedItems) itemMap.set(item.id, item);
        for (const item of items) itemMap.set(item.id, item);
        const orderedItems = selectedIds.map((id) => itemMap.get(id)).filter(Boolean) as ProductPreview[];
        onChange(selectedIds, orderedItems);
      })
      .finally(() => {
        if (!cancelled) setHydrating(false);
      });
    return () => {
      cancelled = true;
    };
    // Hydrate only when the saved ID list changes; selectedItems is updated by this effect.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIdsKey]);

  const doSearch = () => {
    const q = search.trim();
    if (!q) return;
    abortRef.current?.abort();
    const c = new AbortController();
    abortRef.current = c;
    setLoading(true);
    fetch(`/api/products/search?q=${encodeURIComponent(q)}&mode=${mode}&limit=20`, { signal: c.signal })
      .then((r) => (r.ok ? r.json() : []))
      .then((data) => setResults((data as ProductPreview[]).filter((p) => !selectedIds.includes(p.id))))
      .catch((e) => {
        if (e.name !== "AbortError") setResults([]);
      })
      .finally(() => setLoading(false));
  };

  const add = (p: ProductPreview) => {
    if (selectedIds.includes(p.id)) return;
    if (maxSelect && selectedIds.length >= maxSelect) return;
    onChange([...selectedIds, p.id], [...selectedItems, p]);
  };

  const remove = (id: string) => {
    onChange(selectedIds.filter((i) => i !== id), selectedItems.filter((i) => i.id !== id));
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <div className="flex shrink-0 rounded-md bg-muted/40 p-0.5">
          <button onClick={() => setMode("name")} className={`rounded px-2 py-1 text-xs transition-colors ${mode === "name" ? "bg-background shadow-sm" : "text-muted-foreground"}`}>
            名称
          </button>
          <button onClick={() => setMode("id")} className={`rounded px-2 py-1 text-xs transition-colors ${mode === "id" ? "bg-background shadow-sm" : "text-muted-foreground"}`}>
            ID
          </button>
        </div>
        <div className="relative flex-1">
          <Search className="absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            placeholder={mode === "name" ? "输入商品名称..." : "输入平台商品 ID..."}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") doSearch(); }}
            className="h-8 w-full rounded-lg border border-border bg-background pl-7 pr-2 text-sm outline-none focus:ring-1 focus:ring-primary"
          />
        </div>
        <button onClick={doSearch} disabled={!search.trim() || loading} className="h-8 rounded-lg bg-primary/10 px-3 text-xs font-medium text-primary transition-colors hover:bg-primary/20 disabled:opacity-40">
          {loading ? "搜索中" : "搜索"}
        </button>
        {showFavorites && (
          <button onClick={() => setShowPicker(true)} className="h-8 rounded-lg bg-muted px-3 text-xs text-muted-foreground transition-colors hover:text-foreground">
            收藏夹
          </button>
        )}
      </div>

      {(loading || results.length > 0) && (
        <div className="max-h-52 overflow-y-auto rounded-lg border border-border bg-background shadow-lg">
          {loading && <p className="px-3 py-2 text-xs text-muted-foreground">正在搜索...</p>}
          {results.map((p) => (
            <button key={p.id} onClick={() => add(p)} className="flex w-full items-center gap-2 border-b border-border/40 px-3 py-2 text-left text-sm hover:bg-muted/40 last:border-0">
              {p.image_url ? <img src={p.image_url} alt="" className="size-8 rounded object-cover" /> : <span className="size-8 rounded bg-muted" />}
              <span className="min-w-0 flex-1 truncate">{p.product_name}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{p.category_name}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{p.price == null ? "-" : `¥${p.price}`}</span>
            </button>
          ))}
        </div>
      )}

      {(selectedItems.length > 0 || hydrating) && (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground">
            已选 {selectedItems.length}{maxSelect ? `/${maxSelect}` : ""} 个商品{hydrating ? "，正在补全商品信息..." : ""}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {selectedItems.map((p) => (
              <span key={p.id} className="inline-flex max-w-full items-center gap-1 rounded-full bg-primary/10 px-2 py-1 text-xs text-primary">
                <span className="truncate">{p.product_name}</span>
                <span className="font-mono opacity-70">ID:{p.id}</span>
                <button onClick={() => remove(p.id)} className="hover:text-red-500" aria-label="移除商品">
                  <X className="size-3" />
                </button>
              </span>
            ))}
          </div>
        </div>
      )}

      {showFavorites && (
        <FavoritePicker
          open={showPicker}
          onClose={() => setShowPicker(false)}
          onSelect={async (ids) => {
            const nextIds = [...selectedIds];
            for (const id of ids) {
              if (!nextIds.includes(id) && (!maxSelect || nextIds.length < maxSelect)) nextIds.push(id);
            }
            const newItems = await previewProducts(nextIds.filter((id) => !selectedItems.some((item) => item.id === id)));
            const itemMap = new Map<string, ProductPreview>();
            for (const item of selectedItems) itemMap.set(item.id, item);
            for (const item of newItems) itemMap.set(item.id, item);
            onChange(nextIds, nextIds.map((id) => itemMap.get(id)).filter(Boolean) as ProductPreview[]);
          }}
        />
      )}
    </div>
  );
}
