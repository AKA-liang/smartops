"use client";

import { useState, useCallback, useEffect } from "react";
import { PackageSearch, Copy, Check, Search, X, Loader2, Image as ImageIcon, Star } from "lucide-react";
import { ProductData, MODULES, buildCopyText } from "@/lib/product-copy";

export default function ProductsPage() {
  const [inputId, setInputId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ProductData | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set(MODULES.map((m) => m.key)));
  const [copied, setCopied] = useState(false);
  const [copyingImg, setCopyingImg] = useState(false);
  const [copiedImg, setCopiedImg] = useState(false);
  const [lightbox, setLightbox] = useState<string | null>(null);
  const [favorited, setFavorited] = useState(false);
  const [favoriteId, setFavoriteId] = useState<number | null>(null);
  const [favoriting, setFavoriting] = useState(false);

  const toggle = (key: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key); else next.add(key);
      return next;
    });
  };

  const selectAll = () => setSelected(new Set(MODULES.map((m) => m.key)));
  const deselectAll = () => setSelected(new Set());

  const doQuery = useCallback(async (id: string) => {
    setLoading(true);
    setError(null);
    setData(null);
    setFavorited(false);
    setFavoriteId(null);
    try {
      const [productResp, favResp] = await Promise.all([
        fetch("/api/products/" + id),
        fetch("/api/favorites?search=" + encodeURIComponent(id)),
      ]);
      if (!productResp.ok) {
        const err = await productResp.json().catch(() => ({}));
        const detail = (err as { detail?: string | { message?: string; error?: string } }).detail;
        const message = typeof detail === "string" ? detail : detail?.message || detail?.error;
        throw new Error(message || "查询失败");
      }
      const result = await productResp.json();
      setData(result);
      if (favResp.ok) {
        const favData = await favResp.json();
        const match = (favData.items || []).find(
          (f: { productId: string }) => String(f.productId) === String(result.product_id)
        );
        if (match) {
          setFavorited(true);
          setFavoriteId(match.id);
        }
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "请求失败");
    } finally {
      setLoading(false);
    }
  }, []);

  const handleQuery = useCallback(async () => {
    const id = inputId.trim();
    if (!id) return;
    await doQuery(id);
  }, [inputId, doQuery]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const idFromUrl = params.get("id");
    if (idFromUrl && !data && !loading) {
      setInputId(idFromUrl);
      doQuery(idFromUrl);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleCopy = async () => {
    if (!data) return;
    await navigator.clipboard.writeText(buildCopyText(data, selected));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleCopyImage = async (url: string) => {
    try {
      setCopyingImg(true);
      const resp = await fetch(url);
      const blob = await resp.blob();
      await navigator.clipboard.write([
        new ClipboardItem({ [blob.type]: blob })
      ]);
      setCopiedImg(true);
      setTimeout(() => setCopiedImg(false), 2000);
    } catch (e) {
      console.error("Copy image failed:", e);
    } finally {
      setCopyingImg(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") handleQuery();
  };

  const handleFavorite = async () => {
    if (!data) return;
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
            product_id: data.product_id,
            source_row_id: data.source_row_id,
            product_name: data.basic.product_name || "",
            category_name: data.basic.category_name || "",
            price: data.price.price,
            commission: data.commission.captain_rate,
            sales: data.sales.sales_30d,
            image_url: data.images?.[0] || "",
          }),
        });
        const result = await resp.json();
        setFavorited(true);
        setFavoriteId(result.id);
      }
    } catch { /* ignore */ }
    finally { setFavoriting(false); }
  };

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-lg bg-primary/10">
          <PackageSearch className="size-5 text-primary" />
        </div>
        <div>
          <h1 className="text-lg font-bold text-foreground">商品详情复制</h1>
          <p className="text-xs text-muted-foreground">输入商品ID，一键提取并复制完整信息</p>
        </div>
      </div>

      <div className="glass-card rounded-xl p-4">
        <div className="flex gap-3">
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
            <input
              type="text"
              value={inputId}
              onChange={(e) => setInputId(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="输入商品ID（如 99661428）"
              className="w-full h-10 pl-10 pr-4 rounded-lg bg-muted/50 border border-border/50 text-sm text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:border-primary/50 focus:ring-1 focus:ring-primary/20 transition-colors"
            />
          </div>
          <button
            onClick={handleQuery}
            disabled={loading || !inputId.trim()}
            className="inline-flex items-center gap-2 px-5 h-10 rounded-lg bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {loading ? <Loader2 className="size-4 animate-spin" /> : <Search className="size-4" />}
            查询
          </button>
        </div>
      </div>

      {error && (
        <div className="glass-card rounded-xl p-4 border border-red-500/20 bg-red-500/5">
          <p className="text-sm text-red-400">{error}</p>
        </div>
      )}

      {loading && (
        <div className="glass-card rounded-xl p-8 flex items-center justify-center">
          <Loader2 className="size-6 text-primary animate-spin" />
          <span className="ml-3 text-sm text-muted-foreground">查询中...</span>
        </div>
      )}

      {data && (
        <>
          <div className={data.basic.status === "下架" ? "glass-card rounded-xl p-3 border border-red-500/30 bg-red-500/10" : "glass-card rounded-xl p-3 border border-emerald-500/30 bg-emerald-500/10"}>
            <div className="flex items-center gap-2">
              <span className={"inline-flex size-2 rounded-full " + (data.basic.status === "下架" ? "bg-red-500" : "bg-emerald-500")} />
              <span className="text-sm font-medium text-foreground">{String(data.basic.status || "")}</span>
              <span className="text-sm text-muted-foreground">| {String(data.basic.product_name || "")}</span>
              <span className="text-xs text-muted-foreground ml-auto flex items-center gap-2">
                <button
                  onClick={handleFavorite}
                  disabled={favoriting}
                  className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium transition-colors ${
                    favorited
                      ? "bg-amber-500/10 text-amber-500 hover:bg-amber-500/20"
                      : "bg-muted/50 text-muted-foreground hover:text-amber-500 hover:bg-amber-500/10"
                  }`}
                  title={favorited ? "取消收藏" : "收藏商品"}
                >
                  <Star className={`size-3 ${favorited ? "fill-amber-500" : ""} ${favoriting ? "animate-pulse" : ""}`} />
                  {favorited ? "已收藏" : "收藏"}
                </button>
                ID: {data.product_id}
              </span>
            </div>
          </div>

          <div className="glass-card rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground">选择复制模块</span>
              <div className="flex gap-2">
                <button onClick={selectAll} className="text-xs text-primary hover:text-primary/80 transition-colors">全选</button>
                <button onClick={deselectAll} className="text-xs text-muted-foreground hover:text-foreground transition-colors">反选</button>
                <span className="text-xs text-muted-foreground">{selected.size}/9</span>
              </div>
            </div>
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
              {MODULES.map((mod) => {
                const checked = selected.has(mod.key);
                const disabled = (mod.key === "sku" && !data.has_sku) || (mod.key === "images" && data.images.length === 0);
                return (
                  <label
                    key={mod.key}
                    className={"flex items-center gap-2 px-3 py-2 rounded-lg border text-sm cursor-pointer transition-colors " + (checked ? "bg-primary/10 border-primary/30 text-primary" : "bg-muted/30 border-border/50 text-foreground hover:bg-muted/50") + (disabled ? " opacity-40 cursor-not-allowed" : "")}
                  >
                    <input type="checkbox" checked={checked} onChange={() => toggle(mod.key)} disabled={disabled} className="sr-only" />
                    <span>{mod.icon}</span>
                    <span>{mod.label}</span>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="glass-card rounded-xl p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-medium text-foreground">预览</h3>
              <button
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-3 py-1.5 text-xs font-medium text-primary transition-colors"
              >
                {copied ? <><Check className="size-3" /> 已复制</> : <><Copy className="size-3" /> 一键复制</>}
              </button>
            </div>
            <div className="rounded-lg bg-muted/30 border border-border/50 p-4 max-h-96 overflow-y-auto">
              <pre className="text-sm text-foreground leading-relaxed whitespace-pre-wrap font-sans">{buildCopyText(data, selected)}</pre>
            </div>
          </div>

          {selected.has("images") && data.images.length > 0 && (
            <div className="glass-card rounded-xl p-4 space-y-3">
              <h3 className="text-sm font-medium text-foreground">商品图 ({data.images.length})</h3>
              <div className="flex flex-wrap gap-3">
                {data.images.map((url, i) => (
                  <div key={i} className="relative group">
                    <div
                      className="relative size-20 rounded-lg overflow-hidden border border-border/50 cursor-pointer hover:ring-2 hover:ring-primary/50 transition-all"
                      onClick={() => setLightbox(url)}
                    >
                      <img src={url} alt="" className="size-full object-cover" loading="lazy" />
                    </div>
                    <button
                      onClick={(e) => { e.stopPropagation(); handleCopyImage(url); }}
                      disabled={copyingImg}
                      className="absolute -top-1.5 -right-1.5 size-5 rounded-full bg-primary text-primary-foreground flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                      title="复制此图"
                    >
                      {copyingImg ? <Loader2 className="size-2.5 animate-spin" /> : copiedImg ? <Check className="size-2.5" /> : <ImageIcon className="size-2.5" />}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {selected.has("sku") && data.sku.length > 0 && (
            <div className="glass-card rounded-xl p-4 space-y-3">
              <h3 className="text-sm font-medium text-foreground">SKU规格</h3>
              {(data.sku as Array<{name: string; specItems: Array<{id: string; name: string}>}>).map((group, gi) => (
                <div key={gi} className="space-y-1.5">
                  <span className="text-xs font-medium text-muted-foreground">{group.name}</span>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
                    {(group.specItems || []).map((item) => (
                      <span key={item.id} className="px-2 py-1 rounded-md bg-muted/50 border border-border/30 text-xs text-foreground">{item.name}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {selected.has("sku") && !data.has_sku && (
            <div className="glass-card rounded-xl p-4">
              <p className="text-sm text-muted-foreground">无规格数据</p>
            </div>
          )}

          {lightbox && (
            <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-8" onClick={() => setLightbox(null)}>
              <button className="absolute top-4 right-4 size-10 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center transition-colors" onClick={() => setLightbox(null)}>
                <X className="size-5 text-white" />
              </button>
              <img src={lightbox} alt="" className="max-w-full max-h-full object-contain rounded-lg" />
            </div>
          )}

          {!data.has_detail && (
            <div className="glass-card rounded-xl p-4 border border-amber-500/20 bg-amber-500/5">
              <p className="text-xs text-amber-400">部分数据来自detail表，当前商品暂无详细数据</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
