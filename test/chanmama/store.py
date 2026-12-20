"""SQLite 存储层 — 达人、商品、视频、直播数据表"""
import sqlite3
import json
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "chanmama.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS daren (
    author_id       TEXT PRIMARY KEY,
    nickname        TEXT,
    avatar          TEXT,
    follower_count  INTEGER,
    follower_incr   INTEGER,
    -- GMV/销售 (文本展示 + 数值)
    gmv_30_text     TEXT,
    gmv_30_num      REAL,
    volume_30_text  TEXT,
    volume_30_num   REAL,
    -- 直播
    live_count_30   INTEGER,
    live_avg_uv     REAL,
    live_avg_pv     INTEGER,
    live_room_id    TEXT,
    live_rate_text  TEXT,
    -- 短视频
    aweme_count_30  INTEGER,
    aweme_avg_play  INTEGER,
    aweme_avg_like  INTEGER,
    -- 带货
    bring_products  INTEGER,
    product_count   INTEGER,
    shop_count      INTEGER,
    bring_price_min REAL,
    bring_price_max REAL,
    -- 分类/地域
    v6_category     TEXT,
    v7_category     TEXT,
    v11_category    TEXT,
    city            TEXT,
    province        TEXT,
    -- 元数据
    author_type     INTEGER,
    raw_json        TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video (
    aweme_id        TEXT PRIMARY KEY,
    title           TEXT,
    cover           TEXT,
    author_id       TEXT,
    author_nickname TEXT,
    like_count      INTEGER,
    comment_count   INTEGER,
    share_count     INTEGER,
    collect_count   INTEGER,
    play_count      INTEGER,
    duration        INTEGER,
    -- 带货商品
    product_title   TEXT,
    product_promotion_id TEXT,
    product_amount  REAL,
    product_volume  INTEGER,
    -- 元数据
    raw_json        TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS product_category (
    id              INTEGER DEFAULT 0,
    name            TEXT,
    parent_id       INTEGER,
    level           INTEGER,
    raw_json        TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (id, parent_id)
);

CREATE TABLE IF NOT EXISTS crawl_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task            TEXT,
    status          TEXT,
    keyword         TEXT,
    page            INTEGER,
    items_count     INTEGER,
    error           TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_daren_follower ON daren(follower_count DESC);
CREATE INDEX IF NOT EXISTS idx_daren_gmv ON daren(gmv_30_num DESC);
CREATE INDEX IF NOT EXISTS idx_daren_v6cat ON daren(v6_category);
CREATE INDEX IF NOT EXISTS idx_video_author ON video(author_id);
CREATE INDEX IF NOT EXISTS idx_video_like ON video(like_count DESC);
"""


def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _parse_price_range(s):
    """解析价格区间如 '500-10000' → (500, 10000)"""
    if not s or not isinstance(s, str):
        return None, None
    parts = s.split('-')
    try:
        lo = float(parts[0]) if parts[0] else None
        hi = float(parts[1]) if len(parts) > 1 and parts[1] else None
        return lo, hi
    except (ValueError, IndexError):
        return None, None


def _parse_num(text):
    """尝试从文本提取数值，如 '1000w+' → 10000000, '26266217.11' → 26266217.11"""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    if not isinstance(text, str):
        return None
    text = text.strip().rstrip('+')
    if not text or text == '-':
        return None
    try:
        if text.endswith('w'):
            return float(text[:-1]) * 10000
        if text.endswith('亿'):
            return float(text[:-1]) * 1e8
        return float(text)
    except ValueError:
        return None


def save_daren(conn: sqlite3.Connection, d: dict):
    lo, hi = _parse_price_range(d.get("take_product_price_range"))
    v6cats = d.get("with_goods_category_v_6", [])
    v7cats = d.get("with_goods_category_v_7", [])
    v11cats = d.get("with_goods_category_v_11", [])

    conn.execute("""
        INSERT OR REPLACE INTO daren (
            author_id, nickname, avatar, follower_count, follower_incr,
            gmv_30_text, gmv_30_num, volume_30_text, volume_30_num,
            live_count_30, live_avg_uv, live_avg_pv, live_room_id, live_rate_text,
            aweme_count_30, aweme_avg_play, aweme_avg_like,
            bring_products, product_count, shop_count,
            bring_price_min, bring_price_max,
            v6_category, v7_category, v11_category, city, province,
            author_type, raw_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
    """, (
        d.get("author_id", ""),
        d.get("nickname", ""),
        d.get("avatar", ""),
        d.get("follower_count", 0),
        d.get("follower_incr", 0),
        d.get("bring_total_amount_30_text", "") or d.get("total_amount_30_text", ""),
        _parse_num(d.get("bring_total_amount_30_text_cmm_ind") or d.get("total_amount_30_text_cmm_ind")),
        d.get("bring_total_volume_30_text", "") or d.get("total_volume_30_text", ""),
        _parse_num(d.get("bring_total_volume_30_text_cmm_ind") or d.get("total_volume_30_text_cmm_ind")),
        d.get("live_count_30"),
        d.get("live_average_uv_30"),
        d.get("live_pv_medium"),
        d.get("live_room_id", ""),
        d.get("live_rate_30_text", ""),
        d.get("author_aweme_count_30") or d.get("aweme_count"),
        d.get("aweme_avg_play_count_30"),
        d.get("aweme_avg_digg_count_30"),
        1 if d.get("bring_products_30") or d.get("bring_live_products") else 0,
        d.get("product_count"),
        d.get("shop_count") or d.get("total_shop_30"),
        lo, hi,
        v6cats[0] if v6cats else None,
        v7cats[0] if v7cats else None,
        v11cats[0] if v11cats else None,
        d.get("city"),
        d.get("province"),
        d.get("author_type"),
        json.dumps(d, ensure_ascii=False),
    ))
    conn.commit()


def save_video(conn: sqlite3.Connection, v: dict):
    aweme = v.get("aweme_info", {}) or {}
    author = v.get("author_info", {}) or {}
    product = v.get("product_info", {}) or {}

    conn.execute("""
        INSERT OR REPLACE INTO video (
            aweme_id, title, cover, author_id, author_nickname,
            like_count, comment_count, share_count, collect_count,
            play_count, duration,
            product_title, product_promotion_id, product_amount, product_volume,
            raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        aweme.get("aweme_id", ""),
        aweme.get("aweme_title", ""),
        aweme.get("aweme_cover", ""),
        author.get("author_id", ""),
        author.get("nickname", ""),
        aweme.get("digg_count", 0),
        aweme.get("comment_count", 0),
        aweme.get("share_count", 0),
        aweme.get("collect_count", 0),
        aweme.get("play_count", 0),
        aweme.get("duration", 0),
        product.get("title", ""),
        product.get("promotion_id", ""),
        _parse_num(aweme.get("product_amount", 0)),
        aweme.get("product_volume", 0),
        json.dumps(v, ensure_ascii=False),
    ))
    conn.commit()


def save_categories(conn: sqlite3.Connection, categories: list):
    def _walk(cats, parent_id=0, level=0):
        if isinstance(cats, list) and cats and isinstance(cats[0], str):
            for i, name in enumerate(cats):
                conn.execute(
                    "INSERT OR REPLACE INTO product_category (id, name, parent_id, level, raw_json) VALUES (?, ?, ?, ?, ?)",
                    (i, name, parent_id, level, "{}")
                )
            return
        for cat in cats:
            if not isinstance(cat, dict):
                continue
            # fields: name, id
            cid = cat.get("id", 0)
            name = cat.get("name", "")
            conn.execute(
                "INSERT OR REPLACE INTO product_category (id, name, parent_id, level, raw_json) VALUES (?, ?, ?, ?, ?)",
                (cid, name, parent_id, level, json.dumps(cat, ensure_ascii=False))
            )
            children = cat.get("children", [])
            if children:
                _walk(children, cid, level + 1)

    _walk(categories)
    conn.commit()


def log_crawl(conn: sqlite3.Connection, task: str, status: str,
              keyword: str = "", page: int = 0, items: int = 0, error: str = ""):
    conn.execute(
        "INSERT INTO crawl_log (task, status, keyword, page, items_count, error) VALUES (?, ?, ?, ?, ?, ?)",
        (task, status, keyword, page, items, error)
    )
    conn.commit()
