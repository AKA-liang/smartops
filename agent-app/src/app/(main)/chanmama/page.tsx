"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Clock,
  DollarSign,
  Eye,
  Flame,
  Heart,
  Package,
  Radio,
  Search,
  Store,
  Tag,
  TrendingUp,
  UserRound,
  Video,
  X,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Sheet } from "@/components/ui/sheet";
import { ProductSheet, type FavoritePayload } from "@/components/daily-report/product-sheet";
import { getToken } from "@/lib/auth";
import { cn } from "@/lib/utils";

interface ProductItem {
  rank: number;
  promotion_id: string;
  title: string;
  image_url: string;
  day30_amount: number | null;
  day30_volume: number | null;
  day_amount: number | null;
  day_volume: number | null;
  total_sales: number;
  price: number | null;
  market_price: number;
  shop_name: string;
  shop_id: string;
  brand_name: string;
  good_comment_rate: number;
  aweme_count_30: number;
  live_count_30: number;
  author_count_30: number;
  v11_category: string;
  category: string;
  rank_date: string;
  latest_rank_date?: string;
  date_count?: number;
  metric_availability?: Record<string, "available" | "masked" | "missing_field" | "actual_zero">;
}

interface AwemeItem {
  rank: number;
  aweme_id: string;
  title: string;
  cover: string;
  author_id: string;
  author_nickname: string;
  like_count: number;
  comment_count: number;
  share_count: number;
  collect_count: number;
  play_count: number;
  duration: number;
  product_promotion_id: string;
  product_title: string;
  category_group: string;
  category_source: string;
  category_confidence: number;
  category_version: string;
  rank_date: string;
  latest_rank_date?: string;
  date_count?: number;
}

interface StatsData {
  total_products: number;
  total_categories: number;
  total_day_sales: number;
  avg_price: number | null;
  total_day30_volume: number;
  top_category: string;
  top_category_amount: number;
  price_available_count?: number;
  day30_amount_available_count?: number;
  day_amount_available_count?: number;
}

interface AwemeStatsData {
  total_awemes: number;
  total_groups: number;
  total_likes: number;
  total_plays: number;
  top_group: string;
  top_group_likes: number;
}

interface DarenItem {
  author_id: string;
  nickname: string;
  avatar: string;
  follower_count: number;
  follower_incr: number;
  gmv_30_text: string;
  gmv_30_num: number | null;
  volume_30_text: string;
  volume_30_num: number | null;
  live_count_30: number;
  live_avg_uv: number;
  live_pv_medium: number;
  live_room_id: string;
  aweme_count_30: number;
  aweme_avg_play: number;
  aweme_avg_like: number;
  product_count: number;
  shop_count: number;
  bring_price_min: number;
  bring_price_max: number;
  v6_category: string;
  v7_category: string;
  v11_category: string;
  city: string;
  province: string;
  updated_at: string | null;
  date_count?: number;
}

interface DarenStatsData {
  total_daren: number;
  valid_gmv_daren: number;
  median_gmv_30: number;
  avg_gmv_30: number;
  live_active_daren: number;
  latest_updated_at: string | null;
}

interface ShopRankItem {
  rank: number;
  shop_id: string;
  shop_name: string;
  shop_icon: string;
  amount_30_cmm: number;
  volume_30_cmm: number;
  product_num: number;
  author_count_30: number;
  aweme_count_30: number;
  live_count_30: number;
  official_category_id: string;
  official_category_name: string;
  official_category_share: number;
  matched_business_groups: string[];
  category_source: string;
  category_confidence: number;
  category_version: string;
  rank_date: string;
  latest_rank_date?: string;
  date_count?: number;
}

interface ShopStatsData {
  total_shops: number;
  total_groups: number;
  total_amount_30: number;
  total_volume_30: number;
  top_group: string;
}

interface LiveRankItem {
  rank: number;
  room_id: string;
  title: string;
  author_id: string;
  author_nickname: string;
  shop_id: string;
  shop_name: string;
  sales_amount: number;
  sales_volume: number;
  online_count: number;
  category_group: string;
  category_source: string;
  category_confidence: number;
  category_version: string;
  rank_date: string;
  latest_rank_date?: string;
  date_count?: number;
}

interface LiveStatsData {
  total_lives: number;
  total_groups: number;
  total_amount: number;
  total_volume: number;
  top_group: string;
}

interface DateResponse {
  dates: string[];
  targetDate?: string;
}

interface CoverageModule {
  expected_groups: number;
  complete_groups: number;
  partial_groups: number;
  exhausted_groups?: number;
  missing_groups: number;
  saved: number;
  raw_saved?: number;
  raw_collected_groups?: number;
  raw_expected_groups?: number;
  snapshot_saved?: number;
  filtered?: number;
  groups?: Array<{
    category: string;
    expected: number;
    saved: number;
    missing: number;
    status: string;
  }>;
}

interface SyncStatusData {
  running?: Record<string, boolean>;
  coverage?: {
    target_date?: string;
    target?: {
      date: string;
      complete: boolean;
      status?: "complete" | "finished_with_gaps" | "incomplete" | string;
      finished_with_gaps?: boolean;
      collection_started?: boolean;
      has_any_data?: boolean;
      running?: boolean;
      blocked?: boolean;
      cooldown_active?: boolean;
      cooldown_reason?: string | null;
      modules: Record<string, CoverageModule>;
    };
  };
  cooldown?: {
    active?: boolean;
    reason?: string;
    next_allowed_at?: string | null;
    cooldown_seconds?: number;
  };
  active_errors?: Array<{
    task: string;
    status: string;
    category?: string;
    keyword?: string;
    error_msg?: string | null;
    started_at?: string | null;
  }>;
  logs?: Array<{
    task: string;
    status: string;
    category?: string;
    keyword?: string;
    error_msg?: string | null;
    started_at?: string | null;
  }>;
}

type ChanmamaTab = "products" | "awemes" | "darens" | "shops" | "lives";

const PAGE_SIZE = 20;
type DateScope = "selected" | "all";
type FilterKey =
  | "has_day30_amount"
  | "has_day30_volume"
  | "has_day_amount"
  | "price_available"
  | "has_shop"
  | "top100"
  | "complete_metrics"
  | "has_play"
  | "has_product"
  | "has_author"
  | "has_like"
  | "has_amount"
  | "has_volume"
  | "has_online"
  | "business_fit"
  | "has_live"
  | "has_goods"
  | "has_aweme"
  | "has_gmv"
  | "has_sales"
  | "follower_under_500w";

const FILTER_OPTIONS: Record<ChanmamaTab, Array<{ key: FilterKey; label: string }>> = {
  products: [
    { key: "has_day30_amount", label: "有30天销售额" },
    { key: "has_day30_volume", label: "有30天销量" },
    { key: "price_available", label: "价格可用" },
    { key: "has_shop", label: "有店铺" },
    { key: "top100", label: "仅Top100" },
    { key: "complete_metrics", label: "关键字段完整" },
  ],
  awemes: [
    { key: "has_play", label: "有播放" },
    { key: "has_product", label: "有关联商品" },
    { key: "has_author", label: "有达人" },
    { key: "has_like", label: "有点赞" },
    { key: "top100", label: "仅Top100" },
  ],
  darens: [
    { key: "business_fit", label: "招商基础要求" },
    { key: "follower_under_500w", label: "粉丝<500万" },
    { key: "has_live", label: "有直播记录" },
    { key: "has_goods", label: "有带货记录" },
    { key: "has_gmv", label: "有GMV" },
    { key: "has_sales", label: "有销量" },
    { key: "has_aweme", label: "有视频" },
  ],
  shops: [
    { key: "has_amount", label: "有销售额" },
    { key: "has_volume", label: "有销量" },
    { key: "has_product", label: "有商品" },
    { key: "has_author", label: "有达人" },
    { key: "has_live", label: "有直播" },
    { key: "top100", label: "仅Top100" },
  ],
  lives: [
    { key: "has_amount", label: "有销售额" },
    { key: "has_volume", label: "有销量" },
    { key: "has_online", label: "有在线人数" },
    { key: "has_shop", label: "有店铺" },
    { key: "has_author", label: "有达人" },
    { key: "top100", label: "仅Top100" },
  ],
};
const COVERAGE_LABELS: Record<string, string> = {
  product_rank: "\u5546\u54c1",
  aweme: "\u89c6\u9891",
  shop: "\u5e97\u94fa",
  daren: "\u8fbe\u4eba",
  live: "\u76f4\u64ad",
};

function moduleCoverageText(modules?: Record<string, CoverageModule>) {
  if (!modules) return "";
  return Object.entries(COVERAGE_LABELS)
    .map(([key, label]) => {
      const item = modules[key];
      if (!item) return null;
      if (key === "daren") {
        return `\u8fbe\u4eba \u539f\u59cb ${fmtNumber(item.raw_saved ?? 0)} / \u63a8\u8350 ${fmtNumber(item.snapshot_saved ?? item.saved ?? 0)}`;
      }
      if (key === "live") {
        const emptyGroups = item.groups?.filter((group) => group.status === "platform_empty").map((group) => group.category) ?? [];
        const suffix = emptyGroups.length ? `\uff0c${emptyGroups.length} \u4e2a\u7c7b\u76ee\u5e73\u53f0\u65e0\u6570\u636e\uff1a${emptyGroups.join("\u3001")}` : "";
        return `\u76f4\u64ad ${item.complete_groups}/${item.expected_groups}${suffix}`;
      }
      return `${label} ${item.complete_groups}/${item.expected_groups}`;
    })
    .filter(Boolean)
    .join(" \u00b7 ");
}

function summarizeSyncError(error?: string | null): string {
  if (!error) return "";
  if (error.includes("Data too long") && error.includes("column 'cover'")) {
    return "封面链接超长，入库失败";
  }
  if (error.includes("cover field too long")) {
    return "封面链接超长，入库失败";
  }
  const firstLine = error.split("\n")[0] || error;
  return firstLine.length > 140 ? `${firstLine.slice(0, 140)}...` : firstLine;
}

function fmtNumber(n: number | null | undefined): string {
  const value = Number(n || 0);
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`;
  return value.toLocaleString();
}

function fmtMoney(n: number | null | undefined): string {
  if (n === null || n === undefined) return "-";
  return `¥${fmtNumber(Number(n || 0))}`;
}

function fmtOptionalNumber(n: number | null | undefined): string {
  return n === null || n === undefined ? "-" : fmtNumber(n);
}

function fmtOptionalMoney(n: number | null | undefined): string {
  return n === null || n === undefined ? "-" : fmtMoney(n);
}

function fmtPrice(n: number | null | undefined): string {
  if (n === null || n === undefined || Number(n) <= 0) return "-";
  return `¥${Number(n || 0).toLocaleString(undefined, {
    minimumFractionDigits: Number(n || 0) < 1 ? 2 : 0,
    maximumFractionDigits: 2,
  })}`;
}

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "暂无更新";
  return value.replace("T", " ").slice(0, 16);
}

function officialCategoryName(item: Pick<ShopRankItem, "official_category_name" | "official_category_id">): string {
  return item.official_category_name || item.official_category_id || "-";
}

function formatGroups(value: unknown): string {
  if (Array.isArray(value)) return value.filter(Boolean).join("、");
  if (typeof value === "string") return value;
  return "";
}

function sourceLabel(source: string): string {
  if (source === "product_rank") return "热榜商品";
  if (source === "manual_map") return "人工映射";
  return "关键词";
}

function confidenceLabel(value: number): string {
  return `${Math.round(Number(value || 0) * 100)}%`;
}

function defaultSortForTab(tab: ChanmamaTab): string {
  if (tab === "products") return "day30_amount";
  if (tab === "awemes") return "rank";
  if (tab === "darens") return "follower_count";
  if (tab === "shops") return "rank";
  return "rank";
}

function apiHeaders(json = false): HeadersInit {
  const token = getToken();
  return {
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export default function ChanmamaPage() {
  const [dates, setDates] = useState<string[]>([]);
  const [targetDate, setTargetDate] = useState("");
  const [syncStatus, setSyncStatus] = useState<SyncStatusData | null>(null);
  const [selectedDate, setSelectedDate] = useState("");
  const [categories, setCategories] = useState<string[]>([]);
  const [selectedCategory, setSelectedCategory] = useState("");
  const [stats, setStats] = useState<StatsData | null>(null);
  const [awemeStats, setAwemeStats] = useState<AwemeStatsData | null>(null);
  const [darenStats, setDarenStats] = useState<DarenStatsData | null>(null);
  const [shopStats, setShopStats] = useState<ShopStatsData | null>(null);
  const [liveStats, setLiveStats] = useState<LiveStatsData | null>(null);
  const [products, setProducts] = useState<ProductItem[]>([]);
  const [awemes, setAwemes] = useState<AwemeItem[]>([]);
  const [darens, setDarens] = useState<DarenItem[]>([]);
  const [shops, setShops] = useState<ShopRankItem[]>([]);
  const [lives, setLives] = useState<LiveRankItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState("day30_amount");
  const [activeTab, setActiveTab] = useState<ChanmamaTab>("products");
  const [dateScope, setDateScope] = useState<DateScope>("selected");
  const [includeHistory, setIncludeHistory] = useState(false);
  const [activeFilters, setActiveFilters] = useState<FilterKey[]>([]);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [detailProduct, setDetailProduct] = useState<ProductItem | null>(null);
  const [detailAweme, setDetailAweme] = useState<AwemeItem | null>(null);
  const [detailDaren, setDetailDaren] = useState<DarenItem | null>(null);
  const [detailShop, setDetailShop] = useState<ShopRankItem | null>(null);
  const [detailLive, setDetailLive] = useState<LiveRankItem | null>(null);
  const [favoriteMap, setFavoriteMap] = useState<Record<string, number>>({});

  useEffect(() => {
    fetch("/api/chanmama/dates")
      .then((r) => r.json())
      .then((d: DateResponse) => {
        if (d.targetDate) {
          setTargetDate(d.targetDate);
        }
        if (d.dates?.length) {
          setDates(d.dates);
          setSelectedDate(d.targetDate && d.dates.includes(d.targetDate) ? d.targetDate : d.dates[0]);
        }
      })
      .catch(console.error);
  }, []);

  useEffect(() => {
    fetch("/api/favorites/map", { headers: apiHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data?.map) return;
        const map: Record<string, number> = {};
        for (const [key, value] of Object.entries(data.map as Record<string, unknown>)) {
          map[key] = Number(value);
        }
        setFavoriteMap(map);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = () => {
      fetch("/api/chanmama/sync-status")
        .then((r) => r.json())
        .then((d) => {
          if (!cancelled && !d.error) {
            setSyncStatus(d);
            const nextTarget = d?.coverage?.target_date || d?.coverage?.target?.date;
            if (nextTarget) setTargetDate(nextTarget);
          }
        })
        .catch(console.error);
    };
    load();
    const timer = window.setInterval(load, 60000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    setCategories([]);
    if (activeTab === "darens") {
      fetch("/api/chanmama/daren/categories")
        .then((r) => r.json())
        .then((d) => setCategories(d.categories || []))
        .catch(console.error);
      return;
    }
    if (!selectedDate) return;
    const endpoint =
      activeTab === "shops"
        ? `/api/chanmama/shop/categories?date=${selectedDate}`
        : `/api/chanmama/categories?date=${selectedDate}`;
    fetch(endpoint)
      .then((r) => r.json())
      .then((d) => setCategories(d.categories || []))
      .catch(console.error);
  }, [activeTab, selectedDate]);

  useEffect(() => {
    if (!selectedDate) return;
    fetch(`/api/chanmama/stats?date=${selectedDate}`)
      .then((r) => r.json())
      .then((d) => setStats(d))
      .catch(console.error);
  }, [selectedDate]);

  useEffect(() => {
    if (!selectedDate) return;
    fetch(`/api/chanmama/aweme/stats?date=${selectedDate}`)
      .then((r) => r.json())
      .then((d) => setAwemeStats(d))
      .catch(console.error);
    fetch(`/api/chanmama/shop/stats?date=${selectedDate}`)
      .then((r) => r.json())
      .then((d) => setShopStats(d))
      .catch(console.error);
    fetch(`/api/chanmama/live/stats?date=${selectedDate}`)
      .then((r) => r.json())
      .then((d) => setLiveStats(d))
      .catch(console.error);
  }, [selectedDate]);

  useEffect(() => {
    fetch("/api/chanmama/daren/stats")
      .then((r) => r.json())
      .then((d) => setDarenStats(d))
      .catch(console.error);
  }, []);

  const loadItems = useCallback(() => {
    if (activeTab !== "darens" && dateScope === "selected" && !selectedDate) return;
    setLoading(true);

    const params = new URLSearchParams({
      sort,
      page: String(page),
      size: String(PAGE_SIZE),
    });
    if (activeTab !== "darens") {
      params.set("date_scope", dateScope);
      if (dateScope === "selected") params.set("date", selectedDate);
      if (dateScope === "all" && includeHistory) params.set("include_history", "1");
    }
    if (selectedCategory) params.set("category", selectedCategory);
    if (search) params.set("search", search);
    activeFilters.forEach((key) => params.set(key, "1"));

    const endpoint =
      activeTab === "products"
        ? "/api/chanmama/rank"
        : activeTab === "awemes"
          ? "/api/chanmama/aweme"
          : activeTab === "darens"
            ? "/api/chanmama/daren"
            : activeTab === "shops"
              ? "/api/chanmama/shop"
              : "/api/chanmama/live";

    fetch(`${endpoint}?${params}`)
      .then((r) => r.json())
      .then((d) => {
        setProducts([]);
        setAwemes([]);
        setDarens([]);
        setShops([]);
        setLives([]);
        if (activeTab === "products") {
          setProducts(d.items || []);
        } else if (activeTab === "awemes") {
          setAwemes(d.items || []);
        } else if (activeTab === "darens") {
          setDarens(d.items || []);
        } else if (activeTab === "shops") {
          setShops(d.items || []);
        } else {
          setLives(d.items || []);
        }
        setTotal(d.total || 0);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [activeFilters, activeTab, dateScope, includeHistory, page, search, selectedCategory, selectedDate, sort]);

  useEffect(() => {
    loadItems();
  }, [loadItems]);

  const handleTabChange = (tab: ChanmamaTab) => {
    if (tab === activeTab) return;
    setActiveTab(tab);
    setSort(defaultSortForTab(tab));
    setSelectedCategory("");
    setActiveFilters([]);
    setPage(1);
    setDetailProduct(null);
    setDetailAweme(null);
    setDetailDaren(null);
    setDetailShop(null);
    setDetailLive(null);
  };

  const handleDateChange = (value: string) => {
    setSelectedDate(value);
    setPage(1);
  };

  const handleCategoryChange = (value: string) => {
    setSelectedCategory(value);
    setPage(1);
  };

  const handleSortChange = (value: string) => {
    setSort(value);
    setPage(1);
  };

  const handleSearch = () => {
    setSearch(searchInput.trim());
    setPage(1);
  };

  const handleDateScopeChange = (value: DateScope) => {
    setDateScope(value);
    setIncludeHistory(false);
    setPage(1);
  };

  const toggleFilter = (key: FilterKey) => {
    setActiveFilters((prev) => (prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]));
    setPage(1);
  };

  const handleToggleFavorite = async (productId: string, favId: number | null, payload: FavoritePayload) => {
    if (favId) {
      await fetch(`/api/favorites?id=${favId}`, { method: "DELETE", headers: apiHeaders() });
      setFavoriteMap((prev) => {
        const next = { ...prev };
        delete next[productId];
        return next;
      });
      return;
    }
    const resp = await fetch("/api/favorites", {
      method: "POST",
      headers: apiHeaders(true),
      body: JSON.stringify({
        product_id: payload.product_id,
        product_name: payload.product_name,
        category_name: payload.category_name,
        price: payload.price,
        commission: payload.commission,
        sales: payload.sales,
        image_url: payload.image_url,
        source_row_id: payload.source_row_id,
      }),
    });
    const result = await resp.json().catch(() => ({}));
    if (resp.ok && result.id) setFavoriteMap((prev) => ({ ...prev, [productId]: Number(result.id) }));
  };

  const clearSearch = () => {
    setSearchInput("");
    setSearch("");
    setPage(1);
  };

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isEmpty =
    activeTab === "products"
      ? products.length === 0
      : activeTab === "awemes"
        ? awemes.length === 0
        : activeTab === "darens"
          ? darens.length === 0
          : activeTab === "shops"
            ? shops.length === 0
            : lives.length === 0;
  const categoryLabel = activeTab === "darens" || activeTab === "shops" ? "官方类目" : "业务分组";
  const showDateFilter = activeTab !== "darens";
  const showCategoryDistribution = activeTab !== "darens" && categories.length > 0;
  const targetCoverage = syncStatus?.coverage?.target;
  const selectedIsTarget = Boolean(targetDate && selectedDate === targetDate);
  const selectedTargetIncomplete = selectedIsTarget && targetCoverage && !targetCoverage.complete;
  const hasActiveSearchOrFilter =
    Boolean(search.trim()) || Boolean(selectedCategory) || activeFilters.length > 0 || dateScope === "all";
  const targetStatus = targetCoverage?.status || (targetCoverage?.complete ? "complete" : "incomplete");
  const targetComplete = targetStatus === "complete";
  const targetFinishedWithGaps = targetStatus === "finished_with_gaps" || Boolean(targetCoverage?.finished_with_gaps);
  const targetNotCollected = targetStatus === "incomplete" && targetCoverage && !targetCoverage.collection_started && !targetCoverage.has_any_data;
  const targetBlocked = Boolean(syncStatus?.cooldown?.active || targetCoverage?.blocked);
  const latestError = targetComplete || targetNotCollected ? undefined : syncStatus?.active_errors?.[0];
  const anyRunning = !targetComplete && !targetFinishedWithGaps && !targetBlocked && Boolean(syncStatus?.running && Object.values(syncStatus.running).some(Boolean));
  const bannerNeedsAttention = targetBlocked || targetFinishedWithGaps || Boolean(selectedTargetIncomplete);

  return (
    <div className="max-w-7xl mx-auto p-4 sm:p-6 space-y-4">
      <div className="flex items-center gap-3">
        <div className="size-9 rounded-lg bg-gradient-to-br from-orange-400 to-red-500 flex items-center justify-center shrink-0">
          <Flame className="size-5 text-white" />
        </div>
        <div>
          <h1 className="text-lg font-bold text-foreground">蝉妈妈榜单</h1>
          <p className="text-xs text-muted-foreground">每日业务分组 Top100 · 数据来源 蝉妈妈</p>
        </div>
      </div>

      <div className="inline-flex rounded-lg border border-border bg-muted/30 p-1">
        <TabButton active={activeTab === "products"} icon={<Package className="size-4" />} onClick={() => handleTabChange("products")}>
          热销商品
        </TabButton>
        <TabButton active={activeTab === "awemes"} icon={<Video className="size-4" />} onClick={() => handleTabChange("awemes")}>
          爆款视频
        </TabButton>
        <TabButton active={activeTab === "darens"} icon={<UserRound className="size-4" />} onClick={() => handleTabChange("darens")}>
          达人
        </TabButton>
        <TabButton active={activeTab === "shops"} icon={<Store className="size-4" />} onClick={() => handleTabChange("shops")}>
          店铺
        </TabButton>
        <TabButton active={activeTab === "lives"} icon={<Radio className="size-4" />} onClick={() => handleTabChange("lives")}>
          直播
        </TabButton>
      </div>

      {targetDate && selectedIsTarget && (
        <div
          className={cn(
            "rounded-lg border px-4 py-3 text-sm",
            bannerNeedsAttention
              ? "border-amber-500/30 bg-amber-500/10 text-amber-200"
              : "border-emerald-500/25 bg-emerald-500/10 text-emerald-200",
          )}
        >
          <div className="flex flex-wrap items-start gap-3">
            <div className="mt-0.5">
              {bannerNeedsAttention ? (
                <AlertCircle className="size-4" />
              ) : (
                <Clock className="size-4" />
              )}
            </div>
            <div className="min-w-0 flex-1 space-y-1">
              <div className="font-medium">
                {"\u6628\u65e5\u91c7\u96c6\u76ee\u6807\uff1a"}{targetDate}
                {targetBlocked ? " \u00b7 \u9650\u6d41\u51b7\u5374\u4e2d" : anyRunning ? " \u00b7 \u6b63\u5728\u4e32\u884c\u91c7\u96c6" : targetFinishedWithGaps ? " \u00b7 \u5df2\u7ed3\u675f\u6709\u7f3a\u53e3" : targetComplete ? " \u00b7 \u5df2\u5b8c\u6210" : targetNotCollected ? " \u00b7 \u5c1a\u672a\u91c7\u96c6" : " \u00b7 \u5c1a\u672a\u5b8c\u6574"}
              </div>
              {targetCoverage?.modules && (
                <div className="text-xs text-muted-foreground">
                  {moduleCoverageText(targetCoverage.modules)}
                </div>
              )}
              {!targetComplete && syncStatus?.cooldown?.active && (
                <div className="text-xs text-muted-foreground">
                  {"\u51b7\u5374\u539f\u56e0\uff1a"}{syncStatus.cooldown.reason || "\u5e73\u53f0\u9650\u6d41"}{"\uff1b\u4e0b\u6b21\u5141\u8bb8\uff1a"}{syncStatus.cooldown.next_allowed_at || "-"}
                </div>
              )}
              {latestError && (
                <div className="text-xs text-muted-foreground">
                  {"\u6700\u8fd1\u5931\u8d25\uff1a"}{latestError.task}{latestError.category ? ` / ${latestError.category}` : ""}{"\uff0c"}{summarizeSyncError(latestError.error_msg)}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === "products" && stats && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard icon={<Package className="size-4" />} label="热销商品" value={stats.total_products.toLocaleString()} sub="Top100 × 业务分组" />
          <StatCard icon={<DollarSign className="size-4" />} label="昨日销售额" value={fmtMoney(stats.total_day_sales)} sub={`${stats.total_categories} 个业务分组`} />
          <StatCard icon={<TrendingUp className="size-4" />} label="30天销量" value={fmtNumber(stats.total_day30_volume)} sub="近30天总销量" />
          <StatCard icon={<Tag className="size-4" />} label="均价" value={fmtPrice(stats.avg_price)} sub={`Top 分组: ${stats.top_category || "-"}`} />
        </div>
      )}

      {activeTab === "awemes" && awemeStats && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard icon={<Video className="size-4" />} label="爆款视频" value={awemeStats.total_awemes.toLocaleString()} sub={`${awemeStats.total_groups} 个业务分组`} />
          <StatCard icon={<Heart className="size-4" />} label="点赞合计" value={fmtNumber(awemeStats.total_likes)} sub="榜单视频点赞" />
          <StatCard icon={<Eye className="size-4" />} label="播放合计" value={fmtNumber(awemeStats.total_plays)} sub="榜单视频播放" />
          <StatCard icon={<Tag className="size-4" />} label="Top 分组" value={awemeStats.top_group || "-"} sub={`点赞 ${fmtNumber(awemeStats.top_group_likes)}`} />
        </div>
      )}

      {activeTab === "darens" && darenStats && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard icon={<UserRound className="size-4" />} label="达人总数" value={darenStats.total_daren.toLocaleString()} sub={fmtDateTime(darenStats.latest_updated_at)} />
          <StatCard icon={<DollarSign className="size-4" />} label="有效GMV达人" value={darenStats.valid_gmv_daren.toLocaleString()} sub="30天GMV > 0" />
          <StatCard icon={<TrendingUp className="size-4" />} label="GMV中位数" value={fmtMoney(darenStats.median_gmv_30)} sub={`均值 ${fmtMoney(darenStats.avg_gmv_30)}`} />
          <StatCard icon={<Radio className="size-4" />} label="直播活跃达人" value={darenStats.live_active_daren.toLocaleString()} sub="30天直播数 > 0" />
        </div>
      )}

      {activeTab === "shops" && shopStats && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard icon={<Store className="size-4" />} label="店铺" value={shopStats.total_shops.toLocaleString()} sub={`${shopStats.total_groups} 个官方类目`} />
          <StatCard icon={<DollarSign className="size-4" />} label="30天销售额" value={fmtMoney(shopStats.total_amount_30)} sub="去重店铺合计" />
          <StatCard icon={<TrendingUp className="size-4" />} label="30天销量" value={fmtNumber(shopStats.total_volume_30)} sub="去重店铺合计" />
          <StatCard icon={<Tag className="size-4" />} label="Top 官方类目" value={shopStats.top_group || "-"} sub="按销售额" />
        </div>
      )}

      {activeTab === "lives" && liveStats && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatCard icon={<Radio className="size-4" />} label="直播" value={liveStats.total_lives.toLocaleString()} sub={`${liveStats.total_groups} 个业务分组`} />
          <StatCard icon={<DollarSign className="size-4" />} label="销售额" value={fmtMoney(liveStats.total_amount)} sub="直播快照合计" />
          <StatCard icon={<TrendingUp className="size-4" />} label="销量" value={fmtNumber(liveStats.total_volume)} sub="直播快照合计" />
          <StatCard icon={<Tag className="size-4" />} label="Top 分组" value={liveStats.top_group || "-"} sub="按销售额" />
        </div>
      )}

      {showCategoryDistribution && (
        <Card>
          <CardHeader>
            <CardTitle>{categoryLabel}分布</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2">
              {categories.map((category) => (
                <button
                  key={category}
                  onClick={() => handleCategoryChange(selectedCategory === category ? "" : category)}
                  className={cn(
                    "px-3 py-1.5 rounded-lg text-xs font-medium transition-colors border",
                    selectedCategory === category
                      ? "bg-orange-500/15 text-orange-600 border-orange-500/30"
                      : "bg-muted/40 text-muted-foreground hover:bg-muted hover:text-foreground border-transparent",
                  )}
                >
                  {category}
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      <div className="flex flex-wrap items-center gap-3">
        {showDateFilter && (
          <div className="inline-flex rounded-lg border border-border bg-muted/30 p-1">
            <button
              onClick={() => handleDateScopeChange("selected")}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                dateScope === "selected" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
              )}
            >
              当前日期
            </button>
            <button
              onClick={() => handleDateScopeChange("all")}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                dateScope === "all" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
              )}
            >
              全日期
            </button>
          </div>
        )}

        {showDateFilter && (
          <select
            value={selectedDate}
            onChange={(e) => handleDateChange(e.target.value)}
            disabled={dateScope === "all"}
            className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
          >
            {dates.map((date) => (
              <option key={date} value={date}>
                {date}
              </option>
            ))}
          </select>
        )}

        <select
          value={selectedCategory}
          onChange={(e) => handleCategoryChange(e.target.value)}
          className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
        >
          <option value="">全部{categoryLabel}</option>
          {categories.map((category) => (
            <option key={category} value={category}>
              {category}
            </option>
          ))}
        </select>

        <select
          value={sort}
          onChange={(e) => handleSortChange(e.target.value)}
          className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
        >
          {activeTab === "products" ? (
            <>
              <option value="day30_amount">30天销售额</option>
              <option value="day30_volume">30天销量</option>
              <option value="day_amount">昨日销售额</option>
              <option value="rank">排名</option>
              <option value="price">价格</option>
              <option value="total_sales">总销量</option>
              <option value="good_comment_rate">好评率</option>
            </>
          ) : activeTab === "awemes" ? (
            <>
              <option value="rank">排名</option>
              <option value="like_count">点赞数</option>
              <option value="play_count">播放量</option>
              <option value="comment_count">评论数</option>
              <option value="share_count">分享数</option>
              <option value="collect_count">收藏数</option>
              <option value="created_at">入库时间</option>
            </>
          ) : activeTab === "darens" ? (
            <>
              <option value="follower_count">粉丝数</option>
              <option value="gmv_30_num">30天GMV</option>
              <option value="live_count_30">直播数</option>
              <option value="aweme_avg_play">视频播放</option>
              <option value="product_count">商品数</option>
              <option value="shop_count">店铺数</option>
              <option value="updated_at">更新时间</option>
            </>
          ) : activeTab === "shops" ? (
            <>
              <option value="rank">排名</option>
              <option value="amount_30_cmm">30天销售额</option>
              <option value="volume_30_cmm">30天销量</option>
              <option value="product_num">商品数</option>
              <option value="author_count_30">达人数</option>
              <option value="aweme_count_30">视频数</option>
              <option value="live_count_30">直播数</option>
            </>
          ) : (
            <>
              <option value="rank">排名</option>
              <option value="sales_amount">销售额</option>
              <option value="sales_volume">销量</option>
              <option value="online_count">在线人数</option>
              <option value="created_at">入库时间</option>
            </>
          )}
        </select>

        <div className="flex items-center gap-1 rounded-lg border border-border bg-muted/30 px-2 py-1.5">
          <Search className="size-4 text-muted-foreground shrink-0" />
          <input
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            placeholder={
              activeTab === "products"
                ? "搜索商品..."
                : activeTab === "awemes"
                  ? "搜索视频/达人/商品..."
                  : activeTab === "darens"
                    ? "搜索达人..."
                    : activeTab === "shops"
                      ? "搜索店铺..."
                      : "搜索直播/达人/店铺..."
            }
            className="bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none w-36 sm:w-52"
          />
          {searchInput && (
            <button onClick={clearSearch} className="text-muted-foreground hover:text-foreground" aria-label="清空搜索">
              <X className="size-3" />
            </button>
          )}
        </div>

        {selectedCategory && (
          <Badge variant="secondary" className="gap-1">
            {selectedCategory}
            <button onClick={() => handleCategoryChange("")} aria-label={`清除${categoryLabel}`}>
              <X className="size-3" />
            </button>
          </Badge>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {showDateFilter && dateScope === "all" && (
          <label className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-muted/20 px-3 py-1.5 text-xs text-muted-foreground">
            <input
              type="checkbox"
              checked={includeHistory}
              onChange={(e) => {
                setIncludeHistory(e.target.checked);
                setPage(1);
              }}
              className="accent-primary"
            />
            显示历史日期记录
          </label>
        )}
        {activeTab === "darens" && (
          <button
            onClick={() => {
              setActiveFilters([]);
              setPage(1);
            }}
            className={cn(
              "rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors",
              activeFilters.length === 0
                ? "border-primary/40 bg-primary/15 text-primary"
                : "border-border bg-muted/20 text-muted-foreground hover:text-foreground",
            )}
          >
            全部达人
          </button>
        )}
        {FILTER_OPTIONS[activeTab].map((filter) => (
          <button
            key={filter.key}
            onClick={() => toggleFilter(filter.key)}
            className={cn(
              "rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors",
              activeFilters.includes(filter.key)
                ? "border-primary/40 bg-primary/15 text-primary"
                : "border-border bg-muted/20 text-muted-foreground hover:text-foreground",
            )}
          >
            {filter.label}
          </button>
        ))}
        {activeFilters.length > 0 && (
          <button
            onClick={() => {
              setActiveFilters([]);
              setPage(1);
            }}
            className="text-xs text-muted-foreground hover:text-foreground"
          >
            清空筛选
          </button>
        )}
      </div>

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <EmptyState>加载中...</EmptyState>
          ) : isEmpty && selectedIsTarget && !hasActiveSearchOrFilter ? (
            targetNotCollected ? (
              <EmptyState>{"\u8be5\u65e5\u671f\u5c1a\u672a\u91c7\u96c6\uff0c\u53ef\u7b49\u5f85\u5b9a\u65f6\u4efb\u52a1\u6216\u624b\u52a8\u89e6\u53d1\u91c7\u96c6"}</EmptyState>
            ) : (
            <EmptyState>昨日数据尚未完成，查看上方采集状态和日志中心原因</EmptyState>
            )
          ) : isEmpty && hasActiveSearchOrFilter ? (
            <EmptyState>没有找到匹配数据，可以切换全日期或减少筛选条件</EmptyState>
          ) : isEmpty ? (
            <EmptyState>暂无数据</EmptyState>
          ) : activeTab === "products" ? (
            <ProductTable products={products} onSelect={setDetailProduct} />
          ) : activeTab === "awemes" ? (
            <AwemeTable awemes={awemes} onSelect={setDetailAweme} />
          ) : activeTab === "darens" ? (
            <DarenTable darens={darens} onSelect={setDetailDaren} />
          ) : activeTab === "shops" ? (
            <ShopTable shops={shops} onSelect={setDetailShop} />
          ) : (
            <LiveTable lives={lives} onSelect={setDetailLive} />
          )}
        </CardContent>
      </Card>

      {total > 0 && (
        <div className="flex items-center justify-between text-sm text-muted-foreground">
          <span>共 {total.toLocaleString()} 条</span>
          <div className="flex items-center gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
              className="p-1 rounded hover:bg-muted disabled:opacity-30"
              aria-label="上一页"
            >
              <ChevronLeft className="size-4" />
            </button>
            <span className="tabular-nums">
              {page} / {totalPages}
            </span>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage(page + 1)}
              className="p-1 rounded hover:bg-muted disabled:opacity-30"
              aria-label="下一页"
            >
              <ChevronRight className="size-4" />
            </button>
          </div>
        </div>
      )}

      {detailProduct && (
        <ProductSheet
          productId={detailProduct.promotion_id}
          open={!!detailProduct}
          onClose={() => setDetailProduct(null)}
          favoriteId={favoriteMap[detailProduct.promotion_id] ?? null}
          onToggleFavorite={handleToggleFavorite}
          fallback={<ProductDetail product={detailProduct} />}
        />
      )}
      <Sheet open={!!detailAweme} onClose={() => setDetailAweme(null)} className="w-[420px] sm:max-w-[420px]">
        {detailAweme && <AwemeDetail aweme={detailAweme} />}
      </Sheet>
      <Sheet open={!!detailDaren} onClose={() => setDetailDaren(null)} className="w-[420px] sm:max-w-[420px]">
        {detailDaren && <DarenDetail daren={detailDaren} />}
      </Sheet>
      <Sheet open={!!detailShop} onClose={() => setDetailShop(null)} className="w-[420px] sm:max-w-[420px]">
        {detailShop && <ShopDetail shop={detailShop} />}
      </Sheet>
      <Sheet open={!!detailLive} onClose={() => setDetailLive(null)} className="w-[420px] sm:max-w-[420px]">
        {detailLive && <LiveDetail live={detailLive} />}
      </Sheet>
    </div>
  );
}

function TabButton({ active, icon, onClick, children }: { active: boolean; icon: ReactNode; onClick: () => void; children: ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
        active ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {children}
    </button>
  );
}

function DateMeta({ item }: { item: { rank_date?: string; latest_rank_date?: string; date_count?: number } }) {
  if (!item.rank_date && !item.latest_rank_date && !item.date_count) return null;
  return (
    <p className="text-[10px] text-muted-foreground truncate">
      {item.latest_rank_date || item.rank_date || "-"}
      {item.date_count && item.date_count > 1 ? ` · 出现 ${item.date_count} 次` : ""}
    </p>
  );
}

function ProductTable({ products, onSelect }: { products: ProductItem[]; onSelect: (product: ProductItem) => void }) {
  return (
    <>
      <div className="grid grid-cols-12 gap-2 px-4 py-2.5 text-xs font-medium text-muted-foreground border-b border-border/50">
        <span className="col-span-1">#</span>
        <span className="col-span-4">商品</span>
        <span className="col-span-2 text-right">30天销售额</span>
        <span className="col-span-1 text-right">昨日销售额</span>
        <span className="col-span-1 text-right">价格</span>
        <span className="col-span-2">店铺</span>
        <span className="col-span-1 text-right">好评</span>
      </div>
      {products.map((product) => (
        <button
          key={`${product.promotion_id}-${product.rank_date}-${product.rank}`}
          onClick={() => onSelect(product)}
          className="grid grid-cols-12 gap-2 px-4 py-3 w-full text-left hover:bg-muted/30 transition-colors border-b border-border/30 last:border-b-0 items-center"
        >
          <span className={cn("col-span-1 text-sm font-bold", product.rank <= 3 ? "text-orange-500" : "text-muted-foreground")}>
            {product.rank}
          </span>
          <div className="col-span-4 flex items-center gap-2.5 min-w-0">
            {product.image_url && (
              <img
                src={product.image_url}
                alt=""
                className="size-8 rounded-md object-cover shrink-0 bg-muted"
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = "none";
                }}
              />
            )}
            <div className="min-w-0">
              <p className="text-sm truncate">{product.title}</p>
              <DateMeta item={product} />
            </div>
          </div>
          <span className="col-span-2 text-sm text-right font-medium text-orange-600">{fmtMoney(product.day30_amount)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtMoney(product.day_amount)}</span>
          <span className="col-span-1 text-sm text-right">{fmtPrice(product.price)}</span>
          <span className="col-span-2 text-sm text-muted-foreground truncate">{product.shop_name || "-"}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">
            {product.good_comment_rate > 0 ? `${product.good_comment_rate}%` : "-"}
          </span>
        </button>
      ))}
    </>
  );
}

function AwemeTable({ awemes, onSelect }: { awemes: AwemeItem[]; onSelect: (aweme: AwemeItem) => void }) {
  return (
    <>
      <div className="grid grid-cols-12 gap-2 px-4 py-2.5 text-xs font-medium text-muted-foreground border-b border-border/50">
        <span className="col-span-1">#</span>
        <span className="col-span-4">视频</span>
        <span className="col-span-2">业务分组</span>
        <span className="col-span-1 text-right">点赞</span>
        <span className="col-span-1 text-right">评论</span>
        <span className="col-span-1 text-right">分享</span>
        <span className="col-span-2">关联商品</span>
      </div>
      {awemes.map((aweme) => (
        <button
          key={`${aweme.aweme_id}-${aweme.rank_date}-${aweme.rank}-${aweme.category_group}`}
          onClick={() => onSelect(aweme)}
          className="grid grid-cols-12 gap-2 px-4 py-3 w-full text-left hover:bg-muted/30 transition-colors border-b border-border/30 last:border-b-0 items-center"
        >
          <span className={cn("col-span-1 text-sm font-bold", aweme.rank <= 3 ? "text-orange-500" : "text-muted-foreground")}>
            {aweme.rank}
          </span>
          <div className="col-span-4 flex items-center gap-2.5 min-w-0">
            {aweme.cover && (
              <img
                src={aweme.cover}
                alt=""
                className="size-10 rounded-md object-cover shrink-0 bg-muted"
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = "none";
                }}
              />
            )}
            <div className="min-w-0">
              <p className="text-sm truncate">{aweme.title || aweme.aweme_id}</p>
              <p className="text-xs text-muted-foreground truncate">{aweme.author_nickname || aweme.author_id || "-"}</p>
              <DateMeta item={aweme} />
            </div>
          </div>
          <div className="col-span-2 flex flex-wrap gap-1">
            <Badge variant="outline">{aweme.category_group}</Badge>
            <Badge variant="secondary">{sourceLabel(aweme.category_source)} {confidenceLabel(aweme.category_confidence)}</Badge>
          </div>
          <span className="col-span-1 text-sm text-right font-medium text-orange-600">{fmtNumber(aweme.like_count)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(aweme.comment_count)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(aweme.share_count)}</span>
          <span className="col-span-2 text-sm text-muted-foreground truncate">{aweme.product_title || aweme.product_promotion_id || "-"}</span>
        </button>
      ))}
    </>
  );
}

function DarenTable({ darens, onSelect }: { darens: DarenItem[]; onSelect: (daren: DarenItem) => void }) {
  return (
    <>
      <div className="grid grid-cols-12 gap-2 px-4 py-2.5 text-xs font-medium text-muted-foreground border-b border-border/50">
        <span className="col-span-4">达人</span>
        <span className="col-span-2 text-right">粉丝</span>
        <span className="col-span-2 text-right">30天GMV</span>
        <span className="col-span-1 text-right">视频</span>
        <span className="col-span-1 text-right">直播</span>
        <span className="col-span-2">官方类目</span>
      </div>
      {darens.map((daren) => (
        <button
          key={daren.author_id}
          onClick={() => onSelect(daren)}
          className="grid grid-cols-12 gap-2 px-4 py-3 w-full text-left hover:bg-muted/30 transition-colors border-b border-border/30 last:border-b-0 items-center"
        >
          <div className="col-span-4 flex items-center gap-2.5 min-w-0">
            {daren.avatar && (
              <img src={daren.avatar} alt="" className="size-9 rounded-full object-cover shrink-0 bg-muted" loading="lazy" />
            )}
            <div className="min-w-0">
              <p className="text-sm truncate">{daren.nickname || daren.author_id}</p>
              <p className="text-xs text-muted-foreground truncate">{[daren.province, daren.city].filter(Boolean).join(" · ") || "-"}</p>
            </div>
          </div>
          <span className="col-span-2 text-sm text-right font-medium text-orange-600">{fmtNumber(daren.follower_count)}</span>
          <span className="col-span-2 text-sm text-right">{fmtOptionalMoney(daren.gmv_30_num)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(daren.aweme_count_30)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(daren.live_count_30)}</span>
          <span className="col-span-2 text-sm text-muted-foreground truncate">{daren.v11_category || daren.v7_category || daren.v6_category || "-"}</span>
        </button>
      ))}
    </>
  );
}

function ShopTable({ shops, onSelect }: { shops: ShopRankItem[]; onSelect: (shop: ShopRankItem) => void }) {
  return (
    <>
      <div className="grid grid-cols-12 gap-2 px-4 py-2.5 text-xs font-medium text-muted-foreground border-b border-border/50">
        <span className="col-span-1">#</span>
        <span className="col-span-4">店铺</span>
        <span className="col-span-2">官方类目</span>
        <span className="col-span-2 text-right">30天销售额</span>
        <span className="col-span-1 text-right">商品</span>
        <span className="col-span-1 text-right">达人</span>
        <span className="col-span-1 text-right">直播</span>
      </div>
      {shops.map((shop) => (
        <button
          key={`${shop.shop_id}-${shop.rank_date}-${shop.rank}`}
          onClick={() => onSelect(shop)}
          className="grid grid-cols-12 gap-2 px-4 py-3 w-full text-left hover:bg-muted/30 transition-colors border-b border-border/30 last:border-b-0 items-center"
        >
          <span className={cn("col-span-1 text-sm font-bold", shop.rank <= 3 ? "text-orange-500" : "text-muted-foreground")}>{shop.rank}</span>
          <div className="col-span-4 flex items-center gap-2.5 min-w-0">
            {shop.shop_icon && <img src={shop.shop_icon} alt="" className="size-9 rounded-md object-cover shrink-0 bg-muted" loading="lazy" />}
            <div className="min-w-0">
              <p className="text-sm truncate">{shop.shop_name || shop.shop_id}</p>
              <DateMeta item={shop} />
            </div>
          </div>
          <div className="col-span-2 flex flex-wrap gap-1">
            <Badge variant="outline">{officialCategoryName(shop)}</Badge>
          </div>
          <span className="col-span-2 text-sm text-right font-medium text-orange-600">{fmtMoney(shop.amount_30_cmm)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(shop.product_num)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(shop.author_count_30)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(shop.live_count_30)}</span>
        </button>
      ))}
    </>
  );
}

function LiveTable({ lives, onSelect }: { lives: LiveRankItem[]; onSelect: (live: LiveRankItem) => void }) {
  return (
    <>
      <div className="grid grid-cols-12 gap-2 px-4 py-2.5 text-xs font-medium text-muted-foreground border-b border-border/50">
        <span className="col-span-1">#</span>
        <span className="col-span-4">直播</span>
        <span className="col-span-2">业务分组</span>
        <span className="col-span-2 text-right">销售额</span>
        <span className="col-span-1 text-right">销量</span>
        <span className="col-span-2">店铺</span>
      </div>
      {lives.map((live) => (
        <button
          key={`${live.room_id}-${live.rank_date}-${live.rank}-${live.category_group}`}
          onClick={() => onSelect(live)}
          className="grid grid-cols-12 gap-2 px-4 py-3 w-full text-left hover:bg-muted/30 transition-colors border-b border-border/30 last:border-b-0 items-center"
        >
          <span className={cn("col-span-1 text-sm font-bold", live.rank <= 3 ? "text-orange-500" : "text-muted-foreground")}>{live.rank}</span>
          <div className="col-span-4 min-w-0">
            <p className="text-sm truncate">{live.title || live.room_id}</p>
            <p className="text-xs text-muted-foreground truncate">{live.author_nickname || live.author_id || "-"}</p>
            <DateMeta item={live} />
          </div>
          <div className="col-span-2 flex flex-wrap gap-1">
            <Badge variant="outline">{live.category_group}</Badge>
          </div>
          <span className="col-span-2 text-sm text-right font-medium text-orange-600">{fmtMoney(live.sales_amount)}</span>
          <span className="col-span-1 text-sm text-right text-muted-foreground">{fmtNumber(live.sales_volume)}</span>
          <span className="col-span-2 text-sm text-muted-foreground truncate">{live.shop_name || live.shop_id || "-"}</span>
        </button>
      ))}
    </>
  );
}

function ProductDetail({ product }: { product: ProductItem }) {
  return (
    <div className="px-6 py-5 space-y-4">
      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
        仅展示蝉妈妈榜单信息，暂未匹配到云库商品详情。收藏、相似推荐等依赖云库商品 ID 的动作不可用。
      </div>

      {product.image_url && (
        <div className="rounded-xl overflow-hidden border border-border/30">
          <img src={product.image_url} alt="" className="w-full h-48 object-cover" loading="lazy" />
        </div>
      )}

      <div>
        <h3 className="text-base font-semibold text-foreground leading-snug">{product.title}</h3>
        <p className="text-[10px] text-muted-foreground mt-0.5">Promotion ID: {product.promotion_id}</p>
      </div>

      <div className="flex items-center gap-2">
        <Badge variant="default" className="bg-orange-500/10 text-orange-600">
          第 {product.rank} 名
        </Badge>
        <Badge variant="outline">{product.category}</Badge>
        {product.v11_category && <Badge variant="outline">{product.v11_category}</Badge>}
      </div>

      <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
        <InfoRow label="30天销售额" value={fmtMoney(product.day30_amount)} highlight />
        <InfoRow label="30天销量" value={product.day30_volume?.toLocaleString()} />
        <InfoRow label="昨日销售额" value={fmtMoney(product.day_amount)} />
        <InfoRow label="昨日销量" value={product.day_volume?.toLocaleString()} />
        <InfoRow label="售价" value={fmtPrice(product.price)} highlight />
        <InfoRow label="市场价" value={product.market_price ? fmtPrice(product.market_price) : null} />
        <InfoRow label="总销量" value={product.total_sales?.toLocaleString()} />
        <InfoRow label="好评率" value={product.good_comment_rate > 0 ? `${product.good_comment_rate}%` : null} />
        <InfoRow label="店铺" value={product.shop_name || null} />
        <InfoRow label="品牌" value={product.brand_name || null} />
        <InfoRow label="30天关联视频" value={product.aweme_count_30?.toLocaleString()} />
        <InfoRow label="30天关联直播" value={product.live_count_30?.toLocaleString()} />
        <InfoRow label="30天带货达人" value={product.author_count_30?.toLocaleString()} />
      </div>
    </div>
  );
}

function AwemeDetail({ aweme }: { aweme: AwemeItem }) {
  return (
    <div className="px-6 py-5 space-y-4">
      {aweme.cover && (
        <div className="rounded-xl overflow-hidden border border-border/30">
          <img src={aweme.cover} alt="" className="w-full h-52 object-cover" loading="lazy" />
        </div>
      )}

      <div>
        <h3 className="text-base font-semibold text-foreground leading-snug">{aweme.title || aweme.aweme_id}</h3>
        <p className="text-[10px] text-muted-foreground mt-0.5">Aweme ID: {aweme.aweme_id}</p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="default" className="bg-orange-500/10 text-orange-600">第 {aweme.rank} 名</Badge>
        <Badge variant="outline">{aweme.category_group}</Badge>
        <Badge variant="secondary">{sourceLabel(aweme.category_source)} {confidenceLabel(aweme.category_confidence)}</Badge>
      </div>

      <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
        <InfoRow label="达人" value={aweme.author_nickname || aweme.author_id || null} />
        <InfoRow label="关联商品" value={aweme.product_title || aweme.product_promotion_id || null} />
        <InfoRow label="点赞" value={fmtNumber(aweme.like_count)} highlight />
        <InfoRow label="播放" value={fmtNumber(aweme.play_count)} />
        <InfoRow label="评论" value={fmtNumber(aweme.comment_count)} />
        <InfoRow label="分享" value={fmtNumber(aweme.share_count)} />
        <InfoRow label="收藏" value={fmtNumber(aweme.collect_count)} />
        <InfoRow label="时长" value={aweme.duration ? `${aweme.duration}s` : null} />
        <InfoRow label="分类版本" value={aweme.category_version} />
        <InfoRow label="日期" value={aweme.rank_date} />
      </div>
    </div>
  );
}

function DarenDetail({ daren }: { daren: DarenItem }) {
  return (
    <div className="px-6 py-5 space-y-4">
      <div className="flex items-center gap-3">
        {daren.avatar && <img src={daren.avatar} alt="" className="size-14 rounded-full object-cover bg-muted" loading="lazy" />}
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-foreground truncate">{daren.nickname || daren.author_id}</h3>
          <p className="text-[10px] text-muted-foreground mt-0.5">Author ID: {daren.author_id}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {(daren.v11_category || daren.v7_category || daren.v6_category) && (
          <Badge variant="outline">{daren.v11_category || daren.v7_category || daren.v6_category}</Badge>
        )}
        {(daren.province || daren.city) && <Badge variant="secondary">{[daren.province, daren.city].filter(Boolean).join(" · ")}</Badge>}
      </div>

      <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
        <InfoRow label="粉丝" value={fmtNumber(daren.follower_count)} highlight />
        <InfoRow label="粉丝增量" value={fmtNumber(daren.follower_incr)} />
        <InfoRow label="30天GMV" value={fmtOptionalMoney(daren.gmv_30_num)} highlight />
        <InfoRow label="30天销量" value={fmtOptionalNumber(daren.volume_30_num)} />
        <InfoRow label="30天视频数" value={fmtNumber(daren.aweme_count_30)} />
        <InfoRow label="平均播放" value={fmtNumber(daren.aweme_avg_play)} />
        <InfoRow label="平均点赞" value={fmtNumber(daren.aweme_avg_like)} />
        <InfoRow label="30天直播数" value={fmtNumber(daren.live_count_30)} />
        <InfoRow label="直播平均UV" value={fmtNumber(daren.live_avg_uv)} />
        <InfoRow label="商品数" value={fmtNumber(daren.product_count)} />
        <InfoRow label="店铺数" value={fmtNumber(daren.shop_count)} />
        <InfoRow label="带货价格" value={daren.bring_price_max ? `${fmtPrice(daren.bring_price_min)} - ${fmtPrice(daren.bring_price_max)}` : null} />
        <InfoRow label="更新时间" value={fmtDateTime(daren.updated_at)} />
      </div>
    </div>
  );
}

function ShopDetail({ shop }: { shop: ShopRankItem }) {
  return (
    <div className="px-6 py-5 space-y-4">
      <div className="flex items-center gap-3">
        {shop.shop_icon && <img src={shop.shop_icon} alt="" className="size-14 rounded-lg object-cover bg-muted" loading="lazy" />}
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-foreground truncate">{shop.shop_name || shop.shop_id}</h3>
          <p className="text-[10px] text-muted-foreground mt-0.5">Shop ID: {shop.shop_id}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Badge variant="default" className="bg-orange-500/10 text-orange-600">第 {shop.rank} 名</Badge>
        <Badge variant="outline">{officialCategoryName(shop)}</Badge>
      </div>

      <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
        <InfoRow label="30天销售额" value={fmtMoney(shop.amount_30_cmm)} highlight />
        <InfoRow label="30天销量" value={fmtNumber(shop.volume_30_cmm)} />
        <InfoRow label="商品数" value={fmtNumber(shop.product_num)} />
        <InfoRow label="30天达人数" value={fmtNumber(shop.author_count_30)} />
        <InfoRow label="30天视频数" value={fmtNumber(shop.aweme_count_30)} />
        <InfoRow label="30天直播数" value={fmtNumber(shop.live_count_30)} />
        <InfoRow label="采集入口" value={formatGroups(shop.matched_business_groups) || null} />
        <InfoRow label="分类版本" value={shop.category_version} />
        <InfoRow label="日期" value={shop.rank_date} />
      </div>
    </div>
  );
}

function LiveDetail({ live }: { live: LiveRankItem }) {
  return (
    <div className="px-6 py-5 space-y-4">
      <div>
        <h3 className="text-base font-semibold text-foreground leading-snug">{live.title || live.room_id}</h3>
        <p className="text-[10px] text-muted-foreground mt-0.5">Room ID: {live.room_id}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        <Badge variant="default" className="bg-orange-500/10 text-orange-600">第 {live.rank} 名</Badge>
        <Badge variant="outline">{live.category_group}</Badge>
        <Badge variant="secondary">{sourceLabel(live.category_source)} {confidenceLabel(live.category_confidence)}</Badge>
      </div>

      <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
        <InfoRow label="销售额" value={fmtMoney(live.sales_amount)} highlight />
        <InfoRow label="销量" value={fmtNumber(live.sales_volume)} />
        <InfoRow label="在线人数" value={fmtNumber(live.online_count)} />
        <InfoRow label="达人" value={live.author_nickname || live.author_id || null} />
        <InfoRow label="店铺" value={live.shop_name || live.shop_id || null} />
        <InfoRow label="分类版本" value={live.category_version} />
        <InfoRow label="日期" value={live.rank_date} />
      </div>
    </div>
  );
}

function EmptyState({ children }: { children: ReactNode }) {
  return <div className="py-20 text-center text-sm text-muted-foreground">{children}</div>;
}

function StatCard({ icon, label, value, sub }: { icon: ReactNode; label: string; value: string; sub: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center gap-2 text-muted-foreground mb-2">
          {icon}
          <span className="text-xs">{label}</span>
        </div>
        <p className="text-xl font-bold text-foreground">{value}</p>
        <p className="text-xs text-muted-foreground mt-0.5">{sub}</p>
      </CardContent>
    </Card>
  );
}

function InfoRow({ label, value, highlight }: { label: string; value: string | null | undefined; highlight?: boolean }) {
  if (!value) return null;
  return (
    <>
      <span className="text-muted-foreground">{label}</span>
      <span className={highlight ? "font-medium text-foreground" : ""}>{value}</span>
    </>
  );
}
