"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { Sparkles, Copy, Check, Loader2, RefreshCw, X, Star, List } from "lucide-react";
import { ProductSheet, FavoritePayload } from "@/components/daily-report/product-sheet";
import { FavoritePicker } from "@/components/daily-report/favorite-picker";

// ---- Types ----
type Scene = "商品卡片文案" | "直播话术" | "短视频脚本" | "评论区互动";
type Platform = "抖音" | "快手" | "小红书" | "淘宝详情";

interface Params {
  scene: Scene;
  platform: Platform;
  // 商品卡片
  wordCount: "短" | "中" | "长";
  focus: "性价比" | "品质" | "颜值" | "功能";
  // 直播/视频
  style: string;
  duration: string;
  emoji: boolean;
  hashtag: string;
  // 评论区
  tone: string;
}

const DEFAULT_PARAMS: Params = {
  scene: "直播话术",
  platform: "抖音",
  wordCount: "中",
  focus: "性价比",
  style: "激情叫卖",
  duration: "60s",
  emoji: true,
  hashtag: "auto",
  tone: "活泼",
};

const SCENES: Scene[] = ["商品卡片文案", "直播话术", "短视频脚本", "评论区互动"];
const PLATFORMS: Platform[] = ["抖音", "快手", "小红书", "淘宝详情"];

const LIVE_STYLES = ["激情叫卖", "专业测评", "性价比种草", "故事型", "幽默搞笑", "权威背书"];
const VIDEO_STYLES = ["搞笑剧情", "干货测评", "情感共鸣", "颜值展示", "对比挑战"];
const DURATIONS = [
  { value: "30s", label: "30 秒" },
  { value: "60s", label: "1 分钟" },
  { value: "3min", label: "3 分钟" },
];
const WORD_COUNTS = [
  { value: "短", label: "短 (80~150字)" },
  { value: "中", label: "中 (200~350字)" },
  { value: "长", label: "长 (400~600字)" },
];
const FOCUS_OPTIONS = ["性价比", "品质", "颜值", "功能"];
const TONES = ["活泼", "专业", "亲切"];
const HASHTAG_MODES = [
  { value: "auto", label: "自动生成" },
  { value: "none", label: "不生成" },
];

// ---- Select Component ----
function SelectGroup({ label, value, options, onChange }: {
  label: string; value: string; options: { value: string; label: string }[]; onChange: (v: string) => void;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-muted-foreground shrink-0 w-12">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}
        className="h-8 flex-1 rounded-lg border border-border/50 bg-muted/30 px-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary/50">
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </div>
  );
}

function ChipGroup({ label, options, value, onChange }: {
  label: string; options: string[]; value: string; onChange: (v: string) => void;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-muted-foreground shrink-0 w-12">{label}</span>
      <div className="flex flex-wrap gap-1">
        {options.map((o) => (
          <button key={o} onClick={() => onChange(o)}
            className={`h-7 px-2.5 rounded-md text-xs transition-colors ${
              value === o ? "bg-primary/10 text-primary font-medium" : "bg-muted/30 text-muted-foreground hover:bg-muted"
            }`}>
            {o}
          </button>
        ))}
      </div>
    </div>
  );
}

function Toggle({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <button onClick={() => onChange(!value)}
      className={`h-8 px-3 rounded-lg text-xs font-medium transition-colors ${
        value ? "bg-primary/10 text-primary" : "bg-muted/30 text-muted-foreground"
      }`}>
      {label}
    </button>
  );
}

// ---- Save/Load state ----
const STORAGE_KEY = "script_form_v2";

function saveState(state: Record<string, unknown>) {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch { /* ignore */ }
}

// ---- Main Component ----
export function ScriptForm() {

  const [tab, setTab] = useState<"id" | "text">("id");
  const [productId, setProductId] = useState("");
  const [freeText, setFreeText] = useState("");
  const [loadingProduct, setLoadingProduct] = useState(false);
  const [productError, setProductError] = useState("");
  const [productPreview, setProductPreview] = useState("");

  const [params, setParams] = useState<Params>(DEFAULT_PARAMS);
  const [manualTags] = useState("");

  const [generated, setGenerated] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const [productCached, setProductCached] = useState<{ productId: string; sourceRowId?: number; name: string; category: string; price: number | null; commission: number | null; sales: number | null; imageUrl: string | null } | null>(null);
  const [favorited, setFavorited] = useState(false);
  const [favoriteId, setFavoriteId] = useState<number | null>(null);
  const [favoriting, setFavoriting] = useState(false);
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [favoriteMap, setFavoriteMap] = useState<Record<string, number>>({});
  const [showPicker, setShowPicker] = useState(false);

  // Persist state
  useEffect(() => {
    saveState({ tab, productId, freeText, productPreview, params, manualTags, generated });
  }, [tab, productId, freeText, productPreview, params, manualTags, generated]);

  // Reset style/duration when scene changes
  const updateScene = useCallback((s: Scene) => {
    setParams((p) => {
      const base = { ...p, scene: s };
      if (s === "直播话术") return { ...base, style: "激情叫卖", duration: "60s", emoji: true, hashtag: "auto" };
      if (s === "短视频脚本") return { ...base, style: "搞笑剧情", duration: "60s", emoji: true, hashtag: "auto" };
      if (s === "商品卡片文案") return { ...base, wordCount: "中", focus: "性价比", emoji: true };
      if (s === "评论区互动") return { ...base, tone: "活泼" };
      return base;
    });
  }, []);

  // Query product
  const handleQueryProduct = useCallback(async (idOverride?: string) => {
    const targetProductId = (idOverride ?? productId).trim();
    if (!targetProductId) return;
    setLoadingProduct(true); setProductError(""); setProductPreview(""); setProductCached(null); setFavorited(false); setFavoriteId(null);
    try {
      const r = await fetch(`/api/products/${encodeURIComponent(targetProductId)}`);
      if (!r.ok) {
        const err = await r.json().catch(() => null);
        const detail = err?.detail;
        setProductError(typeof detail === "string" ? detail : detail?.message || err?.error || "商品查询失败");
        return;
      }
      const data = await r.json();
      const canonicalProductId = String(data.product_id || targetProductId);
      setProductId(canonicalProductId);
      const lines: string[] = [];
      // Basic
      if (data.basic?.product_name) lines.push("商品名称：" + data.basic.product_name);
      if (data.basic?.sub_product_name) lines.push("副标题：" + data.basic.sub_product_name);
      if (data.basic?.category_name) lines.push("类目：" + data.basic.category_name);
      if (data.basic?.shop_name) lines.push("店铺：" + data.basic.shop_name);
      // Price
      if (data.price?.price != null) lines.push("售价：" + data.price.price + "元");
      if (data.price?.highest_price != null) lines.push("最高价：" + data.price.highest_price + "元");
      if (data.price?.lowest_price != null) lines.push("最低价：" + data.price.lowest_price + "元");
      if (data.price?.stock_text) lines.push("库存：" + data.price.stock_text);
      // Commission
      if (data.commission?.captain_rate != null) lines.push("团长佣金率：" + data.commission.captain_rate + "%");
      if (data.commission?.common_rate != null) lines.push("普通佣金率：" + data.commission.common_rate + "%");
      if (data.commission?.service_rate != null) lines.push("服务费率：" + data.commission.service_rate + "%");
      // Sales
      if (data.sales?.sales_30d != null) lines.push("近30天销量：" + data.sales.sales_30d + "件");
      if (data.sales?.payment_num != null) lines.push("支付订单：" + data.sales.payment_num + "单");
      if (data.sales?.comment_score) lines.push("好评率：" + data.sales.comment_score + "%");
      if (data.sales?.comment_num) lines.push("评价数：" + data.sales.comment_num + "条");
      if (data.sales?.month_orders) lines.push("月销量：" + data.sales.month_orders + "件");
      // Supplier
      if (data.supplier?.dsr) lines.push("商家DSR：" + data.supplier.dsr + "分");
      if (data.supplier?.brand_name) lines.push("品牌：" + data.supplier.brand_name);
      if (data.supplier?.score_shopScore_text) lines.push(data.supplier.score_shopScore_text + "：" + data.supplier.score_shopScore + "分");
      if (data.supplier?.score_productScore_text) lines.push(data.supplier.score_productScore_text + "：" + data.supplier.score_productScore + "分");
      // Logistics
      if (data.logistics?.text) lines.push("物流：" + data.logistics.text);
      // Promotion
      if (data.promotion?.activity_name) lines.push("活动：" + data.promotion.activity_name);
      setProductPreview(lines.join("\n"));
      setProductCached({
        productId: canonicalProductId,
        sourceRowId: data.source_row_id,
        name: data.basic?.product_name || "",
        category: data.basic?.category_name || "",
        price: data.price?.price ?? null,
        commission: data.commission?.captain_rate ?? null,
        sales: data.sales?.sales_30d ?? null,
        imageUrl: data.images?.[0] || null,
      });
    } catch { setProductError("网络异常"); }
    finally { setLoadingProduct(false); }
  }, [productId]);

  // Generate
  const handleGenerate = useCallback(async () => {
    const productData = tab === "id" ? productPreview : freeText;
    if (!productData.trim()) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setGenerated(""); setError(""); setStreaming(true);

    try {
      const body: Record<string, unknown> = {
        scene: params.scene,
        platform: params.platform,
        word_count: params.wordCount,
        focus: params.focus,
        style: params.style,
        duration: params.duration,
        emoji: params.emoji,
        hashtag: params.hashtag === "manual" ? "manual:" + manualTags : params.hashtag,
        tone: params.tone,
      };
      if (tab === "id" && productId.trim()) {
        body.product_id = productId.trim();
      } else {
        body.product_data = productData;
      }

      const r = await fetch("/api/script", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });

      if (!r.ok) {
        const err = await r.json().catch(() => ({ detail: "生成失败" }));
        setError(err.detail || "生成失败");
        setStreaming(false);
        return;
      }

      const reader = r.body?.getReader();
      if (!reader) { setError("无法读取响应流"); setStreaming(false); return; }

      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("event: ")) {
            currentEvent = line.slice(7).trim();
          } else if (line.startsWith("data: ") && currentEvent) {
            try {
              const data = JSON.parse(line.slice(6));
              if (currentEvent === "token" && data.content) {
                // For card scene, strip structured markers in real-time
                let content = data.content;
                if (params.scene === "商品卡片文案") {
                  content = content.replace(/【[^】]*】/g, '').replace(/\[快\]|\[慢\]|\[强调\]|\[停顿\]|\[互动\]/g, '');
                }
                setGenerated((p) => p + content);
              } else if (currentEvent === "error") {
                setError(data.message || "生成出错");
                setStreaming(false);
                return;
              } else if (currentEvent === "done") {
                setStreaming(false);
                return;
              }
              currentEvent = "";
            } catch (e) { console.error("SSE parse:", e); }
          }
        }
      }
      setStreaming(false);
    } catch (err: unknown) {
      if (err instanceof Error && err.name === "AbortError") return;
      setError("网络异常，请重试");
      setStreaming(false);
    }
  }, [tab, productId, productPreview, freeText, params, manualTags]);

  const handleStop = () => { abortRef.current?.abort(); setStreaming(false); };
  const handleCopy = async () => {
    let text = generated;
    if (params.scene === '商品卡片文案') {
      text = text.replace(/【[^】]*】/g, '').replace(/\[快\]|\[慢\]|\[强调\]|\[停顿\]|\[互动\]/g, '').trim();
    }
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleFavorite = async () => {
    if (!productCached || !productId) return;
    setFavoriting(true);
    try {
      if (favorited && favoriteId) {
        await fetch(`/api/favorites?id=${favoriteId}`, { method: "DELETE" });
        setFavorited(false);
        setFavoriteId(null);
      } else {
        const resp = await fetch("/api/favorites", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            product_id: productCached.productId,
            source_row_id: productCached.sourceRowId,
            product_name: productCached.name,
            category_name: productCached.category,
            price: productCached.price,
            commission: productCached.commission,
            sales: productCached.sales,
            image_url: productCached.imageUrl,
          }),
        });
        const result = await resp.json();
        setFavorited(true);
        setFavoriteId(result.id);
      }
    } catch { /* ignore */ }
    finally { setFavoriting(false); }
  };

  useEffect(() => {
    fetch("/api/favorites/map")
      .then((r) => r.ok ? r.json() : null)
      .then((data) => {
        if (data?.map) {
          const m: Record<string, number> = {};
          for (const [k, v] of Object.entries(data.map as Record<string, unknown>)) m[k] = Number(v);
          setFavoriteMap(m);
        }
      })
      .catch(() => {});
  }, []);

  const handleToggleFavorite = (productId: string, favId: number | null, payload: FavoritePayload) => {
    if (favId) {
      fetch(`/api/favorites?id=${favId}`, { method: "DELETE" });
      setFavoriteMap((prev) => { const n = { ...prev }; delete n[productId]; return n; });
    } else {
      fetch("/api/favorites", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: payload.product_id, product_name: payload.product_name, category_name: payload.category_name, price: payload.price, commission: payload.commission, sales: payload.sales, image_url: payload.image_url, source_row_id: payload.source_row_id }),
      }).then((r) => r.json()).then((result) => setFavoriteMap((prev) => ({ ...prev, [productId]: result.id })));
    }
  };

  const canGenerate = tab === "id" ? !!productPreview : !!freeText.trim();

  return (
    <div className="max-w-3xl mx-auto p-6 space-y-5">
      <div className="flex items-center gap-2">
        <Sparkles className="size-5 text-primary" />
        <h2 className="text-lg font-bold text-foreground">带货话术生成</h2>
      </div>

      {/* Scene Selector */}
      <div className="glass-card rounded-xl p-4 space-y-3">
        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">选择场景</span>
        <div className="flex flex-wrap gap-2">
          {SCENES.map((s) => (
            <button key={s} onClick={() => updateScene(s)}
              className={`h-9 px-4 rounded-lg text-sm font-medium transition-colors ${
                params.scene === s ? "bg-primary text-primary-foreground" : "bg-muted/30 text-muted-foreground hover:bg-muted"
              }`}>
              {s}
            </button>
          ))}
        </div>
      </div>

      {/* Input Area */}
      <div className="glass-card rounded-xl p-4 space-y-3">
        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">商品信息</span>
        <div className="flex gap-2 mb-3">
          {(["id", "text"] as const).map((t) => (
            <button key={t} onClick={() => setTab(t)}
              className={`h-8 px-3 rounded-lg text-xs font-medium transition-colors ${
                tab === t ? "bg-primary/10 text-primary" : "bg-muted/30 text-muted-foreground"
              }`}>
              {t === "id" ? "商品 ID 查询" : "自由文本"}
            </button>
          ))}
        </div>
        {tab === "id" ? (
          <div className="flex gap-2">
            <input placeholder="输入商品 ID..." value={productId} onChange={(e) => setProductId(e.target.value)}
              className="flex-1 h-9 rounded-lg border border-border/50 bg-muted/30 px-3 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50" />
            <button onClick={() => setShowPicker(true)}
              className="h-9 px-3 rounded-lg bg-muted/50 hover:bg-muted text-xs text-muted-foreground transition-colors">
              <List className="size-4" />
            </button>
            <button onClick={() => handleQueryProduct()} disabled={loadingProduct || !productId.trim()}
              className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium disabled:opacity-40 transition-opacity">
              {loadingProduct ? <Loader2 className="size-4 animate-spin" /> : "查询"}
            </button>
          </div>
        ) : (
          <textarea placeholder="输入商品信息（名称、价格、卖点、佣金等）..." value={freeText} onChange={(e) => setFreeText(e.target.value)}
            rows={4}
            className="w-full rounded-lg border border-border/50 bg-muted/30 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50 resize-none" />
        )}
        {productError && <p className="text-xs text-red-500">{productError}</p>}
        {productPreview && (
          <div onClick={() => setSelectedProductId(productCached?.productId || productId.trim())} className="rounded-lg bg-muted/20 border border-border/30 px-3 py-2 text-xs text-muted-foreground whitespace-pre-wrap cursor-pointer hover:bg-muted/30 transition-colors">{productPreview}</div>
        )}
      </div>

      {/* Params — varies by scene */}
      <div className="glass-card rounded-xl p-4 space-y-3">
        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">参数配置</span>

        {/* Always show platform */}
        <SelectGroup label="平台" value={params.platform}
          options={PLATFORMS.map((p) => ({ value: p, label: p }))}
          onChange={(v) => setParams((p) => ({ ...p, platform: v as Platform }))} />

        {/* 商品卡片文案 */}
        {params.scene === "商品卡片文案" && (
          <>
            <SelectGroup label="字数" value={params.wordCount}
              options={WORD_COUNTS}
              onChange={(v) => setParams((p) => ({ ...p, wordCount: v as "短"|"中"|"长" }))} />
            <ChipGroup label="侧重" options={FOCUS_OPTIONS} value={params.focus}
              onChange={(v) => setParams((p) => ({ ...p, focus: v as typeof params.focus }))} />
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground shrink-0 w-12">表情</span>
              <Toggle label={params.emoji ? "ON" : "OFF"} value={params.emoji}
                onChange={(v) => setParams((p) => ({ ...p, emoji: v }))} />
            </div>
          </>
        )}

        {/* 直播话术 */}
        {params.scene === "直播话术" && (
          <>
            <ChipGroup label="风格" options={LIVE_STYLES} value={params.style}
              onChange={(v) => setParams((p) => ({ ...p, style: v }))} />
            <SelectGroup label="时长" value={params.duration}
              options={DURATIONS}
              onChange={(v) => setParams((p) => ({ ...p, duration: v }))} />
            <div className="flex items-center gap-4">
              <Toggle label={params.emoji ? "Emoji ON" : "Emoji OFF"} value={params.emoji}
                onChange={(v) => setParams((p) => ({ ...p, emoji: v }))} />
              <SelectGroup label="标签" value={params.hashtag}
                options={HASHTAG_MODES}
                onChange={(v) => setParams((p) => ({ ...p, hashtag: v }))} />
            </div>
          </>
        )}

        {/* 短视频脚本 */}
        {params.scene === "短视频脚本" && (
          <>
            <ChipGroup label="风格" options={VIDEO_STYLES} value={params.style}
              onChange={(v) => setParams((p) => ({ ...p, style: v }))} />
            <SelectGroup label="时长" value={params.duration}
              options={DURATIONS}
              onChange={(v) => setParams((p) => ({ ...p, duration: v }))} />
            <div className="flex items-center gap-4">
              <Toggle label={params.emoji ? "Emoji ON" : "Emoji OFF"} value={params.emoji}
                onChange={(v) => setParams((p) => ({ ...p, emoji: v }))} />
              <SelectGroup label="标签" value={params.hashtag}
                options={HASHTAG_MODES}
                onChange={(v) => setParams((p) => ({ ...p, hashtag: v }))} />
            </div>
          </>
        )}

        {/* 评论区互动 */}
        {params.scene === "评论区互动" && (
          <ChipGroup label="语气" options={TONES} value={params.tone}
            onChange={(v) => setParams((p) => ({ ...p, tone: v }))} />
        )}

        {/* Generate Button */}
        <div className="flex items-center gap-2 pt-1">
          <button onClick={streaming ? handleStop : handleGenerate} disabled={!canGenerate || loadingProduct}
            className={`inline-flex items-center gap-2 rounded-lg px-5 py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
              streaming ? "bg-red-500/10 text-red-500 hover:bg-red-500/20" : "bg-primary text-primary-foreground hover:bg-primary/90"
            }`}>
            {streaming ? <><Loader2 className="size-4 animate-spin" /> 停止</> : <><Sparkles className="size-4" /> 生成话术</>}
          </button>
          {generated && !streaming && (
            <button onClick={handleGenerate} className="inline-flex items-center gap-1.5 rounded-lg bg-muted/50 hover:bg-muted px-3 py-2 text-xs text-muted-foreground hover:text-foreground transition-colors">
              <RefreshCw className="size-3" /> 重新生成
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg bg-red-500/5 border border-red-500/20 px-3 py-2">
          <X className="size-3 text-red-500 shrink-0" /><p className="text-xs text-red-600">{error}</p>
        </div>
      )}

      {(generated || streaming) && (
        <div className="glass-card rounded-xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase tracking-wider text-muted-foreground">{streaming ? "生成中..." : "生成结果"}</span>
            <div className="flex items-center gap-2">
              {generated && !streaming && tab === "id" && productCached && (
                <button
                  onClick={handleFavorite}
                  disabled={favoriting}
                  className={`inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-medium transition-colors ${
                    favorited
                      ? "bg-amber-500/10 text-amber-500 hover:bg-amber-500/20"
                      : "bg-muted/50 text-muted-foreground hover:text-amber-500 hover:bg-amber-500/10"
                  }`}
                  title={favorited ? "取消收藏" : "收藏商品"}
                >
                  <Star className={`size-3 ${favorited ? "fill-amber-500" : ""} ${favoriting ? "animate-pulse" : ""}`} />
                  {favorited ? "已收藏" : "收藏"}
                </button>
              )}
              {generated && !streaming && (
                <button onClick={handleCopy} className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-3 py-1.5 text-xs font-medium text-primary transition-colors">
                  {copied ? <><Check className="size-3" /> 已复制</> : <><Copy className="size-3" /> 一键复制</>}
                </button>
              )}
            </div>
          </div>
          <div className="rounded-lg bg-muted/30 border border-border/50 p-4 min-h-[120px]">
            <div className="text-sm text-foreground leading-relaxed whitespace-pre-wrap">
              {generated}
              {streaming && <span className="inline-block w-1.5 h-4 bg-primary animate-pulse ml-0.5 align-middle" />}
            </div>
          </div>
        </div>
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

      <FavoritePicker open={showPicker} onClose={() => setShowPicker(false)}
        onSelect={ids => {
          const nextId = String(ids[0] || "");
          setProductId(nextId);
          handleQueryProduct(nextId);
        }} />
    </div>
  );
}
