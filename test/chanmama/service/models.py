"""
SQLAlchemy 模型 — 映射 chanmama_* 表到 ecommerce 库
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Column, Integer, BigInteger, String, Text, Date, DateTime,
    DECIMAL, JSON, Index, UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ProductRank(Base):
    __tablename__ = "chanmama_product_rank"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rank_date: Mapped[date] = mapped_column(Date, nullable=False, comment="排名日期")
    category: Mapped[str] = mapped_column(String(32), nullable=False, comment="品类")
    rank: Mapped[int] = mapped_column(Integer, nullable=False, comment="排名")
    promotion_id: Mapped[str] = mapped_column(String(32), nullable=False, comment="推广ID")
    title: Mapped[str] = mapped_column(String(500), default="")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    day30_amount: Mapped[Decimal] = mapped_column(DECIMAL(14, 2), default=0)
    day30_volume: Mapped[int] = mapped_column(Integer, default=0)
    day_amount: Mapped[Decimal] = mapped_column(DECIMAL(14, 2), default=0)
    day_volume: Mapped[int] = mapped_column(Integer, default=0)
    total_sales: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    market_price: Mapped[int] = mapped_column(Integer, default=0)
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    shop_id: Mapped[str] = mapped_column(String(32), default="")
    brand_name: Mapped[str] = mapped_column(String(100), default="")
    good_comment_rate: Mapped[int] = mapped_column(Integer, default=0)
    aweme_count_30: Mapped[int] = mapped_column(Integer, default=0)
    live_count_30: Mapped[int] = mapped_column(Integer, default=0)
    author_count_30: Mapped[int] = mapped_column(Integer, default=0)
    v11_category: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("rank_date", "category", "promotion_id", name="uk_date_cat_pid"),
        Index("idx_pr_date_cat", "rank_date", "category"),
        Index("idx_pr_date_amt", "rank_date", "day30_amount"),
    )


class Product(Base):
    __tablename__ = "chanmama_product"

    promotion_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    product_id: Mapped[str] = mapped_column(String(32), default="")
    dy_promotion_id: Mapped[str] = mapped_column(String(32), default="")
    price: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    market_price: Mapped[int] = mapped_column(Integer, default=0)
    discount_price: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    shop_id: Mapped[str] = mapped_column(String(32), default="")
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    brand_name: Mapped[str] = mapped_column(String(100), default="")
    brand_code: Mapped[str] = mapped_column(String(32), default="")
    sales: Mapped[int] = mapped_column(Integer, default=0)
    sales_inc: Mapped[int] = mapped_column(Integer, default=0)
    volume_365: Mapped[int] = mapped_column(Integer, default=0)
    amount_365: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_90: Mapped[int] = mapped_column(Integer, default=0)
    day30_amount: Mapped[Decimal] = mapped_column(DECIMAL(14, 2), default=0)
    day30_volume: Mapped[int] = mapped_column(Integer, default=0)
    day30_order: Mapped[int] = mapped_column(Integer, default=0)
    day30_aweme_cnt: Mapped[int] = mapped_column(Integer, default=0)
    day30_live_cnt: Mapped[int] = mapped_column(Integer, default=0)
    day30_author_cnt: Mapped[int] = mapped_column(Integer, default=0)
    day7_amount: Mapped[Decimal] = mapped_column(DECIMAL(14, 2), default=0)
    day7_volume: Mapped[int] = mapped_column(Integer, default=0)
    day_amount: Mapped[Decimal] = mapped_column(DECIMAL(14, 2), default=0)
    day_volume: Mapped[int] = mapped_column(Integer, default=0)
    good_comment_rate: Mapped[int] = mapped_column(Integer, default=0)
    product_rate: Mapped[Decimal] = mapped_column(DECIMAL(6, 4), default=0)
    shop_score: Mapped[Decimal] = mapped_column(DECIMAL(3, 1), default=0)
    post_fee: Mapped[int] = mapped_column(Integer, default=0)
    platform: Mapped[str] = mapped_column(String(20), default="")
    v11_category: Mapped[str] = mapped_column(String(100), default="")
    v11_cat_level: Mapped[str] = mapped_column(String(10), default="")
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index("idx_p_shop", "shop_id"),
        Index("idx_p_brand", "brand_name"),
        Index("idx_p_day30_amt", "day30_amount"),
    )


class Shop(Base):
    __tablename__ = "chanmama_shop"

    shop_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    shop_icon: Mapped[str] = mapped_column(String(500), default="")
    shop_type: Mapped[int] = mapped_column(Integer, default=0)
    shop_tel: Mapped[str] = mapped_column(String(20), default="")
    shop_url: Mapped[str] = mapped_column(String(300), default="")
    main_category: Mapped[str] = mapped_column(String(32), default="")
    category_per: Mapped[Optional[dict]] = mapped_column(JSON)
    brand_tag: Mapped[str] = mapped_column(String(100), default="")
    guarantee_brand: Mapped[str] = mapped_column(String(50), default="")
    global_purchase: Mapped[int] = mapped_column(Integer, default=0)
    amount_text: Mapped[str] = mapped_column(String(20), default="")
    amount_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    amount_30_text: Mapped[str] = mapped_column(String(20), default="")
    amount_30_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    amount_7_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    amount_1_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_text: Mapped[str] = mapped_column(String(20), default="")
    volume_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_30_text: Mapped[str] = mapped_column(String(20), default="")
    volume_30_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    product_num: Mapped[int] = mapped_column(Integer, default=0)
    product_num_30: Mapped[int] = mapped_column(Integer, default=0)
    product_num_7: Mapped[int] = mapped_column(Integer, default=0)
    author_count: Mapped[int] = mapped_column(Integer, default=0)
    author_count_30: Mapped[int] = mapped_column(Integer, default=0)
    aweme_count: Mapped[int] = mapped_column(Integer, default=0)
    aweme_count_30: Mapped[int] = mapped_column(Integer, default=0)
    live_count: Mapped[int] = mapped_column(Integer, default=0)
    live_count_30: Mapped[int] = mapped_column(Integer, default=0)
    avg_price: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    avg_commission: Mapped[Decimal] = mapped_column(DECIMAL(5, 2), default=0)
    avg_conversion: Mapped[Decimal] = mapped_column(DECIMAL(8, 4), default=0)
    per_order_price: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    expr_score: Mapped[Decimal] = mapped_column(DECIMAL(3, 1), default=0)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index("idx_s_name", "shop_name"),
        Index("idx_s_amount_30", "amount_30_cmm"),
        Index("idx_s_author", "author_count_30"),
    )


class SyncLog(Base):
    __tablename__ = "chanmama_sync_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="")
    keyword: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="running")
    items_fetched: Mapped[int] = mapped_column(Integer, default=0)
    items_saved: Mapped[int] = mapped_column(Integer, default=0)
    error_msg: Mapped[Optional[str]] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class PipelineRun(Base):
    __tablename__ = "chanmama_pipeline_run"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="safe")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    current_step: Mapped[str] = mapped_column(String(64), default="")
    cooldown_active: Mapped[int] = mapped_column(Integer, default=0)
    cooldown_reason: Mapped[str] = mapped_column(String(500), default="")
    cooldown_until: Mapped[Optional[datetime]] = mapped_column(DateTime)
    error_msg: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index("idx_pipeline_target", "target_date", "status"),
        Index("idx_pipeline_started", "started_at"),
    )


class PipelineStep(Base):
    __tablename__ = "chanmama_pipeline_step"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    step_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    items_fetched: Mapped[int] = mapped_column(Integer, default=0)
    items_saved: Mapped[int] = mapped_column(Integer, default=0)
    result_json: Mapped[Optional[dict]] = mapped_column(JSON)
    error_msg: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        Index("idx_pipeline_step_run", "run_id", "step_name"),
        Index("idx_pipeline_step_status", "status"),
    )


class Daren(Base):
    __tablename__ = "chanmama_daren"

    author_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    nickname: Mapped[str] = mapped_column(String(100), default="")
    avatar: Mapped[str] = mapped_column(String(500), default="")
    follower_count: Mapped[int] = mapped_column(Integer, default=0)
    follower_incr: Mapped[int] = mapped_column(Integer, default=0)
    gmv_30_text: Mapped[str] = mapped_column(String(20), default="")
    gmv_30_num: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_30_text: Mapped[str] = mapped_column(String(20), default="")
    volume_30_num: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    live_count_30: Mapped[int] = mapped_column(Integer, default=0)
    live_avg_uv: Mapped[int] = mapped_column(Integer, default=0)
    live_pv_medium: Mapped[int] = mapped_column(Integer, default=0)
    live_room_id: Mapped[str] = mapped_column(String(32), default="")
    live_rate_text: Mapped[str] = mapped_column(String(20), default="")
    aweme_count_30: Mapped[int] = mapped_column(Integer, default=0)
    aweme_avg_play: Mapped[int] = mapped_column(Integer, default=0)
    aweme_avg_like: Mapped[int] = mapped_column(Integer, default=0)
    bring_products: Mapped[int] = mapped_column(Integer, default=0)
    product_count: Mapped[int] = mapped_column(Integer, default=0)
    shop_count: Mapped[int] = mapped_column(Integer, default=0)
    bring_price_min: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    bring_price_max: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), default=0)
    v6_category: Mapped[str] = mapped_column(String(100), default="")
    v7_category: Mapped[str] = mapped_column(String(100), default="")
    v11_category: Mapped[str] = mapped_column(String(100), default="")
    city: Mapped[str] = mapped_column(String(50), default="")
    province: Mapped[str] = mapped_column(String(50), default="")
    author_type: Mapped[int] = mapped_column(Integer, default=0)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index("idx_d_follower", "follower_count"),
        Index("idx_d_gmv", "gmv_30_num"),
        Index("idx_d_v6cat", "v6_category"),
    )


class DarenSnapshot(Base):
    __tablename__ = "chanmama_daren_snapshot"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rank_date: Mapped[date] = mapped_column(Date, nullable=False)
    category_group: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    category_source: Mapped[str] = mapped_column(String(32), nullable=False, default="star_category")
    category_confidence: Mapped[Decimal] = mapped_column(DECIMAL(4, 2), nullable=False, default=0)
    category_version: Mapped[str] = mapped_column(String(32), nullable=False, default="official_star_v1")
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    author_id: Mapped[str] = mapped_column(String(32), nullable=False)
    nickname: Mapped[str] = mapped_column(String(100), default="")
    follower_count: Mapped[int] = mapped_column(Integer, default=0)
    follower_incr: Mapped[int] = mapped_column(Integer, default=0)
    gmv_30_num: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_30_num: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    live_count_30: Mapped[int] = mapped_column(Integer, default=0)
    aweme_count_30: Mapped[int] = mapped_column(Integer, default=0)
    product_count: Mapped[int] = mapped_column(Integer, default=0)
    shop_count: Mapped[int] = mapped_column(Integer, default=0)
    live_amount_30: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    live_volume_30: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    aweme_amount_30: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    aweme_volume_30: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    main_sale_category: Mapped[str] = mapped_column(String(100), default="")
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("rank_date", "category_group", "author_id", name="uk_ds_date_group_author"),
        Index("idx_ds_date_group", "rank_date", "category_group"),
        Index("idx_ds_gmv", "rank_date", "gmv_30_num"),
    )


class Aweme(Base):
    __tablename__ = "chanmama_aweme"

    aweme_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(1000), default="")
    cover: Mapped[str] = mapped_column(Text, default="")
    author_id: Mapped[str] = mapped_column(String(32), default="")
    author_nickname: Mapped[str] = mapped_column(String(100), default="")
    like_count: Mapped[int] = mapped_column(BigInteger, default=0)
    comment_count: Mapped[int] = mapped_column(BigInteger, default=0)
    share_count: Mapped[int] = mapped_column(BigInteger, default=0)
    collect_count: Mapped[int] = mapped_column(BigInteger, default=0)
    play_count: Mapped[int] = mapped_column(BigInteger, default=0)
    duration: Mapped[int] = mapped_column(Integer, default=0)
    product_promotion_id: Mapped[str] = mapped_column(String(32), default="")
    product_title: Mapped[str] = mapped_column(String(500), default="")
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("idx_a_author", "author_id"),
        Index("idx_a_product", "product_promotion_id"),
    )


class AwemeRank(Base):
    __tablename__ = "chanmama_aweme_rank"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rank_date: Mapped[date] = mapped_column(Date, nullable=False)
    category_group: Mapped[str] = mapped_column(String(32), nullable=False)
    category_source: Mapped[str] = mapped_column(String(32), nullable=False, default="keyword")
    category_confidence: Mapped[Decimal] = mapped_column(DECIMAL(4, 2), nullable=False, default=0)
    category_version: Mapped[str] = mapped_column(String(32), nullable=False, default="business_group_v1")
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    aweme_id: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(1000), default="")
    cover: Mapped[str] = mapped_column(Text, default="")
    author_id: Mapped[str] = mapped_column(String(32), default="")
    author_nickname: Mapped[str] = mapped_column(String(100), default="")
    like_count: Mapped[int] = mapped_column(BigInteger, default=0)
    comment_count: Mapped[int] = mapped_column(BigInteger, default=0)
    share_count: Mapped[int] = mapped_column(BigInteger, default=0)
    collect_count: Mapped[int] = mapped_column(BigInteger, default=0)
    play_count: Mapped[int] = mapped_column(BigInteger, default=0)
    duration: Mapped[int] = mapped_column(Integer, default=0)
    product_promotion_id: Mapped[str] = mapped_column(String(32), default="")
    product_title: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("rank_date", "category_group", "aweme_id", name="uk_ar_date_group_aweme"),
        Index("idx_ar_date_group", "rank_date", "category_group"),
        Index("idx_ar_date_like", "rank_date", "like_count"),
        Index("idx_ar_product", "product_promotion_id"),
        Index("idx_ar_author", "author_id"),
    )


class ShopRank(Base):
    __tablename__ = "chanmama_shop_rank"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rank_date: Mapped[date] = mapped_column(Date, nullable=False)
    category_group: Mapped[str] = mapped_column(String(32), nullable=False)
    category_source: Mapped[str] = mapped_column(String(32), nullable=False, default="keyword")
    category_confidence: Mapped[Decimal] = mapped_column(DECIMAL(4, 2), nullable=False, default=0)
    category_version: Mapped[str] = mapped_column(String(32), nullable=False, default="business_group_v1")
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    shop_id: Mapped[str] = mapped_column(String(32), nullable=False)
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    shop_icon: Mapped[str] = mapped_column(String(500), default="")
    amount_30_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_30_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    product_num: Mapped[int] = mapped_column(Integer, default=0)
    author_count_30: Mapped[int] = mapped_column(Integer, default=0)
    aweme_count_30: Mapped[int] = mapped_column(Integer, default=0)
    live_count_30: Mapped[int] = mapped_column(Integer, default=0)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("rank_date", "category_group", "shop_id", name="uk_sr_date_group_shop"),
        Index("idx_sr_date_group", "rank_date", "category_group"),
        Index("idx_sr_amount", "rank_date", "amount_30_cmm"),
    )


class ShopCleanRank(Base):
    __tablename__ = "chanmama_shop_clean_rank"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rank_date: Mapped[date] = mapped_column(Date, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    shop_id: Mapped[str] = mapped_column(String(32), nullable=False)
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    shop_icon: Mapped[str] = mapped_column(String(500), default="")
    official_category_id: Mapped[str] = mapped_column(String(64), default="")
    official_category_name: Mapped[str] = mapped_column(String(100), default="")
    official_category_share: Mapped[Decimal] = mapped_column(DECIMAL(6, 4), default=0)
    matched_business_groups: Mapped[Optional[list]] = mapped_column(JSON)
    category_source: Mapped[str] = mapped_column(String(32), nullable=False, default="keyword")
    category_confidence: Mapped[Decimal] = mapped_column(DECIMAL(4, 2), nullable=False, default=0)
    category_version: Mapped[str] = mapped_column(String(32), nullable=False, default="business_group_v1")
    amount_30_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    volume_30_cmm: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    product_num: Mapped[int] = mapped_column(Integer, default=0)
    author_count_30: Mapped[int] = mapped_column(Integer, default=0)
    aweme_count_30: Mapped[int] = mapped_column(Integer, default=0)
    live_count_30: Mapped[int] = mapped_column(Integer, default=0)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("rank_date", "shop_id", name="uk_scr_date_shop"),
        Index("idx_scr_date_category", "rank_date", "official_category_id"),
        Index("idx_scr_amount", "rank_date", "amount_30_cmm"),
    )


class LiveRoom(Base):
    __tablename__ = "chanmama_live_room"

    room_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), default="")
    cover: Mapped[str] = mapped_column(String(500), default="")
    author_id: Mapped[str] = mapped_column(String(32), default="")
    author_nickname: Mapped[str] = mapped_column(String(100), default="")
    shop_id: Mapped[str] = mapped_column(String(32), default="")
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    start_time: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="")
    sales_amount: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    sales_volume: Mapped[int] = mapped_column(BigInteger, default=0)
    online_count: Mapped[int] = mapped_column(BigInteger, default=0)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index("idx_lr_author", "author_id"),
        Index("idx_lr_shop", "shop_id"),
        Index("idx_lr_amount", "sales_amount"),
    )


class LiveRank(Base):
    __tablename__ = "chanmama_live_rank"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rank_date: Mapped[date] = mapped_column(Date, nullable=False)
    category_group: Mapped[str] = mapped_column(String(32), nullable=False)
    category_source: Mapped[str] = mapped_column(String(32), nullable=False, default="keyword")
    category_confidence: Mapped[Decimal] = mapped_column(DECIMAL(4, 2), nullable=False, default=0)
    category_version: Mapped[str] = mapped_column(String(32), nullable=False, default="business_group_v1")
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    room_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(500), default="")
    author_id: Mapped[str] = mapped_column(String(32), default="")
    author_nickname: Mapped[str] = mapped_column(String(100), default="")
    shop_id: Mapped[str] = mapped_column(String(32), default="")
    shop_name: Mapped[str] = mapped_column(String(200), default="")
    sales_amount: Mapped[Decimal] = mapped_column(DECIMAL(16, 4), default=0)
    sales_volume: Mapped[int] = mapped_column(BigInteger, default=0)
    online_count: Mapped[int] = mapped_column(BigInteger, default=0)
    raw_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("rank_date", "category_group", "room_id", name="uk_lr_date_group_room"),
        Index("idx_lrank_date_group", "rank_date", "category_group"),
        Index("idx_lrank_amount", "rank_date", "sales_amount"),
    )
