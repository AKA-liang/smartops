-- ============================================================
-- 只读副本初始化脚本
-- Docker mysql-readonly 容器启动时自动执行
-- ============================================================

-- 1. 创建商品基础表（模拟原平台表结构）
CREATE TABLE IF NOT EXISTS products (
    id              BIGINT PRIMARY KEY AUTO_INCREMENT,
    product_name    VARCHAR(256) NOT NULL,
    category        VARCHAR(128),
    sub_category    VARCHAR(128),
    brand           VARCHAR(128),
    description     TEXT,
    status          VARCHAR(8) DEFAULT '上架',
    cost_price      DECIMAL(12,2),
    list_price      DECIMAL(12,2),
    commission_rate DECIMAL(5,4) DEFAULT 0,
    commission_amount DECIMAL(12,2),
    supplier_name   VARCHAR(256),
    supplier_contact VARCHAR(128),
    supplier_region VARCHAR(64),
    shelf_time      DATETIME,
    off_shelf_time  DATETIME,
    sales_volume_30d INT DEFAULT 0,
    positive_rate   DECIMAL(3,2) DEFAULT 0,
    deleted         TINYINT DEFAULT 0,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_category (category),
    INDEX idx_status (status),
    INDEX idx_price (list_price)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. 创建安全视图（不含 session 变量，脱敏由应用层处理）
CREATE OR REPLACE VIEW v_product_safe AS
SELECT
    id                    AS product_id,
    product_name,
    category,
    sub_category,
    brand,
    description,
    status,
    shelf_time,
    off_shelf_time,
    list_price            AS platform_price,
    commission_rate,
    commission_amount,
    cost_price,
    supplier_contact,
    supplier_name,
    supplier_region,
    sales_volume_30d,
    positive_rate,
    created_at,
    updated_at
FROM products
WHERE deleted = 0;

-- 3. 创建只读账号
CREATE USER IF NOT EXISTS 'agent_readonly'@'%' IDENTIFIED BY 'readonly_pass';
GRANT SELECT ON ecommerce.v_product_safe TO 'agent_readonly'@'%';
GRANT SELECT ON ecommerce.products TO 'agent_readonly'@'%';
FLUSH PRIVILEGES;

-- 4. 插入测试数据
INSERT INTO products (product_name, category, sub_category, brand, description, status, cost_price, list_price, commission_rate, supplier_name, supplier_region, sales_volume_30d, positive_rate) VALUES
('桌面静音小风扇', '小家电', '风扇', '米家', 'USB桌面静音低功耗小风扇，三档风速', '上架', 15.00, 39.00, 0.15, '深圳风品电器', '广东深圳', 1250, 0.96),
('便携折叠风扇', '小家电', '风扇', '奥克斯', '便携折叠充电风扇，4档可调，续航8小时', '上架', 18.00, 49.00, 0.12, '宁波小鹿科技', '浙江宁波', 890, 0.94),
('落地塔扇', '小家电', '风扇', '格力', '静音落地塔扇，遥控定时，70度广角送风', '上架', 85.00, 199.00, 0.18, '格力电器', '广东珠海', 2100, 0.97),
('无叶风扇', '小家电', '风扇', '戴森款', '无叶安全风扇，冷暖两用，空气净化', '上架', 120.00, 299.00, 0.20, '戴森代工', '广东东莞', 560, 0.93),
('迷你手持风扇', '小家电', '风扇', '无名', '迷你手持USB风扇，充电款，3色可选', '下架', 5.00, 19.90, 0.10, '义乌小商品', '浙江义乌', 3200, 0.88),
('5G智能手机', '数码', '手机', '华为', 'Mate 60 Pro 12+512GB', '上架', 4500.00, 6999.00, 0.05, '华为终端', '广东深圳', 8900, 0.98),
('无线蓝牙耳机', '数码', '耳机', '漫步者', '主动降噪 TWS 无线蓝牙耳机', '上架', 89.00, 249.00, 0.10, '漫步者科技', '广东东莞', 4500, 0.95),
('智能手表', '数码', '手表', '小米', 'Xiaomi Watch S3 运动健康智能手表', '上架', 399.00, 799.00, 0.08, '小米科技', '北京', 3200, 0.94);
