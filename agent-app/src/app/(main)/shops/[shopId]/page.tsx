"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowLeft, Loader2, PackageSearch, Search, Store } from "lucide-react";

interface ShopDetail {
  shop: {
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
  };
  products: ShopProduct[];
  pagination: {
    page: number;
    page_size: number;
    total: number;
  };
}

interface ShopProduct {
  source_row_id: number;
  product_id: string;
  product_name: string;
  category_name: string;
  price: number | null;
  commission: number | null;
  sales: number;
  image_url: string;
  product_online: number;
  updated_at: string | null;
}

const SORT_OPTIONS = [
  { value: "sales_desc", label: "销量优先" },
  { value: "commission_desc", label: "佣金优先" },
  { value: "price_desc", label: "价格从高到低" },
  { value: "price_asc", label: "价格从低到高" },
  { value: "updated_desc", label: "最近更新" },
];

export default function ShopDetailPage({ params }: { params: { shopId: string } }) {
  const shopId = decodeURIComponent(params.shopId);
  const [detail, setDetail] = useState<ShopDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState("sales_desc");
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const query = new URLSearchParams({
        page: String(page),
        page_size: "30",
        sort,
      });
      if (search.trim()) query.set("q", search.trim());
      if (category) query.set("category", category);
      const resp = await fetch(`/api/shops/${encodeURIComponent(shopId)}?${query}`);
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({}));
        throw new Error(data.detail || data.error || "店铺查询失败");
      }
      setDetail(await resp.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "店铺查询失败");
    } finally {
      setLoading(false);
    }
  }, [shopId, page, sort, search, category]);

  useEffect(() => { load(); }, [load]);

  const totalPages = useMemo(() => {
    if (!detail) return 1;
    return Math.max(1, Math.ceil(detail.pagination.total / detail.pagination.page_size));
  }, [detail]);

  const fmt = (n: number) => n >= 10000 ? `${(n / 10000).toFixed(1)}万` : n.toLocaleString();
  const contactText = (shop: ShopDetail["shop"]) => {
    if (shop.shop_phone) return shop.shop_phone;
    if (shop.contact_status === "encrypted_or_unavailable") return "平台返回加密联系方式";
    return "云库未提供联系方式";
  };

  return (
    <div className="mx-auto max-w-[1400px] space-y-5 p-6">
      <div className="flex items-center gap-3">
        <Link href="/shops" className="flex size-9 items-center justify-center rounded-lg border border-border text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" />
        </Link>
        <div className="flex size-9 items-center justify-center rounded-lg bg-emerald-500/10">
          <Store className="size-5 text-emerald-500" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-foreground">{detail?.shop.shop_name || "店铺详情"}</h1>
          <p className="text-xs text-muted-foreground">店铺 ID：{shopId}</p>
        </div>
      </div>

      {error && <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-500">{error}</div>}

      {detail && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Metric label="商品数" value={fmt(detail.shop.product_count)} />
            <Metric label="30天销量" value={fmt(detail.shop.total_sales_30d)} />
            <Metric label="均价" value={detail.shop.avg_price == null ? "-" : `¥${detail.shop.avg_price}`} />
            <Metric label="DSR" value={detail.shop.dsr || "-"} />
            <Metric label="联系方式" value={contactText(detail.shop)} />
          </div>

          {detail.shop.categories.length > 0 && (
            <div className="rounded-xl border border-border bg-card p-4">
              <div className="mb-3 text-sm font-semibold text-foreground">主营类目</div>
              <div className="flex flex-wrap gap-2">
                <button onClick={() => { setCategory(""); setPage(1); }} className={`rounded-full px-3 py-1 text-xs ${!category ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"}`}>全部</button>
                {detail.shop.categories.map((item) => (
                  <button key={item} onClick={() => { setCategory(item); setPage(1); }} className={`rounded-full px-3 py-1 text-xs ${category === item ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"}`}>{item}</button>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      <div className="rounded-xl border border-border bg-card p-4">
        <div className="flex flex-col gap-3 lg:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { setPage(1); load(); } }}
              placeholder="搜索店内商品或平台商品ID"
              className="h-10 w-full rounded-lg border border-border bg-background pl-9 pr-3 text-sm outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
          <select value={sort} onChange={(e) => { setSort(e.target.value); setPage(1); }} className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none">
            {SORT_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
          <button onClick={() => { setPage(1); load(); }} disabled={loading} className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground disabled:opacity-50">
            {loading ? <Loader2 className="size-4 animate-spin" /> : <Search className="size-4" />}
            筛选
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card">
        <div className="grid grid-cols-[48px_minmax(0,1fr)_120px_120px_120px_120px] gap-3 border-b border-border px-4 py-3 text-xs text-muted-foreground">
          <span>#</span><span>商品</span><span>价格</span><span>佣金</span><span>销量</span><span>状态</span>
        </div>
        {loading && !detail ? (
          <div className="flex items-center justify-center py-16 text-sm text-muted-foreground"><Loader2 className="mr-2 size-4 animate-spin" />加载中...</div>
        ) : detail?.products.length === 0 ? (
          <div className="py-16 text-center text-sm text-muted-foreground">暂无商品</div>
        ) : detail?.products.map((product, index) => (
          <div key={`${product.source_row_id}-${product.product_id}`} className="grid grid-cols-[48px_minmax(0,1fr)_120px_120px_120px_120px] gap-3 border-b border-border px-4 py-3 text-sm last:border-0">
            <span className="text-muted-foreground">{(page - 1) * 30 + index + 1}</span>
            <div className="flex min-w-0 items-center gap-3">
              {product.image_url ? <img src={product.image_url} alt="" className="size-11 rounded-lg object-cover" /> : <div className="flex size-11 items-center justify-center rounded-lg bg-muted"><PackageSearch className="size-4 text-muted-foreground" /></div>}
              <div className="min-w-0">
                <a href={`/products?id=${encodeURIComponent(product.product_id)}`} className="block truncate font-medium text-foreground hover:text-primary">{product.product_name}</a>
                <p className="mt-1 truncate text-xs text-muted-foreground">{product.category_name} · 平台ID {product.product_id}</p>
              </div>
            </div>
            <span>{product.price == null ? "-" : `¥${product.price}`}</span>
            <span>{product.commission == null ? "-" : `${product.commission.toFixed(2)}%`}</span>
            <span>{fmt(product.sales)}</span>
            <span className={product.product_online ? "text-emerald-500" : "text-muted-foreground"}>{product.product_online ? "在线" : "下架"}</span>
          </div>
        ))}
      </div>

      {detail && totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <button onClick={() => setPage((v) => Math.max(1, v - 1))} disabled={page <= 1} className="rounded-lg border border-border px-3 py-1.5 text-sm disabled:opacity-40">上一页</button>
          <span className="text-sm text-muted-foreground">{page} / {totalPages}</span>
          <button onClick={() => setPage((v) => Math.min(totalPages, v + 1))} disabled={page >= totalPages} className="rounded-lg border border-border px-3 py-1.5 text-sm disabled:opacity-40">下一页</button>
        </div>
      )}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-2 truncate text-xl font-bold text-foreground">{value}</div>
    </div>
  );
}
