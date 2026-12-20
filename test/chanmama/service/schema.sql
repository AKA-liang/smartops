"""
Chanmama 数据服务 — MySQL Schema

写入主项目已有的 ecommerce 库（127.0.0.1:3307），
员工通过 Next.js 直接读本地 MySQL，不经过 API。
"""
from pathlib import Path

# 兼容：既可独立运行，也可被 service 包导入
SQL_DIR = Path(__file__).parent

SCHEMA_SQL = """
-- 0. Daily serial pipeline run state
CREATE TABLE IF NOT EXISTS chanmama_pipeline_run (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    target_date          DATE NOT NULL,
    trigger_type         VARCHAR(32) NOT NULL DEFAULT 'manual',
    mode                 VARCHAR(32) NOT NULL DEFAULT 'safe',
    status               VARCHAR(32) NOT NULL DEFAULT 'running',
    current_step         VARCHAR(64) DEFAULT '',
    cooldown_active      INT DEFAULT 0,
    cooldown_reason      VARCHAR(500) DEFAULT '',
    cooldown_until       DATETIME NULL,
    error_msg            TEXT,
    started_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at          DATETIME NULL,
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at           DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_pipeline_target (target_date, status),
    INDEX idx_pipeline_started (started_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Chanmama daily serial pipeline runs';

CREATE TABLE IF NOT EXISTS chanmama_pipeline_step (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    run_id              BIGINT NOT NULL,
    step_name           VARCHAR(64) NOT NULL,
    status              VARCHAR(32) NOT NULL DEFAULT 'pending',
    items_fetched       INT DEFAULT 0,
    items_saved         INT DEFAULT 0,
    result_json         JSON,
    error_msg           TEXT,
    started_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at         DATETIME NULL,
    duration_ms         INT DEFAULT 0,

    INDEX idx_pipeline_step_run (run_id, step_name),
    INDEX idx_pipeline_step_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Chanmama daily serial pipeline steps';

-- ============================================================
-- 蝉妈妈数据表 — 写入 ecommerce 库
-- ============================================================

-- 1. 每日品类热销榜（核心表）
CREATE TABLE IF NOT EXISTS chanmama_product_rank (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    rank_date       DATE NOT NULL COMMENT '排名日期（昨日）',
    category        VARCHAR(32) NOT NULL COMMENT '品类名',
    `rank`          INT NOT NULL COMMENT '排名 1-100',
    promotion_id    VARCHAR(32) NOT NULL COMMENT '商品推广ID',
    title           VARCHAR(500) DEFAULT '' COMMENT '商品标题',
    image_url       VARCHAR(500) DEFAULT '' COMMENT '商品图',
    day30_amount    DECIMAL(14,2) DEFAULT 0 COMMENT '30天销售额',
    day30_volume    INT DEFAULT 0 COMMENT '30天销量',
    day_amount      DECIMAL(14,2) DEFAULT 0 COMMENT '昨日销售额',
    day_volume      INT DEFAULT 0 COMMENT '昨日销量',
    total_sales     INT DEFAULT 0 COMMENT '总销量',
    price           DECIMAL(10,2) DEFAULT 0 COMMENT '售价',
    market_price    INT DEFAULT 0 COMMENT '市场价（分）',
    shop_name       VARCHAR(200) DEFAULT '' COMMENT '店铺名',
    shop_id         VARCHAR(32) DEFAULT '' COMMENT '店铺ID',
    brand_name      VARCHAR(100) DEFAULT '' COMMENT '品牌名',
    good_comment_rate INT DEFAULT 0 COMMENT '好评率',
    aweme_count_30  INT DEFAULT 0 COMMENT '30天关联视频数',
    live_count_30   INT DEFAULT 0 COMMENT '30天关联直播数',
    author_count_30 INT DEFAULT 0 COMMENT '30天带货达人数',
    v11_category    VARCHAR(100) DEFAULT '' COMMENT 'V11品类',
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_date_cat_pid (rank_date, category, promotion_id),
    INDEX idx_date_cat (rank_date, category),
    INDEX idx_date_amt (rank_date, day30_amount DESC),
    INDEX idx_promotion (promotion_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='每日品类热销榜';


-- 2. 商品基础信息（从 /v1/product/detail 获取，按 promotion_id 去重）
CREATE TABLE IF NOT EXISTS chanmama_product (
    promotion_id    VARCHAR(32) PRIMARY KEY COMMENT '商品推广ID',
    title           VARCHAR(500) DEFAULT '' COMMENT '商品标题',
    image_url       VARCHAR(500) DEFAULT '' COMMENT '主图',
    product_id      VARCHAR(32) DEFAULT '' COMMENT '商品ID',
    dy_promotion_id VARCHAR(32) DEFAULT '' COMMENT '抖音推广ID',
    price           DECIMAL(10,2) DEFAULT 0 COMMENT '售价',
    market_price    INT DEFAULT 0 COMMENT '市场价（分）',
    discount_price  DECIMAL(10,2) DEFAULT 0 COMMENT '折后价',

    shop_id         VARCHAR(32) DEFAULT '' COMMENT '店铺ID',
    shop_name       VARCHAR(200) DEFAULT '' COMMENT '店铺名',
    brand_name      VARCHAR(100) DEFAULT '' COMMENT '品牌名',
    brand_code      VARCHAR(32) DEFAULT '' COMMENT '品牌编码',

    sales           INT DEFAULT 0 COMMENT '总销量',
    sales_inc       INT DEFAULT 0 COMMENT '日增销量',
    volume_365      INT DEFAULT 0 COMMENT '年销量',
    amount_365      DECIMAL(16,4) DEFAULT 0 COMMENT '年销售额',
    volume_90       INT DEFAULT 0 COMMENT '90天销量',

    day30_amount    DECIMAL(14,2) DEFAULT 0 COMMENT '30天销售额',
    day30_volume    INT DEFAULT 0 COMMENT '30天销量',
    day30_order     INT DEFAULT 0 COMMENT '30天订单数',
    day30_aweme_cnt INT DEFAULT 0 COMMENT '30天视频数',
    day30_live_cnt  INT DEFAULT 0 COMMENT '30天直播数',
    day30_author_cnt INT DEFAULT 0 COMMENT '30天达人带货数',

    day7_amount     DECIMAL(14,2) DEFAULT 0 COMMENT '7天销售额',
    day7_volume     INT DEFAULT 0 COMMENT '7天销量',

    day_amount      DECIMAL(14,2) DEFAULT 0 COMMENT '昨日销售额',
    day_volume      INT DEFAULT 0 COMMENT '昨日销量',

    good_comment_rate INT DEFAULT 0 COMMENT '好评率',
    product_rate    DECIMAL(6,4) DEFAULT 0 COMMENT '商品分',
    shop_score      DECIMAL(3,1) DEFAULT 0 COMMENT '店铺评分',
    post_fee        INT DEFAULT 0 COMMENT '邮费',

    platform        VARCHAR(20) DEFAULT '' COMMENT '平台（小店/京东等）',
    v11_category    VARCHAR(100) DEFAULT '' COMMENT 'V11品类',
    v11_cat_level   VARCHAR(10) DEFAULT '' COMMENT '品类层级',

    raw_json        JSON COMMENT '原始响应',
    first_seen_at   DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '首次发现',
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_shop (shop_id),
    INDEX idx_brand (brand_name),
    INDEX idx_day30_amt (day30_amount DESC),
    INDEX idx_v11_cat (v11_category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈商品信息';


-- 3. 店铺信息（从 /v2/shop/search 获取）
CREATE TABLE IF NOT EXISTS chanmama_shop (
    shop_id         VARCHAR(32) PRIMARY KEY COMMENT '店铺ID',
    shop_name       VARCHAR(200) DEFAULT '' COMMENT '店铺名',
    shop_icon       VARCHAR(500) DEFAULT '' COMMENT '店铺图标',
    shop_type       INT DEFAULT 0 COMMENT '店铺类型',
    shop_tel        VARCHAR(20) DEFAULT '' COMMENT '店铺电话',
    shop_url        VARCHAR(300) DEFAULT '' COMMENT '店铺链接',

    main_category   VARCHAR(32) DEFAULT '' COMMENT '主营品类ID',
    category_per    JSON COMMENT '品类占比',
    brand_tag       VARCHAR(100) DEFAULT '' COMMENT '品牌标签',
    guarantee_brand VARCHAR(50) DEFAULT '' COMMENT '担保品牌',
    global_purchase TINYINT DEFAULT 0 COMMENT '是否全球购',

    -- GMV
    amount_text     VARCHAR(20) DEFAULT '' COMMENT '销售额（文本）',
    amount_cmm      DECIMAL(16,4) DEFAULT 0 COMMENT '销售额数值',
    amount_30_text  VARCHAR(20) DEFAULT '' COMMENT '30天销售额文本',
    amount_30_cmm   DECIMAL(16,4) DEFAULT 0 COMMENT '30天销售额数值',
    amount_7_cmm    DECIMAL(16,4) DEFAULT 0 COMMENT '7天销售额数值',
    amount_1_cmm    DECIMAL(16,4) DEFAULT 0 COMMENT '昨日销售额数值',

    -- 销量
    volume_text     VARCHAR(20) DEFAULT '' COMMENT '销量文本',
    volume_cmm      DECIMAL(16,4) DEFAULT 0 COMMENT '销量数值',
    volume_30_text  VARCHAR(20) DEFAULT '' COMMENT '30天销量文本',
    volume_30_cmm   DECIMAL(16,4) DEFAULT 0 COMMENT '30天销量数值',

    -- 商品/达人/视频/直播
    product_num     INT DEFAULT 0 COMMENT '商品数',
    product_num_30  INT DEFAULT 0 COMMENT '30天商品数',
    product_num_7   INT DEFAULT 0 COMMENT '7天商品数',
    author_count    INT DEFAULT 0 COMMENT '达人数',
    author_count_30 INT DEFAULT 0 COMMENT '30天达人数',
    aweme_count     INT DEFAULT 0 COMMENT '视频数',
    aweme_count_30  INT DEFAULT 0 COMMENT '30天视频数',
    live_count      INT DEFAULT 0 COMMENT '直播数',
    live_count_30   INT DEFAULT 0 COMMENT '30天直播数',

    avg_price       DECIMAL(10,2) DEFAULT 0 COMMENT '均价',
    avg_commission  DECIMAL(5,2) DEFAULT 0 COMMENT '平均佣金率',
    avg_conversion  DECIMAL(8,4) DEFAULT 0 COMMENT '平均转化率',
    per_order_price DECIMAL(10,2) DEFAULT 0 COMMENT '客单价',
    expr_score      DECIMAL(3,1) DEFAULT 0 COMMENT '体验分',

    raw_json        JSON COMMENT '原始响应',
    first_seen_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_name (shop_name),
    INDEX idx_amount_30 (amount_30_cmm DESC),
    INDEX idx_author_cnt (author_count_30 DESC),
    INDEX idx_main_cat (main_category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈店铺信息';


-- 4. 同步日志
CREATE TABLE IF NOT EXISTS chanmama_sync_log (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    task            VARCHAR(64) NOT NULL COMMENT '任务名（product_rank/shop_search/daren_search）',
    category        VARCHAR(32) DEFAULT '' COMMENT '品类（如有）',
    keyword         VARCHAR(64) DEFAULT '' COMMENT '搜索关键词（如有）',
    status          VARCHAR(16) NOT NULL DEFAULT 'running' COMMENT 'running/success/error',
    items_fetched   INT DEFAULT 0 COMMENT '获取数',
    items_saved     INT DEFAULT 0 COMMENT '入库数',
    error_msg       TEXT COMMENT '错误信息',
    duration_ms     INT DEFAULT 0 COMMENT '耗时（毫秒）',
    started_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at     DATETIME
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈同步日志';


-- 5. 视频信息
CREATE TABLE IF NOT EXISTS chanmama_aweme (
    aweme_id        VARCHAR(32) PRIMARY KEY,
    title           VARCHAR(1000) DEFAULT '' COMMENT '视频标题',
    cover           TEXT COMMENT '封面',
    author_id       VARCHAR(32) DEFAULT '' COMMENT '达人ID',
    author_nickname VARCHAR(100) DEFAULT '' COMMENT '达人昵称',
    like_count      BIGINT DEFAULT 0,
    comment_count   BIGINT DEFAULT 0,
    share_count     BIGINT DEFAULT 0,
    collect_count   BIGINT DEFAULT 0,
    play_count      BIGINT DEFAULT 0,
    duration        INT DEFAULT 0 COMMENT '时长（秒）',
    product_promotion_id VARCHAR(32) DEFAULT '' COMMENT '关联商品',
    product_title   VARCHAR(500) DEFAULT '',
    raw_json        JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_author (author_id),
    INDEX idx_product (product_promotion_id),
    INDEX idx_like (like_count DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈视频信息';


CREATE TABLE IF NOT EXISTS chanmama_aweme_rank (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    rank_date           DATE NOT NULL COMMENT '榜单日期',
    category_group      VARCHAR(32) NOT NULL COMMENT '业务分组，非官方二级分类',
    category_source     VARCHAR(32) NOT NULL DEFAULT 'keyword' COMMENT 'keyword/product_rank/manual_map',
    category_confidence DECIMAL(4,2) NOT NULL DEFAULT 0 COMMENT '分类置信度',
    category_version    VARCHAR(32) NOT NULL DEFAULT 'business_group_v1',
    `rank`              INT NOT NULL COMMENT '分组内排名',
    aweme_id            VARCHAR(32) NOT NULL,
    title               VARCHAR(1000) DEFAULT '',
    cover               TEXT,
    author_id           VARCHAR(32) DEFAULT '',
    author_nickname     VARCHAR(100) DEFAULT '',
    like_count          BIGINT DEFAULT 0,
    comment_count       BIGINT DEFAULT 0,
    share_count         BIGINT DEFAULT 0,
    collect_count       BIGINT DEFAULT 0,
    play_count          BIGINT DEFAULT 0,
    duration            INT DEFAULT 0,
    product_promotion_id VARCHAR(32) DEFAULT '',
    product_title       VARCHAR(500) DEFAULT '',
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_ar_date_group_aweme (rank_date, category_group, aweme_id),
    INDEX idx_ar_date_group (rank_date, category_group),
    INDEX idx_ar_date_like (rank_date, like_count DESC),
    INDEX idx_ar_product (product_promotion_id),
    INDEX idx_ar_author (author_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈爆款视频每日业务分组榜';


-- 6. 达人信息
CREATE TABLE IF NOT EXISTS chanmama_daren (
    author_id       VARCHAR(32) PRIMARY KEY COMMENT '达人ID',
    nickname        VARCHAR(100) DEFAULT '' COMMENT '昵称',
    avatar          VARCHAR(500) DEFAULT '' COMMENT '头像',
    follower_count  INT DEFAULT 0 COMMENT '粉丝数',
    follower_incr   INT DEFAULT 0 COMMENT '粉丝增量',

    -- GMV/销量
    gmv_30_text     VARCHAR(20) DEFAULT '' COMMENT '30天GMV文本',
    gmv_30_num      DECIMAL(16,4) DEFAULT 0 COMMENT '30天GMV数值',
    volume_30_text  VARCHAR(20) DEFAULT '' COMMENT '30天销量文本',
    volume_30_num   DECIMAL(16,4) DEFAULT 0 COMMENT '30天销量数值',

    -- 直播
    live_count_30   INT DEFAULT 0 COMMENT '30天直播数',
    live_avg_uv     INT DEFAULT 0 COMMENT '直播平均UV',
    live_pv_medium  INT DEFAULT 0 COMMENT '直播PV中位数',
    live_room_id    VARCHAR(32) DEFAULT '' COMMENT '直播房间ID',
    live_rate_text  VARCHAR(20) DEFAULT '' COMMENT '直播率文本',

    -- 短视频
    aweme_count_30  INT DEFAULT 0 COMMENT '30天视频数',
    aweme_avg_play  INT DEFAULT 0 COMMENT '视频平均播放',
    aweme_avg_like  INT DEFAULT 0 COMMENT '视频平均点赞',

    -- 带货
    bring_products  INT DEFAULT 0 COMMENT '是否带货',
    product_count   INT DEFAULT 0 COMMENT '商品数',
    shop_count      INT DEFAULT 0 COMMENT '店铺数',
    bring_price_min DECIMAL(10,2) DEFAULT 0 COMMENT '带货最低价',
    bring_price_max DECIMAL(10,2) DEFAULT 0 COMMENT '带货最高价',

    -- 分类/地域
    v6_category     VARCHAR(100) DEFAULT '' COMMENT 'V6品类',
    v7_category     VARCHAR(100) DEFAULT '' COMMENT 'V7品类',
    v11_category    VARCHAR(100) DEFAULT '' COMMENT 'V11品类',
    city            VARCHAR(50) DEFAULT '' COMMENT '城市',
    province        VARCHAR(50) DEFAULT '' COMMENT '省份',

    -- 元数据
    author_type     INT DEFAULT 0 COMMENT '达人类型',
    raw_json        JSON COMMENT '原始响应',
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_d_follower (follower_count DESC),
    INDEX idx_d_gmv (gmv_30_num DESC),
    INDEX idx_d_v6cat (v6_category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈达人信息';


CREATE TABLE IF NOT EXISTS chanmama_daren_snapshot (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    rank_date           DATE NOT NULL,
    category_group      VARCHAR(32) NOT NULL DEFAULT '',
    category_source     VARCHAR(32) NOT NULL DEFAULT 'star_category',
    category_confidence DECIMAL(4,2) NOT NULL DEFAULT 0,
    category_version    VARCHAR(32) NOT NULL DEFAULT 'official_star_v1',
    `rank`              INT NOT NULL DEFAULT 0,
    author_id           VARCHAR(32) NOT NULL,
    nickname            VARCHAR(100) DEFAULT '',
    follower_count      INT DEFAULT 0,
    follower_incr       INT DEFAULT 0,
    gmv_30_num          DECIMAL(16,4) DEFAULT 0,
    volume_30_num       DECIMAL(16,4) DEFAULT 0,
    live_count_30       INT DEFAULT 0,
    aweme_count_30      INT DEFAULT 0,
    product_count       INT DEFAULT 0,
    shop_count          INT DEFAULT 0,
    live_amount_30      DECIMAL(16,4) DEFAULT 0,
    live_volume_30      DECIMAL(16,4) DEFAULT 0,
    aweme_amount_30     DECIMAL(16,4) DEFAULT 0,
    aweme_volume_30     DECIMAL(16,4) DEFAULT 0,
    main_sale_category  VARCHAR(100) DEFAULT '',
    raw_json            JSON,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_ds_date_group_author (rank_date, category_group, author_id),
    INDEX idx_ds_date_group (rank_date, category_group),
    INDEX idx_ds_gmv (rank_date, gmv_30_num DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈达人每日趋势快照';


-- 7. 店铺每日业务分组榜
CREATE TABLE IF NOT EXISTS chanmama_shop_rank (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    rank_date           DATE NOT NULL COMMENT '榜单日期',
    category_group      VARCHAR(32) NOT NULL COMMENT '业务分组，非官方二级分类',
    category_source     VARCHAR(32) NOT NULL DEFAULT 'keyword' COMMENT 'keyword/product_rank/manual_map',
    category_confidence DECIMAL(4,2) NOT NULL DEFAULT 0 COMMENT '分类置信度',
    category_version    VARCHAR(32) NOT NULL DEFAULT 'business_group_v1',
    `rank`              INT NOT NULL COMMENT '分组内排名',
    shop_id             VARCHAR(32) NOT NULL,
    shop_name           VARCHAR(200) DEFAULT '',
    shop_icon           VARCHAR(500) DEFAULT '',
    amount_30_cmm       DECIMAL(16,4) DEFAULT 0,
    volume_30_cmm       DECIMAL(16,4) DEFAULT 0,
    product_num         INT DEFAULT 0,
    author_count_30     INT DEFAULT 0,
    aweme_count_30      INT DEFAULT 0,
    live_count_30       INT DEFAULT 0,
    raw_json            JSON,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_sr_date_group_shop (rank_date, category_group, shop_id),
    INDEX idx_sr_date_group (rank_date, category_group),
    INDEX idx_sr_amount (rank_date, amount_30_cmm DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈店铺每日业务分组榜';


-- 7b. 店铺每日干净榜：按 rank_date + shop_id 去重，官方类目用于展示
CREATE TABLE IF NOT EXISTS chanmama_shop_clean_rank (
    id                       BIGINT AUTO_INCREMENT PRIMARY KEY,
    rank_date                DATE NOT NULL COMMENT '榜单日期',
    `rank`                   INT NOT NULL COMMENT '全局去重后排名',
    shop_id                  VARCHAR(32) NOT NULL,
    shop_name                VARCHAR(200) DEFAULT '',
    shop_icon                VARCHAR(500) DEFAULT '',
    official_category_id     VARCHAR(64) DEFAULT '' COMMENT '官方类目 ID 或原始字段值',
    official_category_name   VARCHAR(100) DEFAULT '' COMMENT '官方类目展示名；无映射时显示 ID',
    official_category_share  DECIMAL(6,4) DEFAULT 0,
    matched_business_groups  JSON COMMENT '采集入口业务分组，仅用于追溯',
    category_source          VARCHAR(32) NOT NULL DEFAULT 'keyword',
    category_confidence      DECIMAL(4,2) NOT NULL DEFAULT 0,
    category_version         VARCHAR(32) NOT NULL DEFAULT 'business_group_v1',
    amount_30_cmm            DECIMAL(16,4) DEFAULT 0,
    volume_30_cmm            DECIMAL(16,4) DEFAULT 0,
    product_num              INT DEFAULT 0,
    author_count_30          INT DEFAULT 0,
    aweme_count_30           INT DEFAULT 0,
    live_count_30            INT DEFAULT 0,
    raw_json                 JSON,
    created_at               DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_scr_date_shop (rank_date, shop_id),
    INDEX idx_scr_date_category (rank_date, official_category_id),
    INDEX idx_scr_amount (rank_date, amount_30_cmm DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈店铺每日去重干净榜';


-- 8. 直播间原始信息
CREATE TABLE IF NOT EXISTS chanmama_live_room (
    room_id             VARCHAR(64) PRIMARY KEY COMMENT '直播间ID',
    title               VARCHAR(500) DEFAULT '',
    cover               VARCHAR(500) DEFAULT '',
    author_id           VARCHAR(32) DEFAULT '',
    author_nickname     VARCHAR(100) DEFAULT '',
    shop_id             VARCHAR(32) DEFAULT '',
    shop_name           VARCHAR(200) DEFAULT '',
    start_time          VARCHAR(64) DEFAULT '',
    status              VARCHAR(32) DEFAULT '',
    sales_amount        DECIMAL(16,4) DEFAULT 0,
    sales_volume        BIGINT DEFAULT 0,
    online_count        BIGINT DEFAULT 0,
    raw_json            JSON,
    first_seen_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_lr_author (author_id),
    INDEX idx_lr_shop (shop_id),
    INDEX idx_lr_amount (sales_amount DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈直播间原始信息';


-- 9. 直播每日业务分组榜
CREATE TABLE IF NOT EXISTS chanmama_live_rank (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    rank_date           DATE NOT NULL COMMENT '榜单日期',
    category_group      VARCHAR(32) NOT NULL COMMENT '业务分组，非官方二级分类',
    category_source     VARCHAR(32) NOT NULL DEFAULT 'keyword' COMMENT 'keyword/product_rank/manual_map',
    category_confidence DECIMAL(4,2) NOT NULL DEFAULT 0 COMMENT '分类置信度',
    category_version    VARCHAR(32) NOT NULL DEFAULT 'business_group_v1',
    `rank`              INT NOT NULL COMMENT '分组内排名',
    room_id             VARCHAR(64) NOT NULL,
    title               VARCHAR(500) DEFAULT '',
    author_id           VARCHAR(32) DEFAULT '',
    author_nickname     VARCHAR(100) DEFAULT '',
    shop_id             VARCHAR(32) DEFAULT '',
    shop_name           VARCHAR(200) DEFAULT '',
    sales_amount        DECIMAL(16,4) DEFAULT 0,
    sales_volume        BIGINT DEFAULT 0,
    online_count        BIGINT DEFAULT 0,
    raw_json            JSON,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_lr_date_group_room (rank_date, category_group, room_id),
    INDEX idx_lrank_date_group (rank_date, category_group),
    INDEX idx_lrank_amount (rank_date, sales_amount DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='蝉妈妈直播每日业务分组榜';
"""
