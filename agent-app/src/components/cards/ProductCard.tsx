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

export function ProductListCard({ products }: { products: Product[] }) {
  return (
    <div className="mt-3 space-y-2">
      {products.map((p) => (
        <div key={p.product_id} className="rounded-lg border bg-card p-3 text-sm">
          <div className="flex items-center justify-between">
            <span className="font-medium">{p.product_name}</span>
            <span className={`text-xs px-1.5 py-0.5 rounded ${p.status === "上架" ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-500"}`}>
              {p.status}
            </span>
          </div>
          <div className="mt-1.5 grid grid-cols-3 gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span>平台价: ¥{p.platform_price}</span>
            <span>佣金: {p.commission_rate}%</span>
            <span>月销: {p.sales_volume_30d}</span>
            <span>好评: {p.positive_rate}%</span>
            <span>类目: {p.category}</span>
            <span>地区: {p.supplier_region}</span>
          </div>
        </div>
      ))}
    </div>
  );
}
