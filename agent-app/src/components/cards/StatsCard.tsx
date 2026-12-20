type StatsData = {
  total_count?: number;
  avg_price?: number;
  min_price?: number;
  max_price?: number;
  avg_commission_rate?: number;
  supplier_count?: number;
  online_count?: number;
  offline_count?: number;
  avg_sales_30d?: number;
  avg_positive_rate?: number;
  time_range?: string;
};

export function StatsCard({ stats }: { stats: StatsData }) {
  return (
    <div className="rounded-lg border bg-card p-4">
      <p className="text-sm font-medium mb-2">
        统计数据
        {stats.time_range && (
          <span className="text-xs text-muted-foreground ml-2">({stats.time_range})</span>
        )}
      </p>
      <div className="grid grid-cols-2 gap-3 text-sm">
        {stats.total_count !== undefined && (
          <div>
            <span className="text-muted-foreground text-xs">总量</span>
            <p className="font-medium">{stats.total_count} 件</p>
          </div>
        )}
        {stats.avg_price !== undefined && (
          <div>
            <span className="text-muted-foreground text-xs">均价</span>
            <p className="font-medium">¥{stats.avg_price}</p>
          </div>
        )}
        {stats.min_price !== undefined && stats.max_price !== undefined && (
          <div>
            <span className="text-muted-foreground text-xs">价格区间</span>
            <p className="font-medium">¥{stats.min_price} - ¥{stats.max_price}</p>
          </div>
        )}
        {stats.avg_commission_rate !== undefined && (
          <div>
            <span className="text-muted-foreground text-xs">平均佣金率</span>
            <p className="font-medium">{stats.avg_commission_rate}%</p>
          </div>
        )}
        {stats.supplier_count !== undefined && (
          <div>
            <span className="text-muted-foreground text-xs">供应商数</span>
            <p className="font-medium">{stats.supplier_count} 家</p>
          </div>
        )}
        {stats.online_count !== undefined && stats.offline_count !== undefined && (
          <div>
            <span className="text-muted-foreground text-xs">上架/下架</span>
            <p className="font-medium">{stats.online_count} / {stats.offline_count}</p>
          </div>
        )}
      </div>
    </div>
  );
}
