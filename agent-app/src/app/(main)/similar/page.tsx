"use client";

import { useState, useEffect, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Sparkles, ListTodo, Loader2, ArrowLeft } from "lucide-react";
import { getToken } from "@/lib/auth";
import Link from "next/link";

interface SimilarProduct {
  product_id: string;
  source_row_id?: number;
  product_name: string;
  category: string;
  price: number;
  commission: number;
  sales_30d: number;
  positive_rate: number;
  similarity: number;
  reason: string;
}

function SimilarContent() {
  const searchParams = useSearchParams();
  const idsParam = searchParams.get("ids") || "";
  const [results, setResults] = useState<SimilarProduct[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectionMsg, setSelectionMsg] = useState("");
  const [source, setSource] = useState<{ product_name: string; category_name: string; price: number; commission: number; sales: number; dsr: number; count: number } | null>(null);

  useEffect(() => {
    const ids = idsParam.split(/[,，\s]+/).map((id) => id.trim()).filter(Boolean);
    if (ids.length === 0) return;
    const token = getToken();
    if (!token) return;
    setLoading(true);
    fetch("/api/products/similar", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ product_ids: ids, top_k: 20 }),
    })
      .then(async (r) => {
        if (!r.ok) { const err = await r.json().catch(() => ({})); throw new Error(err.detail || err.error || "查询失败"); }
        return r.json();
      })
      .then((data) => {
        setSource(data.source || null);
        setResults(data.recommendations || []);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [idsParam]);

  const handleAddToSelection = async (p: SimilarProduct) => {
    const token = getToken();
    if (!token) return;
    const r = await fetch("/api/selection", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        productId: p.product_id,
        platformProductId: p.product_id,
        sourceRowId: p.source_row_id,
        productName: p.product_name,
        shopName: "",
        categoryName: p.category,
        priceAtTime: p.price,
        commissionAtTime: p.commission,
        salesAtTime: p.sales_30d,
        imageUrl: null,
        source: "product_sheet",
      }),
    });
    if (!r.ok) return;
    const data = await r.json();
    setSelectionMsg(data?.duplicate ? "该商品已在选品池中，未重复创建" : "已加入选品池");
    setTimeout(() => setSelectionMsg(""), 2400);
  };

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-4">
      <div className="flex items-center gap-3">
        <div className="size-8 rounded-lg bg-gradient-to-br from-purple-400 to-pink-500 flex items-center justify-center">
          <Sparkles className="size-4 text-white" />
        </div>
        <div>
          <h2 className="text-lg font-bold text-foreground">相似商品推荐</h2>
          <p className="text-xs text-muted-foreground">
            {source ? `基于"${source.product_name}"的向量相似度搜索` : "基于 Milvus 向量相似度"}
          </p>
        </div>
        <Link href="/products" className="ml-auto inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-3" /> 返回
        </Link>
        {selectionMsg && (
          <div className="text-xs text-green-500 bg-green-500/10 px-2.5 py-1 rounded-full">
            {selectionMsg}
          </div>
        )}
      </div>

      {loading ? (
        <div className="text-center py-12"><Loader2 className="size-5 animate-spin mx-auto text-muted-foreground" /></div>
      ) : error ? (
        <div className="text-center py-12 text-sm text-red-500">{error}</div>
      ) : results.length === 0 ? (
        <div className="text-center py-12 text-sm text-muted-foreground">暂无相似推荐结果</div>
      ) : (
        <div className="grid grid-cols-1 gap-2">
          {results.map((p) => (
            <div key={p.product_id} className="glass-card rounded-xl p-3 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <Link href={`/products?id=${p.product_id}`} target="_blank" className="text-sm font-medium text-foreground truncate hover:text-primary transition-colors">
                  {p.product_name}
                </Link>
                <div className="flex items-center gap-2 mt-1 flex-wrap">
                  <span className="text-[10px] text-muted-foreground">{p.category}</span>
                  {p.price != null && <span className="text-[10px] text-muted-foreground">&yen;{p.price.toFixed(2)}</span>}
                  {p.commission != null && <span className="text-[10px] text-muted-foreground">{p.commission}% 佣金</span>}
                  <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-purple-500/10 text-purple-600">
                    相似度 {p.similarity.toFixed(2)}
                  </span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-green-500/10 text-green-600">
                    {p.reason}
                  </span>
                </div>
              </div>
              <button
                onClick={() => handleAddToSelection(p)}
                className="shrink-0 inline-flex items-center gap-1 rounded-lg bg-primary/10 hover:bg-primary/20 px-2.5 py-1.5 text-xs font-medium text-primary transition-colors"
              >
                <ListTodo className="size-3" /> 加入选品
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function SimilarPage() {
  return (
    <Suspense fallback={<div className="text-center py-12"><Loader2 className="size-5 animate-spin mx-auto text-muted-foreground" /></div>}>
      <SimilarContent />
    </Suspense>
  );
}
