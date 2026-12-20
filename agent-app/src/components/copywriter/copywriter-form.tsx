"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { Sparkles, Copy, Check, Search, Loader2, RefreshCw, X, Star, List } from "lucide-react";
import { ProductSheet, FavoritePayload } from "@/components/daily-report/product-sheet";
import { FavoritePicker } from "@/components/daily-report/favorite-picker";

// ---- Types ----

interface ProductPreview {
  product_id: string;
  source_row_id?: number;
  basic: Record<string, unknown>;
  price: Record<string, unknown>;
  sales: Record<string, unknown>;
  commission: Record<string, unknown>;
  supplier: Record<string, unknown>;
  logistics: Record<string, unknown>;
  promotion: Record<string, unknown>;
  images: string[];
}

type Platform = "抖音" | "小红书" | "微信朋友圈" | "淘宝详情页" | "快手";
type Style = "专业正式" | "活泼俏皮" | "激情促销" | "简洁种草" | "小红书风";
type WordCount = "短" | "中" | "长";
type Focus = "性价比" | "品质高端" | "功能强大" | "颜值设计" | "送礼推荐";
type HashtagMode = "auto" | "manual" | "none";

interface Params {
  platform: Platform;
  style: Style;
  word_count: WordCount;
  focus: Focus;
  emoji: boolean;
  hashtag: HashtagMode;
}

const DEFAULT_PARAMS: Params = {
  platform: "小红书",
  style: "简洁种草",
  word_count: "中",
  focus: "性价比",
  emoji: true,
  hashtag: "auto",
};

const PLATFORMS: Platform[] = ["抖音", "小红书", "微信朋友圈", "淘宝详情页", "快手"];
const STYLES: Style[] = ["专业正式", "活泼俏皮", "激情促销", "简洁种草", "小红书风"];
const WORD_COUNTS: { value: WordCount; label: string }[] = [
  { value: "短", label: "短 (50~100字)" },
  { value: "中", label: "中 (100~200字)" },
  { value: "长", label: "长 (200~400字)" },
];
const FOCUSES: Focus[] = ["性价比", "品质高端", "功能强大", "颜值设计", "送礼推荐"];
const HASHTAG_MODES: { value: HashtagMode; label: string }[] = [
  { value: "auto", label: "自动生成" },
  { value: "manual", label: "手动输入" },
  { value: "none", label: "不生成" },
];

// ---- Component ----

export function CopywriterForm() {
  // Input mode
  const [tab, setTab] = useState<"id" | "text">("id");
  const [productId, setProductId] = useState("");
  const [freeText, setFreeText] = useState("");

  // Product data
  const [preview, setPreview] = useState<ProductPreview | null>(null);
  const [loadingProduct, setLoadingProduct] = useState(false);
  const [productError, setProductError] = useState("");

  // Params
  const [params, setParams] = useState<Params>(DEFAULT_PARAMS);
  const [manualTags, setManualTags] = useState("");

  // Generation
  const [generated, setGenerated] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [generatingError, setGeneratingError] = useState("");
  const [copied, setCopied] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const [favorited, setFavorited] = useState(false);
  const [favoriteId, setFavoriteId] = useState<number | null>(null);
  const [favoriting, setFavoriting] = useState(false);
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [favoriteMap, setFavoriteMap] = useState<Record<string, number>>({});
  const [showPicker, setShowPicker] = useState(false);

  // ---- Product ID Query ----

  const handleQueryProduct = useCallback(async (idOverride?: string) => {
    const targetProductId = (idOverride ?? productId).trim();
    if (!targetProductId) return;
    setLoadingProduct(true);
    setProductError("");
    setPreview(null);
    setFavorited(false);
    setFavoriteId(null);
    try {
      const r = await fetch(`/api/products/${encodeURIComponent(targetProductId)}`);
      if (!r.ok) {
        const err = await r.json();
        setProductError(err.detail || "商品查询失败");
        return;
      }
      const data = await r.json();
      if (data.product_id) setProductId(String(data.product_id));
      setPreview(data);
    } catch {
      setProductError("网络异常，请稍后重试");
    } finally {
      setLoadingProduct(false);
    }
  }, [productId]);

  // ---- Generate ----

  const handleGenerate = useCallback(async () => {
    const productData = tab === "id"
      ? (preview ? JSON.stringify(preview) : "")
      : freeText;

    if (!productData.trim()) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setGenerated("");
    setGeneratingError("");
    setStreaming(true);

    try {
      const r = await fetch("/api/copywriter", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          product_data: productData,
          ...params,
          hashtag: params.hashtag === "manual" ? `manual:${manualTags}` : params.hashtag,
        }),
        signal: controller.signal,
      });

      if (!r.ok) {
        const err = await r.json();
        setGeneratingError(err.error || "生成失败，请重试");
        setStreaming(false);
        return;
      }

      const reader = r.body?.getReader();
      if (!reader) { setGeneratingError("无法读取响应流"); setStreaming(false); return; }

      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("event: token")) continue;
          if (line.startsWith("data: ")) {
            try {
              const parsed = JSON.parse(line.slice(6));
              if (parsed.content) {
                setGenerated((prev) => prev + parsed.content);
              }
            } catch (e) { console.error("SSE parse:", e); }
          }
          if (line.startsWith("event: error")) {
            const idx = line.indexOf("data: ");
            if (idx >= 0) {
              const parsed = JSON.parse(line.slice(idx + 6));
              setGeneratingError(parsed.message || "生成异常");
            }
            setStreaming(false);
            return;
          }
          if (line.startsWith("event: done")) {
            setStreaming(false);
            return;
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name === "AbortError") return;
      setGeneratingError("网络异常，请稍后重试");
    } finally {
      setStreaming(false);
    }
  }, [tab, preview, freeText, params, manualTags]);

  const handleStop = () => {
    abortRef.current?.abort();
    setStreaming(false);
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(generated);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (e) { console.error("copywriter fallback:", e); }
  };

  const handleFavorite = async () => {
    if (!preview) return;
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
            product_id: preview.product_id,
            source_row_id: preview.source_row_id,
            product_name: preview.basic?.product_name || "",
            category_name: preview.basic?.category_name || "",
            price: (preview.price as Record<string, unknown>)?.price ?? null,
            commission: (preview.commission as Record<string, unknown>)?.captain_rate ?? null,
            sales: (preview.sales as Record<string, unknown>)?.sales_30d ?? null,
            image_url: preview.images?.[0] || "",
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

  const canGenerate = tab === "id" ? !!preview : freeText.trim().length > 0;

  // ---- Render helpers ----

  const SelectGroup = ({
    label,
    value,
    options,
    onChange,
  }: {
    label: string;
    value: string;
    options: { value: string; label: string }[] | string[];
    onChange: (v: string) => void;
  }) => (
    <div className="flex items-center gap-2">
      <span className="text-xs text-muted-foreground shrink-0 w-16">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="flex-1 h-8 rounded-lg border border-border/50 bg-muted/30 px-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary/50"
      >
        {options.map((opt) => {
          const v = typeof opt === "string" ? opt : opt.value;
          const lbl = typeof opt === "string" ? opt : opt.label;
          return <option key={v} value={v}>{lbl}</option>;
        })}
      </select>
    </div>
  );

  const Toggle = ({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) => (
    <button
      onClick={() => onChange(!value)}
      className={`flex items-center gap-2 h-8 rounded-lg border px-3 text-xs transition-colors ${
        value
          ? "bg-primary/10 border-primary/30 text-primary"
          : "bg-muted/30 border-border/50 text-muted-foreground"
      }`}
    >
      {label}
    </button>
  );

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-lg bg-primary/10">
          <Sparkles className="size-5 text-primary" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-foreground">电商文案生成器</h2>
          <p className="text-xs text-muted-foreground">输入商品信息，AI 一键生成多平台营销文案</p>
        </div>
      </div>

      {/* Input area */}
      <div className="glass-card rounded-xl p-5 space-y-4">
        {/* Tabs */}
        <div className="flex rounded-lg bg-muted/30 p-0.5 gap-0.5">
          {(["id", "text"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`flex-1 h-8 rounded-md text-xs font-medium transition-colors ${
                tab === t ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {t === "id" ? "商品 ID 查询" : "自由文本输入"}
            </button>
          ))}
        </div>

        {tab === "id" && (
          <div className="flex gap-2">
            <input
              placeholder="输入商品 ID..."
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleQueryProduct()}
              className="flex-1 h-9 rounded-lg border border-border/50 bg-muted/30 px-3 text-sm text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-primary/50"
            />
            <button
              onClick={() => setShowPicker(true)}
              className="inline-flex items-center gap-1 rounded-lg bg-muted/50 hover:bg-muted px-3 py-2 text-xs text-muted-foreground transition-colors"
            >
              <List className="size-3" />
            </button>
            <button
              onClick={() => handleQueryProduct()}
              disabled={loadingProduct || !productId.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-4 py-2 text-xs font-medium text-primary transition-colors disabled:opacity-40"
            >
              {loadingProduct ? <Loader2 className="size-3 animate-spin" /> : <Search className="size-3" />}
              查询
            </button>
          </div>
        )}

        {tab === "text" && (
          <textarea
            placeholder="粘贴或输入商品描述信息..."
            value={freeText}
            onChange={(e) => setFreeText(e.target.value)}
            rows={4}
            className="w-full rounded-lg border border-border/50 bg-muted/30 px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-primary/50 resize-none"
          />
        )}

        {productError && (
          <div className="flex items-center gap-2 rounded-lg bg-red-500/5 border border-red-500/20 px-3 py-2">
            <X className="size-3 text-red-500 shrink-0" />
            <p className="text-xs text-red-600">{productError}</p>
          </div>
        )}
      </div>

      {/* Product Preview */}
        {preview && (
          <div className="glass-card rounded-xl p-4 space-y-2 cursor-pointer hover:bg-muted/20 transition-colors" onClick={() => setSelectedProductId(preview.product_id)}>
            <div className="flex items-center justify-between">
              <span className="text-[10px] uppercase tracking-wider text-muted-foreground">商品数据预览</span>
              <span className="text-[10px] text-muted-foreground/60">以下信息将作为 LLM 上下文</span>
            </div>
            {preview.basic.status === "下架" && (
              <p className="text-xs text-amber-500/70">⚠ 该商品已下架，仍可生成文案但建议确认后再使用</p>
            )}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-1 text-xs">
              <div><span className="text-muted-foreground">名称：</span><span className="font-medium">{preview.basic.product_name as string || "-"}</span></div>
              {preview.basic.sub_product_name as string && <div><span className="text-muted-foreground">规格：</span><span>{preview.basic.sub_product_name as string}</span></div>}
              <div><span className="text-muted-foreground">类目：</span><span>{preview.basic.category_name as string || "-"}</span></div>
              <div><span className="text-muted-foreground">店铺：</span><span>{preview.supplier.shop_name as string || preview.basic.shop_name as string || "-"}</span></div>
              {preview.supplier.brand_name as string && <div><span className="text-muted-foreground">品牌：</span><span>{preview.supplier.brand_name as string}</span></div>}
              <div><span className="text-muted-foreground">售价：</span><span className="font-medium text-primary">¥{(preview.price.price as number)?.toFixed(2)}</span></div>
              {Number(preview.price.highest_price) > 0 && <div><span className="text-muted-foreground">最高价：</span><span>¥{(preview.price.highest_price as number)?.toFixed(2)}</span></div>}
              <div><span className="text-muted-foreground">近30天销量：</span><span>{(preview.sales.sales_30d as number)?.toLocaleString() || "-"}</span></div>
              {preview.sales.comment_score != null && <div><span className="text-muted-foreground">好评率：</span><span>{preview.sales.comment_score as string}</span></div>}
              {preview.commission.captain_rate != null && <div><span className="text-muted-foreground">团长佣金率：</span><span>{preview.commission.captain_rate as string}%</span></div>}
              {preview.supplier.dsr != null && <div><span className="text-muted-foreground">商家评分：</span><span>{preview.supplier.dsr as string}</span></div>}
              {preview.logistics.text as string && <div className="col-span-2"><span className="text-muted-foreground">物流：</span><span>{preview.logistics.text as string}</span></div>}
              {preview.promotion.activity_name as string && <div className="col-span-2"><span className="text-muted-foreground">活动：</span><span>{preview.promotion.activity_name as string}</span></div>}
              {preview.images && preview.images.length > 0 && <div className="col-span-3"><span className="text-muted-foreground">商品图：</span><span>{preview.images.length} 张</span></div>}
            </div>
          </div>
        )}

        {/* Parameters */}
      <div className="glass-card rounded-xl p-5 space-y-3">
        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">生成参数</span>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-3">
          <SelectGroup
            label="平台"
            value={params.platform}
            options={PLATFORMS.map((p) => ({ value: p, label: p }))}
            onChange={(v) => setParams((p) => ({ ...p, platform: v as Platform }))}
          />
          <SelectGroup
            label="风格"
            value={params.style}
            options={STYLES.map((s) => ({ value: s, label: s }))}
            onChange={(v) => setParams((p) => ({ ...p, style: v as Style }))}
          />
          <SelectGroup
            label="字数"
            value={params.word_count}
            options={WORD_COUNTS}
            onChange={(v) => setParams((p) => ({ ...p, word_count: v as WordCount }))}
          />
          <SelectGroup
            label="卖点侧重"
            value={params.focus}
            options={FOCUSES.map((f) => ({ value: f, label: f }))}
            onChange={(v) => setParams((p) => ({ ...p, focus: v as Focus }))}
          />
          <SelectGroup
            label="Hashtag"
            value={params.hashtag}
            options={HASHTAG_MODES}
            onChange={(v) => setParams((p) => ({ ...p, hashtag: v as HashtagMode }))}
          />
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground shrink-0 w-16">表情</span>
            <Toggle
              label={params.emoji ? "😊 开启" : "🚫 关闭"}
              value={params.emoji}
              onChange={(v) => setParams((p) => ({ ...p, emoji: v }))}
            />
          </div>
        </div>

        {params.hashtag === "manual" && (
          <input
            placeholder="输入自定义标签，用空格分隔..."
            value={manualTags}
            onChange={(e) => setManualTags(e.target.value)}
            className="w-full h-8 rounded-lg border border-border/50 bg-muted/30 px-3 text-xs text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-primary/50"
          />
        )}

        {/* Generate button */}
        <div className="flex items-center gap-2 pt-1">
          <button
            onClick={streaming ? handleStop : handleGenerate}
            disabled={!canGenerate || loadingProduct}
            className={`inline-flex items-center gap-2 rounded-lg px-5 py-2 text-sm font-medium transition-colors disabled:opacity-40 ${
              streaming
                ? "bg-red-500/10 text-red-500 hover:bg-red-500/20"
                : "bg-primary text-primary-foreground hover:bg-primary/90"
            }`}
          >
            {streaming ? (
              <><Loader2 className="size-4 animate-spin" /> 停止生成</>
            ) : loadingProduct ? (
              <><Loader2 className="size-4 animate-spin" /> 加载中...</>
            ) : (
              <><Sparkles className="size-4" /> 生成文案</>
            )}
          </button>

          {generated && !streaming && (
            <button
              onClick={handleGenerate}
              className="inline-flex items-center gap-1.5 rounded-lg bg-muted/50 hover:bg-muted px-3 py-2 text-xs text-muted-foreground hover:text-foreground transition-colors"
              title="重新生成"
            >
              <RefreshCw className="size-3" />
              重新生成
            </button>
          )}
        </div>
      </div>

      {/* Error */}
      {generatingError && (
        <div className="flex items-center gap-2 rounded-lg bg-red-500/5 border border-red-500/20 px-3 py-2">
          <X className="size-3 text-red-500 shrink-0" />
          <p className="text-xs text-red-600">{generatingError}</p>
        </div>
      )}

      {/* Result */}
      {(generated || streaming) && (
        <div className="glass-card rounded-xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
              {streaming ? "生成中..." : "生成结果"}
            </span>
            <div className="flex items-center gap-2">
              {generated && !streaming && tab === "id" && preview && (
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
                <button
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-3 py-1.5 text-xs font-medium text-primary transition-colors"
                >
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

      {selectedProductId && preview && (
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
