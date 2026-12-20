"use client";

import { useState, useEffect, useCallback, useMemo } from "react";
import type { ReactNode } from "react";
import {
  ArrowUpRight,
  BarChart3,
  Clock,
  DollarSign,
  Eye,
  Flame,
  PackageSearch,
  RefreshCw,
  Search,
  Sparkles,
  Star,
  TrendingUp,
} from "lucide-react";
import { ProductSheet, FavoritePayload } from "@/components/daily-report/product-sheet";

interface CategoryRow {
  category: string;
  growth: number;
  product_count?: number;
  avg_price: number;
  avg_commission: number;
  avg_sales: number;
  total_sales?: number;
}

interface HotProduct {
  id: string;
  productId?: string;
  source_row_id?: number;
  name: string;
  category: string;
  sales: number;
  price: number | null;
  commission: number | null;
  type?: "new" | "resurgence";
  data_source?: string;
}

interface CommissionRow {
  category: string;
  commission: number;
}

type TrendTab = "categories" | "hot" | "commission";
type CategorySort = "score" | "growth" | "commission" | "sales";
type HotFilter = "all" | "highCommission" | "highSales";

const TABS: Array<{ key: TrendTab; label: string; description: string }> = [
  { key: "categories", label: "类目机会", description: "看哪些类目正在放量" },
  { key: "hot", label: "爆品雷达", description: "找新品爆款和老品翻红" },
  { key: "commission", label: "佣金机会", description: "优先挑可谈判高佣池" },
];

function fmtNumber(value: number | null | undefined) {
  const n = Number(value || 0);
  if (Math.abs(n) >= 10000) return `${(n / 10000).toFixed(1)}万`;
  return n.toLocaleString();
}

function fmtMoney(value: number | null | undefined) {
  const n = Number(value || 0);
  return `¥${n.toFixed(n % 1 === 0 ? 0 : 2)}`;
}

function fmtPercent(value: number | null | undefined) {
  return `${Number(value || 0).toFixed(2).replace(/\.00$/, "")}%`;
}

function opportunityScore(category: CategoryRow) {
  const growth = Math.max(category.growth || 0, 0);
  const sales = Math.max(category.avg_sales || 0, 0);
  const commission = Math.max(category.avg_commission || 0, 0);
  const scale = Math.max(category.product_count || 0, 0);
  const score =
    Math.min(Math.log10(growth + 1) * 18, 36) +
    Math.min(Math.log10(sales + 1) * 8, 28) +
    Math.min(commission * 1.1, 28) +
    Math.min(Math.log10(scale + 1) * 3, 8);
  return Math.max(0, Math.min(100, Math.round(score)));
}

function categoryTags(category: CategoryRow) {
  const tags: string[] = [];
  if (category.growth >= 1000) tags.push("高速增长");
  if (category.avg_commission >= 25) tags.push("高佣");
  if (category.avg_sales >= 50000) tags.push("销量强");
  if ((category.product_count || 0) > 0 && (category.product_count || 0) <= 100) tags.push("小盘机会");
  return tags.length ? tags.slice(0, 3) : ["稳定"];
}

function productPayload(product: HotProduct): FavoritePayload {
  return {
    product_id: product.id,
    source_row_id: product.source_row_id,
    product_name: product.name,
    category_name: product.category,
    shop_name: "",
    price: product.price ?? null,
    commission: product.commission ?? null,
    sales: product.sales ?? null,
    image_url: "",
  };
}

export default function TrendsPage() {
  const [categoryFromQuery, setCategoryFromQuery] = useState("");
  const [tab, setTab] = useState<TrendTab>("categories");
  const [categories, setCategories] = useState<CategoryRow[]>([]);
  const [hotProducts, setHotProducts] = useState<HotProduct[]>([]);
  const [allHotProducts, setAllHotProducts] = useState<HotProduct[]>([]);
  const [commissions, setCommissions] = useState<CommissionRow[]>([]);
  const [snapshotTime, setSnapshotTime] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [collecting, setCollecting] = useState(false);
  const [period, setPeriod] = useState<"7d" | "30d">("7d");
  const [hotType, setHotType] = useState<"new" | "resurgence">("new");
  const [hotFilter, setHotFilter] = useState<HotFilter>("all");
  const [categorySort, setCategorySort] = useState<CategorySort>("score");
  const [search, setSearch] = useState("");
  const [activeCategory, setActiveCategory] = useState("");
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [favoriteMap, setFavoriteMap] = useState<Record<string, number>>({});
  const [categoryProducts, setCategoryProducts] = useState<Record<string, HotProduct[]>>({});
  const [categoryProductErrors, setCategoryProductErrors] = useState<Record<string, string>>({});
  const [loadingCategories, setLoadingCategories] = useState<Set<string>>(new Set());

  useEffect(() => {
    const readCategoryFromUrl = () => {
      const value = new URLSearchParams(window.location.search).get("category")?.trim() || "";
      setCategoryFromQuery(value);
    };
    readCategoryFromUrl();
    window.addEventListener("popstate", readCategoryFromUrl);
    return () => window.removeEventListener("popstate", readCategoryFromUrl);
  }, []);

  const fetchCategoryProducts = useCallback(async (category: string) => {
    if (!category || categoryProducts[category] || loadingCategories.has(category)) return;
    setLoadingCategories((prev) => new Set(prev).add(category));
    setCategoryProductErrors((prev) => {
      const next = { ...prev };
      delete next[category];
      return next;
    });
    try {
      const r = await fetch(`/api/trends/category-products?category=${encodeURIComponent(category)}`);
      if (!r.ok) throw new Error("category products failed");
      const data = await r.json();
      setCategoryProducts((prev) => ({ ...prev, [category]: data || [] }));
    } catch (e) {
      console.error("trend category products:", e);
      setCategoryProducts((prev) => ({ ...prev, [category]: [] }));
      setCategoryProductErrors((prev) => ({ ...prev, [category]: "类目商品加载失败" }));
    } finally {
      setLoadingCategories((prev) => {
        const next = new Set(prev);
        next.delete(category);
        return next;
      });
    }
  }, [categoryProducts, loadingCategories]);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      const [categoriesResp, hotResp, allHotResp, commissionResp, snapshotResp] = await Promise.all([
        fetch(`/api/trends/categories?period=${period}`),
        fetch(`/api/trends/hot?limit=50&type=${hotType}`),
        fetch("/api/trends/hot?limit=200&type=all"),
        fetch("/api/trends/commission"),
        fetch("/api/trends/snapshot-time"),
      ]);

      if (!categoriesResp.ok || !hotResp.ok || !allHotResp.ok || !commissionResp.ok) {
        throw new Error("trends request failed");
      }

      const [nextCategories, nextHot, nextAllHot, nextCommissions] = await Promise.all([
        categoriesResp.json(),
        hotResp.json(),
        allHotResp.json(),
        commissionResp.json(),
      ]);

      setCategories(nextCategories || []);
      setHotProducts(nextHot || []);
      setAllHotProducts(nextAllHot || []);
      setCommissions(nextCommissions || []);

      if (snapshotResp.ok) {
        const snapshot = await snapshotResp.json();
        setSnapshotTime(snapshot.latest_snapshot || "");
      }

      setActiveCategory((current) => {
        const preferred = categoryFromQuery || current;
        if (preferred && nextCategories?.some((c: CategoryRow) => c.category === preferred)) return preferred;
        return categoryFromQuery || nextCategories?.[0]?.category || "";
      });
      if (categoryFromQuery) setTab("categories");
    } catch (e) {
      console.error("trends load:", e);
      setLoadError("趋势数据加载失败，请稍后重试。");
    } finally {
      setLoading(false);
    }
  }, [categoryFromQuery, hotType, period]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (activeCategory) fetchCategoryProducts(activeCategory);
  }, [activeCategory, fetchCategoryProducts]);

  useEffect(() => {
    fetch("/api/favorites/map")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.map) {
          const m: Record<string, number> = {};
          for (const [k, v] of Object.entries(data.map as Record<string, unknown>)) m[String(k)] = v as number;
          setFavoriteMap(m);
        }
      })
      .catch(() => {});
  }, []);

  const handleCollect = async () => {
    setCollecting(true);
    setLoadError("");
    try {
      const resp = await fetch("/api/trends/collect", { method: "POST" });
      if (!resp.ok) throw new Error("collect failed");
      setCategoryProducts({});
      await load();
    } catch (e) {
      console.error("trends collect:", e);
      setLoadError("采集失败，请检查数据源或稍后重试。");
    } finally {
      setCollecting(false);
    }
  };

  const handleToggleFavorite = async (productId: string, favId: number | null, payload: FavoritePayload) => {
    if (favId) {
      await fetch(`/api/favorites?id=${favId}`, { method: "DELETE" });
      setFavoriteMap((prev) => {
        const next = { ...prev };
        delete next[productId];
        return next;
      });
      return;
    }

    const resp = await fetch("/api/favorites", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        product_id: payload.product_id,
        source_row_id: payload.source_row_id,
        product_name: payload.product_name,
        category_name: payload.category_name,
        price: payload.price,
        commission: payload.commission,
        sales: payload.sales,
        image_url: payload.image_url,
      }),
    });
    const result = await resp.json();
    setFavoriteMap((prev) => ({ ...prev, [productId]: result.id }));
  };

  const categoryMap = useMemo(() => {
    const map = new Map<string, CategoryRow>();
    categories.forEach((category) => map.set(category.category, category));
    return map;
  }, [categories]);

  const filteredCategories = useMemo(() => {
    const q = search.trim().toLowerCase();
    const rows = categories.filter((category) => !q || category.category.toLowerCase().includes(q));
    rows.sort((a, b) => {
      if (categorySort === "growth") return (b.growth || 0) - (a.growth || 0);
      if (categorySort === "commission") return (b.avg_commission || 0) - (a.avg_commission || 0);
      if (categorySort === "sales") return (b.avg_sales || 0) - (a.avg_sales || 0);
      return opportunityScore(b) - opportunityScore(a);
    });
    return rows;
  }, [categories, categorySort, search]);

  const commissionCategories = useMemo(() => {
    return commissions.map((row) => ({
      ...row,
      detail: categoryMap.get(row.category),
    }));
  }, [categoryMap, commissions]);

  const filteredHotProducts = useMemo(() => {
    return hotProducts.filter((product) => {
      if (hotFilter === "highCommission") return Number(product.commission || 0) >= 20;
      if (hotFilter === "highSales") return Number(product.sales || 0) >= 10000;
      return true;
    });
  }, [hotFilter, hotProducts]);

  const activeCategoryDetail = categoryMap.get(activeCategory);
  const activeProducts = activeCategory ? categoryProducts[activeCategory] || [] : [];
  const topGrowth = categories[0] || null;
  const topCommission = commissionCategories[0] || null;
  const staleSnapshot = snapshotTime ? Date.now() - new Date(snapshotTime).getTime() > 6 * 60 * 60 * 1000 : false;
  const currentTab = TABS.find((item) => item.key === tab) || TABS[0];

  return (
    <div className="mx-auto max-w-[1500px] p-4 sm:p-6 space-y-5">
      <header className="flex flex-wrap items-center gap-3">
        <div className="size-9 rounded-lg bg-emerald-500 flex items-center justify-center">
          <TrendingUp className="size-4 text-white" />
        </div>
        <div className="min-w-0">
          <h2 className="text-lg font-bold text-foreground">热点趋势</h2>
          <p className="text-xs text-muted-foreground">
            探索类目增长、爆品和高佣机会
            <span className="mx-1.5 text-muted-foreground/50">·</span>
            {snapshotTime ? `最新快照：${snapshotTime}` : "暂无趋势数据"}
            {staleSnapshot && <span className="ml-2 text-amber-500">快照已超过 6 小时，请考虑采集</span>}
          </p>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <button onClick={handleCollect} disabled={collecting} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-emerald-500/10 px-3 text-xs font-medium text-emerald-500 transition-colors hover:bg-emerald-500/20 disabled:opacity-40">
            <RefreshCw className={`size-3.5 ${collecting ? "animate-spin" : ""}`} />
            {collecting ? "采集中..." : "立即采集"}
          </button>
          <button onClick={load} className="inline-flex size-8 items-center justify-center rounded-lg hover:bg-muted/30" aria-label="刷新趋势数据">
            <RefreshCw className="size-4 text-muted-foreground" />
          </button>
        </div>
      </header>

      {loadError && (
        <div className="rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-sm text-red-400">
          {loadError}
        </div>
      )}

      {categoryFromQuery && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/20 bg-primary/10 px-3 py-2 text-xs text-primary">
          <span>已从日报打开类目：{categoryFromQuery}</span>
          <button
            type="button"
            onClick={() => setActiveCategory(categoryFromQuery)}
            className="font-medium hover:underline"
          >
            重新聚焦
          </button>
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard icon={<Clock className="size-4" />} label="最新快照" value={snapshotTime ? snapshotTime.slice(5, 16) : "-"} hint={staleSnapshot ? "快照超过 6 小时，请关注采集状态" : "每 3 小时自动刷新，缓存至下次成功采集"} tone={staleSnapshot ? "warn" : "neutral"} />
        <SummaryCard icon={<TrendingUp className="size-4" />} label="增长最快类目" value={topGrowth?.category || "-"} hint={topGrowth ? `增长 ${fmtNumber(topGrowth.growth)} · 均销 ${fmtNumber(topGrowth.avg_sales)}` : "暂无类目数据"} tone="good" />
        <SummaryCard icon={<DollarSign className="size-4" />} label="高佣机会" value={topCommission?.category || "-"} hint={topCommission ? `平均佣金 ${fmtPercent(topCommission.commission)}` : "暂无佣金数据"} tone="primary" />
        <SummaryCard icon={<Flame className="size-4" />} label="爆品池" value={`${fmtNumber(allHotProducts.length)} 个`} hint={`当前视图 ${fmtNumber(filteredHotProducts.length)} 个 · 新品/翻红`} tone="hot" />
      </section>

      <section className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-lg bg-muted/40 p-0.5">
          {TABS.map((item) => (
            <button
              key={item.key}
              onClick={() => setTab(item.key)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${tab === item.key ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"}`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">{currentTab.description}</p>
      </section>

      {loading ? (
        <LoadingState />
      ) : tab === "hot" ? (
        <HotWorkbench
          products={filteredHotProducts}
          hotType={hotType}
          hotFilter={hotFilter}
          favoriteMap={favoriteMap}
          onHotTypeChange={setHotType}
          onFilterChange={setHotFilter}
          onOpen={setSelectedProductId}
          onToggleFavorite={(product) => handleToggleFavorite(product.id, favoriteMap[product.id] ?? null, productPayload(product))}
        />
      ) : (
        <section className="grid items-start gap-4 lg:grid-cols-[420px_minmax(0,1fr)]">
          <aside className="glass-card self-start rounded-xl p-4 lg:sticky lg:top-20">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold">{tab === "commission" ? "高佣类目" : "类目机会"}</h3>
                <p className="mt-1 text-xs text-muted-foreground">{tab === "commission" ? "按平均佣金率排序，联动右侧商品。" : "按机会分、增长、佣金和销量筛选。"}</p>
              </div>
              <Sparkles className="size-4 text-primary" />
            </div>

            {tab === "categories" && (
              <div className="mt-4 space-y-3">
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
                  <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="搜索类目"
                    className="h-9 w-full rounded-lg border border-border/50 bg-background pl-9 pr-3 text-xs outline-none focus:ring-2 focus:ring-ring"
                  />
                </div>
                <div className="flex flex-wrap gap-1">
                  {[
                    { key: "score", label: "机会分" },
                    { key: "growth", label: "增长" },
                    { key: "commission", label: "佣金" },
                    { key: "sales", label: "销量" },
                  ].map((item) => (
                    <button
                      key={item.key}
                      onClick={() => setCategorySort(item.key as CategorySort)}
                      className={`h-7 rounded-lg px-2.5 text-xs font-medium ${categorySort === item.key ? "bg-primary text-primary-foreground" : "bg-muted/40 text-muted-foreground hover:text-foreground"}`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {tab === "categories" && (
              <div className="mt-4 flex gap-1 rounded-lg bg-muted/40 p-0.5 w-fit">
                {(["7d", "30d"] as const).map((item) => (
                  <button
                    key={item}
                    onClick={() => setPeriod(item)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium ${period === item ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}
                  >
                    近{item === "7d" ? "7" : "30"}天
                  </button>
                ))}
              </div>
            )}

            <div className="mt-4 space-y-2 lg:max-h-[calc(100vh-245px)] lg:overflow-y-auto lg:pr-1">
              {(tab === "commission" ? commissionCategories : filteredCategories).length === 0 ? (
                <EmptyState message={tab === "commission" ? "暂无佣金趋势数据。" : "暂无匹配类目。"} />
              ) : tab === "commission" ? (
                commissionCategories.map((row, index) => (
                  <CommissionCategoryButton
                    key={row.category}
                    row={row}
                    rank={index + 1}
                    active={activeCategory === row.category}
                    onClick={() => setActiveCategory(row.category)}
                  />
                ))
              ) : (
                filteredCategories.map((category, index) => (
                  <CategoryButton
                    key={category.category}
                    category={category}
                    rank={index + 1}
                    active={activeCategory === category.category}
                    onClick={() => setActiveCategory(category.category)}
                  />
                ))
              )}
            </div>
          </aside>

          <CategoryDetail
            category={activeCategoryDetail || (activeCategory ? { category: activeCategory, growth: 0, avg_price: 0, avg_commission: topCommission?.commission || 0, avg_sales: 0 } : null)}
            products={activeProducts}
            loading={activeCategory ? loadingCategories.has(activeCategory) : false}
            error={activeCategory ? categoryProductErrors[activeCategory] : ""}
            favoriteMap={favoriteMap}
            onOpen={setSelectedProductId}
            onToggleFavorite={(product) => handleToggleFavorite(product.id, favoriteMap[product.id] ?? null, productPayload(product))}
          />
        </section>
      )}

      {selectedProductId && (
        <ProductSheet
          productId={selectedProductId}
          open={selectedProductId !== null}
          onClose={() => setSelectedProductId(null)}
          favoriteId={favoriteMap[selectedProductId] ?? null}
          onToggleFavorite={handleToggleFavorite}
        />
      )}
    </div>
  );
}

function SummaryCard({ icon, label, value, hint, tone }: { icon: ReactNode; label: string; value: string; hint: string; tone: "neutral" | "good" | "warn" | "primary" | "hot" }) {
  const toneClass = {
    neutral: "text-muted-foreground bg-muted/30",
    good: "text-emerald-500 bg-emerald-500/10",
    warn: "text-amber-500 bg-amber-500/10",
    primary: "text-primary bg-primary/10",
    hot: "text-red-400 bg-red-500/10",
  }[tone];
  return (
    <div className="glass-card rounded-xl p-4">
      <div className="flex items-start gap-3">
        <div className={`flex size-9 shrink-0 items-center justify-center rounded-lg ${toneClass}`}>{icon}</div>
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="mt-1 line-clamp-2 text-base font-semibold leading-5 text-foreground">{value}</p>
          <p className="mt-1 text-[11px] text-muted-foreground">{hint}</p>
        </div>
      </div>
    </div>
  );
}

function LoadingState() {
  return (
    <div className="grid gap-4 lg:grid-cols-[420px_minmax(0,1fr)]">
      {[0, 1].map((column) => (
        <div key={column} className="glass-card rounded-xl p-4 space-y-3">
          <div className="h-4 w-32 rounded bg-muted/40" />
          {Array.from({ length: column === 0 ? 8 : 5 }).map((_, index) => (
            <div key={index} className="h-16 rounded-lg bg-muted/20 animate-pulse" />
          ))}
        </div>
      ))}
    </div>
  );
}

function EmptyState({ message }: { message: string }) {
  return <p className="py-12 text-center text-xs text-muted-foreground">{message}</p>;
}

function CategoryButton({ category, rank, active, onClick }: { category: CategoryRow; rank: number; active: boolean; onClick: () => void }) {
  const score = opportunityScore(category);
  return (
    <button
      onClick={onClick}
      className={`w-full rounded-lg border px-3 py-3 text-left transition-colors ${active ? "border-primary/50 bg-primary/10" : "border-border/40 bg-muted/10 hover:bg-muted/30"}`}
    >
      <div className="flex items-start gap-3">
        <span className="mt-0.5 w-5 text-xs font-bold text-muted-foreground">{rank}</span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-foreground">{category.category}</p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {categoryTags(category).map((tag) => (
              <span key={tag} className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] text-primary">{tag}</span>
            ))}
          </div>
        </div>
        <div className="text-right">
          <p className="text-lg font-bold text-foreground">{score}</p>
          <p className="text-[10px] text-muted-foreground">机会分</p>
        </div>
      </div>
      <div className="mt-3 grid grid-cols-4 gap-2 text-[11px] text-muted-foreground">
        <span className="text-emerald-500">+{fmtNumber(category.growth)}</span>
        <span>{fmtMoney(category.avg_price)}</span>
        <span>{fmtPercent(category.avg_commission)}</span>
        <span>{fmtNumber(category.avg_sales)}</span>
      </div>
    </button>
  );
}

function CommissionCategoryButton({ row, rank, active, onClick }: { row: CommissionRow & { detail?: CategoryRow }; rank: number; active: boolean; onClick: () => void }) {
  const detail = row.detail;
  return (
    <button
      onClick={onClick}
      className={`w-full rounded-lg border px-3 py-3 text-left transition-colors ${active ? "border-primary/50 bg-primary/10" : "border-border/40 bg-muted/10 hover:bg-muted/30"}`}
    >
      <div className="flex items-start gap-3">
        <span className="mt-0.5 w-5 text-xs font-bold text-muted-foreground">{rank}</span>
        <div className="min-w-0 flex-1">
          <p className="line-clamp-2 text-sm font-medium leading-5 text-foreground">{row.category}</p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {detail ? `增长 +${fmtNumber(detail.growth)} · 均销 ${fmtNumber(detail.avg_sales)}` : "点击查看代表商品"}
          </p>
        </div>
        <div className="text-right">
          <p className="text-sm font-semibold text-primary">{fmtPercent(row.commission)}</p>
          <p className="text-[10px] text-muted-foreground">平均佣金</p>
        </div>
      </div>
      <div className="mt-3 h-1 rounded-full bg-muted/30">
        <div className="h-1 rounded-full bg-primary" style={{ width: `${Math.min(row.commission * 1.6, 100)}%` }} />
      </div>
    </button>
  );
}

function CategoryDetail({ category, products, loading, error, favoriteMap, onOpen, onToggleFavorite }: {
  category: CategoryRow | null;
  products: HotProduct[];
  loading: boolean;
  error?: string;
  favoriteMap: Record<string, number>;
  onOpen: (id: string) => void;
  onToggleFavorite: (product: HotProduct) => void;
}) {
  if (!category) {
    return (
      <section className="glass-card rounded-xl p-5">
        <EmptyState message="请选择一个类目查看商品。" />
      </section>
    );
  }

  return (
    <section className="glass-card min-w-0 rounded-xl p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">当前类目</p>
          <h3 className="mt-1 line-clamp-2 text-lg font-semibold leading-6 text-foreground">{category.category}</h3>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {categoryTags(category).map((tag) => (
              <span key={tag} className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] text-primary">{tag}</span>
            ))}
          </div>
        </div>
        <ArrowUpRight className="size-4 text-muted-foreground" />
      </div>

      <div className="mt-4 grid gap-2 sm:grid-cols-4">
        <MiniMetric label="增长量" value={`+${fmtNumber(category.growth)}`} tone="good" />
        <MiniMetric label="商品数" value={fmtNumber(category.product_count)} />
        <MiniMetric label="平均佣金" value={fmtPercent(category.avg_commission)} tone="primary" />
        <MiniMetric label="平均销量" value={fmtNumber(category.avg_sales)} />
      </div>

      <div className="mt-4 flex items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-semibold">代表商品</h4>
          <p className="mt-1 text-xs text-muted-foreground">按销量排序，用来判断类目是否值得继续跟进。</p>
        </div>
        <PackageSearch className="size-4 text-muted-foreground" />
      </div>

      <ProductList
        products={products}
        loading={loading}
        error={error}
        emptyMessage="该类目暂无在线代表商品。"
        favoriteMap={favoriteMap}
        onOpen={onOpen}
        onToggleFavorite={onToggleFavorite}
      />
    </section>
  );
}

function MiniMetric({ label, value, tone = "neutral" }: { label: string; value: string; tone?: "neutral" | "good" | "primary" }) {
  const color = tone === "good" ? "text-emerald-500" : tone === "primary" ? "text-primary" : "text-foreground";
  return (
    <div className="rounded-lg border border-border/40 bg-muted/10 px-3 py-2">
      <p className="text-[11px] text-muted-foreground">{label}</p>
      <p className={`mt-1 text-sm font-semibold ${color}`}>{value}</p>
    </div>
  );
}

function HotWorkbench({ products, hotType, hotFilter, favoriteMap, onHotTypeChange, onFilterChange, onOpen, onToggleFavorite }: {
  products: HotProduct[];
  hotType: "new" | "resurgence";
  hotFilter: HotFilter;
  favoriteMap: Record<string, number>;
  onHotTypeChange: (type: "new" | "resurgence") => void;
  onFilterChange: (filter: HotFilter) => void;
  onOpen: (id: string) => void;
  onToggleFavorite: (product: HotProduct) => void;
}) {
  return (
    <section className="grid items-start gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
      <aside className="glass-card rounded-xl p-4 xl:sticky xl:top-20">
        <div className="flex items-center gap-2">
          <Flame className="size-4 text-red-400" />
          <h3 className="text-sm font-semibold">爆品筛选</h3>
        </div>
        <div className="mt-4 space-y-4">
          <div>
            <p className="mb-2 text-xs text-muted-foreground">爆品类型</p>
            <div className="flex gap-1 rounded-lg bg-muted/40 p-0.5 w-fit">
              {[
                { key: "new" as const, label: "新品爆款" },
                { key: "resurgence" as const, label: "老品翻红" },
              ].map((item) => (
                <button
                  key={item.key}
                  onClick={() => onHotTypeChange(item.key)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium ${hotType === item.key ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-2 text-xs text-muted-foreground">快速筛选</p>
            <div className="flex flex-wrap gap-1">
              {[
                { key: "all", label: "全部" },
                { key: "highCommission", label: "高佣 20%+" },
                { key: "highSales", label: "销量 1万+" },
              ].map((item) => (
                <button
                  key={item.key}
                  onClick={() => onFilterChange(item.key as HotFilter)}
                  className={`h-7 rounded-lg px-2.5 text-xs font-medium ${hotFilter === item.key ? "bg-primary text-primary-foreground" : "bg-muted/40 text-muted-foreground hover:text-foreground"}`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
          <div className="rounded-lg border border-border/40 bg-muted/10 p-3">
            <p className="text-xs text-muted-foreground">当前结果</p>
            <p className="mt-1 text-2xl font-bold text-foreground">{fmtNumber(products.length)}</p>
            <p className="mt-1 text-[11px] text-muted-foreground">点击商品可查看详情或加入收藏。</p>
          </div>
        </div>
      </aside>
      <section className="glass-card min-w-0 rounded-xl p-4">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold">{hotType === "new" ? "新品爆款" : "老品翻红"}</h3>
            <p className="mt-1 text-xs text-muted-foreground">按销量和佣金综合排序，适合快速进入选品池判断。</p>
          </div>
          <BarChart3 className="size-4 text-muted-foreground" />
        </div>
        <ProductList
          products={products}
          loading={false}
          emptyMessage="当前筛选下暂无爆品。"
          favoriteMap={favoriteMap}
          onOpen={onOpen}
          onToggleFavorite={onToggleFavorite}
        />
      </section>
    </section>
  );
}

function ProductList({ products, loading, error, emptyMessage, favoriteMap, onOpen, onToggleFavorite }: {
  products: HotProduct[];
  loading: boolean;
  error?: string;
  emptyMessage: string;
  favoriteMap: Record<string, number>;
  onOpen: (id: string) => void;
  onToggleFavorite: (product: HotProduct) => void;
}) {
  if (loading) return <p className="py-10 text-center text-xs text-muted-foreground">正在加载商品...</p>;
  if (error) return <p className="py-10 text-center text-xs text-red-400">{error}</p>;
  if (products.length === 0) return <p className="py-10 text-center text-xs text-muted-foreground">{emptyMessage}</p>;

  return (
    <div className="mt-3 space-y-2">
      {products.slice(0, 20).map((product, index) => (
        <article key={`${product.id}-${index}`} className="rounded-lg border border-border/40 bg-muted/10 p-3">
          <div className="flex gap-3">
            <span className="mt-0.5 w-6 shrink-0 text-xs font-bold text-muted-foreground">{index + 1}</span>
            <div className="min-w-0 flex-1">
              <button onClick={() => onOpen(product.id)} className="block max-w-full text-left text-sm font-medium leading-5 text-foreground hover:text-primary">
                <span className="line-clamp-2">{product.name}</span>
              </button>
              <div className="mt-1 flex flex-wrap gap-x-2 gap-y-1 text-[11px] leading-4 text-muted-foreground">
                <span className="max-w-[260px] truncate">{product.category || "未分类"}</span>
                <span>{fmtMoney(product.price)}</span>
                <span className="text-primary">佣金 {fmtPercent(product.commission)}</span>
                <span>销量 {fmtNumber(product.sales)}</span>
                {product.type && <span>{product.type === "new" ? "新品" : "翻红"}</span>}
              </div>
            </div>
          </div>
          <div className="mt-2.5 flex flex-wrap gap-1.5 pl-9">
            <button onClick={() => onOpen(product.id)} className="inline-flex h-7 items-center gap-1.5 rounded-lg bg-muted/40 px-2.5 text-xs font-medium hover:bg-muted">
              <Eye className="size-3" />
              查看详情
            </button>
            <button onClick={() => onToggleFavorite(product)} className={`inline-flex h-7 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium ${favoriteMap[product.id] ? "bg-amber-500/15 text-amber-500 hover:bg-amber-500/25" : "bg-muted/40 hover:bg-muted"}`}>
              <Star className={`size-3 ${favoriteMap[product.id] ? "fill-amber-500" : ""}`} />
              {favoriteMap[product.id] ? "已收藏" : "收藏"}
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
