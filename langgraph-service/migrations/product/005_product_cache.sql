-- 005_product_cache: 商品详情响应缓存表（ensure schema）
CREATE TABLE IF NOT EXISTS product_cache (
    id BIGINT PRIMARY KEY,
    data_json JSON NOT NULL,
    source_synced_at DATETIME COMMENT '对应 seller_snapshot.synced_at',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
