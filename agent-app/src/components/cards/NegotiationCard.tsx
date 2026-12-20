type NegotiationData = {
  script: string;
  scenario: string;
  product_count: number;
};

export function NegotiationCard({ data }: { data: NegotiationData }) {
  return (
    <div className="rounded-lg border bg-amber-50 p-4">
      <div className="flex items-center justify-between mb-2">
        <span className="text-sm font-medium text-amber-800">
          谈判参考 - {data.scenario}
        </span>
        <span className="text-xs text-amber-600">参考 {data.product_count} 件商品</span>
      </div>
      <div className="text-sm whitespace-pre-wrap leading-relaxed text-amber-900">
        {data.script}
      </div>
    </div>
  );
}
