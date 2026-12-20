"use client";

import Link from "next/link";
import { useState } from "react";
import { Search, Store, Phone, ChevronRight, Loader2 } from "lucide-react";

interface ShopResult {
  shop_id: string;
  shop_name: string;
  shop_phone: string | null;
  contact_status?: "available" | "encrypted_or_unavailable" | "unavailable";
  dsr: string | null;
  product_count: number;
  total_sales_30d: number;
  avg_price: number | null;
  categories: string[];
  updated_at: string | null;
}

export default function ShopsPage() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"fuzzy" | "keyword">("fuzzy");
  const [results, setResults] = useState<ShopResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setSearched(true);
    setResults([]);
    try {
      const params = new URLSearchParams({ q: query.trim(), mode, limit: "30" });
      const resp = await fetch(`/api/shops/search?${params}`);
      if (resp.ok) setResults(await resp.json());
    } finally {
      setLoading(false);
    }
  };

  const fmt = (n: number) => n >= 10000 ? `${(n / 10000).toFixed(1)}万` : n.toLocaleString();
  const contactLabel = (shop: ShopResult) => {
    if (shop.shop_phone) return shop.shop_phone;
    if (shop.contact_status === "encrypted_or_unavailable") return "平台返回加密联系方式";
    return "云库未提供联系方式";
  };

  return (
    <div className="mx-auto max-w-[1200px] space-y-5 p-6">
      <div className="flex items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-lg bg-emerald-500/10">
          <Store className="size-5 text-emerald-500" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-foreground">店铺查询</h1>
          <p className="text-xs text-muted-foreground">通过店铺名或关键词查找店铺，再查看店铺商品和商品详情。</p>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card p-4">
        <div className="flex flex-col gap-3 lg:flex-row">
          <div className="flex rounded-lg bg-muted/40 p-1">
            <button onClick={() => setMode("fuzzy")} className={`rounded-md px-3 py-2 text-sm ${mode === "fuzzy" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}>模糊搜索</button>
            <button onClick={() => setMode("keyword")} className={`rounded-md px-3 py-2 text-sm ${mode === "keyword" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}>关键词搜索</button>
          </div>
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSearch()}
              placeholder="输入店铺名、店铺ID或多个关键词..."
              className="h-11 w-full rounded-lg border border-border bg-background pl-10 pr-4 text-sm outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
          <button onClick={handleSearch} disabled={loading || !query.trim()} className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-foreground disabled:opacity-40">
            {loading ? <Loader2 className="size-4 animate-spin" /> : <Search className="size-4" />}
            查询
          </button>
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          模糊搜索适合记得部分店名；关键词搜索会要求每个关键词都命中，更适合缩小候选范围。
        </p>
      </div>

      <div className="rounded-xl border border-border bg-card">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-foreground">候选店铺</h2>
          <span className="text-xs text-muted-foreground">{results.length ? `共 ${results.length} 个结果` : "先搜索店铺"}</span>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-16 text-sm text-muted-foreground">
            <Loader2 className="mr-2 size-4 animate-spin" />搜索中...
          </div>
        ) : searched && results.length === 0 ? (
          <div className="py-16 text-center text-sm text-muted-foreground">没有找到匹配店铺</div>
        ) : (
          <div className="divide-y divide-border">
            {results.map((shop) => (
              <Link key={shop.shop_id} href={`/shops/${encodeURIComponent(shop.shop_id)}`} className="flex items-center gap-4 px-4 py-4 transition-colors hover:bg-muted/30">
                <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-emerald-500/10">
                  <Store className="size-5 text-emerald-500" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="truncate text-sm font-semibold text-foreground">{shop.shop_name}</span>
                    {shop.shop_phone ? (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs text-emerald-600">
                        <Phone className="size-3" />{shop.shop_phone}
                      </span>
                    ) : (
                      <span className="inline-flex shrink-0 items-center rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                        {contactLabel(shop)}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                    <span>ID {shop.shop_id}</span>
                    <span>{shop.product_count} 个商品</span>
                    <span>30天销量 {fmt(shop.total_sales_30d)}</span>
                    {shop.avg_price != null && <span>均价 ¥{shop.avg_price}</span>}
                    {shop.dsr && <span>DSR {shop.dsr}</span>}
                  </div>
                  {shop.categories.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {shop.categories.slice(0, 6).map((category) => (
                        <span key={category} className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{category}</span>
                      ))}
                    </div>
                  )}
                </div>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
