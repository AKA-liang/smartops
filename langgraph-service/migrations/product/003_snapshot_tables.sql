-- Local mysql-readonly snapshot tables for cloud-first/local-fallback product reads.
-- Apply this to the local ecommerce database, not the Agent DB.

CREATE TABLE IF NOT EXISTS seller_snapshot (
  id BIGINT PRIMARY KEY,
  product_id VARCHAR(128),
  product_name VARCHAR(512),
  sub_product_name VARCHAR(512),
  category_name VARCHAR(128),
  shop_name VARCHAR(256),
  shop_id BIGINT,
  product_online TINYINT DEFAULT 0,
  deleted TINYINT DEFAULT 0,
  product_price BIGINT,
  highest_price BIGINT,
  lowest_price BIGINT,
  cos_fee BIGINT,
  product_stock_num BIGINT,
  commission_rate VARCHAR(32),
  common_commission_rate VARCHAR(32),
  service_rate VARCHAR(32),
  sales BIGINT,
  payment_num INT,
  payment_amount BIGINT,
  settlement_num INT,
  settlement_amount BIGINT,
  dsr VARCHAR(32),
  logistics_info VARCHAR(512),
  product_img VARCHAR(1024),
  activity_name VARCHAR(256),
  free_sample TINYINT DEFAULT 0,
  free_sample_condition VARCHAR(256),
  data_from VARCHAR(32),
  update_time DATETIME,
  create_time DATETIME,
  synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_update_time (update_time),
  INDEX idx_product_online (product_online),
  INDEX idx_deleted (deleted),
  INDEX idx_category_name (category_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS detail_snapshot (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  product_id VARCHAR(128) NOT NULL,
  base_info JSON,
  shop_info JSON,
  brand_info JSON,
  comment_info JSON,
  promotion_info JSON,
  coupon_info JSON,
  presell_info JSON,
  rights_info JSON,
  logistics_info JSON,
  month_sale_data JSON,
  update_time DATETIME,
  synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_product_id (product_id),
  INDEX idx_update_time (update_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS sku_snapshot (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  seller_id BIGINT NOT NULL,
  product_id VARCHAR(128),
  sku JSON,
  price BIGINT,
  stock INT,
  status TINYINT DEFAULT 1,
  update_time DATETIME,
  synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_seller_id (seller_id),
  INDEX idx_product_id (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- sku_snapshot 同步使用 staging table + RENAME TABLE 原子替换：
-- 1. 创建 sku_snapshot_next 写入全量数据
-- 2. RENAME TABLE sku_snapshot TO sku_snapshot_prev, sku_snapshot_next TO sku_snapshot
-- 3. DROP TABLE IF EXISTS sku_snapshot_prev
-- 失败时旧 sku_snapshot 完整保留，不添加 UNIQUE(seller_id, product_id)，
-- 因为云端 sku 表可能同一商品多行。
