"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Edit3, Search, SlidersHorizontal, Trash2, TrendingUp, UserPlus, X } from "lucide-react";
import { ProductSearchSelector } from "@/components/daily-report/product-search-selector";
import { Sheet } from "@/components/ui/sheet";
import { getToken } from "@/lib/auth";

type ProductPreview = {
  id: string;
  product_id?: string;
  source_row_id?: number;
  product_name: string;
  category_name: string;
  price: number | null;
  commission: number | null;
  image_url?: string;
};

type Daren = {
  id: number;
  name: string;
  platform: string;
  followerCount: number;
  minCommissionRate: number;
  preferredCategories: { category: string; weight: number }[];
  priceRange: { min?: number; max?: number };
  historicalProductIds: string[];
  notes: string;
  canEdit?: boolean;
  douyinId?: string | null;
  contactPhone?: string | null;
  contactWechat?: string | null;
  contactSource?: string | null;
  contactNote?: string | null;
};

type ProductMatchResult = {
  product_id: string;
  source_row_id?: number;
  product_name: string;
  category: string;
  shop_name?: string;
  price: number | null;
  commission_rate: number | null;
  sales_volume_30d: number;
  positive_rate: number;
  image_url?: string;
  score: number;
  reasons: string[];
  score_breakdown?: Record<string, number>;
  data_quality?: Record<string, unknown>;
};

type DarenMatchResult = {
  daren_id: string;
  source: "manual_profile" | "chanmama_snapshot";
  name: string;
  platform: string;
  follower_count: number;
  min_commission_rate: number;
  categories: string[];
  douyin_id?: string | null;
  contact_wechat?: string | null;
  contact_phone?: string | null;
  score: number;
  reasons: string[];
  score_breakdown?: Record<string, number>;
  data_quality?: Record<string, unknown>;
};

const splitTokens = (text: string) => text.split(/[,，、\s]+/).map((item) => item.trim()).filter(Boolean);
const formatNumber = (value: unknown) => Number(value || 0).toLocaleString();
const formatWan = (value: number) => value >= 10000 ? `${(value / 10000).toFixed(1)}万` : value.toLocaleString();

function apiHeaders(json = false): HeadersInit {
  const token = getToken();
  return {
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

function scoreText(score: number) {
  return Math.round((score || 0) * 100);
}

export default function MatchPage() {
  const [direction, setDirection] = useState<"daren_to_product" | "product_to_daren">("product_to_daren");
  const [darenList, setDarenList] = useState<Daren[]>([]);
  const [selectedDaren, setSelectedDaren] = useState<Daren | null>(null);
  const [selectedProductIds, setSelectedProductIds] = useState<string[]>([]);
  const [selectedProductItems, setSelectedProductItems] = useState<ProductPreview[]>([]);
  const [candidateSource, setCandidateSource] = useState<"all" | "manual" | "chanmama">("all");
  const [followerMax, setFollowerMax] = useState("500");
  const [requireLive, setRequireLive] = useState(false);
  const [requireCommerce, setRequireCommerce] = useState(false);
  const [minCommission, setMinCommission] = useState("5");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [productResults, setProductResults] = useState<ProductMatchResult[]>([]);
  const [darenResults, setDarenResults] = useState<DarenMatchResult[]>([]);
  const [activeProduct, setActiveProduct] = useState<ProductMatchResult | null>(null);
  const [activeDaren, setActiveDaren] = useState<DarenMatchResult | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editDaren, setEditDaren] = useState<Daren | null>(null);
  const [formProductItems, setFormProductItems] = useState<ProductPreview[]>([]);
  const [form, setForm] = useState({
    name: "",
    platform: "抖音",
    followersWan: "",
    minCommissionRate: "5",
    categories: "",
    priceMin: "",
    priceMax: "",
    productIds: "",
    notes: "",
    douyinId: "",
    contactPhone: "",
    contactWechat: "",
    contactSource: "",
    contactNote: "",
  });

  const loadDaren = useCallback(async () => {
    const resp = await fetch("/api/daren", { headers: apiHeaders() });
    if (!resp.ok) return;
    setDarenList(await resp.json());
  }, []);

  useEffect(() => {
    loadDaren();
  }, [loadDaren]);

  const selectedFormIds = useMemo(() => splitTokens(form.productIds), [form.productIds]);
  const selectedDarenCategories = selectedDaren?.preferredCategories?.map((item) => item.category).filter(Boolean) || [];

  const resetForm = () => {
    setShowForm(false);
    setEditDaren(null);
    setFormProductItems([]);
    setForm({
      name: "",
      platform: "抖音",
      followersWan: "",
      minCommissionRate: "5",
      categories: "",
      priceMin: "",
      priceMax: "",
      productIds: "",
      notes: "",
      douyinId: "",
      contactPhone: "",
      contactWechat: "",
      contactSource: "",
      contactNote: "",
    });
  };

  const openEdit = (item: Daren) => {
    setEditDaren(item);
    setShowForm(true);
    setFormProductItems([]);
    setForm({
      name: item.name || "",
      platform: item.platform || "抖音",
      followersWan: item.followerCount ? String(Number(item.followerCount) / 10000) : "",
      minCommissionRate: String(item.minCommissionRate || 5),
      categories: item.preferredCategories?.map((cat) => cat.category).join("，") || "",
      priceMin: item.priceRange?.min != null ? String(item.priceRange.min) : "",
      priceMax: item.priceRange?.max != null ? String(item.priceRange.max) : "",
      productIds: item.historicalProductIds?.join(",") || "",
      notes: item.notes || "",
      douyinId: item.douyinId || "",
      contactPhone: item.contactPhone || "",
      contactWechat: item.contactWechat || "",
      contactSource: item.contactSource || "",
      contactNote: item.contactNote || "",
    });
  };

  const saveDaren = async () => {
    const body: Record<string, unknown> = {
      name: form.name.trim(),
      platform: form.platform,
      followerCount: Math.round((Number(form.followersWan) || 0) * 10000),
      minCommissionRate: Number(form.minCommissionRate) || 5,
      preferredCategories: splitTokens(form.categories).map((category) => ({ category, weight: 1 })),
      priceRange: {
        min: form.priceMin ? Number(form.priceMin) : undefined,
        max: form.priceMax ? Number(form.priceMax) : undefined,
      },
      historicalProductIds: selectedFormIds,
      notes: form.notes,
      douyinId: form.douyinId || null,
      contactPhone: form.contactPhone || null,
      contactWechat: form.contactWechat || null,
      contactSource: form.contactSource || null,
      contactNote: form.contactNote || null,
    };
    if (editDaren) body.id = editDaren.id;
    const resp = await fetch("/api/daren", {
      method: editDaren ? "PUT" : "POST",
      headers: apiHeaders(true),
      body: JSON.stringify(body),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      setError(data.error || "保存达人失败");
      return;
    }
    resetForm();
    loadDaren();
  };

  const deleteDaren = async (item: Daren) => {
    if (!confirm(`确定删除达人「${item.name}」吗？`)) return;
    const resp = await fetch(`/api/daren?id=${item.id}`, { method: "DELETE", headers: apiHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      setError(data.error || "删除达人失败");
      return;
    }
    if (selectedDaren?.id === item.id) setSelectedDaren(null);
    loadDaren();
  };

  const runMatch = async () => {
    setLoading(true);
    setError("");
    setWarnings([]);
    setProductResults([]);
    setDarenResults([]);
    try {
      const body = {
        direction,
        mode: direction === "daren_to_product" ? "daren" : "products",
        daren_id: selectedDaren?.id || 0,
        product_ids: selectedProductIds,
        top_k: 20,
        min_commission: Number(minCommission) || 0,
        follower_max: Math.max(1, Math.round((Number(followerMax) || 500) * 10000)),
        require_live: requireLive,
        require_commerce: requireCommerce,
        candidate_source: candidateSource,
      };
      if (direction === "daren_to_product" && !selectedDaren) {
        setError("请先选择一个达人");
        return;
      }
      if (direction === "product_to_daren" && selectedProductIds.length === 0) {
        setError("请先选择至少一个商品");
        return;
      }
      const resp = await fetch("/api/match", { method: "POST", headers: apiHeaders(true), body: JSON.stringify(body) });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const detail = data.detail;
        setError(typeof detail === "string" ? detail : detail?.message || data.error || "匹配失败");
        return;
      }
      setWarnings(Array.isArray(data.warnings) ? data.warnings.filter(Boolean) : []);
      setProductResults(Array.isArray(data.recommendations) ? data.recommendations : []);
      setDarenResults(Array.isArray(data.daren_recommendations) ? data.daren_recommendations : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "网络异常");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1500px] space-y-5 p-6">
      <header className="flex flex-wrap items-center gap-3">
        <div className="flex size-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-purple-500 text-white">
          <TrendingUp className="size-5" />
        </div>
        <div>
          <h1 className="text-xl font-semibold text-foreground">达人匹配引擎</h1>
          <p className="text-sm text-muted-foreground">用达人画像、商品特征和数据质量解释推荐结果。</p>
        </div>
        <button onClick={() => { resetForm(); setShowForm(true); }} className="ml-auto inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
          <UserPlus className="size-4" /> 新增达人
        </button>
      </header>

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-500">
          <AlertCircle className="size-4" /> {error}
        </div>
      )}

      {showForm && (
        <section className="rounded-xl border border-border bg-card p-4">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-foreground">{editDaren ? "编辑达人" : "新增达人"}</h2>
              <p className="text-xs text-muted-foreground">历史商品会作为达人找商品的主要参考，也会影响商品找达人评分。</p>
            </div>
            <button onClick={resetForm} className="rounded-lg p-1 text-muted-foreground hover:bg-muted hover:text-foreground">
              <X className="size-4" />
            </button>
          </div>
          <div className="grid gap-3 lg:grid-cols-4">
            <input value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} placeholder="达人名称" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <select value={form.platform} onChange={(e) => setForm((p) => ({ ...p, platform: e.target.value }))} className="h-10 rounded-lg border border-border bg-background px-3 text-sm">
              <option>抖音</option>
              <option>快手</option>
              <option>小红书</option>
              <option>视频号</option>
              <option>蝉妈妈</option>
            </select>
            <input value={form.followersWan} onChange={(e) => setForm((p) => ({ ...p, followersWan: e.target.value }))} placeholder="粉丝数，单位万" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <input value={form.minCommissionRate} onChange={(e) => setForm((p) => ({ ...p, minCommissionRate: e.target.value }))} placeholder="最低佣金率 %" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <input value={form.categories} onChange={(e) => setForm((p) => ({ ...p, categories: e.target.value }))} placeholder="偏好类目，用逗号分隔" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary lg:col-span-2" />
            <input value={form.priceMin} onChange={(e) => setForm((p) => ({ ...p, priceMin: e.target.value }))} placeholder="最低客单价" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <input value={form.priceMax} onChange={(e) => setForm((p) => ({ ...p, priceMax: e.target.value }))} placeholder="最高客单价" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <div className="lg:col-span-4">
              <ProductSearchSelector
                selectedIds={selectedFormIds}
                selectedItems={formProductItems}
                onChange={(ids, items) => {
                  setForm((p) => ({ ...p, productIds: ids.join(",") }));
                  setFormProductItems(items);
                }}
                showFavorites
              />
            </div>
            <input value={form.douyinId} onChange={(e) => setForm((p) => ({ ...p, douyinId: e.target.value }))} placeholder="抖音号" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <input value={form.contactPhone} onChange={(e) => setForm((p) => ({ ...p, contactPhone: e.target.value }))} placeholder="联系电话" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <input value={form.contactWechat} onChange={(e) => setForm((p) => ({ ...p, contactWechat: e.target.value }))} placeholder="微信号" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <input value={form.contactSource} onChange={(e) => setForm((p) => ({ ...p, contactSource: e.target.value }))} placeholder="联系方式来源" className="h-10 rounded-lg border border-border bg-background px-3 text-sm outline-none focus:ring-1 focus:ring-primary" />
            <textarea value={form.notes} onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))} placeholder="备注：达人风格、合作注意事项、历史反馈等" rows={3} className="resize-none rounded-lg border border-border bg-background px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-primary lg:col-span-4" />
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <button onClick={resetForm} className="rounded-lg border border-border px-4 py-2 text-sm text-muted-foreground hover:text-foreground">取消</button>
            <button onClick={saveDaren} disabled={!form.name.trim()} className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-40">
              {editDaren ? "保存修改" : "创建达人"}
            </button>
          </div>
        </section>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[340px_minmax(0,430px)_minmax(0,1fr)]">
        <aside className="rounded-xl border border-border bg-card">
          <div className="border-b border-border px-4 py-3">
            <h2 className="text-sm font-semibold text-foreground">达人档案</h2>
            <p className="text-xs text-muted-foreground">人工维护的达人可编辑，也可用于达人找商品。</p>
          </div>
          <div className="max-h-[calc(100vh-230px)] overflow-y-auto p-3">
            {darenList.length === 0 && <p className="py-8 text-center text-sm text-muted-foreground">暂无达人档案</p>}
            {darenList.map((item) => (
              <button
                key={item.id}
                onClick={() => {
                  setSelectedDaren(item);
                  setDirection("daren_to_product");
                }}
                className={`mb-2 w-full rounded-lg border p-3 text-left transition-colors ${selectedDaren?.id === item.id ? "border-primary/60 bg-primary/10" : "border-border bg-background hover:bg-muted/40"}`}
              >
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-foreground">{item.name}</p>
                    <p className="mt-1 text-xs text-muted-foreground">{item.platform} · 粉丝 {formatWan(item.followerCount)} · 佣金 {item.minCommissionRate}%+</p>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {(item.preferredCategories || []).slice(0, 3).map((cat) => (
                        <span key={cat.category} className="rounded-full bg-muted px-2 py-0.5 text-[10px] text-muted-foreground">{cat.category}</span>
                      ))}
                    </div>
                  </div>
                  {item.canEdit && (
                    <div className="flex shrink-0 gap-1">
                      <span onClick={(e) => { e.stopPropagation(); openEdit(item); }} className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-primary">
                        <Edit3 className="size-3.5" />
                      </span>
                      <span onClick={(e) => { e.stopPropagation(); deleteDaren(item); }} className="rounded-md p-1 text-muted-foreground hover:bg-red-500/10 hover:text-red-500">
                        <Trash2 className="size-3.5" />
                      </span>
                    </div>
                  )}
                </div>
              </button>
            ))}
          </div>
        </aside>

        <section className="space-y-4 rounded-xl border border-border bg-card p-4">
          <div>
            <h2 className="text-sm font-semibold text-foreground">匹配条件</h2>
            <p className="text-xs text-muted-foreground">先选方向，再输入达人或商品。筛选会影响候选和评分。</p>
          </div>
          <div className="grid grid-cols-2 gap-2 rounded-lg bg-muted/30 p-1">
            <button onClick={() => setDirection("product_to_daren")} className={`rounded-md px-3 py-2 text-sm font-medium ${direction === "product_to_daren" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}>商品找达人</button>
            <button onClick={() => setDirection("daren_to_product")} className={`rounded-md px-3 py-2 text-sm font-medium ${direction === "daren_to_product" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}>达人找商品</button>
          </div>

          {direction === "product_to_daren" ? (
            <ProductSearchSelector
              selectedIds={selectedProductIds}
              selectedItems={selectedProductItems}
              onChange={(ids, items) => {
                setSelectedProductIds(ids);
                setSelectedProductItems(items);
              }}
              showFavorites
              maxSelect={5}
            />
          ) : (
            <div className="rounded-lg border border-border bg-background p-3">
              {selectedDaren ? (
                <>
                  <p className="text-sm font-medium text-foreground">{selectedDaren.name}</p>
                  <p className="mt-1 text-xs text-muted-foreground">历史商品 {selectedDaren.historicalProductIds?.length || 0} 个 · 偏好 {selectedDarenCategories.join("、") || "未填写"}</p>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">请从左侧选择一个达人</p>
              )}
            </div>
          )}

          <div className="space-y-3 border-t border-border pt-4">
            <div className="flex items-center gap-2 text-sm font-medium text-foreground">
              <SlidersHorizontal className="size-4" /> 基础筛选
            </div>
            <label className="block text-xs text-muted-foreground">
              候选来源
              <select value={candidateSource} onChange={(e) => setCandidateSource(e.target.value as typeof candidateSource)} className="mt-1 h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground">
                <option value="all">人工档案 + 蝉妈妈快照</option>
                <option value="manual">仅人工档案</option>
                <option value="chanmama">仅蝉妈妈快照</option>
              </select>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs text-muted-foreground">
                粉丝上限（万）
                <input value={followerMax} onChange={(e) => setFollowerMax(e.target.value)} className="mt-1 h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground" />
              </label>
              <label className="text-xs text-muted-foreground">
                最低佣金 %
                <input value={minCommission} onChange={(e) => setMinCommission(e.target.value)} className="mt-1 h-9 w-full rounded-lg border border-border bg-background px-2 text-sm text-foreground" />
              </label>
            </div>
            <label className="flex items-center gap-2 text-sm text-foreground">
              <input type="checkbox" checked={requireLive} onChange={(e) => setRequireLive(e.target.checked)} />
              必须有直播记录
            </label>
            <label className="flex items-center gap-2 text-sm text-foreground">
              <input type="checkbox" checked={requireCommerce} onChange={(e) => setRequireCommerce(e.target.checked)} />
              必须有带货记录
            </label>
          </div>

          <button onClick={runMatch} disabled={loading} className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground disabled:opacity-50">
            <Search className="size-4" /> {loading ? "匹配中..." : "开始匹配"}
          </button>
        </section>

        <section className="rounded-xl border border-border bg-card">
          <div className="border-b border-border px-4 py-3">
            <h2 className="text-sm font-semibold text-foreground">推荐结果</h2>
            <p className="text-xs text-muted-foreground">点开结果可以看基础信息、评分拆解和风险提示。</p>
          </div>
          <div className="max-h-[calc(100vh-230px)] overflow-y-auto p-4">
            {warnings.map((warning) => (
              <div key={warning} className="mb-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-500">{warning}</div>
            ))}
            {!loading && productResults.length === 0 && darenResults.length === 0 && <p className="py-16 text-center text-sm text-muted-foreground">暂无结果，设置条件后开始匹配。</p>}
            <div className="space-y-3">
              {darenResults.map((item, index) => (
                <button key={`${item.source}-${item.daren_id}`} onClick={() => setActiveDaren(item)} className="w-full rounded-lg border border-border bg-background p-3 text-left hover:bg-muted/30">
                  <div className="flex items-start gap-3">
                    <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">{index + 1}</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="truncate text-sm font-medium text-foreground">{item.name}</p>
                        <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] text-muted-foreground">{item.source === "manual_profile" ? "人工档案" : "蝉妈妈快照"}</span>
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">粉丝 {formatNumber(item.follower_count)} · {item.categories?.slice(0, 3).join("、") || "未标注类目"}</p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {item.reasons.slice(0, 3).map((reason) => <span key={reason} className="rounded-full bg-green-500/10 px-2 py-0.5 text-[10px] text-green-500">{reason}</span>)}
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-lg font-semibold text-foreground">{scoreText(item.score)}</p>
                      <p className="text-[10px] text-muted-foreground">匹配分</p>
                    </div>
                  </div>
                </button>
              ))}
              {productResults.map((item, index) => (
                <button key={item.product_id} onClick={() => setActiveProduct(item)} className="w-full rounded-lg border border-border bg-background p-3 text-left hover:bg-muted/30">
                  <div className="flex items-start gap-3">
                    {item.image_url ? <img src={item.image_url} alt="" className="size-12 rounded-lg object-cover" /> : <span className="flex size-12 items-center justify-center rounded-lg bg-muted text-xs text-muted-foreground">{index + 1}</span>}
                    <div className="min-w-0 flex-1">
                      <p className="line-clamp-2 text-sm font-medium text-foreground">{item.product_name}</p>
                      <p className="mt-1 text-xs text-muted-foreground">{item.category || "未标注类目"} · 佣金 {item.commission_rate ?? "-"}% · 销量 {formatNumber(item.sales_volume_30d)}</p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {item.reasons.slice(0, 3).map((reason) => <span key={reason} className="rounded-full bg-green-500/10 px-2 py-0.5 text-[10px] text-green-500">{reason}</span>)}
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-lg font-semibold text-foreground">{scoreText(item.score)}</p>
                      <p className="text-[10px] text-muted-foreground">匹配分</p>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </section>
      </div>

      <Sheet open={Boolean(activeDaren || activeProduct)} onClose={() => { setActiveDaren(null); setActiveProduct(null); }} className="w-[420px] sm:max-w-[420px]">
        <div className="space-y-4 px-6 py-5">
          {activeDaren && (
            <>
              <div>
                <p className="text-xs text-muted-foreground">{activeDaren.source === "manual_profile" ? "人工达人档案" : "蝉妈妈达人快照"}</p>
                <h3 className="mt-1 text-lg font-semibold text-foreground">{activeDaren.name}</h3>
                <p className="text-xs text-muted-foreground">ID: {activeDaren.daren_id}</p>
              </div>
              <InfoGrid rows={[
                ["平台", activeDaren.platform],
                ["粉丝数", formatNumber(activeDaren.follower_count)],
                ["最低佣金", `${activeDaren.min_commission_rate || 0}%`],
                ["直播次数", String(activeDaren.data_quality?.live_count_30 ?? "-")],
                ["带货商品", String(activeDaren.data_quality?.product_count ?? "-")],
                ["联系方式", activeDaren.contact_wechat || activeDaren.contact_phone || activeDaren.douyin_id || "未维护"],
              ]} />
              <ScoreBreakdown data={activeDaren.score_breakdown} />
              <ReasonList reasons={activeDaren.reasons} />
            </>
          )}
          {activeProduct && (
            <>
              {activeProduct.image_url && <img src={activeProduct.image_url} alt="" className="h-48 w-full rounded-xl object-cover" />}
              <div>
                <p className="text-xs text-muted-foreground">推荐商品</p>
                <h3 className="mt-1 text-base font-semibold leading-snug text-foreground">{activeProduct.product_name}</h3>
                <p className="text-xs text-muted-foreground">平台 ID: {activeProduct.product_id}</p>
              </div>
              <InfoGrid rows={[
                ["价格", activeProduct.price == null || activeProduct.price <= 0 ? "-" : `¥${activeProduct.price}`],
                ["佣金", activeProduct.commission_rate == null ? "-" : `${activeProduct.commission_rate}%`],
                ["近30天销量", formatNumber(activeProduct.sales_volume_30d)],
                ["店铺", activeProduct.shop_name || "-"],
                ["类目", activeProduct.category || "-"],
                ["店铺分", String(activeProduct.positive_rate || "-")],
              ]} />
              <ScoreBreakdown data={activeProduct.score_breakdown} />
              <ReasonList reasons={activeProduct.reasons} />
            </>
          )}
        </div>
      </Sheet>
    </div>
  );
}

function InfoGrid({ rows }: { rows: [string, string][] }) {
  return (
    <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="rounded-lg bg-muted/30 px-3 py-2">
          <p className="text-[10px] text-muted-foreground">{label}</p>
          <p className="mt-1 truncate font-medium text-foreground">{value}</p>
        </div>
      ))}
    </div>
  );
}

function ScoreBreakdown({ data }: { data?: Record<string, number> }) {
  if (!data) return null;
  const labels: Record<string, string> = {
    category: "类目",
    commission: "佣金",
    price: "价格",
    commerce: "带货",
    follower: "粉丝",
    contact: "联系",
    semantic: "相似",
    sales: "销量",
    shop_score: "店铺",
  };
  return (
    <div>
      <h4 className="mb-2 text-sm font-medium text-foreground">评分拆解</h4>
      <div className="space-y-2">
        {Object.entries(data).map(([key, value]) => (
          <div key={key}>
            <div className="mb-1 flex justify-between text-xs">
              <span className="text-muted-foreground">{labels[key] || key}</span>
              <span className="text-foreground">{Math.round(Number(value || 0) * 100)}</span>
            </div>
            <div className="h-1.5 rounded-full bg-muted">
              <div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(0, Math.min(100, Number(value || 0) * 100))}%` }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function ReasonList({ reasons }: { reasons: string[] }) {
  return (
    <div>
      <h4 className="mb-2 text-sm font-medium text-foreground">推荐理由</h4>
      <div className="space-y-2">
        {reasons.map((reason) => (
          <div key={reason} className="flex items-start gap-2 rounded-lg bg-green-500/10 px-3 py-2 text-sm text-green-600">
            <CheckCircle2 className="mt-0.5 size-4 shrink-0" />
            <span>{reason}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
