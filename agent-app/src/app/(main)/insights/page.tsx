"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChartHorizontal, Loader2, RefreshCw, Search, TrendingUp } from "lucide-react";
import { getToken } from "@/lib/auth";
import { SAMPLE_ACTIVE_STATUSES } from "@/lib/selection";

interface SampleProduct {
  seller_id: number;
  product_id: string;
  product_name: string;
  shop_name: string;
  category_name: string;
  apply_count: number;
  distinct_kols: number;
  commission_rate: number | null;
  common_commission_rate: number | null;
}

interface SampleCategory {
  category_name: string;
  apply_count: number;
  distinct_kols: number;
  product_count: number;
}

interface SalesCategory {
  category_name: string;
  net_items: number;
  pay_amount: number;
  refund_amount: number;
  daren_count: number;
  product_count: number;
}

type Tab = "sample" | "sales";

const SAMPLE_PERIOD_OPTIONS = [
  { value: "today", label: "今日实时" },
  { value: "yesterday", label: "昨日" },
  { value: "7d", label: "近7天" },
  { value: "30d", label: "近30天" },
  { value: "90d", label: "近90天" },
];

const SALES_PERIOD_OPTIONS = [
  { value: "7d", label: "近7天" },
  { value: "30d", label: "近30天" },
  { value: "90d", label: "近90天" },
];

const SAMPLE_STATUS_OPTIONS = [
  { value: "all", label: "全部申请" },
  { value: SAMPLE_ACTIVE_STATUSES.join(","), label: "有效申请" },
];

export default function InsightsPage() {
  const [tab, setTab] = useState<Tab>("sample");
  const [loading, setLoading] = useState(false);
  const [samplePeriod, setSamplePeriod] = useState("today");
  const [sampleStatus, setSampleStatus] = useState("all");
  const [sampleCategory, setSampleCategory] = useState("");
  const [sampleSearch, setSampleSearch] = useState("");
  const [sampleProducts, setSampleProducts] = useState<SampleProduct[]>([]);
  const [sampleCategories, setSampleCategories] = useState<SampleCategory[]>([]);
  const [cacheState, setCacheState] = useState<{ state: string; refreshedAt: string; ttl: string }>({ state: "-", refreshedAt: "-", ttl: "-" });

  const [salesPeriod, setSalesPeriod] = useState("30d");
  const [salesCategories, setSalesCategories] = useState<SalesCategory[]>([]);

  const loadSample = useCallback(async (refresh = false) => {
    const token = getToken();
    if (!token) return;
    setLoading(true);
    try {
      const common = new URLSearchParams({ period: samplePeriod, status: sampleStatus });
      if (refresh) common.set("refresh", "1");
      const productParams = new URLSearchParams(common);
      productParams.set("limit", "50");
      productParams.set("offset", "0");
      if (sampleCategory) productParams.set("category", sampleCategory);

      const [productsResp, categoriesResp] = await Promise.all([
        fetch(`/api/insights/sample-products?${productParams}`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`/api/insights/sample-categories?${common}`, { headers: { Authorization: `Bearer ${token}` } }),
      ]);

      if (productsResp.ok) setSampleProducts(await productsResp.json());
      if (categoriesResp.ok) setSampleCategories(await categoriesResp.json());
      setCacheState({
        state: productsResp.headers.get("X-SmartOps-Cache") || "-",
        refreshedAt: new Date().toLocaleString("zh-CN"),
        ttl: productsResp.headers.get("X-SmartOps-Cache-TTL") || "-",
      });
    } finally {
      setLoading(false);
    }
  }, [samplePeriod, sampleStatus, sampleCategory]);

  const loadSales = useCallback(async () => {
    const token = getToken();
    if (!token) return;
    setLoading(true);
    try {
      const params = new URLSearchParams({ period: salesPeriod });
      const resp = await fetch(`/api/insights/sales-categories?${params}`, { headers: { Authorization: `Bearer ${token}` } });
      if (resp.ok) setSalesCategories(await resp.json());
    } finally {
      setLoading(false);
    }
  }, [salesPeriod]);

  useEffect(() => {
    if (tab === "sample") loadSample(false);
    if (tab === "sales") loadSales();
  }, [tab, loadSample, loadSales]);

  const visibleSampleProducts = sampleProducts.filter((item) => {
    if (!sampleSearch.trim()) return true;
    const text = `${item.product_name} ${item.shop_name} ${item.product_id}`.toLowerCase();
    return text.includes(sampleSearch.trim().toLowerCase());
  });

  const fmt = (n: number) => n >= 10000 ? `${(n / 10000).toFixed(1)}万` : n.toLocaleString();
  const cacheText = cacheState.state === "HIT" ? "命中缓存" : cacheState.state === "REFRESH" ? "手动刷新" : "刚刚更新";
  const sampleApplyTotal = sampleCategories.reduce((sum, item) => sum + Number(item.apply_count || 0), 0);
  const sampleProductTotal = sampleCategories.reduce((sum, item) => sum + Number(item.product_count || 0), 0);
  const sampleDarenTotal = sampleCategories.reduce((sum, item) => sum + Number(item.distinct_kols || 0), 0);
  const sampleMaxApply = Math.max(1, ...sampleCategories.map((item) => Number(item.apply_count || 0)));
  const salesNetItemsTotal = salesCategories.reduce((sum, item) => sum + Number(item.net_items || 0), 0);
  const salesPayAmountTotal = salesCategories.reduce((sum, item) => sum + Number(item.pay_amount || 0), 0);
  const salesMaxAmount = Math.max(1, ...salesCategories.map((item) => Number(item.pay_amount || 0)));
  const topSampleCategory = sampleCategories[0]?.category_name || "-";
  const topSalesCategory = salesCategories[0]?.category_name || "-";

  return (
    <div className="mx-auto max-w-[1400px] space-y-5 p-6">
      <div className="flex items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-lg bg-primary/10">
          <BarChartHorizontal className="size-5 text-primary" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-foreground">榜单洞察</h1>
          <p className="text-xs text-muted-foreground">样品申请热度和出单类目表现</p>
        </div>
      </div>

      <div className="flex w-fit gap-1 rounded-lg bg-muted/30 p-1">
        <button onClick={() => setTab("sample")} className={`rounded-md px-3 py-1.5 text-sm font-medium ${tab === "sample" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}>样品申请榜</button>
        <button onClick={() => setTab("sales")} className={`rounded-md px-3 py-1.5 text-sm font-medium ${tab === "sales" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}>出单推荐榜</button>
      </div>

      {tab === "sample" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-border bg-card p-4">
            <div className="flex flex-wrap items-center gap-2">
              {SAMPLE_PERIOD_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  onClick={() => {
                    setSamplePeriod(option.value);
                    setSampleCategory("");
                  }}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium ${samplePeriod === option.value ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground hover:text-foreground"}`}
                >
                  {option.label}
                </button>
              ))}
              <span className="mx-1 h-5 w-px bg-border" />
              {SAMPLE_STATUS_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  onClick={() => setSampleStatus(option.value)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium ${sampleStatus === option.value ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground hover:text-foreground"}`}
                >
                  {option.label}
                </button>
              ))}
              <div className="relative ml-auto min-w-[240px]">
                <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <input value={sampleSearch} onChange={(e) => setSampleSearch(e.target.value)} placeholder="搜索商品、店铺、平台ID" className="h-9 w-full rounded-lg border border-border bg-background pl-9 pr-3 text-sm outline-none focus:ring-2 focus:ring-ring" />
              </div>
              <button onClick={() => loadSample(true)} disabled={loading} className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3 text-sm font-medium text-primary-foreground disabled:opacity-50">
                <RefreshCw className={`size-4 ${loading ? "animate-spin" : ""}`} />
                刷新
              </button>
            </div>
            {samplePeriod === "today" && (
              <p className="mt-3 text-xs text-muted-foreground">
                今日实时：无缓存或缓存过期会自动查询云库并缓存 3 小时；当前 {cacheText}，最近进入/刷新 {cacheState.refreshedAt}。
              </p>
            )}
          </div>

          <div className="grid gap-3 md:grid-cols-4">
            <InsightMetric label="总申请" value={fmt(sampleApplyTotal)} />
            <InsightMetric label="覆盖商品" value={fmt(sampleProductTotal)} />
            <InsightMetric label="参与达人" value={fmt(sampleDarenTotal)} />
            <InsightMetric label="最高类目" value={topSampleCategory} />
          </div>

          {sampleCategories.length > 0 && (
            <div className="rounded-xl border border-border bg-card p-4">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-sm font-semibold text-foreground">类目申请分布</h2>
                <span className="text-xs text-muted-foreground">按申请次数排序</span>
              </div>
              <div className="space-y-2">
                {sampleCategories.slice(0, 8).map((category) => (
                  <button
                    key={category.category_name}
                    onClick={() => setSampleCategory(sampleCategory === category.category_name ? "" : category.category_name)}
                    className="grid w-full grid-cols-[160px_minmax(0,1fr)_72px] items-center gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-muted/30"
                  >
                    <span className="truncate text-xs font-medium text-foreground">{category.category_name}</span>
                    <span className="h-2 rounded-full bg-muted">
                      <span
                        className="block h-full rounded-full bg-primary"
                        style={{ width: `${Math.max(4, Math.round((Number(category.apply_count || 0) / sampleMaxApply) * 100))}%` }}
                      />
                    </span>
                    <span className="text-right text-xs text-muted-foreground">{fmt(category.apply_count)}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {sampleCategories.length > 0 && (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
              {sampleCategories.slice(0, 10).map((category) => (
                <button key={category.category_name} onClick={() => setSampleCategory(sampleCategory === category.category_name ? "" : category.category_name)} className={`rounded-xl border p-3 text-left ${sampleCategory === category.category_name ? "border-primary bg-primary/10" : "border-border bg-card"}`}>
                  <div className="truncate text-sm font-medium text-foreground">{category.category_name}</div>
                  <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                    <span>{fmt(category.apply_count)} 次申请</span>
                    <span>{category.product_count} 商品</span>
                  </div>
                </button>
              ))}
            </div>
          )}

          <div className="rounded-xl border border-border bg-card">
            <div className="grid grid-cols-[48px_minmax(0,1fr)_140px_120px_120px] gap-3 border-b border-border px-4 py-3 text-xs text-muted-foreground">
              <span>#</span><span>商品</span><span>申请</span><span>达人</span><span>佣金</span>
            </div>
            {loading ? (
              <div className="flex items-center justify-center py-16 text-muted-foreground"><Loader2 className="mr-2 size-4 animate-spin" />加载中...</div>
            ) : visibleSampleProducts.length === 0 ? (
              <div className="py-16 text-center text-sm text-muted-foreground">暂无样品申请数据</div>
            ) : visibleSampleProducts.map((item, index) => (
              <div key={`${item.seller_id}-${item.product_id}`} className="grid grid-cols-[48px_minmax(0,1fr)_140px_120px_120px] gap-3 border-b border-border px-4 py-3 text-sm last:border-0">
                <span className="text-muted-foreground">{index + 1}</span>
                <div className="min-w-0">
                  <a href={`/products?id=${encodeURIComponent(item.product_id)}`} className="block truncate font-medium text-foreground hover:text-primary">{item.product_name}</a>
                  <p className="mt-1 truncate text-xs text-muted-foreground">{item.shop_name} · {item.category_name} · ID {item.product_id}</p>
                </div>
                <span className="font-semibold text-primary">{fmt(item.apply_count)}</span>
                <span>{fmt(item.distinct_kols)}</span>
                <span>{item.commission_rate == null ? "-" : `${(Number(item.commission_rate) / 100).toFixed(1)}%`}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "sales" && (
        <div className="space-y-4">
          <div className="flex gap-2">
            {SALES_PERIOD_OPTIONS.map((option) => (
              <button key={option.value} onClick={() => setSalesPeriod(option.value)} className={`rounded-lg px-3 py-1.5 text-xs font-medium ${salesPeriod === option.value ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground hover:text-foreground"}`}>
                {option.label}
              </button>
            ))}
          </div>
          <div className="grid gap-3 md:grid-cols-4">
            <InsightMetric label="推荐类目" value={fmt(salesCategories.length)} />
            <InsightMetric label="最高类目" value={topSalesCategory} />
            <InsightMetric label="净出单" value={fmt(salesNetItemsTotal)} />
            <InsightMetric label="支付金额" value={`¥${fmt(Math.round(salesPayAmountTotal))}`} />
          </div>
          {salesCategories.length > 0 && (
            <div className="rounded-xl border border-border bg-card p-4">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-sm font-semibold text-foreground">出单金额分布</h2>
                <span className="text-xs text-muted-foreground">按支付金额排序</span>
              </div>
              <div className="space-y-2">
                {salesCategories.slice(0, 8).map((category) => (
                  <div key={category.category_name} className="grid grid-cols-[160px_minmax(0,1fr)_92px] items-center gap-3 rounded-lg px-2 py-1.5">
                    <span className="truncate text-xs font-medium text-foreground">{category.category_name}</span>
                    <span className="h-2 rounded-full bg-muted">
                      <span
                        className="block h-full rounded-full bg-emerald-500"
                        style={{ width: `${Math.max(4, Math.round((Number(category.pay_amount || 0) / salesMaxAmount) * 100))}%` }}
                      />
                    </span>
                    <span className="text-right text-xs text-muted-foreground">¥{fmt(Math.round(category.pay_amount || 0))}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="rounded-xl border border-border bg-card">
            <div className="grid grid-cols-[minmax(0,1fr)_140px_140px_120px_120px] gap-3 border-b border-border px-4 py-3 text-xs text-muted-foreground">
              <span>类目</span><span>净出单</span><span>支付金额</span><span>达人</span><span>商品</span>
            </div>
            {loading ? (
              <div className="flex items-center justify-center py-16 text-muted-foreground"><Loader2 className="mr-2 size-4 animate-spin" />加载中...</div>
            ) : salesCategories.length === 0 ? (
              <div className="py-16 text-center text-sm text-muted-foreground">暂无出单数据</div>
            ) : salesCategories.map((item) => (
              <div key={item.category_name} className="grid grid-cols-[minmax(0,1fr)_140px_140px_120px_120px] gap-3 border-b border-border px-4 py-3 text-sm last:border-0">
                <span className="truncate font-medium text-foreground">{item.category_name}</span>
                <span className="font-semibold text-primary">{fmt(item.net_items)}</span>
                <span>¥{fmt(Math.round(item.pay_amount))}</span>
                <span>{fmt(item.daren_count)}</span>
                <span>{fmt(item.product_count)}</span>
              </div>
            ))}
          </div>
          <p className="flex items-center gap-1 text-xs text-muted-foreground"><TrendingUp className="size-3" />出单榜用于判断类目转化，不替代样品申请热度。</p>
        </div>
      )}
    </div>
  );
}

function InsightMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-2 truncate text-lg font-semibold text-foreground">{value}</div>
    </div>
  );
}
