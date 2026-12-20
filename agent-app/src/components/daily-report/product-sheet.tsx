"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Check, Copy, RefreshCw, Sparkles, Star } from "lucide-react";
import { Sheet } from "@/components/ui/sheet";
import { ALL_MODULES, ProductData, buildCopyText } from "@/lib/product-copy";

export interface FavoritePayload {
  product_id: string;
  source_row_id?: number;
  product_name: string;
  category_name: string;
  shop_name?: string;
  price: number | null;
  commission: number | null;
  sales: number | null;
  image_url: string;
}

interface ProductSheetProps {
  productId: string;
  open: boolean;
  onClose: () => void;
  favoriteId: number | null;
  onToggleFavorite: (productId: string, favId: number | null, payload: FavoritePayload) => void;
  extraActions?: (data: ProductData, payload: FavoritePayload) => React.ReactNode;
  fallback?: React.ReactNode;
}

type ProductDataWithSource = ProductData & {
  data_source?: string;
  snapshot_synced_at?: string;
  is_stale?: boolean;
};

function formatCount(value: unknown): string | null {
  if (value == null || value === "") return null;
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万`;
  return n.toLocaleString();
}

function formatScore5(value: unknown): string | null {
  if (value == null || value === "") return null;
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  return `${n.toFixed(n % 1 === 0 ? 0 : 1)} / 5`;
}

export function ProductSheet({ productId, open, onClose, favoriteId, onToggleFavorite, extraActions, fallback }: ProductSheetProps) {
  const [data, setData] = useState<ProductData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const fetchProduct = () => {
    setLoading(true);
    setError("");
    setData(null);
    fetch("/api/products/" + productId)
      .then(async (r) => {
        if (!r.ok) {
          const err = await r.json().catch(() => ({}));
          const detail = (err as { detail?: string | { message?: string; error?: string } }).detail;
          const message = typeof detail === "string" ? detail : detail?.message || detail?.error;
          throw new Error(message || "查询失败");
        }
        return r.json();
      })
      .then((result) => setData(result))
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (open && productId) fetchProduct();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, productId]);

  const handleCopy = async () => {
    if (!data) return;
    await navigator.clipboard.writeText(buildCopyText(data, ALL_MODULES));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const sourceData = data as ProductDataWithSource | null;
  const isDelisted = data?.basic?.status === "offline" || data?.basic?.status === "下架";

  const buildPayload = (): FavoritePayload => ({
    product_id: data!.product_id,
    source_row_id: data!.source_row_id,
    product_name: (data!.basic.product_name as string) || "",
    category_name: (data!.basic.category_name as string) || "",
    shop_name: (data!.supplier.shop_name as string) || undefined,
    price: (data!.price.price as number) ?? null,
    commission: (data!.commission.captain_rate as number) ?? null,
    sales: (data!.sales.sales_30d as number) ?? null,
    image_url: data!.images?.[0] || "",
  });

  return (
    <Sheet open={open} onClose={onClose} className="w-[420px] sm:max-w-[420px]">
      <div className="px-6 py-5 space-y-4">
        {loading && (
          <div className="space-y-4 animate-pulse">
            <div className="h-48 rounded-lg bg-muted" />
            <div className="h-5 rounded bg-muted w-3/4" />
            <div className="space-y-2">
              {Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="h-4 rounded bg-muted" style={{ width: `${60 + Math.random() * 40}%` }} />
              ))}
            </div>
          </div>
        )}

        {error && (fallback ? (
          <>{fallback}</>
        ) : (
          <div className="flex flex-col items-center gap-3 py-12 text-center">
            <AlertCircle className="size-8 text-red-500" />
            <p className="text-sm text-red-500">{error}</p>
            <button
              onClick={fetchProduct}
              className="inline-flex items-center gap-1.5 rounded-lg bg-red-500/10 hover:bg-red-500/20 px-3 py-1.5 text-xs font-medium text-red-500 transition-colors"
            >
              <RefreshCw className="size-3" /> 重试
            </button>
          </div>
        ))}

        {data && (
          <>
            {isDelisted && (
              <div className="rounded-lg bg-red-500/10 border border-red-500/20 px-3 py-2 text-xs font-medium text-red-500">
                该商品已下架
              </div>
            )}

            {data.images?.[0] && (
              <div className="rounded-xl overflow-hidden border border-border/30">
                <img src={data.images[0]} alt="" className="w-full h-48 object-cover" loading="lazy" />
              </div>
            )}

            <div>
              <h3 className="text-base font-semibold text-foreground leading-snug">
                {(data.basic.product_name as string) || "-"}
              </h3>
              <p className="text-[10px] text-muted-foreground mt-0.5">ID: {data.product_id}</p>
            </div>

            <div className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
              <InfoRow label="售价" value={data.price.price != null ? `¥${(data.price.price as number).toFixed(2)}` : null} highlight />
              <InfoRow label="佣金率" value={data.commission.captain_rate != null ? `${data.commission.captain_rate}%` : null} />
              <InfoRow label="近30天销量" value={formatCount(data.sales.sales_30d)} />
              <InfoRow label="库存" value={formatCount(data.price.stock)} />
              <InfoRow label="店铺" value={(data.supplier.shop_name as string) || null} />
              <InfoRow label="类目" value={(data.basic.category_name as string) || null} />
              <InfoRow label="店铺体验分" value={data.supplier.dsr != null ? String(data.supplier.dsr) : null} />
              <InfoRow label="评价分" value={formatScore5(data.sales.comment_score)} />
              <InfoRow label="评价数" value={formatCount(data.sales.comment_num)} />
            </div>

            <div className="flex items-center gap-2 pt-2">
              <button
                onClick={() => onToggleFavorite(data.product_id, favoriteId, buildPayload())}
                className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium transition-colors flex-1 justify-center ${
                  favoriteId
                    ? "bg-amber-500/10 text-amber-600 hover:bg-amber-500/20"
                    : "bg-amber-500 text-white hover:bg-amber-500/90"
                }`}
              >
                <Star className={`size-4 ${favoriteId ? "fill-amber-500" : ""}`} />
                {favoriteId ? "已收藏" : "加入收藏夹"}
              </button>
              <button
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-4 py-2 text-sm font-medium text-primary transition-colors"
              >
                {copied ? <><Check className="size-4" /> 已复制</> : <><Copy className="size-4" /> 复制信息</>}
              </button>
            </div>

            {extraActions && <div className="pt-1">{extraActions(data, buildPayload())}</div>}

            <div className="pt-1">
              <button
                onClick={() => {
                  const params = new URLSearchParams({ ids: String(data.product_id) });
                  window.open(`/similar?${params}`, "_blank");
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-purple-500/10 hover:bg-purple-500/20 px-4 py-2 text-sm font-medium text-purple-600 transition-colors w-full justify-center"
              >
                <Sparkles className="size-4" />
                找相似商品
              </button>
            </div>

            {(sourceData?.data_source || sourceData?.snapshot_synced_at) && (
              <div className="rounded-lg border border-border/40 bg-muted/20 px-3 py-2 text-[10px] leading-4 text-muted-foreground">
                数据源：{sourceData.data_source || "-"}
                {sourceData.snapshot_synced_at ? ` / 快照：${sourceData.snapshot_synced_at}` : ""}
                {sourceData.is_stale ? " / 可能滞后" : ""}
              </div>
            )}
          </>
        )}
      </div>
    </Sheet>
  );
}

function InfoRow({ label, value, highlight }: { label: string; value: string | null; highlight?: boolean }) {
  if (!value) return null;
  return (
    <>
      <span className="text-muted-foreground">{label}</span>
      <span className={highlight ? "font-medium text-foreground" : ""}>{value}</span>
    </>
  );
}
