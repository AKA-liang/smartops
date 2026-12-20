"use client";

import Link from "next/link";
import { useState, useEffect, useCallback, useMemo } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Copy,
  Eye,
  FileText,
  ListTodo,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Star,
  TrendingUp,
} from "lucide-react";
import { getToken } from "@/lib/auth";
import { ProductSheet, FavoritePayload } from "@/components/daily-report/product-sheet";

interface TopItem {
  id: string;
  productId?: string;
  sourceRowId?: number;
  name: string;
  category: string;
  product_img: string;
  shop_name: string;
  dsr: number;
  sales: number;
  price: number;
}

interface TopCommItem extends TopItem {
  commission: number;
}

interface InsightSummary {
  headline: string;
  summary: string;
  bullets: string[];
  riskLevel: "low" | "medium" | "high";
}

interface ActionItem {
  type: string;
  title: string;
  reason: string;
  priority: "low" | "medium" | "high";
  productId?: string;
  category?: string;
}

interface ReportAnomaly {
  type: string;
  text: string;
  level: "red" | "amber";
  productId?: string;
}

interface DailyReport {
  date: string;
  new_products: number;
  total_online: number;
  avg_commission: number;
  top_sales: TopItem[];
  top_commission: TopCommItem[];
  category_growth: CategoryRow[];
  anomalies: ReportAnomaly[];
  insight_summary?: InsightSummary;
  action_items?: ActionItem[];
  generated_at: string;
}

interface CategoryRow {
  category: string;
  product_count: number;
  avg_price: number;
  avg_commission: number;
  avg_sales: number;
  new_1h: number;
  opportunity_score?: number;
  tags?: string[];
}

type ReportProduct = TopItem & { commission?: number; source: "sales" | "commission" };

const DEFAULT_INSIGHT: InsightSummary = {
  headline: "今日选品日报已生成",
  summary: "先查看关键指标，再处理行动项和异常预警。",
  bullets: [],
  riskLevel: "low",
};

function fmtNumber(value: number | null | undefined) {
  const n = Number(value || 0);
  if (Math.abs(n) >= 10000) return `${(n / 10000).toFixed(1)}万`;
  return n.toLocaleString();
}

function fmtMoney(value: number | null | undefined) {
  const n = Number(value || 0);
  return `¥${n.toFixed(n % 1 === 0 ? 0 : 2)}`;
}

function signed(value: number) {
  return `${value >= 0 ? "+" : ""}${value.toLocaleString()}`;
}

function scoreCategory(c: CategoryRow) {
  if (typeof c.opportunity_score === "number" && c.opportunity_score > 0) return c.opportunity_score;
  const score =
    Math.min(Math.log10((c.product_count || 0) + 1) * 12, 36) +
    Math.min((c.avg_commission || 0) * 1.8, 40) +
    Math.min((c.avg_sales || 0) / 120, 18) +
    Math.min((c.new_1h || 0) * 4, 18);
  return Math.max(0, Math.min(100, Math.round(score)));
}

function categoryTags(c: CategoryRow) {
  if (c.tags?.length) return c.tags;
  const tags: string[] = [];
  if (c.avg_commission >= 20) tags.push("高佣");
  if (c.new_1h >= 5) tags.push("上新快");
  if (c.avg_sales >= 100) tags.push("销量强");
  return tags.length ? tags : ["稳定"];
}

function productPayload(product: ReportProduct): FavoritePayload {
  return {
    product_id: product.id,
    source_row_id: product.sourceRowId,
    product_name: product.name,
    category_name: product.category,
    shop_name: product.shop_name,
    price: product.price ?? null,
    commission: product.commission ?? null,
    sales: product.sales ?? null,
    image_url: product.product_img || "",
  };
}

function trendCategoryHref(category: string) {
  return `/trends?category=${encodeURIComponent(category)}`;
}

function buildMarkdown(report: DailyReport, yesterday: DailyReport | null, categories: CategoryRow[]): string {
  const insight = report.insight_summary || DEFAULT_INSIGHT;
  const actions = report.action_items || [];
  const anomalies = report.anomalies || [];
  const totalDiff = yesterday ? report.total_online - yesterday.total_online : null;
  const newDiff = yesterday ? report.new_products - yesterday.new_products : null;
  const commissionDiff = yesterday ? report.avg_commission - yesterday.avg_commission : null;

  const lines = [
    `# 选品日报 ${report.date?.split(" ")[0]}`,
    "",
    `## 今日结论`,
    `**${insight.headline}**`,
    insight.summary,
    ...insight.bullets.map((b) => `- ${b}`),
    "",
    `## 关键指标`,
    `- 在线商品：${report.total_online.toLocaleString()}${totalDiff == null ? "" : `（${signed(totalDiff)}）`}`,
    `- 新增商品：${report.new_products.toLocaleString()}${newDiff == null ? "" : `（${signed(newDiff)}）`}`,
    `- 平均佣金：${report.avg_commission}%${commissionDiff == null ? "" : `（${commissionDiff >= 0 ? "+" : ""}${commissionDiff.toFixed(1)} 个点）`}`,
    "",
  ];

  if (categories.length > 0) {
    lines.push("## 类目机会");
    categories.slice(0, 5).forEach((c, i) => {
      lines.push(`${i + 1}. ${c.category}：机会分 ${scoreCategory(c)}，${categoryTags(c).join(" / ")}，商品 ${fmtNumber(c.product_count)}，佣金 ${c.avg_commission}%`);
    });
    lines.push("");
  }

  if (actions.length > 0) {
    lines.push("## 建议动作");
    actions.forEach((a, i) => lines.push(`${i + 1}. ${a.title}：${a.reason}`));
    lines.push("");
  }

  lines.push("## 销量 TOP 5");
  report.top_sales?.slice(0, 5).forEach((p, i) => {
    lines.push(`${i + 1}. ${p.name}｜${p.category}｜${fmtMoney(p.price)}｜销量 ${fmtNumber(p.sales)}`);
  });
  lines.push("", "## 高佣 TOP 5");
  report.top_commission?.slice(0, 5).forEach((p, i) => {
    lines.push(`${i + 1}. ${p.name}｜${p.category}｜佣金 ${p.commission}%｜销量 ${fmtNumber(p.sales)}`);
  });

  if (anomalies.length > 0) {
    lines.push("", "## 异常预警");
    anomalies.slice(0, 6).forEach((a) => lines.push(`- [${a.type}] ${a.text}`));
  }

  lines.push("", "> 由智营 SmartOps 自动生成");
  return lines.join("\n");
}

export default function DailyReportPage() {
  const [report, setReport] = useState<DailyReport | null>(null);
  const [yesterdayReport, setYesterdayReport] = useState<DailyReport | null>(null);
  const [dates, setDates] = useState<string[]>([]);
  const [date, setDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [notice, setNotice] = useState("");
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [favoriteMap, setFavoriteMap] = useState<Record<string, number>>({});
  const [categoryBreakdown, setCategoryBreakdown] = useState<CategoryRow[]>([]);
  const [selectedCategory, setSelectedCategory] = useState("");

  const load = useCallback(async (targetDate: string) => {
    setLoading(true);
    setCategoryBreakdown([]);
    setSelectedCategory("");
    try {
      const [reportResp, categoriesResp] = await Promise.all([
        fetch(`/api/daily-report/${targetDate}`),
        fetch(`/api/daily-report/${targetDate}/categories`),
      ]);
      if (reportResp.ok) {
        const data = await reportResp.json();
        setReport(data.date ? data : null);
        setDate(targetDate);
      } else {
        setReport(null);
      }
      if (categoriesResp.ok) {
        const data = await categoriesResp.json();
        setCategoryBreakdown(data.categories || []);
      } else {
        setCategoryBreakdown([]);
      }
    } catch (e) {
      console.error("load report:", e);
      setReport(null);
      setCategoryBreakdown([]);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDates = useCallback(async () => {
    try {
      const r = await fetch("/api/daily-report/history");
      if (r.ok) {
        const list: string[] = await r.json();
        setDates(list);
        if (list.length > 0) {
          await load(list[0]);
          return;
        }
      }
    } catch (e) {
      console.error("load dates:", e);
    }
    setLoading(false);
  }, [load]);

  useEffect(() => {
    loadDates();
  }, [loadDates]);

  useEffect(() => {
    if (!date || dates.length < 2) return;
    const idx = dates.indexOf(date);
    if (idx >= 0 && idx + 1 < dates.length) {
      fetch(`/api/daily-report/${dates[idx + 1]}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => setYesterdayReport(data?.date ? data : null))
        .catch(() => setYesterdayReport(null));
    } else {
      setYesterdayReport(null);
    }
  }, [date, dates]);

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

  useEffect(() => {
    setSelectedProductId(null);
    setSelectedCategory("");
  }, [report]);

  const categories = useMemo(() => {
    const source = categoryBreakdown.length > 0 ? categoryBreakdown : report?.category_growth || [];
    return [...source].sort((a, b) => scoreCategory(b) - scoreCategory(a));
  }, [categoryBreakdown, report]);

  const salesProducts = useMemo<ReportProduct[]>(() => {
    return (report?.top_sales || []).map((p) => ({ ...p, source: "sales" as const }));
  }, [report]);

  const commissionProducts = useMemo<ReportProduct[]>(() => {
    return (report?.top_commission || []).map((p) => ({ ...p, source: "commission" as const }));
  }, [report]);

  const comparison = report && yesterdayReport ? {
    totalOnline: report.total_online - yesterdayReport.total_online,
    newProducts: report.new_products - yesterdayReport.new_products,
    avgCommission: report.avg_commission - yesterdayReport.avg_commission,
    top1Changed: report.top_sales?.[0]?.id !== yesterdayReport.top_sales?.[0]?.id,
    previousTop1: yesterdayReport.top_sales?.[0] || null,
  } : null;

  const nav = (delta: number) => {
    const idx = dates.indexOf(date);
    const newIdx = idx + delta;
    if (newIdx >= 0 && newIdx < dates.length) load(dates[newIdx]);
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      const resp = await fetch("/api/daily-report/generate", { method: "POST" });
      if (!resp.ok) throw new Error("daily report generation failed");
      await loadDates();
      setNotice("日报已重新生成");
      setTimeout(() => setNotice(""), 2400);
    } catch (e) {
      console.error("generate:", e);
      setNotice("日报生成失败");
      setTimeout(() => setNotice(""), 2400);
    } finally {
      setGenerating(false);
    }
  };

  const handleCopyReport = async () => {
    if (!report) return;
    await navigator.clipboard.writeText(buildMarkdown(report, yesterdayReport, categories));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleCopyProduct = async (product: ReportProduct) => {
    await navigator.clipboard.writeText([
      product.name,
      `类目：${product.category}`,
      `店铺：${product.shop_name || "-"}`,
      `价格：${fmtMoney(product.price)}`,
      product.commission != null ? `佣金：${product.commission}%` : "",
      `销量：${fmtNumber(product.sales)}`,
      `商品ID：${product.id}`,
    ].filter(Boolean).join("\n"));
    setNotice("商品信息已复制");
    setTimeout(() => setNotice(""), 2000);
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

  const handleAddToSelection = async (product: ReportProduct) => {
    const token = getToken();
    if (!token) {
      setNotice("请先登录后再加入选品池");
      return;
    }
    const r = await fetch("/api/selection", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        productId: product.id,
        platformProductId: product.id,
        sourceRowId: product.sourceRowId,
        productName: product.name,
        shopName: product.shop_name || "",
        categoryName: product.category || "",
        priceAtTime: product.price ?? null,
        commissionAtTime: product.commission ?? null,
        salesAtTime: product.sales ?? null,
        imageUrl: product.product_img || null,
        source: "product_sheet",
        notes: `来自选品日报 ${report?.date?.split(" ")[0] || ""}`,
      }),
    });
    if (!r.ok) {
      setNotice("加入选品池失败");
      setTimeout(() => setNotice(""), 2400);
      return;
    }
    const data = await r.json();
    if (data?.duplicate) {
      setNotice("该商品已在选品池中，未重复创建");
      setTimeout(() => setNotice(""), 3200);
      return;
    }
    const exact = data?.duplicates?.exact?.length || 0;
    const fuzzy = data?.duplicates?.fuzzy?.length || 0;
    setNotice(exact || fuzzy ? `已加入选品池，发现 ${exact + fuzzy} 条可能重复记录` : "已加入选品池");
    setTimeout(() => setNotice(""), 3200);
  };

  const insight = report?.insight_summary || DEFAULT_INSIGHT;
  const actionItems = report?.action_items || [];
  const anomalies = report?.anomalies || [];

  if (loading) {
    return <div className="max-w-6xl mx-auto p-6 text-muted-foreground text-sm">加载日报中...</div>;
  }

  return (
    <div className="mx-auto max-w-[1500px] p-4 sm:p-6 space-y-5">
      <header className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="flex items-center gap-3">
          <div className="size-9 rounded-lg bg-gradient-to-br from-sky-400 to-indigo-500 flex items-center justify-center shadow-sm">
            <FileText className="size-4 text-white" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-foreground">选品日报</h2>
            <p className="text-xs text-muted-foreground">
              {report ? `每日结论、异常提醒和行动建议 · ${report.date?.split(" ")[0]} · 生成于 ${report.generated_at?.split(".")[0]}` : "该日期暂无日报"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 lg:ml-auto">
          {dates.length > 0 && (
            <div className="flex items-center gap-1 rounded-lg border border-border/70 bg-background/60 p-1">
              <button
                onClick={() => nav(1)}
                disabled={dates.indexOf(date) >= dates.length - 1}
                className="p-1.5 rounded-md hover:bg-muted disabled:opacity-30"
                title="上一份日报"
              >
                <ChevronLeft className="size-3.5" />
              </button>
              <select
                value={date}
                onChange={(e) => load(e.target.value)}
                className="h-7 min-w-[124px] bg-transparent px-2 text-xs font-medium outline-none"
              >
                {dates.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
              <button
                onClick={() => nav(-1)}
                disabled={dates.indexOf(date) <= 0}
                className="p-1.5 rounded-md hover:bg-muted disabled:opacity-30"
                title="下一份日报"
              >
                <ChevronRight className="size-3.5" />
              </button>
            </div>
          )}
          {report && (
            <button
              onClick={handleCopyReport}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium hover:bg-muted transition-colors"
            >
              {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
              {copied ? "已复制" : "复制日报"}
            </button>
          )}
          <button
            onClick={handleGenerate}
            disabled={generating}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-40"
          >
            <RefreshCw className={`size-3.5 ${generating ? "animate-spin" : ""}`} />
            手动生成
          </button>
        </div>
      </header>

      {notice && (
        <div className="rounded-lg border border-primary/20 bg-primary/10 px-3 py-2 text-xs font-medium text-primary">
          {notice}
        </div>
      )}

      {!report ? (
        <div className="text-center py-20 text-muted-foreground">
          <FileText className="size-10 mx-auto mb-3 opacity-20" />
          <p className="text-sm">该日期暂无选品日报</p>
          <p className="text-xs mt-1">日报每天自动生成，也可以手动生成用于验证。</p>
        </div>
      ) : (
        <>
          <section className="grid items-start gap-4 lg:grid-cols-[1.55fr_0.9fr]">
            <div className="space-y-4">
              <InsightPanel insight={insight} actions={actionItems} onActionClick={(item) => {
                if (item.productId) setSelectedProductId(item.productId);
                if (item.category) setSelectedCategory(item.category);
              }} />
              <MetricStrip report={report} comparison={comparison} onOpenProduct={setSelectedProductId} />
            </div>
            <SidePanel anomalies={anomalies} actions={actionItems} onProductClick={setSelectedProductId} onCategoryClick={setSelectedCategory} />
          </section>

          <section className="grid items-start gap-4 lg:grid-cols-[380px_minmax(0,1fr)]">
            <CategoryPanel
              categories={categories}
              selectedCategory={selectedCategory}
              onSelect={setSelectedCategory}
            />
            <div className="grid min-w-0 items-start gap-4 xl:grid-cols-2">
              <ProductList
                title="销量摘要"
                description="日报只保留最需要先看的动销商品。"
                products={salesProducts}
                limit={5}
                emptyMessage="该日期暂无销量 TOP 商品快照。"
                favoriteMap={favoriteMap}
                onOpen={setSelectedProductId}
                onAddToSelection={handleAddToSelection}
                onCopy={handleCopyProduct}
                onToggleFavorite={(product) => handleToggleFavorite(product.id, favoriteMap[product.id] ?? null, productPayload(product))}
              />
              <ProductList
                title="佣金摘要"
                description="用于快速判断今日可谈判或可撮合商品。"
                products={commissionProducts}
                limit={5}
                emptyMessage="该日期暂无高佣 TOP 商品快照。"
                favoriteMap={favoriteMap}
                onOpen={setSelectedProductId}
                onAddToSelection={handleAddToSelection}
                onCopy={handleCopyProduct}
                onToggleFavorite={(product) => handleToggleFavorite(product.id, favoriteMap[product.id] ?? null, productPayload(product))}
              />
            </div>
          </section>
        </>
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

function InsightPanel({ insight, actions, onActionClick }: {
  insight: InsightSummary;
  actions: ActionItem[];
  onActionClick: (item: ActionItem) => void;
}) {
  const riskClass = insight.riskLevel === "high" ? "text-red-500 bg-red-500/10" : insight.riskLevel === "medium" ? "text-amber-500 bg-amber-500/10" : "text-emerald-500 bg-emerald-500/10";
  return (
    <section className="glass-card rounded-xl p-5">
      <div className="flex items-start gap-3">
        <div className="size-9 rounded-lg bg-primary/10 flex items-center justify-center shrink-0">
          <Sparkles className="size-4 text-primary" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-foreground">今日结论</h3>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${riskClass}`}>
              {insight.riskLevel === "high" ? "高风险" : insight.riskLevel === "medium" ? "需关注" : "稳定"}
            </span>
          </div>
          <p className="mt-2 text-xl font-bold leading-snug text-foreground">{insight.headline}</p>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">{insight.summary}</p>
        </div>
      </div>
      {insight.bullets?.length > 0 && (
        <div className="mt-4 grid gap-2 sm:grid-cols-2">
          {insight.bullets.slice(0, 4).map((bullet, index) => (
            <div key={index} className="rounded-lg border border-border/50 bg-muted/20 px-3 py-2 text-xs leading-5 text-muted-foreground">
              {bullet}
            </div>
          ))}
        </div>
      )}
      {actions.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {actions.slice(0, 4).map((item, index) => (
            <button
              key={`${item.type}-${index}`}
              onClick={() => onActionClick(item)}
              className="inline-flex max-w-full items-center gap-1.5 rounded-lg bg-primary/10 px-3 py-1.5 text-xs font-medium text-primary hover:bg-primary/20"
            >
              <ClipboardCheck className="size-3.5 shrink-0" />
              <span className="truncate">{item.title}</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

function SidePanel({ anomalies, actions, onProductClick, onCategoryClick }: {
  anomalies: ReportAnomaly[];
  actions: ActionItem[];
  onProductClick: (id: string) => void;
  onCategoryClick: (category: string) => void;
}) {
  return (
    <aside className="space-y-4">
      <section className="glass-card rounded-xl p-4">
        <div className="flex items-center gap-2">
          <ShieldAlert className="size-4 text-amber-500" />
          <h3 className="text-sm font-semibold">异常预警</h3>
        </div>
        <div className="mt-3 space-y-2">
          {anomalies.length === 0 ? (
            <p className="text-xs text-muted-foreground">当前没有明显榜单或佣金异常。</p>
          ) : anomalies.slice(0, 5).map((item, index) => (
            <button
              key={`${item.type}-${index}`}
              onClick={() => item.productId && onProductClick(item.productId)}
              className={`w-full rounded-lg border px-3 py-2 text-left text-xs leading-5 transition-colors hover:bg-muted/30 ${
                item.level === "red" ? "border-red-500/20 bg-red-500/5 text-red-500" : "border-amber-500/20 bg-amber-500/5 text-amber-500"
              }`}
            >
              <span className="font-medium">{item.type}</span>
              <span className="block text-muted-foreground">{item.text}</span>
            </button>
          ))}
        </div>
      </section>
      <section className="glass-card rounded-xl p-4">
        <div className="flex items-center gap-2">
          <ListTodo className="size-4 text-primary" />
          <h3 className="text-sm font-semibold">待办动作</h3>
        </div>
        <div className="mt-3 space-y-2">
          {actions.length === 0 ? (
            <p className="text-xs text-muted-foreground">暂无建议动作。</p>
          ) : actions.slice(0, 6).map((item, index) => (
            <button
              key={`${item.title}-${index}`}
              onClick={() => {
                if (item.productId) onProductClick(item.productId);
                if (item.category) onCategoryClick(item.category);
              }}
              className="w-full rounded-lg bg-muted/20 px-3 py-2 text-left hover:bg-muted/40"
            >
              <span className="flex items-center justify-between gap-2 text-xs font-medium">
                <span className="truncate">{item.title}</span>
                <span className={item.priority === "high" ? "text-red-500" : "text-amber-500"}>{item.priority === "high" ? "高" : "中"}</span>
              </span>
              <span className="mt-1 block text-[11px] leading-4 text-muted-foreground">{item.reason}</span>
            </button>
          ))}
        </div>
      </section>
    </aside>
  );
}

function MetricStrip({ report, comparison, onOpenProduct }: {
  report: DailyReport;
  comparison: { totalOnline: number; newProducts: number; avgCommission: number; top1Changed: boolean; previousTop1: TopItem | null } | null;
  onOpenProduct: (id: string) => void;
}) {
  const metrics = [
    { label: "在线商品", value: report.total_online.toLocaleString(), delta: comparison ? signed(comparison.totalOnline) : null, tone: comparison && comparison.totalOnline < 0 ? "bad" : "good" },
    { label: "新增商品", value: `+${report.new_products.toLocaleString()}`, delta: comparison ? signed(comparison.newProducts) : null, tone: comparison && comparison.newProducts < 0 ? "bad" : "good" },
    { label: "平均佣金", value: `${report.avg_commission}%`, delta: comparison ? `${comparison.avgCommission >= 0 ? "+" : ""}${comparison.avgCommission.toFixed(1)}点` : null, tone: comparison && comparison.avgCommission < 0 ? "bad" : "good" },
  ];
  const top1 = report.top_sales?.[0] || null;
  const top1Delta = top1
    ? comparison
      ? comparison.top1Changed
        ? `由 ${comparison.previousTop1?.name || "上一期榜首"} 变为当前榜首`
        : `未变化 · 销量 ${fmtNumber(top1.sales)}`
      : `销量 ${fmtNumber(top1.sales)} · ${fmtMoney(top1.price)}`
    : "暂无销量榜首";

  return (
    <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {metrics.map((metric) => (
        <div key={metric.label} className="glass-card rounded-xl p-4">
          <p className="text-xs text-muted-foreground">{metric.label}</p>
          <div className="mt-2 flex items-end justify-between gap-2">
            <p className="text-2xl font-bold text-foreground">{metric.value}</p>
            {metric.delta && (
              <span className={`text-xs font-medium ${metric.tone === "bad" ? "text-red-500" : metric.tone === "warn" ? "text-amber-500" : metric.tone === "good" ? "text-emerald-500" : "text-muted-foreground"}`}>
                {metric.delta}
              </span>
            )}
          </div>
        </div>
      ))}
      <button
        type="button"
        onClick={() => top1 && onOpenProduct(top1.id)}
        disabled={!top1}
        className="glass-card rounded-xl p-4 text-left transition-colors hover:bg-muted/20 disabled:cursor-default disabled:hover:bg-transparent"
      >
        <p className="text-xs text-muted-foreground">TOP 1 销量商品</p>
        <p className="mt-2 line-clamp-2 text-sm font-semibold leading-5 text-foreground">
          {top1?.name || "暂无商品"}
        </p>
        <div className="mt-2 flex items-center justify-between gap-2">
          <span className={`text-xs font-medium ${comparison?.top1Changed ? "text-amber-500" : "text-muted-foreground"}`}>
            {top1Delta}
          </span>
          {top1 && <ArrowUpRight className="size-3.5 text-muted-foreground" />}
        </div>
      </button>
    </section>
  );
}

function CategoryPanel({ categories, selectedCategory, onSelect }: {
  categories: CategoryRow[];
  selectedCategory: string;
  onSelect: (category: string) => void;
}) {
  const selected = categories.find((category) => category.category === selectedCategory);
  const displayCategories = selected && !categories.slice(0, 6).some((category) => category.category === selectedCategory)
    ? [selected, ...categories.slice(0, 5)]
    : categories.slice(0, 6);

  return (
    <section className="glass-card self-start rounded-xl p-4 lg:sticky lg:top-20">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">今日推荐关注类目</h3>
          <p className="mt-1 text-xs text-muted-foreground">日报只给方向，判断细节进入趋势深挖。</p>
        </div>
        <TrendingUp className="size-4 text-primary" />
      </div>
      <div className="mt-4 space-y-2">
        {categories.length === 0 ? (
          <p className="py-8 text-center text-xs text-muted-foreground">该日期暂无类目快照。</p>
        ) : displayCategories.map((category) => {
          const score = scoreCategory(category);
          const active = selectedCategory === category.category;
          return (
            <div
              key={category.category}
              className={`rounded-lg border px-3 py-3 transition-colors ${
                active ? "border-primary/40 bg-primary/10" : "border-border/40 bg-muted/10"
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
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
                <span>商品 {fmtNumber(category.product_count)}</span>
                <span>均价 {fmtMoney(category.avg_price)}</span>
                <span>佣金 {category.avg_commission}%</span>
                <span>1h +{category.new_1h}</span>
              </div>
              <div className="mt-3 flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => onSelect(category.category)}
                  className="text-[11px] font-medium text-muted-foreground hover:text-foreground"
                >
                  {active ? "已标记关注" : "标记关注"}
                </button>
                <Link
                  href={trendCategoryHref(category.category)}
                  className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-2 py-1 text-[11px] font-medium text-primary hover:bg-primary/20"
                  onClick={() => onSelect(category.category)}
                >
                  查看趋势
                  <ArrowUpRight className="size-3" />
                </Link>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function ProductList({ title, description, products, loading, error, emptyMessage, limit = 10, favoriteMap, onOpen, onAddToSelection, onCopy, onToggleFavorite }: {
  title: string;
  description: string;
  products: ReportProduct[];
  loading?: boolean;
  error?: string;
  emptyMessage?: string;
  limit?: number;
  favoriteMap: Record<string, number>;
  onOpen: (id: string) => void;
  onAddToSelection: (product: ReportProduct) => void;
  onCopy: (product: ReportProduct) => void;
  onToggleFavorite: (product: ReportProduct) => void;
}) {
  return (
    <section className="glass-card min-w-0 rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">{title}</h3>
          <p className="mt-1 text-xs text-muted-foreground">{description}</p>
        </div>
        <ArrowUpRight className="size-4 text-muted-foreground" />
      </div>
      <div className="mt-3 space-y-2">
        {loading ? (
          <p className="py-8 text-center text-xs text-muted-foreground">正在加载类目商品...</p>
        ) : error ? (
          <p className="py-8 text-center text-xs text-red-500">{error}</p>
        ) : products.length === 0 ? (
          <p className="py-8 text-center text-xs text-muted-foreground">{emptyMessage || "暂无商品。"}</p>
        ) : products.slice(0, limit).map((product, index) => (
          <article key={`${product.source}-${product.id}-${index}`} className="rounded-lg border border-border/40 bg-muted/10 p-2.5">
            <div className="flex gap-3">
              {product.product_img ? (
                <img src={product.product_img} alt="" className="size-12 rounded-lg border border-border/40 object-cover shrink-0" loading="lazy" />
              ) : (
                <div className="size-12 rounded-lg border border-border/40 bg-muted/30 flex items-center justify-center shrink-0">
                  <FileText className="size-4 text-muted-foreground/40" />
                </div>
              )}
              <div className="min-w-0 flex-1">
                <button onClick={() => onOpen(product.id)} className="block max-w-full text-left text-sm font-medium leading-5 text-foreground hover:text-primary">
                  <span className="line-clamp-2">
                  {index + 1}. {product.name}
                  </span>
                </button>
                <div className="mt-1 flex flex-wrap gap-x-2 gap-y-1 text-[11px] leading-4 text-muted-foreground">
                  <span className="truncate max-w-[180px]">{product.shop_name || "未知店铺"}</span>
                  <span>{product.category || "未分类"}</span>
                  <span>{fmtMoney(product.price)}</span>
                  {product.commission != null && <span className="text-primary">佣金 {product.commission}%</span>}
                  <span>销量 {fmtNumber(product.sales)}</span>
                  {product.dsr ? <span>店铺分 {product.dsr}</span> : null}
                </div>
              </div>
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              <button onClick={() => onAddToSelection(product)} className="inline-flex h-7 items-center gap-1.5 rounded-lg bg-primary px-2.5 text-xs font-medium text-primary-foreground hover:bg-primary/90">
                <ListTodo className="size-3" />
                加入选品池
              </button>
              <button onClick={() => onOpen(product.id)} className="inline-flex h-7 items-center gap-1.5 rounded-lg bg-muted/40 px-2.5 text-xs font-medium hover:bg-muted">
                <Eye className="size-3" />
                查看详情
              </button>
              <button onClick={() => onToggleFavorite(product)} className={`inline-flex h-7 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium ${
                favoriteMap[product.id] ? "bg-amber-500/15 text-amber-500 hover:bg-amber-500/25" : "bg-muted/40 hover:bg-muted"
              }`}>
                <Star className={`size-3 ${favoriteMap[product.id] ? "fill-amber-500" : ""}`} />
                {favoriteMap[product.id] ? "已收藏" : "收藏"}
              </button>
              <button onClick={() => onCopy(product)} className="inline-flex h-7 items-center gap-1.5 rounded-lg bg-muted/40 px-2.5 text-xs font-medium hover:bg-muted">
                <Copy className="size-3" />
                复制
              </button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
