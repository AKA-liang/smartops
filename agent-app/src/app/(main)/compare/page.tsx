"use client";

import { useState, useCallback, useEffect } from "react";
import { ArrowLeftRight, Plus, X, Loader2, Star, List } from "lucide-react";
import { FavoritePicker } from "@/components/daily-report/favorite-picker";

interface ProductInfo {
  product_id: string;
  source_row_id?: number;
  error?: string;
  product_name?: string;
  sub_product_name?: string | null;
  category_name?: string;
  shop_name?: string;
  status?: string;
  price?: number;
  highest_price?: number;
  lowest_price?: number;
  cost_price?: number;
  stock?: number;
  commission_rate?: number;
  common_commission_rate?: number;
  service_rate?: number;
  sales_30d?: number;
  dsr?: number;
  logistics?: string;
  activity_name?: string | null;
  free_sample?: boolean;
  comment_score?: number;
}

function fmtPrice(n: unknown) { if (n == null || n === "") return "-"; const num = Number(n); return isNaN(num) ? String(n) : "¥" + num.toFixed(2); }
function fmtNum(n: unknown) { if (n == null || n === "") return "-"; const num = Number(n); if (isNaN(num)) return String(n); return num >= 10000 ? (num / 10000).toFixed(1) + "万" : num.toLocaleString(); }
function fmtPct(n: unknown) { if (n == null || n === "") return "-"; const num = Number(n); return isNaN(num) ? String(n) : num + "%"; }

function getBest(vals: number[], dir: "high" | "low"): Set<number> {
  if (vals.length < 2) return new Set();
  const filtered = vals.filter(v => v != null && !isNaN(v));
  if (filtered.length < 2) return new Set();
  const best = dir === "high" ? Math.max(...filtered) : Math.min(...filtered);
  return new Set([best]);
}

export default function ComparePage() {
  const [ids, setIds] = useState<string[]>(["", ""]);
  const [loading, setLoading] = useState(false);
  const [products, setProducts] = useState<ProductInfo[]>([]);
  const [error, setError] = useState("");
  const [favorited, setFavorited] = useState<Set<string>>(new Set());
  const [favoriting, setFavoriting] = useState<Set<string>>(new Set());
  const [showPicker, setShowPicker] = useState(false);

  const addId = () => { if (ids.length < 5) setIds([...ids, ""]); };
  const removeId = (i: number) => { if (ids.length > 2) setIds(ids.filter((_, j) => j !== i)); };
  const updateId = (i: number, v: string) => { const next = [...ids]; next[i] = v; setIds(next); };

  const doCompare = useCallback(async (nums: string[]) => {
    setLoading(true); setError(""); setProducts([]); setFavorited(new Set());
    setIds(nums.map(String).length >= 2 ? nums.map(String) : [...nums.map(String), ""]);
    try {
      const r = await fetch("/api/compare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product_ids: nums }) });
      const data = await r.json();
      if (!r.ok) { setError(data.error || "查询失败"); return; }
      setProducts(data.products || []);
    } catch { setError("网络异常"); }
    finally { setLoading(false); }
  }, []);

  const handleCompare = useCallback(async () => {
    const nums = ids.map((id) => id.trim()).filter(Boolean);
    if (nums.length < 2) { setError("至少输入 2 个商品 ID"); return; }
    await doCompare(nums);
  }, [ids, doCompare]);

  useEffect(() => {
    const idsParam = new URLSearchParams(window.location.search).get("ids");
    if (!idsParam) return;
    const parsed = idsParam.split(",").map((id) => id.trim()).filter(Boolean).slice(0, 5);
    if (parsed.length >= 2) doCompare(parsed);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleFavorite = async (p: ProductInfo) => {
    if (p.error) return;
    setFavoriting((prev) => new Set(prev).add(p.product_id));
    try {
      await fetch("/api/favorites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          product_id: p.product_id,
          source_row_id: p.source_row_id,
          product_name: p.product_name || "",
          category_name: p.category_name || "",
          price: p.price,
          commission: p.commission_rate,
          sales: p.sales_30d,
        }),
      });
      setFavorited((prev) => new Set(prev).add(p.product_id));
    } catch { /* ignore */ }
    finally { setFavoriting((prev) => { const n = new Set(prev); n.delete(p.product_id); return n; }); }
  };

  const handleFavoriteAll = async () => {
    const valid = products.filter((p) => !p.error && !favorited.has(p.product_id));
    if (valid.length === 0) return;
    for (const p of valid) {
      setFavoriting((prev) => new Set(prev).add(p.product_id));
      try {
        await fetch("/api/favorites", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            product_id: p.product_id,
            source_row_id: p.source_row_id,
            product_name: p.product_name || "",
            category_name: p.category_name || "",
            price: p.price,
            commission: p.commission_rate,
            sales: p.sales_30d,
          }),
        });
        setFavorited((prev) => new Set(prev).add(p.product_id));
      } catch { /* ignore */ }
      finally { setFavoriting((prev) => { const n = new Set(prev); n.delete(p.product_id); return n; }); }
    }
  };

  const prices = products.map(p => p.price ?? 0);
  const sales = products.map(p => p.sales_30d ?? 0);
  const commissions = products.map(p => p.commission_rate ?? 0);
  const bestPrice = getBest(prices, "low");
  const bestSales = getBest(sales, "high");
  const bestComm = getBest(commissions, "high");

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-lg bg-primary/10"><ArrowLeftRight className="size-5 text-primary" /></div>
        <div><h2 className="text-lg font-bold text-foreground">商品对比</h2><p className="text-xs text-muted-foreground">输入 2~5 个商品 ID，核心维度横向对比</p></div>
      </div>

      <div className="glass-card rounded-xl p-5 space-y-3">
        <div className="space-y-2">
          {ids.map((id, i) => (
            <div key={i} className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground w-6 shrink-0">#{i + 1}</span>
              <input value={id} onChange={e => updateId(i, e.target.value)} onKeyDown={e => e.key === "Enter" && handleCompare()} placeholder={`商品 ID ${i + 1}`} className="flex-1 h-9 rounded-lg border border-border/50 bg-muted/30 px-3 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50" />
              {ids.length > 2 && <button onClick={() => removeId(i)} className="p-1.5 rounded hover:bg-muted/50"><X className="size-3 text-muted-foreground" /></button>}
            </div>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <button onClick={addId} disabled={ids.length >= 5} className="inline-flex items-center gap-1 rounded-lg bg-muted/50 hover:bg-muted px-3 py-1.5 text-xs text-muted-foreground disabled:opacity-30"><Plus className="size-3" /> 添加</button>
          <button onClick={() => setShowPicker(true)} className="inline-flex items-center gap-1 rounded-lg bg-muted/50 hover:bg-muted px-3 py-1.5 text-xs text-muted-foreground transition-colors"><List className="size-3" /> 从收藏夹选择</button>
          <button onClick={handleCompare} disabled={loading} className="inline-flex items-center gap-1.5 rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 px-4 py-1.5 text-xs font-medium disabled:opacity-40">{loading ? <Loader2 className="size-3 animate-spin" /> : <ArrowLeftRight className="size-3" />} 开始对比</button>
          {products.length >= 2 && (
            <button onClick={handleFavoriteAll} disabled={favoriting.size > 0} className="inline-flex items-center gap-1 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 px-3 py-1.5 text-xs font-medium text-amber-500 transition-colors">
              <Star className={`size-3 ${favoriting.size > 0 ? "animate-pulse" : ""}`} /> 收藏全部
            </button>
          )}
        </div>
        {error && <p className="text-xs text-red-500">{error}</p>}
      </div>

      {products.length >= 2 && (
        <div className="overflow-x-auto glass-card rounded-xl">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border/50">
                <th className="text-left p-3 text-xs text-muted-foreground font-medium w-24 shrink-0">维度</th>
                {products.map((p, i) => (
                  <th key={i} className="text-left p-3 min-w-[180px]">
                    <div className="flex items-center gap-1.5">
                      <span className="font-medium text-foreground">{p.product_name || `#${p.product_id}`}</span>
                      {!p.error && (
                        <button
                          onClick={() => handleFavorite(p)}
                          disabled={favoriting.has(p.product_id)}
                          className={`shrink-0 inline-flex items-center rounded p-0.5 transition-colors ${
                            favorited.has(p.product_id)
                              ? "text-amber-500"
                              : "text-muted-foreground/40 hover:text-amber-500"
                          }`}
                          title={favorited.has(p.product_id) ? "已收藏" : "收藏商品"}
                        >
                          <Star className={`size-3 ${favorited.has(p.product_id) ? "fill-amber-500" : ""} ${favoriting.has(p.product_id) ? "animate-pulse" : ""}`} />
                        </button>
                      )}
                    </div>
                    {p.error ? <span className="text-xs text-red-500">{p.error}</span> : <div className="text-[10px] text-muted-foreground">ID: {p.product_id} {p.status === "下架" && <span className="text-amber-500 ml-1">⚠下架</span>}</div>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/30">
              {[
                ["类目", (p: ProductInfo) => p.category_name || "-"],
                ["店铺", (p: ProductInfo) => p.shop_name || "-"],
                ["售价", (p: ProductInfo) => fmtPrice(p.price), (i: number) => bestPrice.has(prices[i])],
                ["佣金率", (p: ProductInfo) => fmtPct(p.commission_rate), (i: number) => bestComm.has(commissions[i])],
                ["近30天销量", (p: ProductInfo) => fmtNum(p.sales_30d), (i: number) => bestSales.has(sales[i])],
                ["好评率", (p: ProductInfo) => fmtPct(p.comment_score)],
                ["商家评分", (p: ProductInfo) => p.dsr != null ? String(p.dsr) : "-"],
                ["物流", (p: ProductInfo) => p.logistics || "-"],
                ["活动", (p: ProductInfo) => p.activity_name || (p.free_sample ? "支持领样" : "-")],
                ["库存", (p: ProductInfo) => fmtNum(p.stock)],
              ].map(([label, fn, highFn]) => (
                <tr key={label as string} className="hover:bg-muted/20">
                  <td className="p-3 text-xs text-muted-foreground font-medium">{label as string}</td>
                  {products.map((p, i) => {
                    const val = (fn as Function)(p);
                    const highlight = highFn ? (highFn as Function)(i) : false;
                    return (
                      <td key={i} className={`p-3 ${p.error ? "text-muted-foreground/40" : ""} ${highlight ? "bg-green-500/5 text-green-600 font-medium" : ""}`}>
                        {val}
                        {highlight && <span className="ml-1 text-[10px] text-green-500">最佳</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <FavoritePicker open={showPicker} onClose={() => setShowPicker(false)}
        onSelect={ids => setIds(ids.map(String))} multiple maxSelect={5} />
    </div>
  );
}
