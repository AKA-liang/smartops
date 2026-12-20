type Product = {
  product_id: string;
  product_name: string;
  category: string;
  status: string;
  platform_price: number;
  commission_rate: number;
  sales_volume_30d: number;
  positive_rate: number;
  supplier_region: string;
};

type Summary = {
  total: number;
  avg_price: number;
  avg_commission: number;
  online_count: number;
  offline_count: number;
};

export function ProductListCard({ products, summary }: { products: Product[]; summary?: Summary }) {
  return (
    <div className="rounded-lg border bg-card p-4">
      {summary && (
        <div className="mb-3 pb-3 border-b">
          <p className="text-sm font-medium">汇总</p>
          <div className="mt-1.5 grid grid-cols-3 gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span>共 {summary.total} 件</span>
            <span>均价 ¥{summary.avg_price}</span>
            <span>平均佣金 {summary.avg_commission}%</span>
            <span>上架 {summary.online_count} 件</span>
            <span>下架 {summary.offline_count} 件</span>
          </div>
        </div>
      )}
      <div className="space-y-2">
        {products.map((p) => (
          <div key={p.product_id} className="text-sm border-b last:border-0 pb-2 last:pb-0">
            <div className="flex justify-between items-center">
              <span className="font-medium">{p.product_name}</span>
              <span className={`text-xs px-1.5 py-0.5 rounded ${p.status === "上架" ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-500"}`}>
                {p.status}
              </span>
            </div>
            <div className="mt-1 grid grid-cols-3 text-xs text-muted-foreground">
              <span>¥{p.platform_price}</span>
              <span>佣金 {p.commission_rate}%</span>
              <span>月销 {p.sales_volume_30d}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
