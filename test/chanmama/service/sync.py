"""
蝉妈妈同步服务 — 核心同步逻辑

每天早上 5:00（北京时间）自动执行：
  1. 品类热销榜 Top100 × 官方 26 个一级类目
  2. 可选：店铺数据、达人数据

写入主项目 ecommerce 库，员工直接通过 Next.js 读取。
"""
import io, sys, json, time, logging, signal, threading, os, random
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from contextlib import contextmanager

import sqlalchemy as sa
from sqlalchemy.orm import Session
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

sys.path.insert(0, str(Path(__file__).parent.parent))
from chanmama_client import ChanmamaClient, APIError, AuthError, RateLimitError
from service.models import (
    Base,
    ProductRank,
    Product,
    Shop,
    ShopRank,
    ShopCleanRank,
    SyncLog,
    PipelineRun,
    PipelineStep,
    Aweme,
    AwemeRank,
    Daren,
    DarenSnapshot,
    LiveRoom,
    LiveRank,
)
from service.categories import (
    PRODUCT_TOP_CATEGORIES,
    product_category_id_map,
    product_category_keywords,
    product_category_names,
    star_category_keywords,
)

def _int(v):
    """安全转 int，兼容 API 返回的 float/str"""
    if v is None:
        return 0
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return 0


def _count_int(v):
    """Convert API count values; negative sentinels mean unknown."""
    return max(0, _int(v))


def _dec(v):
    """安全转 Decimal"""
    if v is None:
        return Decimal("0")
    try:
        return Decimal(str(v))
    except Exception:
        return Decimal("0")


def _num(v) -> float:
    """Parse numeric API values, including common Chinese unit suffixes."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if not isinstance(v, str):
        return 0.0
    text = v.strip().replace(",", "").replace("，", "").replace("￥", "").replace("¥", "").rstrip("+")
    for sep in ("~", "～"):
        if sep in text:
            text = text.split(sep)[-1].strip()
    if not text or text == "-":
        return 0.0
    try:
        if text.endswith(("万", "Íò", "w", "W")):
            return float(text[:-1]) * 10000
        if text.endswith(("亿", "ÒÚ")):
            return float(text[:-1]) * 100000000
        return float(text)
    except ValueError:
        return 0.0


def _clip_text(value, max_length: int = 1000) -> str:
    text = "" if value is None else str(value)
    return text[:max_length]


def _short_sync_error(exc: Exception, module: str = "", category: str = "") -> str:
    text = str(exc)
    if "Data too long" in text and "column 'cover'" in text:
        prefix = f"{module} / {category}: " if module and category else ""
        return f"{prefix}cover field too long; platform returned a long signed image URL"
    first_line = text.splitlines()[0] if text else exc.__class__.__name__
    prefix = f"{module} / {category}: " if module and category else ""
    return _clip_text(prefix + first_line, 500)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _sleep_with_jitter(seconds: float, jitter: float = 0.3):
    delay = max(0, seconds) + random.uniform(0, max(0, jitter))
    time.sleep(delay)


def _sleep_between(min_seconds: float, max_seconds: float):
    min_seconds = max(0.0, float(min_seconds))
    max_seconds = max(min_seconds, float(max_seconds))
    time.sleep(random.uniform(min_seconds, max_seconds))


logger = logging.getLogger("chanmama.sync")
CST = timezone(timedelta(hours=8))
CATEGORY_VERSION = "official_product_v1"
CATEGORY_SOURCE_KEYWORD = "keyword"
CATEGORY_SOURCE_PRODUCT_RANK = "product_rank"
CATEGORY_SOURCE_MANUAL = "manual_map"
CATEGORY_SOURCE_STAR = "star_category"
LIVE_CATEGORY_VERSION = "live_rank_official_v1"
PRODUCT_RANK_SOURCE = "official_product_hot_rank"
PRODUCT_RANK_ENDPOINT_CANDIDATES = [
    "/v6/board/home/rank/yesterdaySaleRank",
    "/v6/board/home/rank/yesterdayHotRank",
    "/v7/board/choose/product/dayRank",
    "/v1/product/category/rank",
    "/v1/product/rank",
    "/v1/product/hot/list",
]


def _cst_today() -> date:
    return datetime.now(CST).date()


def _cst_now() -> datetime:
    return datetime.now(CST)


def beijing_iso(value) -> str | None:
    """Serialize DB/runtime timestamps as Asia/Shanghai ISO strings."""
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(float(value), timezone.utc)
        elif isinstance(value, str):
            dt = datetime.fromisoformat(value)
        elif isinstance(value, datetime):
            dt = value
        else:
            return str(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(CST).isoformat(timespec="seconds")
    except Exception:
        return str(value)


# ============================================================
# 配置
# ============================================================

# 旧版手写业务组（仅保留为展示映射参考，运行时会被官方类目覆盖）
CATEGORY_KEYWORDS = {
    "美妆护肤": ["美妆", "护肤品", "面膜", "口红", "粉底", "精华"],
    "服饰内衣": ["穿搭", "衣服", "内衣", "连衣裙", "T恤", "衬衫"],
    "食品饮料": ["零食", "美食", "饮料", "坚果", "糕点", "辣条"],
    "日用百货": ["日用", "百货", "收纳", "纸巾", "雨伞", "杯子"],
    "家居家纺": ["家居", "家纺", "四件套", "枕头", "床垫", "被子"],
    "母婴用品": ["母婴", "宝宝", "奶粉", "尿不湿", "湿巾", "玩具"],
    "3C数码": ["数码", "手机", "耳机", "充电器", "钢化膜", "数据线"],
    "运动户外": ["运动", "户外", "跑步鞋", "瑜伽", "帐篷", "球拍"],
    "珠宝饰品": ["珠宝", "饰品", "项链", "耳环", "手镯", "戒指"],
    "鞋靴箱包": ["鞋", "包包", "靴子", "运动鞋", "凉鞋", "高跟鞋"],
    "厨卫家电": ["家电", "厨房", "电饭煲", "空气炸锅", "热水壶", "冰箱"],
    "宠物用品": ["宠物", "猫粮", "狗粮", "猫砂", "猫罐头", "狗狗零食"],
    "图书教育": ["图书", "教育", "绘本", "字帖", "试卷", "书籍"],
    "个护清洁": ["个护", "牙刷", "牙膏", "洗发水", "沐浴露", "洗衣液"],
    "生鲜蔬果": ["生鲜", "水果", "蔬菜", "姜蒜", "鸡蛋", "牛肉"],
    "女装": ["女装", "裙子", "牛仔裤女", "卫衣女", "针织衫", "旗袍"],
    "男装": ["男装", "Polo衫", "T恤男", "卫裤男", "夹克", "西装"],
}


# 达人搜索关键词（覆盖各品类）
DAREN_KEYWORDS = [
    "美妆", "护肤", "穿搭", "美食", "母婴", "家居", "数码", "运动",
    "个护", "珠宝", "零食", "茶叶", "生鲜", "女装", "男装", "内衣",
    "鞋包", "配饰", "日用", "家电", "家具", "宠物", "图书", "教育",
    "汽车", "游戏", "旅行", "音乐", "舞蹈", "搞笑",
]


# 爆款视频关键词。默认任务会按环境变量截断，避免一次性打太多请求。
AWEME_KEYWORDS = [
    "美妆", "护肤", "穿搭", "美食", "母婴", "家居", "数码", "运动",
    "零食", "女装", "男装", "家电",
]


# Runtime category scope for the 2026-06-21 validation backfill.
CATEGORY_KEYWORDS = product_category_keywords(_env_int("CHANMAMA_PRODUCT_KEYWORDS_PER_CATEGORY", 3))
DAREN_KEYWORDS = star_category_keywords()
AWEME_KEYWORDS = product_category_names()


# The captured live-rank endpoint has its own product_category taxonomy. These
# defaults are only for coverage/status before the first live API payload is
# seen; sync_live always prefers the categories returned by the live-rank API.
LIVE_RANK_DEFAULT_PRODUCT_CATEGORIES = [
    "总榜",
    "珠光宝气",
    "个人护理",
    "内衣裤袜",
    "零食特产",
    "彩妆香水",
    "保健食品",
    "时尚饰品",
    "国家补贴",
    "抖音旗舰",
    "冲饮",
    "生鲜",
    "女装",
    "女鞋",
    "男装",
    "箱包",
]


class ChanmamaSyncService:
    def __init__(self, db_url: str, session_file: Path = None):
        self.engine = sa.create_engine(db_url, pool_size=5, pool_recycle=3600)
        if session_file is None:
            session_file = Path(__file__).parent.parent / "capture" / "session.json"
        self.session_file = session_file
        self.cooldown_file = Path(os.getenv(
            "CHANMAMA_COOLDOWN_FILE",
            str(self.session_file.parent / "cooldown.json"),
        ))
        self._task_locks = {
            "collector": threading.Lock(),
            "product_rank": threading.Lock(),
            "daren": threading.Lock(),
            "aweme": threading.Lock(),
            "shop": threading.Lock(),
            "live": threading.Lock(),
            "pipeline": threading.Lock(),
        }

    def init_db(self):
        """创建所有表（幂等）"""
        Base.metadata.create_all(self.engine)
        self.ensure_schema_compatibility()
        self.mark_stale_running_logs()
        self.clean_invalid_daren_metrics()
        self.rebuild_shop_clean_rank_snapshots()
        logger.info("数据库表已就绪")

    def ensure_schema_compatibility(self):
        statements = [
            "ALTER TABLE chanmama_aweme MODIFY COLUMN title VARCHAR(1000) DEFAULT ''",
            "ALTER TABLE chanmama_aweme MODIFY COLUMN cover TEXT",
            "ALTER TABLE chanmama_aweme MODIFY COLUMN product_title VARCHAR(500) DEFAULT ''",
            "ALTER TABLE chanmama_aweme_rank MODIFY COLUMN title VARCHAR(1000) DEFAULT ''",
            "ALTER TABLE chanmama_aweme_rank MODIFY COLUMN cover TEXT",
            "ALTER TABLE chanmama_aweme_rank MODIFY COLUMN product_title VARCHAR(500) DEFAULT ''",
        ]
        with self.engine.begin() as conn:
            for statement in statements:
                try:
                    conn.execute(sa.text(statement))
                except Exception as exc:
                    logger.warning("Schema compatibility statement failed: %s (%s)", statement, exc)

    def latest_product_rank_date(self) -> date | None:
        with self._session() as s:
            return s.query(sa.func.max(ProductRank.rank_date)).scalar()

    def validation_target_date(self) -> date:
        raw = os.getenv("CHANMAMA_VALIDATION_BACKFILL_DATE", "2026-06-21")
        return date.fromisoformat(raw)

    def daily_target_date(self) -> date:
        return _cst_today() - timedelta(days=1)

    def _date_scope_guard(self, target_date: date, task: str) -> dict | None:
        enforce = os.getenv("CHANMAMA_ENFORCE_VALIDATION_DATE_SCOPE", "false").lower() in {"1", "true", "yes", "on"}
        if not enforce:
            return None
        validation_date = self.validation_target_date()
        if target_date != validation_date:
            return {
                "status": "skipped",
                "reason": "validation_date_scope",
                "task": task,
                "allowed_date": validation_date.isoformat(),
                "date": target_date.isoformat(),
            }
        return None

    def _expected_top_n(self, module: str) -> int:
        env_names = {
            "product_rank": "CHANMAMA_PRODUCT_RANK_TOP_N",
            "aweme": "CHANMAMA_AWEME_RANK_TOP_N",
            "shop": "CHANMAMA_SHOP_RANK_TOP_N",
            "live": "CHANMAMA_LIVE_RANK_TOP_N",
        }
        return _env_int(env_names.get(module, "CHANMAMA_PRODUCT_RANK_TOP_N"), 100)

    def product_rank_category_counts(self, rank_date: date) -> dict[str, int]:
        with self._session() as s:
            rows = (
                s.query(ProductRank.category, sa.func.count(ProductRank.id))
                .filter(ProductRank.rank_date == rank_date)
                .group_by(ProductRank.category)
                .all()
            )
            return {category: int(count) for category, count in rows}

    def _pending_official_category_items(self, rank_date: date, module: str, limit: int | None = None) -> list[tuple[str, list[str]]]:
        expected = self._expected_top_n(module)
        if module == "product_rank":
            counts = self.product_rank_category_counts(rank_date)
        elif module == "aweme":
            counts = self._rank_group_counts(AwemeRank, AwemeRank.category_group, rank_date)
        elif module == "shop":
            counts = self._rank_group_counts(ShopRank, ShopRank.category_group, rank_date)
        elif module == "live":
            counts = self._rank_group_counts(LiveRank, LiveRank.category_group, rank_date)
        else:
            counts = {}
        pending = [
            (category, keywords)
            for category, keywords in CATEGORY_KEYWORDS.items()
            # A non-zero partial category means the platform returned fewer
            # than TopN rows for this category. Treat it as exhausted so the
            # watchdog does not repeatedly re-query the same limited list.
            if counts.get(category, 0) == 0
        ]
        if limit is not None:
            pending = pending[:max(1, limit)]
        return pending

    def is_product_rank_date_complete(self, rank_date: date) -> bool:
        counts = self.product_rank_category_counts(rank_date)
        expected = self._expected_top_n("product_rank")
        return all(counts.get(category, 0) > 0 for category in CATEGORY_KEYWORDS)

    def missing_product_rank_dates(self, max_days: int | None = None) -> list[date]:
        target_date = self.daily_target_date()
        return [] if self.is_product_rank_date_complete(target_date) else [target_date]

    def _rank_group_counts(self, model, group_attr, rank_date: date) -> dict[str, int]:
        with self._session() as s:
            rows = (
                s.query(group_attr, sa.func.count(model.id))
                .filter(model.rank_date == rank_date)
                .group_by(group_attr)
                .all()
            )
            return {str(group): int(count) for group, count in rows}

    @staticmethod
    def _sync_log_resolution_key(log: SyncLog) -> tuple[str, str, str]:
        return (
            str(log.task or "").strip().lower(),
            str(log.category or "").strip().lower(),
            str(log.keyword or "").strip().lower(),
        )

    def active_sync_errors(self, limit: int = 5, task_names: list[str] | None = None, scan_limit: int = 200) -> list[dict]:
        with self._session() as s:
            query = s.query(SyncLog).filter(SyncLog.status.in_(["success", "error"]))
            if task_names:
                query = query.filter(SyncLog.task.in_(task_names))
            rows = query.order_by(SyncLog.id.desc()).limit(scan_limit).all()

            resolved: set[tuple[str, str, str]] = set()
            active: list[dict] = []
            for row in rows:
                key = self._sync_log_resolution_key(row)
                if row.status == "success":
                    resolved.add(key)
                    continue
                if row.status == "error" and row.error_msg and key not in resolved:
                    active.append({
                        "id": row.id,
                        "task": row.task,
                        "category": row.category,
                        "keyword": row.keyword,
                        "status": row.status,
                        "items_fetched": row.items_fetched,
                        "items_saved": row.items_saved,
                        "duration_ms": row.duration_ms,
                        "error_msg": row.error_msg,
                        "started_at": beijing_iso(row.started_at),
                        "finished_at": beijing_iso(row.finished_at),
                    })
                    resolved.add(key)
                    if len(active) >= limit:
                        break
            return active

    def _latest_task_error(self, task_names: list[str]) -> str | None:
        active = self.active_sync_errors(limit=1, task_names=task_names)
        return active[0]["error_msg"] if active else None

    def _daren_snapshot_counts(self, rank_date: date) -> dict[str, int]:
        with self._session() as s:
            rows = (
                s.query(DarenSnapshot.category_group, sa.func.count(DarenSnapshot.id))
                .filter(DarenSnapshot.rank_date == rank_date)
                .group_by(DarenSnapshot.category_group)
                .all()
            )
            return {str(group): int(count) for group, count in rows}

    def _daren_raw_count(self) -> int:
        with self._session() as s:
            return int(s.query(sa.func.count(Daren.author_id)).scalar() or 0)

    def _latest_pipeline_step_result(self, rank_date: date, step_name: str) -> dict:
        with self._session() as s:
            row = (
                s.query(PipelineStep.result_json)
                .join(PipelineRun, PipelineStep.run_id == PipelineRun.id)
                .filter(PipelineRun.target_date == rank_date)
                .filter(PipelineStep.step_name == step_name)
                .filter(PipelineStep.result_json.isnot(None))
                .order_by(PipelineStep.id.desc())
                .first()
            )
            if not row or not isinstance(row[0], dict):
                return {}
            return dict(row[0])

    def _pipeline_run_exists(self, rank_date: date) -> bool:
        with self._session() as s:
            return (
                s.query(PipelineRun.id)
                .filter(PipelineRun.target_date == rank_date)
                .first()
                is not None
            )

    def _pipeline_step_exists(self, rank_date: date, step_name: str) -> bool:
        with self._session() as s:
            return (
                s.query(PipelineStep.id)
                .join(PipelineRun, PipelineStep.run_id == PipelineRun.id)
                .filter(PipelineRun.target_date == rank_date)
                .filter(PipelineStep.step_name == step_name)
                .first()
                is not None
            )

    @staticmethod
    def _live_rank_coverage_groups(counts: dict[str, int] | None = None) -> list[str]:
        counts = counts or {}
        groups: list[str] = []
        seen: set[str] = set()
        for category in [*LIVE_RANK_DEFAULT_PRODUCT_CATEGORIES, *sorted(counts)]:
            category = str(category or "").strip()
            if category and category not in seen:
                seen.add(category)
                groups.append(category)
        return groups

    def coverage_report(self, rank_date: date | str | None = None) -> dict:
        if rank_date is None:
            rank_date = self.daily_target_date()
        if isinstance(rank_date, str):
            rank_date = date.fromisoformat(rank_date)

        product_groups = product_category_names()
        live_counts = self._rank_group_counts(LiveRank, LiveRank.category_group, rank_date)
        live_groups = self._live_rank_coverage_groups(live_counts)
        collection_started = self._pipeline_run_exists(rank_date)
        live_step_started = self._pipeline_step_exists(rank_date, "live")
        daren_step_started = self._pipeline_step_exists(rank_date, "daren")
        live_result = self._latest_pipeline_step_result(rank_date, "live")
        live_empty_groups = (
            {str(group) for group in (live_result.get("empty_groups") or []) if str(group).strip()}
            if live_step_started
            else set()
        )
        daren_result = self._latest_pipeline_step_result(rank_date, "daren")
        daren_raw_saved = int(daren_result.get("raw_saved") or daren_result.get("fetched") or 0)
        daren_collection_attempted = bool(daren_step_started or daren_raw_saved > 0)
        daren_limit = _env_int("CHANMAMA_PIPELINE_DAREN_KEYWORD_LIMIT", _env_int("CHANMAMA_DAREN_KEYWORD_LIMIT", len(DAREN_KEYWORDS)))
        daren_groups = DAREN_KEYWORDS[:max(1, min(daren_limit, len(DAREN_KEYWORDS)))]
        module_defs = {
            "product_rank": {
                "groups": product_groups,
                "expected": self._expected_top_n("product_rank"),
                "counts": self.product_rank_category_counts(rank_date),
                "source": PRODUCT_RANK_SOURCE,
                "endpoint": PRODUCT_RANK_ENDPOINT_CANDIDATES[0],
                "category_taxonomy": "official_product_category_v7",
                "sort_field": "yesterday_sale_rank",
                "last_error": self._latest_task_error(["product_rank"]),
            },
            "aweme": {
                "groups": product_groups,
                "expected": self._expected_top_n("aweme"),
                "counts": self._rank_group_counts(AwemeRank, AwemeRank.category_group, rank_date),
                "source": "search_based_aweme",
                "endpoint": "/v1/home/aweme/search",
                "category_taxonomy": "official_product_category_v7_keywords",
                "sort_field": "like_count",
                "last_error": self._latest_task_error(["aweme_keyword"]),
            },
            "shop": {
                "groups": product_groups,
                "expected": self._expected_top_n("shop"),
                "counts": self._rank_group_counts(ShopRank, ShopRank.category_group, rank_date),
                "source": "search_based_shop",
                "endpoint": "/v2/shop/search",
                "category_taxonomy": "official_product_category_v7_keywords",
                "sort_field": "total_amount",
                "last_error": self._latest_task_error(["shop_search"]),
            },
            "live": {
                "groups": live_groups,
                "expected": self._expected_top_n("live"),
                "counts": live_counts,
                "source": "douyin_live_rank_official",
                "endpoint": "/v5/douyin/live/rank/official",
                "category_taxonomy": "live_rank_product_category",
                "sort_field": "score",
                "last_error": self._latest_task_error(["live_rank", "live_rank_hours", "live_rank_categories"]),
                "exhausted_zero_groups": live_empty_groups,
            },
            "daren": {
                "groups": daren_groups,
                "expected": _env_int("CHANMAMA_PIPELINE_DAREN_PAGE_SIZE", _env_int("CHANMAMA_DAREN_PAGE_SIZE", 50))
                * _env_int("CHANMAMA_PIPELINE_DAREN_MAX_PAGES", _env_int("CHANMAMA_DAREN_MAX_PAGES", 1)),
                "counts": self._daren_snapshot_counts(rank_date),
                "source": "official_star_category_search_raw_with_recommendation_snapshot",
                "endpoint": "/v5/home/author/search",
                "category_taxonomy": "star_category",
                "sort_field": os.getenv("CHANMAMA_PIPELINE_DAREN_SORT_FIELD", os.getenv("CHANMAMA_DAREN_SORT_FIELD", "follower_count")),
                "last_error": self._latest_task_error(["daren_search"]),
                "latest_result": daren_result,
                "collection_attempted": daren_collection_attempted,
            },
        }

        modules = {}
        complete = True
        finished_with_gaps = False
        for module, info in module_defs.items():
            expected = max(1, int(info["expected"]))
            groups = []
            complete_groups = 0
            partial_groups = 0
            exhausted_groups = 0
            missing_groups = 0
            total_saved = 0
            for group in info["groups"]:
                saved = int(info["counts"].get(group, 0))
                missing = max(0, expected - saved)
                if saved >= expected:
                    status = "complete"
                    complete_groups += 1
                elif saved > 0:
                    status = "exhausted"
                    exhausted_groups += 1
                    complete = False
                    finished_with_gaps = True
                elif module == "daren" and info.get("collection_attempted"):
                    status = "no_recommended_match"
                    exhausted_groups += 1
                    complete = False
                    finished_with_gaps = True
                elif group in info.get("exhausted_zero_groups", set()):
                    status = "platform_empty"
                    exhausted_groups += 1
                    complete = False
                    finished_with_gaps = True
                else:
                    status = "missing"
                    missing_groups += 1
                    complete = False
                total_saved += saved
                groups.append({
                    "category": group,
                    "expected": expected,
                    "saved": saved,
                    "missing": missing,
                    "status": status,
                })
            module_entry = {
                "expected_groups": len(info["groups"]),
                "complete_groups": complete_groups,
                "partial_groups": partial_groups,
                "exhausted_groups": exhausted_groups,
                "missing_groups": missing_groups,
                "saved": total_saved,
                "groups": groups,
                "source": info.get("source"),
                "endpoint": info.get("endpoint"),
                "category_taxonomy": info.get("category_taxonomy"),
                "sort_field": info.get("sort_field"),
                "last_error": info.get("last_error"),
            }
            if module == "daren":
                latest = info.get("latest_result") or {}
                raw_saved = int(latest.get("raw_saved") or latest.get("fetched") or 0)
                snapshot_saved = int(latest.get("snapshotted") or total_saved or 0)
                filtered = int(latest.get("filtered") or max(0, raw_saved - snapshot_saved))
                raw_collected_groups = len(daren_groups) if raw_saved else 0
                module_entry.update({
                    "raw_saved": raw_saved,
                    "raw_collected_groups": raw_collected_groups,
                    "raw_expected_groups": len(daren_groups),
                    "snapshot_saved": snapshot_saved,
                    "filtered": filtered,
                    "completion_basis": "raw_collection",
                    "snapshot_note": "chanmama_daren_snapshot is the business-fit recommendation subset, not the raw collection coverage source",
                    "collection_attempted": bool(info.get("collection_attempted")),
                    "module_status": "raw_collected" if raw_saved else "no_recommended_match" if info.get("collection_attempted") else "not_collected",
                })
                if raw_saved <= 0:
                    complete = False
                else:
                    finished_with_gaps = True
            modules[module] = module_entry

        cooldown = self.get_cooldown_status()
        has_any_data = any(
            int(module.get("saved") or 0) > 0 or int(module.get("raw_saved") or 0) > 0
            for module in modules.values()
        )
        collection_started = bool(collection_started or has_any_data)
        has_missing_groups = any(int(module.get("missing_groups") or 0) > 0 for module in modules.values())
        finished_with_gaps = bool(finished_with_gaps and collection_started and not has_missing_groups)
        status = "complete" if complete else "finished_with_gaps" if finished_with_gaps else "incomplete"
        return {
            "date": rank_date.isoformat(),
            "complete": complete,
            "status": status,
            "finished_with_gaps": bool(finished_with_gaps and not complete),
            "collection_started": collection_started,
            "has_any_data": has_any_data,
            "blocked": bool(cooldown.get("active")),
            "running": self.is_task_running("pipeline"),
            "category_version": CATEGORY_VERSION,
            "official_product_groups": len(product_groups),
            "cooldown_active": bool(cooldown.get("active")),
            "cooldown_reason": cooldown.get("reason"),
            "cooldown_until": cooldown.get("until"),
            "modules": modules,
        }

    def backfill_missing_product_ranks(self) -> dict:
        missing_dates = self.missing_product_rank_dates()
        stats = {"status": "ok", "dates": [], "skipped": False}
        if not missing_dates:
            return stats
        logger.info("Product rank backfill dates: %s", [d.isoformat() for d in missing_dates])
        for target_date in missing_dates:
            result = self.sync_product_rank(target_date=target_date, only_missing=True)
            stats["dates"].append({"date": target_date.isoformat(), "result": result})
            if result.get("status") == "rate_limited":
                stats["status"] = "rate_limited"
                break
            if result.get("status") == "skipped":
                stats["skipped"] = True
                break
        return stats

    def start_product_rank_backfill_thread(self) -> threading.Thread | None:
        enabled = os.getenv("CHANMAMA_BACKFILL_ON_STARTUP", "true").lower() in {"1", "true", "yes"}
        if not enabled or not self.missing_product_rank_dates():
            return None
        thread = threading.Thread(target=self.backfill_missing_product_ranks, name="chanmama-rank-backfill", daemon=True)
        thread.start()
        return thread

    @contextmanager
    def _session(self):
        with Session(self.engine) as s:
            yield s

    def _get_client(self) -> ChanmamaClient:
        rate_limit = _env_float("CHANMAMA_RATE_LIMIT_SECONDS", 10)
        return ChanmamaClient(session_file=self.session_file, rate_limit=rate_limit,
                             auto_relogin=True)

    def session_status(self) -> dict:
        return self._get_client().session_status()

    def ensure_session_ready(self) -> dict:
        status = self._get_client().ensure_session_ready()
        logger.info(
            "蝉妈妈 session 状态: exists=%s has_token=%s expiring=%s expires_at=%s has_credentials=%s",
            status.get("exists"),
            status.get("has_token"),
            status.get("expiring"),
            status.get("expires_at"),
            status.get("has_credentials"),
        )
        return status

    def mark_stale_running_logs(self, max_age_minutes: int | None = None) -> int:
        """服务重启后，把遗留 running 任务标成 error。"""
        with self._session() as s:
            query = s.query(SyncLog).filter(SyncLog.status == "running")
            if max_age_minutes is not None:
                cutoff = datetime.now() - timedelta(minutes=max_age_minutes)
                query = query.filter(SyncLog.started_at < cutoff)
            rows = query.all()
            for log in rows:
                log.status = "error"
                if max_age_minutes is None:
                    log.error_msg = "服务重启后任务未继续运行，启动时标记为中断"
                else:
                    log.error_msg = f"任务超过 {max_age_minutes} 分钟未完成，服务启动时标记为超时"
                log.finished_at = datetime.now()
            run_query = s.query(PipelineRun).filter(PipelineRun.status == "running")
            if max_age_minutes is not None:
                run_query = run_query.filter(PipelineRun.started_at < cutoff)
            for run in run_query.all():
                run.status = "error"
                run.error_msg = "service restarted before pipeline finished"
                run.finished_at = datetime.now()
                run.updated_at = datetime.now()
            step_query = s.query(PipelineStep).filter(PipelineStep.status == "running")
            if max_age_minutes is not None:
                step_query = step_query.filter(PipelineStep.started_at < cutoff)
            for step in step_query.all():
                step.status = "error"
                step.error_msg = "service restarted before pipeline step finished"
                step.finished_at = datetime.now()
                if step.started_at:
                    step.duration_ms = max(0, int((step.finished_at - step.started_at).total_seconds() * 1000))
            s.commit()
            return len(rows)

    def clean_invalid_daren_metrics(self) -> int:
        """Treat negative daren GMV/volume sentinels as unknown local data."""
        with self._session() as s:
            gmv_result = s.execute(sa.text("""
                UPDATE chanmama_daren
                SET gmv_30_num = 0
                WHERE gmv_30_num < 0
            """))
            volume_result = s.execute(sa.text("""
                UPDATE chanmama_daren
                SET volume_30_num = 0
                WHERE volume_30_num < 0
            """))
            s.commit()
            changed = int(gmv_result.rowcount or 0) + int(volume_result.rowcount or 0)
            if changed:
                logger.info("Cleaned invalid daren metric sentinel values: %d fields", changed)
            return changed

    @staticmethod
    def _first_present(item: dict, keys: list[str]):
        for key in keys:
            value = item.get(key)
            if value not in (None, ""):
                return value
        return None

    @classmethod
    def _shop_decimal(cls, item: dict, keys: list[str], fallback: Decimal | int | float | None = None) -> Decimal:
        parsed = _dec(_num(cls._first_present(item, keys)))
        if parsed == 0 and fallback is not None:
            return _dec(fallback)
        return parsed

    @classmethod
    def _shop_count(cls, item: dict, keys: list[str], fallback: int = 0) -> int:
        value = cls._first_present(item, keys)
        parsed = _count_int(value)
        return parsed if parsed else _count_int(fallback)

    @staticmethod
    def _official_category_label(value: str) -> str:
        value = str(value or "").strip()
        if not value:
            return ""
        label = product_category_id_map().get(value)
        if label:
            return label
        return f"官方类目 {value}" if value.isdigit() else value

    @classmethod
    def _shop_official_category(cls, item: dict) -> dict:
        main_category = str(item.get("main_category") or item.get("category_id") or "").strip()
        entries: list[dict] = []
        category_per = item.get("category_per")
        if isinstance(category_per, list):
            entries = [entry for entry in category_per if isinstance(entry, dict)]
        elif isinstance(category_per, dict):
            for key, value in category_per.items():
                if isinstance(value, dict):
                    entries.append({"name": value.get("name") or key, "per": value.get("per")})
                else:
                    entries.append({"name": key, "per": value})

        selected = None
        if entries:
            selected = max(entries, key=lambda entry: _num(entry.get("per")))

        raw_name = str((selected or {}).get("name") or (selected or {}).get("id") or main_category).strip()
        category_id = main_category or raw_name
        share = _dec(_num((selected or {}).get("per")))
        if share < 0:
            share = Decimal("0")
        if share > 1:
            share = Decimal("1")
        return {
            "official_category_id": category_id,
            "official_category_name": cls._official_category_label(raw_name or category_id),
            "official_category_share": share,
        }

    def _shop_clean_candidate_from_rank(self, row: ShopRank) -> dict:
        raw = row.raw_json or {}
        official = self._shop_official_category(raw)
        return {
            "category_group": row.category_group,
            "category_source": row.category_source,
            "category_confidence": row.category_confidence,
            "category_version": row.category_version,
            "shop_id": row.shop_id,
            "shop_name": row.shop_name,
            "shop_icon": row.shop_icon,
            **official,
            "amount_30_cmm": self._shop_decimal(raw, [
                "total_amount_30_text_cmm_ind",
                "total_amount_30_cmm_ind",
                "total_amount_30",
                "amount_30",
            ], row.amount_30_cmm),
            "volume_30_cmm": self._shop_decimal(raw, [
                "total_volume_30_text_cmm_ind",
                "total_volume_30_cmm_ind",
                "total_volume_30",
                "volume_30",
            ], row.volume_30_cmm),
            "product_num": self._shop_count(raw, ["total_product_num", "product_num"], row.product_num),
            "author_count_30": self._shop_count(raw, ["author_count_30"], row.author_count_30),
            "aweme_count_30": self._shop_count(raw, ["aweme_count_30"], row.aweme_count_30),
            "live_count_30": self._shop_count(raw, ["live_count_30"], row.live_count_30),
            "raw_json": raw,
        }

    def _rebuild_shop_clean_rank_for_date(self, s: Session, rank_date: date) -> dict:
        rows = s.query(ShopRank).filter(ShopRank.rank_date == rank_date).all()
        s.query(ShopCleanRank).filter(ShopCleanRank.rank_date == rank_date).delete(synchronize_session=False)
        if not rows:
            return {"rank_date": rank_date.isoformat(), "raw_rows": 0, "ranked": 0}

        by_shop: dict[str, dict] = {}
        for row in rows:
            candidate = self._shop_clean_candidate_from_rank(row)
            shop_id = candidate["shop_id"]
            entry = by_shop.setdefault(shop_id, {"groups": set(), "candidate": candidate})
            entry["groups"].add(candidate["category_group"])
            current = entry["candidate"]
            current_score = (current["amount_30_cmm"], current["volume_30_cmm"], current["author_count_30"])
            next_score = (candidate["amount_30_cmm"], candidate["volume_30_cmm"], candidate["author_count_30"])
            if next_score > current_score:
                entry["candidate"] = candidate

        ranked = []
        for entry in by_shop.values():
            candidate = dict(entry["candidate"])
            candidate.pop("category_group", None)
            candidate["matched_business_groups"] = sorted(entry["groups"])
            ranked.append(candidate)
        ranked.sort(key=lambda item: (item["amount_30_cmm"], item["volume_30_cmm"], item["author_count_30"]), reverse=True)

        for rank, item in enumerate(ranked, 1):
            s.add(ShopCleanRank(rank_date=rank_date, rank=rank, **item))
        return {"rank_date": rank_date.isoformat(), "raw_rows": len(rows), "ranked": len(ranked)}

    def rebuild_shop_clean_rank_snapshots(self, rank_date: date | None = None) -> dict:
        with self._session() as s:
            if rank_date:
                dates = [rank_date]
            else:
                dates = [row[0] for row in s.query(ShopRank.rank_date).distinct().all()]
            results = [self._rebuild_shop_clean_rank_for_date(s, d) for d in dates]
            s.commit()
        ranked = sum(int(row.get("ranked", 0)) for row in results)
        if ranked:
            logger.info("Rebuilt shop clean rank snapshots: dates=%d rows=%d", len(results), ranked)
        return {"dates": len(results), "ranked": ranked, "results": results}

    def _try_acquire_task(self, task: str) -> bool:
        lock = self._task_locks[task]
        return lock.acquire(blocking=False)

    def _release_task(self, task: str):
        lock = self._task_locks[task]
        if lock.locked():
            lock.release()

    def is_task_running(self, task: str) -> bool:
        return self._task_locks[task].locked()

    def is_collector_running(self) -> bool:
        return self.is_task_running("collector")

    def _try_acquire_collector(self, task: str) -> bool:
        if self._try_acquire_task("collector"):
            return True
        logger.warning("蝉妈妈采集器已有任务运行，跳过本次触发: %s", task)
        return False

    def _release_collector(self):
        self._release_task("collector")

    def _collector_running_response(self, task: str) -> dict:
        return {"status": "running", "task": task, "reason": "collector task already running"}

    def get_cooldown_status(self) -> dict:
        if not self.cooldown_file.exists():
            return {
                "active": False,
                "cooldown_type": None,
                "consecutive_rate_limits": 0,
                "backoff_level": 0,
                "cooldown_seconds": 0,
                "next_allowed_at": None,
            }

        try:
            data = json.loads(self.cooldown_file.read_text("utf-8"))
        except Exception:
            return {
                "active": True,
                "reason": "cooldown file is unreadable",
                "until": None,
                "next_allowed_at": None,
                "seconds_remaining": None,
                "cooldown_type": "unknown",
                "consecutive_rate_limits": 0,
                "backoff_level": 0,
                "cooldown_seconds": None,
            }

        data = self._normalize_cooldown_payload(data)
        now = time.time()
        until_ts = float(data.get("until_ts") or 0)
        active = until_ts > now
        until = datetime.fromtimestamp(until_ts, CST).isoformat() if until_ts else None
        return {
            "active": active,
            "reason": data.get("reason", ""),
            "until": until,
            "next_allowed_at": until,
            "seconds_remaining": max(0, int(until_ts - now)) if until_ts else 0,
            "set_at": data.get("set_at"),
            "cooldown_type": data.get("cooldown_type"),
            "consecutive_rate_limits": _count_int(data.get("consecutive_rate_limits")),
            "backoff_level": _count_int(data.get("backoff_level")),
            "cooldown_seconds": _count_int(data.get("cooldown_seconds")),
        }

    @staticmethod
    def _parse_cooldown_time(value) -> datetime | None:
        if not value:
            return None
        try:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(float(value), CST)
            parsed = datetime.fromisoformat(str(value))
            if parsed.tzinfo:
                return parsed.astimezone(CST)
            return parsed.replace(tzinfo=CST)
        except Exception:
            return None

    @staticmethod
    def _rate_limit_backoff_steps() -> list[int]:
        raw = os.getenv("CHANMAMA_RATE_LIMIT_BACKOFF_SECONDS", "1800,3600,7200")
        steps: list[int] = []
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                seconds = int(float(part))
            except ValueError:
                continue
            if seconds > 0:
                steps.append(seconds)
        if steps:
            return steps
        legacy_seconds = _env_int("CHANMAMA_RATE_LIMIT_COOLDOWN_SECONDS", 1800)
        return [max(60, legacy_seconds)]

    @classmethod
    def _rate_limit_backoff_seconds(cls, consecutive_rate_limits: int) -> tuple[int, int]:
        steps = cls._rate_limit_backoff_steps()
        count = max(1, consecutive_rate_limits)
        index = min(count, len(steps)) - 1
        return steps[index], index + 1

    @staticmethod
    def _is_rate_limit_payload(data: dict) -> bool:
        reason = str(data.get("reason") or "")
        cooldown_type = str(data.get("cooldown_type") or "")
        return cooldown_type == "rate_limit" or "errCode=80000" in reason or "errCode=80002" in reason

    def _normalize_cooldown_payload(self, data: dict) -> dict:
        data = dict(data or {})
        if self._is_rate_limit_payload(data):
            is_legacy_payload = "cooldown_seconds" not in data or "cooldown_type" not in data
            count = _count_int(data.get("consecutive_rate_limits")) or 1
            seconds, level = self._rate_limit_backoff_seconds(count)
            data["cooldown_type"] = "rate_limit"
            data["consecutive_rate_limits"] = count
            data["backoff_level"] = _count_int(data.get("backoff_level")) or level
            data["cooldown_seconds"] = _count_int(data.get("cooldown_seconds")) or seconds

            # 兼容旧版固定 6 小时冷却文件：按首次平台限流 30 分钟重新计算。
            if is_legacy_payload:
                set_at = self._parse_cooldown_time(data.get("set_at")) or datetime.fromtimestamp(time.time(), CST)
                data["until_ts"] = set_at.timestamp() + seconds
            return data

        data["cooldown_type"] = data.get("cooldown_type") or "manual"
        data["consecutive_rate_limits"] = 0
        data["backoff_level"] = 0
        data["cooldown_seconds"] = _count_int(data.get("cooldown_seconds"))
        return data

    def _set_cooldown(self, reason: str, seconds: int | None = None, cooldown_type: str = "rate_limit"):
        consecutive_rate_limits = 0
        backoff_level = 0
        if seconds is None and cooldown_type == "rate_limit":
            previous_count = 0
            if self.cooldown_file.exists():
                try:
                    previous = self._normalize_cooldown_payload(json.loads(self.cooldown_file.read_text("utf-8")))
                    if previous.get("cooldown_type") == "rate_limit":
                        previous_count = _count_int(previous.get("consecutive_rate_limits"))
                except Exception:
                    previous_count = 0
            consecutive_rate_limits = previous_count + 1
            seconds, backoff_level = self._rate_limit_backoff_seconds(consecutive_rate_limits)
        elif seconds is None:
            seconds = _env_int("CHANMAMA_RATE_LIMIT_COOLDOWN_SECONDS", 1800)

        now = time.time()
        payload = {
            "reason": reason,
            "set_at": datetime.fromtimestamp(now, CST).isoformat(),
            "until_ts": now + seconds,
            "cooldown_type": cooldown_type,
            "consecutive_rate_limits": consecutive_rate_limits,
            "backoff_level": backoff_level,
            "cooldown_seconds": seconds,
        }
        self.cooldown_file.parent.mkdir(parents=True, exist_ok=True)
        self.cooldown_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.warning(
            "已进入蝉妈妈冷却窗口 %d 秒(type=%s level=%s consecutive=%s): %s",
            seconds,
            cooldown_type,
            backoff_level,
            consecutive_rate_limits,
            reason,
        )

    def _set_auth_cooldown(self, reason: str):
        self._set_cooldown(
            f"auth_failed: {reason}",
            _env_int("CHANMAMA_AUTH_COOLDOWN_SECONDS", 21600),
            cooldown_type="auth",
        )

    def _reset_rate_limit_backoff(self, reason: str = "success"):
        if not self.cooldown_file.exists():
            return
        try:
            data = self._normalize_cooldown_payload(json.loads(self.cooldown_file.read_text("utf-8")))
        except Exception:
            return
        if data.get("cooldown_type") != "rate_limit":
            return
        try:
            self.cooldown_file.unlink(missing_ok=True)
            logger.info("已重置蝉妈妈限流退避状态: %s", reason)
        except Exception:
            logger.exception("重置蝉妈妈限流退避状态失败")

    def _cooldown_guard(self) -> dict | None:
        status = self.get_cooldown_status()
        if status.get("active"):
            logger.warning("蝉妈妈冷却中，跳过任务: %s", status)
            return {"status": "skipped", "reason": "rate_limit_cooldown", "cooldown": status}
        return None

    # ============================================================
    # 每日品类热销榜
    # ============================================================

    # ============================================================
    # Daily serial pipeline
    # ============================================================

    def _pipeline_target_date(self, target_date: date | str | None = None) -> date:
        if target_date is None:
            return _cst_today() - timedelta(days=1)
        if isinstance(target_date, date):
            return target_date
        return date.fromisoformat(str(target_date))

    @staticmethod
    def _jsonable(value):
        if isinstance(value, dict):
            return {str(k): ChanmamaSyncService._jsonable(v) for k, v in value.items()}
        if isinstance(value, list):
            return [ChanmamaSyncService._jsonable(v) for v in value]
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, Decimal):
            return float(value)
        return value

    @staticmethod
    def _cooldown_until_datetime(cooldown: dict | None) -> datetime | None:
        if not cooldown:
            return None
        until = cooldown.get("until")
        if not until:
            return None
        try:
            parsed = datetime.fromisoformat(until)
            if parsed.tzinfo:
                parsed = parsed.astimezone(CST).replace(tzinfo=None)
            return parsed
        except Exception:
            return None

    def _pipeline_mode_limits(self, mode: str) -> dict:
        smoke = mode == "smoke"
        product_group_count = len(product_category_names())
        daren_group_count = len(DAREN_KEYWORDS)
        return {
            "step_delay_min": 0 if smoke else _env_int("CHANMAMA_PIPELINE_STEP_DELAY_MIN_SECONDS", 300),
            "step_delay_max": 0 if smoke else _env_int("CHANMAMA_PIPELINE_STEP_DELAY_MAX_SECONDS", 480),
            "aweme": {
                "keyword_limit": _env_int("CHANMAMA_PIPELINE_AWEME_KEYWORD_LIMIT", _env_int("CHANMAMA_AWEME_KEYWORD_LIMIT", product_group_count)),
                "keyword_pages": _env_int("CHANMAMA_PIPELINE_AWEME_KEYWORD_PAGES", 1),
                "product_limit": _env_int("CHANMAMA_PIPELINE_AWEME_PRODUCT_LIMIT", _env_int("CHANMAMA_AWEME_PRODUCT_LIMIT", 0)),
                "product_pages": _env_int("CHANMAMA_PIPELINE_AWEME_PRODUCT_PAGES", 1),
                "page_size": _env_int("CHANMAMA_PIPELINE_AWEME_PAGE_SIZE", _env_int("CHANMAMA_AWEME_PAGE_SIZE", 100)),
            },
            "daren": {
                "keyword_limit": _env_int("CHANMAMA_PIPELINE_DAREN_KEYWORD_LIMIT", daren_group_count),
                "max_pages": _env_int("CHANMAMA_PIPELINE_DAREN_MAX_PAGES", 1),
                "page_size": _env_int("CHANMAMA_PIPELINE_DAREN_PAGE_SIZE", 50),
                "author_type": os.getenv("CHANMAMA_PIPELINE_DAREN_AUTHOR_TYPE", os.getenv("CHANMAMA_DAREN_AUTHOR_TYPE", "0")),
                "category_id": os.getenv("CHANMAMA_PIPELINE_DAREN_CATEGORY_ID", os.getenv("CHANMAMA_DAREN_CATEGORY_ID", "-1")),
                "sort_field": os.getenv("CHANMAMA_PIPELINE_DAREN_SORT_FIELD", os.getenv("CHANMAMA_DAREN_SORT_FIELD", "follower_count")),
                "sort_order": os.getenv("CHANMAMA_PIPELINE_DAREN_SORT_ORDER", os.getenv("CHANMAMA_DAREN_SORT_ORDER", "desc")),
            },
            "shop": {
                "group_limit": _env_int("CHANMAMA_PIPELINE_SHOP_GROUP_LIMIT", product_group_count),
                "pages": _env_int("CHANMAMA_PIPELINE_SHOP_PAGES", 1),
                "page_size": _env_int("CHANMAMA_PIPELINE_SHOP_PAGE_SIZE", 100),
            },
                "live": {
                    "group_limit": _env_int("CHANMAMA_PIPELINE_LIVE_GROUP_LIMIT", len(LIVE_RANK_DEFAULT_PRODUCT_CATEGORIES)),
                    "pages": _env_int("CHANMAMA_PIPELINE_LIVE_PAGES", 2),
                    "page_size": _env_int("CHANMAMA_PIPELINE_LIVE_PAGE_SIZE", 50),
                },
        }

    def _pipeline_delay(self, limits: dict):
        min_seconds = max(0, int(limits.get("step_delay_min", 0)))
        max_seconds = max(min_seconds, int(limits.get("step_delay_max", min_seconds)))
        if max_seconds <= 0:
            return
        delay = random.uniform(min_seconds, max_seconds)
        logger.info("Pipeline step cooldown sleep %.1f seconds", delay)
        time.sleep(delay)

    @staticmethod
    def _step_counts(result: dict | None) -> tuple[int, int]:
        result = result or {}
        fetched = (
            result.get("items_fetched")
            or result.get("fetched")
            or result.get("products")
            or result.get("ranked")
            or 0
        )
        saved = (
            result.get("items_saved")
            or result.get("saved")
            or result.get("products")
            or result.get("ranked")
            or 0
        )
        return _count_int(fetched), _count_int(saved)

    def _create_pipeline_run(self, target_date: date, trigger_type: str, mode: str) -> int:
        with self._session() as s:
            run = PipelineRun(
                target_date=target_date,
                trigger_type=trigger_type,
                mode=mode,
                status="running",
                current_step="",
            )
            s.add(run)
            s.commit()
            return run.id

    def _set_pipeline_current_step(self, run_id: int, step_name: str):
        with self._session() as s:
            run = s.get(PipelineRun, run_id)
            if run:
                run.current_step = step_name
                run.updated_at = datetime.now()
                s.commit()

    def _start_pipeline_step(self, run_id: int, step_name: str) -> int:
        with self._session() as s:
            step = PipelineStep(run_id=run_id, step_name=step_name, status="running")
            s.add(step)
            s.commit()
            return step.id

    def _finish_pipeline_step(
        self,
        step_id: int,
        status: str,
        result: dict | None = None,
        error_msg: str = "",
    ):
        original_status = status
        status_map = {
            "unsupported_or_endpoint_not_found": "unsupported",
            "rate_limited": "limited",
            "auth_failed": "auth",
        }
        status = status_map.get(status, status)
        if len(status) > 32:
            status = "error"
        result_payload = self._jsonable(result or {})
        if original_status != status and isinstance(result_payload, dict):
            result_payload.setdefault("status_detail", original_status)
        with self._session() as s:
            step = s.get(PipelineStep, step_id)
            if not step:
                return
            fetched, saved = self._step_counts(result)
            now = datetime.now()
            step.status = status
            step.items_fetched = fetched
            step.items_saved = saved
            step.result_json = result_payload
            detail_msg = error_msg or (original_status if original_status != status else "")
            step.error_msg = detail_msg[:1000] if detail_msg else None
            step.finished_at = now
            if step.started_at:
                step.duration_ms = max(0, int((now - step.started_at).total_seconds() * 1000))
            s.commit()

    def _finish_pipeline_run(
        self,
        run_id: int,
        status: str,
        error_msg: str = "",
        cooldown: dict | None = None,
    ):
        if cooldown is None:
            cooldown = self.get_cooldown_status()
        with self._session() as s:
            run = s.get(PipelineRun, run_id)
            if not run:
                return
            cooldown_active = bool(cooldown and cooldown.get("active"))
            run.status = status
            run.current_step = ""
            run.cooldown_active = 1 if cooldown_active else 0
            run.cooldown_reason = (cooldown or {}).get("reason", "")[:500] if cooldown_active else ""
            run.cooldown_until = self._cooldown_until_datetime(cooldown) if cooldown_active else None
            run.error_msg = error_msg[:1000] if error_msg else None
            run.finished_at = datetime.now()
            run.updated_at = datetime.now()
            s.commit()

    def has_successful_pipeline(self, target_date: date | str | None = None) -> bool:
        rank_date = self._pipeline_target_date(target_date)
        with self._session() as s:
            has_success = s.query(PipelineRun).filter(
                PipelineRun.target_date == rank_date,
                PipelineRun.status == "success",
            ).count() > 0
        if has_success:
            return True
        return self._daily_collection_satisfied(rank_date)

    def _daily_collection_satisfied(self, rank_date: date) -> bool:
        coverage = self.coverage_report(rank_date)
        return bool(
            coverage.get("complete")
            or (coverage.get("finished_with_gaps") and coverage.get("collection_started"))
        )

    def pipeline_status(self, limit: int = 5) -> dict:
        with self._session() as s:
            runs = (
                s.query(PipelineRun)
                .order_by(PipelineRun.id.desc())
                .limit(limit)
                .all()
            )
            items = []
            for run in runs:
                steps = (
                    s.query(PipelineStep)
                    .filter(PipelineStep.run_id == run.id)
                    .order_by(PipelineStep.id.asc())
                    .all()
                )
                items.append({
                    "id": run.id,
                    "target_date": run.target_date.isoformat() if run.target_date else None,
                    "trigger_type": run.trigger_type,
                    "mode": run.mode,
                    "status": run.status,
                    "current_step": run.current_step,
                    "cooldown_active": bool(run.cooldown_active),
                    "cooldown_reason": run.cooldown_reason,
                    "cooldown_until": beijing_iso(run.cooldown_until),
                    "error_msg": run.error_msg,
                    "started_at": beijing_iso(run.started_at),
                    "finished_at": beijing_iso(run.finished_at),
                    "steps": [
                        {
                            "step_name": step.step_name,
                            "status": step.status,
                            "items_fetched": step.items_fetched,
                            "items_saved": step.items_saved,
                            "duration_ms": step.duration_ms,
                            "error_msg": step.error_msg,
                            "started_at": beijing_iso(step.started_at),
                            "finished_at": beijing_iso(step.finished_at),
                            "result": step.result_json or {},
                        }
                        for step in steps
                    ],
                })
        return {
            "running": self.is_task_running("pipeline"),
            "latest": items[0] if items else None,
            "history": items,
        }

    def run_daily_pipeline(
        self,
        target_date: date | str | None = None,
        trigger_type: str = "manual",
        mode: str = "safe",
    ) -> dict:
        if not self._try_acquire_collector("pipeline"):
            return self._collector_running_response("pipeline")
        if not self._try_acquire_task("pipeline"):
            self._release_collector()
            return {"status": "running", "reason": "pipeline task already running"}

        rank_date = self._pipeline_target_date(target_date)
        scoped = self._date_scope_guard(rank_date, "pipeline")
        if scoped:
            self._release_task("pipeline")
            self._release_collector()
            return scoped
        if self._daily_collection_satisfied(rank_date):
            self._release_task("pipeline")
            self._release_collector()
            return {"status": "skipped", "reason": "already_complete", "date": rank_date.isoformat()}
        limits = self._pipeline_mode_limits(mode)
        run_id = self._create_pipeline_run(rank_date, trigger_type, mode)
        logger.info("Daily Chanmama pipeline started: run_id=%s date=%s mode=%s trigger=%s", run_id, rank_date, mode, trigger_type)

        def _stop(run_status: str, message: str, cooldown: dict | None = None) -> dict:
            self._finish_pipeline_run(run_id, run_status, message, cooldown)
            return {"status": run_status, "run_id": run_id, "date": rank_date.isoformat(), "message": message}

        try:
            cooldown = self._cooldown_guard()
            if cooldown:
                return _stop("skipped", "rate_limit_cooldown", cooldown.get("cooldown"))

            steps = [
                ("session", lambda: self.ensure_session_ready()),
                ("product_rank", lambda: self.sync_product_rank(target_date=rank_date, only_missing=True, use_collector_lock=False)),
                ("aweme", lambda: self.sync_aweme(target_date=rank_date, use_collector_lock=False, **limits["aweme"])),
                ("shop", lambda: self.sync_shop(target_date=rank_date, use_collector_lock=False, **limits["shop"])),
                ("daren", lambda: self.sync_daren(target_date=rank_date, use_collector_lock=False, **limits["daren"])),
                ("live", lambda: self.sync_live(target_date=rank_date, use_collector_lock=False, **limits["live"])),
            ]

            for idx, (step_name, fn) in enumerate(steps):
                if step_name != "session" and self._daily_collection_satisfied(rank_date):
                    self._reset_rate_limit_backoff("pipeline_already_complete")
                    return _stop("success", "already_complete")
                self._set_pipeline_current_step(run_id, step_name)
                step_id = self._start_pipeline_step(run_id, step_name)
                try:
                    result = fn() or {}
                    result_status = result.get("status", "ok")
                    self._finish_pipeline_step(step_id, result_status, result)
                except (RateLimitError, AuthError) as e:
                    if isinstance(e, RateLimitError):
                        self._set_cooldown(str(e))
                    else:
                        self._set_auth_cooldown(str(e))
                    cooldown = self.get_cooldown_status()
                    result_status = "rate_limited" if isinstance(e, RateLimitError) else "auth_failed"
                    self._finish_pipeline_step(
                        step_id,
                        result_status,
                        {"status": result_status, "limited_at": {"module": step_name}},
                        str(e),
                    )
                    return _stop(result_status, str(e), cooldown)
                except Exception as e:
                    logger.exception("Pipeline step failed: %s", step_name)
                    self._finish_pipeline_step(step_id, "error", {"status": "error"}, str(e))
                    return _stop("error", f"{step_name}: {e}")

                if result_status in {"rate_limited", "auth_failed"}:
                    return _stop(result_status, f"{step_name}: {result_status}", self.get_cooldown_status())
                if result_status in {"skipped", "error"}:
                    return _stop(result_status, f"{step_name}: {result.get('reason') or result.get('error') or result_status}")

                if self._daily_collection_satisfied(rank_date):
                    self._reset_rate_limit_backoff("pipeline_complete")
                    return _stop("success", "complete")

                if idx < len(steps) - 1:
                    self._pipeline_delay(limits)

            coverage = self.coverage_report(rank_date)
            final_status = "success" if coverage.get("complete") else "partial"
            if final_status in {"success", "partial"}:
                self._reset_rate_limit_backoff("pipeline_success")
            self._finish_pipeline_run(run_id, final_status)
            logger.info("Daily Chanmama pipeline finished: run_id=%s date=%s", run_id, rank_date)
            return {"status": final_status, "run_id": run_id, "date": rank_date.isoformat(), "coverage": coverage}
        finally:
            self._release_task("pipeline")
            self._release_collector()

    def ensure_daily_pipeline(self, trigger_type: str = "watchdog", mode: str = "safe", force: bool = False) -> dict:
        rank_date = self.daily_target_date()
        now = _cst_now()
        cron_hour = _env_int("CHANMAMA_PIPELINE_CRON_HOUR", 1)
        cron_minute = _env_int("CHANMAMA_PIPELINE_CRON_MINUTE", 0)
        due_at = now.replace(hour=cron_hour, minute=cron_minute, second=0, microsecond=0)
        if not force and now < due_at:
            return {"status": "skipped", "reason": "not_due", "due_at": due_at.isoformat()}
        if self.has_successful_pipeline(rank_date):
            return {"status": "skipped", "reason": "already_complete", "date": rank_date.isoformat()}
        if self.is_task_running("pipeline"):
            return {"status": "running", "date": rank_date.isoformat()}
        cooldown = self.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        return self.run_daily_pipeline(target_date=rank_date, trigger_type=trigger_type, mode=mode)

    def start_daily_pipeline_compensation_thread(self) -> threading.Thread | None:
        enabled = os.getenv("CHANMAMA_PIPELINE_ON_STARTUP", "true").lower() in {"1", "true", "yes"}
        if not enabled:
            return None
        if self.is_task_running("pipeline"):
            return None
        cron_hour = _env_int("CHANMAMA_PIPELINE_CRON_HOUR", 1)
        cron_minute = _env_int("CHANMAMA_PIPELINE_CRON_MINUTE", 0)
        now = _cst_now()
        due_at = now.replace(hour=cron_hour, minute=cron_minute, second=0, microsecond=0)
        rank_date = self.daily_target_date()
        if now < due_at or self.has_successful_pipeline(rank_date) or self.get_cooldown_status().get("active"):
            return None
        min_delay = _env_int("CHANMAMA_STARTUP_PIPELINE_DELAY_MIN_SECONDS", 180)
        max_delay = max(min_delay, _env_int("CHANMAMA_STARTUP_PIPELINE_DELAY_MAX_SECONDS", 600))
        delay = random.uniform(min_delay, max_delay)

        def _run():
            logger.info("Startup pipeline compensation waiting %.1f seconds", delay)
            time.sleep(delay)
            self.ensure_daily_pipeline(trigger_type="startup", mode=os.getenv("CHANMAMA_PIPELINE_MODE", "safe"))

        thread = threading.Thread(target=_run, name="chanmama-daily-pipeline-compensation", daemon=True)
        thread.start()
        return thread

    def start_product_rank_backfill_thread(self) -> threading.Thread | None:
        enabled = os.getenv("CHANMAMA_BACKFILL_ON_STARTUP", "true").lower() in {"1", "true", "yes"}
        if not enabled or not self.missing_product_rank_dates():
            return None
        thread = threading.Thread(target=self.backfill_missing_product_ranks, name="chanmama-rank-backfill", daemon=True)
        thread.start()
        return thread

    def _sync_product_rank_legacy_video_search(
        self,
        target_date: date | None = None,
        only_missing: bool = False,
        use_collector_lock: bool = True,
    ) -> dict:
        """
        同步前一日品类热销榜 Top100。
        target_date: 默认昨天
        """
        collector_acquired = False
        if use_collector_lock:
            if not self._try_acquire_collector("product_rank"):
                return self._collector_running_response("product_rank")
            collector_acquired = True

        if not self._try_acquire_task("product_rank"):
            logger.warning("热销榜同步已在运行，跳过本次触发")
            if collector_acquired:
                self._release_collector()
            return {"status": "skipped", "reason": "product_rank task already running"}

        if target_date is None:
            target_date = _cst_today() - timedelta(days=1)
        scoped = self._date_scope_guard(target_date, "product_rank")
        if scoped:
            self._release_task("product_rank")
            if collector_acquired:
                self._release_collector()
            return scoped

        try:
            rank_date = target_date.isoformat()
            logger.info("=" * 60)
            logger.info("开始同步品类热销榜 — %s", rank_date)
            logger.info("=" * 60)

            cooldown = self._cooldown_guard()
            if cooldown:
                return cooldown

            client = self._get_client()
            stats = {"status": "ok", "categories": 0, "products": 0, "errors": []}
            existing_counts = self.product_rank_category_counts(target_date) if only_missing else {}
            expected = self._expected_top_n("product_rank")
            batch_limit = _env_int("CHANMAMA_PRODUCT_RANK_CATEGORY_BATCH_LIMIT", len(CATEGORY_KEYWORDS)) if only_missing else len(CATEGORY_KEYWORDS)
            if batch_limit <= 0:
                batch_limit = len(CATEGORY_KEYWORDS)
            attempted_categories = 0

            for category, keywords in CATEGORY_KEYWORDS.items():
                if only_missing and existing_counts.get(category, 0) >= expected:
                    logger.info("[%s] 已有 %d 条快照，启动补偿跳过", category, existing_counts[category])
                    continue
                if attempted_categories >= batch_limit:
                    break
                attempted_categories += 1
                log_id = self._log_start("product_rank", category=category)
                t0 = time.time()

                try:
                    # 1. 收集 promotion_ids
                    pids = self._collect_promotion_ids(client, keywords)
                    logger.info("[%s] 收集 %d 个商品", category, len(pids))

                    # 2. 获取详情
                    details = self._get_product_details(client, pids)

                    # 3. 排名
                    ranked = self._rank_products(details, top_n=100)
                    if not ranked:
                        ms = int((time.time() - t0) * 1000)
                        self._log_end(log_id, "empty", len(pids), 0, ms, error="empty ranked result")
                        logger.warning("[%s] 未获取到可入榜商品，保留已有快照并等待后续补跑", category)
                        stats["errors"].append(f"{category}:empty")
                        _sleep_between(
                            _env_float("CHANMAMA_CATEGORY_DELAY_MIN_SECONDS", 60),
                            _env_float("CHANMAMA_CATEGORY_DELAY_MAX_SECONDS", 90),
                        )
                        continue

                    # 4. 原子替换当日该品类快照，避免重跑时残留旧 Top100
                    saved = 0
                    with self._session() as s:
                        self._replace_rank_snapshot(s, rank_date, category, ranked)
                        for p in ranked:
                            self._upsert_product_row(s, p, rank_date)
                            saved += 1
                        s.commit()

                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", len(pids), saved, ms)
                    logger.info("[%s] Top 3:", category)
                    for i, p in enumerate(ranked[:3]):
                        logger.info("  %d. %s | ¥%.0f", i + 1, p["title"][:40], p["day30_amount"])

                    stats["categories"] += 1
                    stats["products"] += saved

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 触发限流，停止本轮热销榜同步: %s", category, e)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(category)
                    stats["limited_at"] = {"module": "product_rank", "category": category}
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 认证失败，停止本轮热销榜同步: %s", category, e)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(category)
                    return stats
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.exception("[%s] 同步失败: %s", category, e)
                    stats["errors"].append(category)

                # 品类间延迟
                _sleep_between(
                    _env_float("CHANMAMA_CATEGORY_DELAY_MIN_SECONDS", 60),
                    _env_float("CHANMAMA_CATEGORY_DELAY_MAX_SECONDS", 90),
                )

            logger.info("热销榜同步完成: %d品类 %d商品 %d失败",
                        stats["categories"], stats["products"], len(stats["errors"]))
            stats["batch_limit"] = batch_limit
            stats["remaining_categories"] = len(self._pending_official_category_items(target_date, "product_rank"))
            if stats["categories"] or stats["products"]:
                self._reset_rate_limit_backoff("product_rank_success")
            return stats
        finally:
            self._release_task("product_rank")
            if collector_acquired:
                self._release_collector()

    def sync_product_rank(
        self,
        target_date: date | None = None,
        only_missing: bool = False,
        use_collector_lock: bool = True,
    ) -> dict:
        """Sync official product hot-rank Top100 by official top category."""
        collector_acquired = False
        if use_collector_lock:
            if not self._try_acquire_collector("product_rank"):
                return self._collector_running_response("product_rank")
            collector_acquired = True

        if not self._try_acquire_task("product_rank"):
            if collector_acquired:
                self._release_collector()
            return {"status": "skipped", "reason": "product_rank task already running"}

        if target_date is None:
            target_date = _cst_today() - timedelta(days=1)
        scoped = self._date_scope_guard(target_date, "product_rank")
        if scoped:
            self._release_task("product_rank")
            if collector_acquired:
                self._release_collector()
            return scoped

        try:
            rank_date = target_date.isoformat()
            cooldown = self._cooldown_guard()
            if cooldown:
                return cooldown

            client = self._get_client()
            existing_counts = self.product_rank_category_counts(target_date) if only_missing else {}
            expected = self._expected_top_n("product_rank")
            batch_limit = _env_int("CHANMAMA_PRODUCT_RANK_CATEGORY_BATCH_LIMIT", len(PRODUCT_TOP_CATEGORIES)) if only_missing else len(PRODUCT_TOP_CATEGORIES)
            if batch_limit <= 0:
                batch_limit = len(PRODUCT_TOP_CATEGORIES)

            stats = {
                "status": "ok",
                "categories": 0,
                "products": 0,
                "errors": [],
                "source": PRODUCT_RANK_SOURCE,
                "endpoint": PRODUCT_RANK_ENDPOINT_CANDIDATES[0],
                "category_taxonomy": "official_product_category_v7",
                "sort_field": "yesterday_sale_rank",
            }
            attempted_categories = 0

            for category_info in PRODUCT_TOP_CATEGORIES:
                category = str(category_info.get("name") or "").strip()
                category_id = str(category_info.get("id") or "").strip()
                if not category or not category_id:
                    continue
                if only_missing and existing_counts.get(category, 0) >= expected:
                    continue
                if attempted_categories >= batch_limit:
                    break
                attempted_categories += 1
                log_id = self._log_start("product_rank", category=category, keyword=category_id)
                t0 = time.time()

                try:
                    data = client.product_hot_rank(
                        category_id=category_id,
                        page=1,
                        size=expected,
                        rank_type=os.getenv("CHANMAMA_PRODUCT_RANK_TYPE", "1"),
                    )
                    source = data.get("_rank_source") or {}
                    ranked = self._rank_product_hot_items(data, category, top_n=expected)
                    if not ranked:
                        ms = int((time.time() - t0) * 1000)
                        self._log_end(log_id, "empty", 0, 0, ms, error="empty official product hot rank result")
                        stats["errors"].append(f"{category}:empty")
                        if attempted_categories < batch_limit:
                            _sleep_between(
                                _env_float("CHANMAMA_CATEGORY_DELAY_MIN_SECONDS", 60),
                                _env_float("CHANMAMA_CATEGORY_DELAY_MAX_SECONDS", 90),
                            )
                        continue

                    saved = 0
                    with self._session() as s:
                        self._replace_rank_snapshot(s, rank_date, category, ranked)
                        for p in ranked:
                            self._upsert_product_row(s, p, rank_date)
                            saved += 1
                        s.commit()

                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", len(ranked), saved, ms)
                    stats["categories"] += 1
                    stats["products"] += saved
                    stats["endpoint"] = source.get("endpoint") or stats["endpoint"]

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(category)
                    stats["limited_at"] = {"module": "product_rank", "category": category}
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(category)
                    return stats
                except APIError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    if "product hot rank endpoint unavailable" in str(e):
                        stats["status"] = "unsupported_or_endpoint_not_found"
                        stats["errors"].append(category)
                        stats["last_error"] = str(e)
                        return stats
                    stats["errors"].append(category)
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.exception("[%s] official product hot-rank sync failed: %s", category, e)
                    stats["errors"].append(category)

                if attempted_categories < batch_limit:
                    _sleep_between(
                        _env_float("CHANMAMA_CATEGORY_DELAY_MIN_SECONDS", 60),
                        _env_float("CHANMAMA_CATEGORY_DELAY_MAX_SECONDS", 90),
                    )

            stats["batch_limit"] = batch_limit
            stats["remaining_categories"] = len(self._pending_official_category_items(target_date, "product_rank"))
            if stats["categories"] or stats["products"]:
                self._reset_rate_limit_backoff("product_rank_success")
            return stats
        finally:
            self._release_task("product_rank")
            if collector_acquired:
                self._release_collector()

    @staticmethod
    def _extract_product_hot_items(data: dict) -> list[dict]:
        payload = data.get("data") if isinstance(data, dict) else None
        candidates: list[list] = []
        if isinstance(payload, list):
            candidates.append(payload)
        elif isinstance(payload, dict):
            for key in ("list", "items", "products", "rank_list", "rankList", "data"):
                value = payload.get(key)
                if isinstance(value, list):
                    candidates.append(value)
                elif isinstance(value, dict):
                    nested = value.get("list") or value.get("items") or value.get("products")
                    if isinstance(nested, list):
                        candidates.append(nested)
        for items in candidates:
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
        return []

    @staticmethod
    def _flatten_product_item(item: dict) -> dict:
        merged: dict = {}
        for key in ("product", "product_info", "productInfo", "goods", "item"):
            value = item.get(key)
            if isinstance(value, dict):
                merged.update(value)
        merged.update(item)
        return merged

    @staticmethod
    def _string_field(item: dict, keys: list[str], max_length: int = 500) -> str:
        for key in keys:
            value = item.get(key)
            if isinstance(value, list) and value:
                value = value[0]
            if isinstance(value, dict):
                value = value.get("url") or value.get("image") or value.get("name") or value.get("title")
            if value not in (None, ""):
                return _clip_text(value, max_length)
        return ""

    @classmethod
    def _decimal_field(cls, item: dict, keys: list[str]) -> Decimal:
        return _dec(_num(cls._first_present(item, keys)))

    @classmethod
    def _int_field(cls, item: dict, keys: list[str]) -> int:
        return _count_int(_num(cls._first_present(item, keys)))

    def _normalize_product_hot_item(self, item: dict, category: str) -> dict | None:
        d = self._flatten_product_item(item)
        promotion_id = self._string_field(d, [
            "promotion_id", "product_promotion_id", "dy_promotion_id", "product_id", "id",
        ], 32)
        title = self._string_field(d, ["title", "product_title", "name", "product_name"], 500)
        if not promotion_id or not title:
            return None
        shop = d.get("shop") if isinstance(d.get("shop"), dict) else {}
        shop_info = d.get("shop_info") if isinstance(d.get("shop_info"), dict) else {}
        category_value = d.get("v11_category") or d.get("category") or d.get("category_info") or category
        if isinstance(category_value, dict):
            v11_category = self._string_field(category_value, ["name", "label", "title"], 100)
        else:
            v11_category = _clip_text(category_value or category, 100)
        price = self._decimal_field(d, [
            "trade_price_text", "sku_union_price_text", "discount_price", "final_price",
            "price", "product_price", "selling_price", "trade_price", "sku_union_price", "coupon_price",
        ])
        day30_amount = self._decimal_field(d, [
            "day30_amount", "day30_amount_v2", "total_amount_30", "amount_30", "gmv_30",
            "sales_amount_30", "month_amount", "amount_text_cmm_ind", "amount_text", "amount",
        ])
        day30_volume = self._int_field(d, [
            "day30_volume", "total_volume_30", "volume_30", "sales_30", "month_sales", "sales",
            "order_count_text_cmm_ind", "order_count_text", "order_count",
        ])
        return {
            "promotion_id": promotion_id,
            "title": title,
            "image": self._string_field(d, ["image", "image_url", "cover", "product_img", "pic", "thumb"], 500),
            "day30_amount": float(day30_amount),
            "day30_volume": day30_volume,
            "day_amount": float(self._decimal_field(d, ["day_amount", "day_amount_v2", "amount_1", "total_amount_1", "yesterday_amount"])),
            "day_volume": self._int_field(d, ["day_volume", "volume_1", "total_volume_1", "yesterday_volume_text_cmm_ind", "day_order_count_text_cmm_ind", "yesterday_volume", "day_order_count"]),
            "total_sales": self._int_field(d, ["total_sales", "sales", "history_total_volume_text_cmm_ind", "history_total_volume_text", "history_total_volume", "total_volume", "volume"]),
            "price": float(price),
            "market_price": self._int_field(d, ["market_price", "origin_price", "original_price"]),
            "shop_name": self._string_field({**shop, **shop_info, **d}, ["shop_name", "name"], 200),
            "shop_id": self._string_field({**shop, **shop_info, **d}, ["shop_id", "id"], 32),
            "brand_name": self._string_field(d, ["brand_name", "brand"], 100),
            "good_comment_rate": self._int_field(d, ["good_comment_rate", "good_rate"]),
            "aweme_count_30": self._int_field(d, ["day30_aweme_count", "aweme_count_30"]),
            "live_count_30": self._int_field(d, ["day30_live_count", "live_count_30"]),
            "author_count_30": self._int_field(d, ["day30_author_count", "author_count_30"]),
            "v11_category": v11_category,
            "product_id": self._string_field(d, ["product_id"], 32),
            "dy_promotion_id": self._string_field(d, ["dy_promotion_id"], 32),
            "discount_price": float(price),
            "brand_code": self._string_field(d, ["brand_code"], 32),
            "sales_inc": self._int_field(d, ["sales_inc", "volume_inc"]),
            "volume_365": self._int_field(d, ["volume_365", "day365_volume"]),
            "amount_365": float(self._decimal_field(d, ["amount_365", "amount_365_v2", "day365_amount"])),
            "volume_90": self._int_field(d, ["volume_90", "day90_volume"]),
            "day30_order": self._int_field(d, ["day30_order_count", "order_count_30"]),
            "day30_aweme_cnt": self._int_field(d, ["day30_aweme_count", "aweme_count_30"]),
            "day30_live_cnt": self._int_field(d, ["day30_live_count", "live_count_30"]),
            "day30_author_cnt": self._int_field(d, ["day30_author_count", "author_count_30"]),
            "day7_amount": float(self._decimal_field(d, ["day7_amount", "amount_7"])),
            "day7_volume": self._int_field(d, ["day7_volume", "volume_7"]),
            "product_rate": float(self._decimal_field(d, ["product_rate", "commission_rate", "rate"])),
            "shop_score": float(self._decimal_field(d, ["shop_score", "dsr"])),
            "post_fee": self._int_field(d, ["post_fee"]),
            "platform": self._string_field(d, ["platform"], 20),
            "v11_cat_level": self._string_field(d, ["v11_category_level"], 10),
            "source": PRODUCT_RANK_SOURCE,
            "raw": item,
        }

    def _rank_product_hot_items(self, data: dict, category: str, top_n: int = 100) -> list[dict]:
        ranked: list[dict] = []
        seen: set[str] = set()
        for item in self._extract_product_hot_items(data):
            normalized = self._normalize_product_hot_item(item, category)
            if not normalized:
                continue
            pid = normalized["promotion_id"]
            if pid in seen:
                continue
            seen.add(pid)
            ranked.append(normalized)
            if len(ranked) >= top_n:
                break
        return ranked

    def _collect_promotion_ids(self, client, keywords: list[str]) -> list[dict]:
        """从多个关键词搜索视频，收集 promotion_id"""
        seen = set()
        all_pids = []
        max_pages = _env_int("CHANMAMA_AWEME_SEARCH_MAX_PAGES", 2)
        page_size = _env_int("CHANMAMA_AWEME_SEARCH_PAGE_SIZE", 20)
        for kw in keywords:
            for page in range(1, max_pages + 1):
                try:
                    data = client.aweme_search(kw, page=page, size=page_size,
                                               sort_field="like_count", sort_order="desc")
                    for a in data.get("data", {}).get("list", []):
                        p = (a.get("product_info", {}) or {})
                        pid = p.get("promotion_id", "")
                        if pid and pid not in seen:
                            seen.add(pid)
                            all_pids.append({
                                "promotion_id": pid,
                                "title": p.get("title", ""),
                                "image": p.get("image", ""),
                            })
                    pi = data.get("data", {}).get("page_info", {})
                    if page >= pi.get("totalPage", 0) or not data.get("data", {}).get("list"):
                        break
                except RateLimitError:
                    raise
                except APIError as e:
                    logger.warning("[%s] aweme_search API error on page %s: %s", kw, page, e)
                    break
                except Exception as e:
                    logger.warning("[%s] aweme_search failed on page %s: %s", kw, page, e)
                    break
                _sleep_with_jitter(_env_float("CHANMAMA_PAGE_DELAY_SECONDS", 0.8), 0.4)
        return all_pids

    def _get_product_details(self, client, pids: list[dict]) -> dict:
        """批量获取商品详情"""
        details = {}
        for i, p in enumerate(pids):
            pid = p["promotion_id"]
            try:
                data = client.get("/v1/product/detail", params={"promotion_id": pid})
                details[pid] = {**p, **data.get("data", {})}
            except RateLimitError:
                raise
            except APIError as e:
                if "频繁" in str(e):
                    time.sleep(10)
                    try:
                        data = client.get("/v1/product/detail", params={"promotion_id": pid})
                        details[pid] = {**p, **data.get("data", {})}
                    except Exception:
                        pass
            except Exception:
                pass
            _sleep_with_jitter(_env_float("CHANMAMA_DETAIL_DELAY_SECONDS", 0.5), 0.3)
        return details

    def _rank_products(self, details: dict, top_n: int = 100) -> list[dict]:
        ranked = []
        for pid, d in details.items():
            ranked.append({
                "promotion_id": pid,
                "title": d.get("title") or d.get("product_title", ""),
                "image": d.get("image", ""),
                "day30_amount": float(d.get("day30_amount") or d.get("day30_amount_v2") or 0),
                "day30_volume": _int(d.get("day30_volume")),
                "day_amount": float(d.get("day_amount") or d.get("day_amount_v2") or 0),
                "day_volume": _int(d.get("day_volume")),
                "total_sales": _int(d.get("sales")),
                "price": float(d.get("discount_price") or d.get("final_price") or 0),
                "market_price": _int(d.get("market_price")),
                "shop_name": d.get("shop_name", ""),
                "shop_id": d.get("shop_id", ""),
                "brand_name": d.get("brand_name") or "",
                "good_comment_rate": _int(d.get("good_comment_rate")),
                "aweme_count_30": _int(d.get("day30_aweme_count")),
                "live_count_30": _int(d.get("day30_live_count")),
                "author_count_30": _int(d.get("day30_author_count")),
                "v11_category": (d.get("v11_category", {}) or {}).get("name", ""),
                # for product table
                "product_id": d.get("product_id", ""),
                "dy_promotion_id": d.get("dy_promotion_id", ""),
                "discount_price": float(d.get("discount_price") or 0),
                "brand_code": d.get("brand_code") or "",
                "sales_inc": _int(d.get("sales_inc")),
                "volume_365": _int(d.get("volume_365")),
                "amount_365": float(d.get("amount_365_v2") or 0),
                "volume_90": _int(d.get("volume_90")),
                "day30_order": _int(d.get("day30_order_count")),
                "day30_aweme_cnt": _int(d.get("day30_aweme_count")),
                "day30_live_cnt": _int(d.get("day30_live_count")),
                "day30_author_cnt": _int(d.get("day30_author_count")),
                "day7_amount": float(d.get("day7_amount") or 0),
                "day7_volume": _int(d.get("day7_volume")),
                "product_rate": float(d.get("product_rate") or 0),
                "shop_score": float(d.get("shop_score") or 0),
                "post_fee": _int(d.get("post_fee")),
                "platform": d.get("platform", ""),
                "v11_cat_level": d.get("v11_category_level", ""),
            })
        ranked.sort(key=lambda x: x["day30_amount"], reverse=True)
        return ranked[:top_n]

    def _replace_rank_snapshot(self, s: Session, rank_date: str, category: str, ranked: list[dict]):
        """替换指定日期+品类的 Top100 快照。"""
        s.query(ProductRank).filter(
            ProductRank.rank_date == date.fromisoformat(rank_date),
            ProductRank.category == category,
        ).delete(synchronize_session=False)
        for rank, p in enumerate(ranked, 1):
            self._insert_rank_row(s, rank_date, category, rank, p)

    def _insert_rank_row(self, s: Session, rank_date: str, category: str, rank: int, p: dict):
        from sqlalchemy.dialects.mysql import insert
        stmt = insert(ProductRank).values(
            rank_date=date.fromisoformat(rank_date),
            category=category,
            rank=rank,
            promotion_id=p["promotion_id"],
            title=p["title"],
            image_url=p["image"],
            day30_amount=Decimal(str(p["day30_amount"])),
            day30_volume=p["day30_volume"],
            day_amount=Decimal(str(p["day_amount"])),
            day_volume=p["day_volume"],
            total_sales=p["total_sales"],
            price=Decimal(str(p["price"])),
            market_price=p["market_price"],
            shop_name=p["shop_name"],
            shop_id=p["shop_id"],
            brand_name=p["brand_name"],
            good_comment_rate=p["good_comment_rate"],
            aweme_count_30=p["aweme_count_30"],
            live_count_30=p["live_count_30"],
            author_count_30=p["author_count_30"],
            v11_category=p["v11_category"],
        )
        s.execute(stmt)
        return None

    def _upsert_product_row(self, s: Session, p: dict, rank_date: str):
        from sqlalchemy.dialects.mysql import insert
        stmt = insert(Product).values(
            promotion_id=p["promotion_id"],
            title=p["title"],
            image_url=p["image"],
            product_id=p.get("product_id", ""),
            dy_promotion_id=p.get("dy_promotion_id", ""),
            price=Decimal(str(p["price"])),
            market_price=p.get("market_price", 0),
            discount_price=Decimal(str(p.get("discount_price", 0))),
            shop_id=p.get("shop_id", ""),
            shop_name=p.get("shop_name", ""),
            brand_name=p.get("brand_name", ""),
            brand_code=p.get("brand_code", ""),
            sales=p.get("total_sales", 0),
            sales_inc=p.get("sales_inc", 0),
            volume_365=p.get("volume_365", 0),
            amount_365=Decimal(str(p.get("amount_365", 0))),
            volume_90=p.get("volume_90", 0),
            day30_amount=Decimal(str(p.get("day30_amount", 0))),
            day30_volume=p.get("day30_volume", 0),
            day30_order=p.get("day30_order", 0),
            day30_aweme_cnt=p.get("day30_aweme_cnt", 0),
            day30_live_cnt=p.get("day30_live_cnt", 0),
            day30_author_cnt=p.get("day30_author_cnt", 0),
            day7_amount=Decimal(str(p.get("day7_amount", 0))),
            day7_volume=p.get("day7_volume", 0),
            day_amount=Decimal(str(p.get("day_amount", 0))),
            day_volume=p.get("day_volume", 0),
            good_comment_rate=p.get("good_comment_rate", 0),
            product_rate=Decimal(str(p.get("product_rate", 0))),
            shop_score=Decimal(str(p.get("shop_score", 0))),
            post_fee=p.get("post_fee", 0),
            platform=p.get("platform", ""),
            v11_category=p.get("v11_category", ""),
            v11_cat_level=p.get("v11_cat_level", ""),
            raw_json=p,
        )
        s.execute(stmt.on_duplicate_key_update(
            title=stmt.inserted.title,
            image_url=stmt.inserted.image_url,
            price=stmt.inserted.price,
            discount_price=stmt.inserted.discount_price,
            shop_name=stmt.inserted.shop_name,
            brand_name=stmt.inserted.brand_name,
            sales=stmt.inserted.sales,
            sales_inc=stmt.inserted.sales_inc,
            volume_365=stmt.inserted.volume_365,
            amount_365=stmt.inserted.amount_365,
            day30_amount=stmt.inserted.day30_amount,
            day30_volume=stmt.inserted.day30_volume,
            day30_order=stmt.inserted.day30_order,
            day30_aweme_cnt=stmt.inserted.day30_aweme_cnt,
            day30_live_cnt=stmt.inserted.day30_live_cnt,
            day30_author_cnt=stmt.inserted.day30_author_cnt,
            day7_amount=stmt.inserted.day7_amount,
            day7_volume=stmt.inserted.day7_volume,
            day_amount=stmt.inserted.day_amount,
            day_volume=stmt.inserted.day_volume,
        ))
        return None

    # ============================================================
    # 达人数据采集
    # ============================================================

    def sync_daren(
        self,
        target_date: date | None = None,
        keyword_limit: int | None = None,
        max_pages: int | None = None,
        page_size: int | None = None,
        author_type: str | None = None,
        category_id: str | None = None,
        sort_field: str | None = None,
        sort_order: str | None = None,
        use_collector_lock: bool = True,
    ) -> dict:
        """按关键词搜索达人，批量入库（按 author_id 去重更新）"""
        collector_acquired = False
        if use_collector_lock:
            if not self._try_acquire_collector("daren"):
                return self._collector_running_response("daren")
            collector_acquired = True

        if not self._try_acquire_task("daren"):
            logger.warning("达人同步已在运行，跳过本次触发")
            if collector_acquired:
                self._release_collector()
            return {"status": "skipped", "reason": "daren task already running"}

        if target_date is None:
            target_date = _cst_today() - timedelta(days=1)
        scoped = self._date_scope_guard(target_date, "daren")
        if scoped:
            self._release_task("daren")
            if collector_acquired:
                self._release_collector()
            return scoped

        if max_pages is None:
            max_pages = _env_int("CHANMAMA_DAREN_MAX_PAGES", 2)
        if page_size is None:
            page_size = _env_int("CHANMAMA_DAREN_PAGE_SIZE", 20)
        if keyword_limit is None:
            keyword_limit = _env_int("CHANMAMA_DAREN_KEYWORD_LIMIT", 1)
        if author_type is None:
            author_type = os.getenv("CHANMAMA_DAREN_AUTHOR_TYPE", "0")
        if category_id is None:
            category_id = os.getenv("CHANMAMA_DAREN_CATEGORY_ID", "-1")
        if sort_field is None:
            sort_field = os.getenv("CHANMAMA_DAREN_SORT_FIELD", "follower_count")
        if sort_order is None:
            sort_order = os.getenv("CHANMAMA_DAREN_SORT_ORDER", "desc")
        keywords = DAREN_KEYWORDS[:max(1, min(keyword_limit, len(DAREN_KEYWORDS)))]

        logger.info("=" * 60)
        logger.info("开始同步达人数据 (%d/%d 个关键词, %d 页/关键词)", len(keywords), len(DAREN_KEYWORDS), max_pages)
        logger.info("=" * 60)

        try:
            cooldown = self._cooldown_guard()
            if cooldown:
                return cooldown

            client = self._get_client()
            stats = {
                "status": "ok",
                "rank_date": target_date.isoformat(),
                "keyword_limit": len(keywords),
                "fetched": 0,
                "raw_saved": 0,
                "saved": 0,
                "snapshotted": 0,
                "filtered": 0,
                "filters": self._daren_filter_summary(),
                "errors": [],
            }
            seen = set()

            from sqlalchemy.dialects.mysql import insert

            for kw in keywords:
                log_id = self._log_start("daren_search", keyword=kw)
                t0 = time.time()
                kw_fetched = 0
                kw_saved = 0
                kw_filtered = 0

                try:
                    for page in range(1, max_pages + 1):
                        data = client.daren_search(kw, page=page, size=page_size,
                                                   sort_field=sort_field, sort_order=sort_order,
                                                   author_type=author_type, category_id=category_id)
                        items = data.get("data", {}).get("list", [])
                        page_info = data.get("data", {}).get("page_info", {})
                        if not items:
                            break

                        with self._session() as s:
                            for d in items:
                                aid = d.get("author_id", "")
                                if not aid or aid in seen:
                                    continue
                                seen.add(aid)
                                kw_fetched += 1
                                self._upsert_daren_row(s, d)
                                if self._daren_passes_basic_filter(d):
                                    kw_saved += 1
                                    self._upsert_daren_snapshot_row(s, d, target_date, kw, rank=kw_saved)
                                else:
                                    kw_filtered += 1

                            s.commit()

                        total_pages = page_info.get("totalPage", 0)
                        if page >= total_pages:
                            break
                        _sleep_with_jitter(_env_float("CHANMAMA_PAGE_DELAY_SECONDS", 0.8), 0.4)

                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", kw_fetched, kw_fetched, ms)
                    stats["fetched"] += kw_fetched
                    stats["raw_saved"] += kw_fetched
                    stats["saved"] += kw_fetched
                    stats["snapshotted"] += kw_saved
                    stats["filtered"] += kw_filtered
                    logger.info("[%s] 采集 %d 达人, 快照 %d, 过滤 %d, 累计快照 %d", kw, kw_fetched, kw_saved, kw_filtered, stats["saved"])

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 触发限流，停止本轮达人同步: %s", kw, e)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(kw)
                    stats["limited_at"] = {"module": "daren", "category": kw}
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 认证失败，停止本轮达人同步: %s", kw, e)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(kw)
                    return stats
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.exception("[%s] 同步失败: %s", kw, e)
                    stats["errors"].append(kw)

                _sleep_between(
                    _env_float("CHANMAMA_GROUP_DELAY_MIN_SECONDS", 20),
                    _env_float("CHANMAMA_GROUP_DELAY_MAX_SECONDS", 60),
                )

            logger.info("达人同步完成: %d 达人, %d 失败", stats["saved"], len(stats["errors"]))
            if stats["raw_saved"] or stats["snapshotted"]:
                self._reset_rate_limit_backoff("daren_success")
            return stats
        finally:
            self._release_task("daren")
            if collector_acquired:
                self._release_collector()

    def _daren_filter_enabled(self) -> bool:
        return os.getenv("CHANMAMA_DAREN_BASIC_FILTER_ENABLED", "true").lower() in {"1", "true", "yes", "on"}

    def _daren_filter_summary(self) -> dict:
        return {
            "enabled": self._daren_filter_enabled(),
            "max_followers_exclusive": _env_int("CHANMAMA_DAREN_MAX_FOLLOWERS_EXCLUSIVE", 5_000_000),
            "require_live": os.getenv("CHANMAMA_DAREN_REQUIRE_LIVE", "true").lower() in {"1", "true", "yes", "on"},
            "require_goods": os.getenv("CHANMAMA_DAREN_REQUIRE_GOODS", "true").lower() in {"1", "true", "yes", "on"},
        }

    def _daren_has_goods_record(self, d: dict) -> bool:
        amount_or_volume_fields = [
            ["bring_total_amount_30_text_cmm_ind", "total_amount_30_text_cmm_ind", "total_amount_30"],
            ["bring_total_volume_30_text_cmm_ind", "total_volume_30_text_cmm_ind", "total_volume_30"],
            ["live_total_amount_30_text_cmm_ind", "live_total_amount_30"],
            ["live_total_volume_30_text_cmm_ind", "live_total_volume_30"],
            ["aweme_total_amount_30_text_cmm_ind", "aweme_total_amount_30"],
            ["aweme_total_volume_30_text_cmm_ind", "aweme_total_volume_30"],
        ]
        if _count_int(d.get("product_count")) > 0:
            return True
        return any(self._daren_decimal(d, keys) > 0 for keys in amount_or_volume_fields)

    def _daren_passes_basic_filter(self, d: dict) -> bool:
        if not self._daren_filter_enabled():
            return True
        max_followers = _env_int("CHANMAMA_DAREN_MAX_FOLLOWERS_EXCLUSIVE", 5_000_000)
        follower_count = _count_int(d.get("follower_count"))
        if follower_count >= max_followers:
            return False
        if os.getenv("CHANMAMA_DAREN_REQUIRE_LIVE", "true").lower() in {"1", "true", "yes", "on"}:
            if _count_int(d.get("live_count_30")) <= 0:
                return False
        if os.getenv("CHANMAMA_DAREN_REQUIRE_GOODS", "true").lower() in {"1", "true", "yes", "on"}:
            if not self._daren_has_goods_record(d):
                return False
        return True

    def _upsert_daren_row(self, s: Session, d: dict):
        from sqlalchemy.dialects.mysql import insert
        import json as _json

        def _parse_num(text):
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

        def _parse_price_range(ps):
            if not ps or not isinstance(ps, str):
                return None, None
            cleaned = (
                ps.replace("￥", "")
                .replace("¥", "")
                .replace(",", "")
                .replace(" ", "")
            )
            parts = cleaned.split('-')
            try:
                lo = _parse_num(parts[0]) if parts[0] else None
                hi = _parse_num(parts[1]) if len(parts) > 1 and parts[1] else lo
                return lo, hi
            except (ValueError, IndexError):
                return None, None

        def _safe_money(value, max_value=Decimal("99999999.99")):
            if value is None:
                return Decimal("0")
            try:
                parsed = Decimal(str(value))
            except Exception:
                return Decimal("0")
            if parsed < 0:
                return Decimal("0")
            if parsed > max_value:
                return max_value
            return parsed

        def _safe_count(value):
            parsed = _parse_num(value)
            return _count_int(parsed if parsed is not None else value)

        def _safe_metric(value):
            parsed = _parse_num(value)
            if parsed is None or parsed < 0:
                return Decimal("0")
            return Decimal(str(parsed))

        lo, hi = _parse_price_range(d.get("take_product_price_range"))
        v6cats = d.get("with_goods_category_v_6", [])
        v7cats = d.get("with_goods_category_v_7", [])
        v11cats = d.get("with_goods_category_v_11", [])

        stmt = insert(Daren).values(
            author_id=d.get("author_id", ""),
            nickname=d.get("nickname", ""),
            avatar=d.get("avatar", ""),
            follower_count=_safe_count(d.get("follower_count")),
            follower_incr=_safe_count(d.get("follower_incr")),
            gmv_30_text=d.get("bring_total_amount_30_text", "") or d.get("total_amount_30_text", ""),
            gmv_30_num=_safe_metric(d.get("bring_total_amount_30_text_cmm_ind") or d.get("total_amount_30_text_cmm_ind")),
            volume_30_text=d.get("bring_total_volume_30_text", "") or d.get("total_volume_30_text", ""),
            volume_30_num=_safe_metric(d.get("bring_total_volume_30_text_cmm_ind") or d.get("total_volume_30_text_cmm_ind")),
            live_count_30=_safe_count(d.get("live_count_30")),
            live_avg_uv=_safe_count(d.get("live_average_uv_30")),
            live_pv_medium=_safe_count(d.get("live_pv_medium")),
            live_room_id=d.get("live_room_id", ""),
            live_rate_text=d.get("live_rate_30_text", ""),
            aweme_count_30=_safe_count(d.get("author_aweme_count_30") or d.get("aweme_count")),
            aweme_avg_play=_safe_count(d.get("aweme_avg_play_count_30")),
            aweme_avg_like=_safe_count(d.get("aweme_avg_digg_count_30")),
            bring_products=1 if (d.get("bring_products_30") or d.get("bring_live_products")) else 0,
            product_count=_safe_count(d.get("product_count")),
            shop_count=_safe_count(d.get("shop_count") or d.get("total_shop_30")),
            bring_price_min=_safe_money(lo),
            bring_price_max=_safe_money(hi),
            v6_category=v6cats[0] if v6cats else "",
            v7_category=v7cats[0] if v7cats else "",
            v11_category=v11cats[0] if v11cats else "",
            city=d.get("city", ""),
            province=d.get("province", ""),
            author_type=_safe_count(d.get("author_type")),
            raw_json=_json.loads(_json.dumps(d, ensure_ascii=False)),
        )
        s.execute(stmt.on_duplicate_key_update(
            nickname=stmt.inserted.nickname,
            avatar=stmt.inserted.avatar,
            follower_count=stmt.inserted.follower_count,
            follower_incr=stmt.inserted.follower_incr,
            gmv_30_text=stmt.inserted.gmv_30_text,
            gmv_30_num=stmt.inserted.gmv_30_num,
            volume_30_text=stmt.inserted.volume_30_text,
            volume_30_num=stmt.inserted.volume_30_num,
            live_count_30=stmt.inserted.live_count_30,
            live_avg_uv=stmt.inserted.live_avg_uv,
            live_pv_medium=stmt.inserted.live_pv_medium,
            live_room_id=stmt.inserted.live_room_id,
            live_rate_text=stmt.inserted.live_rate_text,
            aweme_count_30=stmt.inserted.aweme_count_30,
            aweme_avg_play=stmt.inserted.aweme_avg_play,
            aweme_avg_like=stmt.inserted.aweme_avg_like,
            bring_products=stmt.inserted.bring_products,
            product_count=stmt.inserted.product_count,
            shop_count=stmt.inserted.shop_count,
            bring_price_min=stmt.inserted.bring_price_min,
            bring_price_max=stmt.inserted.bring_price_max,
            v6_category=stmt.inserted.v6_category,
            v7_category=stmt.inserted.v7_category,
            v11_category=stmt.inserted.v11_category,
            city=stmt.inserted.city,
            province=stmt.inserted.province,
            raw_json=stmt.inserted.raw_json,
        ))
        return None

    @staticmethod
    def _daren_decimal(item: dict, keys: list[str]) -> Decimal:
        for key in keys:
            value = item.get(key)
            if value not in (None, "", "-"):
                return _dec(_num(value))
        return Decimal("0")

    @staticmethod
    def _daren_count(value) -> int:
        if value in (None, "", "-"):
            return 0
        return _count_int(value)

    @staticmethod
    def _daren_main_sale_category(item: dict) -> str:
        categories = item.get("main_sale_categories") or item.get("main_sale_category") or ""
        if isinstance(categories, list):
            names = []
            for row in categories:
                if isinstance(row, dict):
                    name = row.get("name") or row.get("cat_name") or row.get("label") or row.get("category_name")
                else:
                    name = str(row)
                if name:
                    names.append(str(name))
            return ",".join(names[:3])
        if isinstance(categories, dict):
            return str(categories.get("name") or categories.get("cat_name") or categories.get("label") or "")
        return str(categories or "")

    def _upsert_daren_snapshot_row(self, s: Session, d: dict, rank_date: date, category_group: str, rank: int):
        from sqlalchemy.dialects.mysql import insert
        import json as _json

        author_id = str(d.get("author_id") or "")
        if not author_id:
            return None
        raw = _json.loads(_json.dumps(d, ensure_ascii=False))
        stmt = insert(DarenSnapshot).values(
            rank_date=rank_date,
            category_group=category_group,
            category_source=CATEGORY_SOURCE_STAR,
            category_confidence=Decimal("0.80"),
            category_version="official_star_v1",
            rank=rank,
            author_id=author_id,
            nickname=d.get("nickname", ""),
            follower_count=self._daren_count(d.get("follower_count")),
            follower_incr=self._daren_count(d.get("follower_incr")),
            gmv_30_num=self._daren_decimal(d, ["bring_total_amount_30_text_cmm_ind", "total_amount_30_text_cmm_ind", "total_amount_30"]),
            volume_30_num=self._daren_decimal(d, ["bring_total_volume_30_text_cmm_ind", "total_volume_30_text_cmm_ind", "total_volume_30"]),
            live_count_30=self._daren_count(d.get("live_count_30")),
            aweme_count_30=self._daren_count(d.get("author_aweme_count_30") or d.get("aweme_count")),
            product_count=self._daren_count(d.get("product_count")),
            shop_count=self._daren_count(d.get("shop_count") or d.get("total_shop_30")),
            live_amount_30=self._daren_decimal(d, ["live_total_amount_30_text_cmm_ind", "live_total_amount_30"]),
            live_volume_30=self._daren_decimal(d, ["live_total_volume_30_text_cmm_ind", "live_total_volume_30"]),
            aweme_amount_30=self._daren_decimal(d, ["aweme_total_amount_30_text_cmm_ind", "aweme_total_amount_30"]),
            aweme_volume_30=self._daren_decimal(d, ["aweme_total_volume_30_text_cmm_ind", "aweme_total_volume_30"]),
            main_sale_category=self._daren_main_sale_category(d),
            raw_json=raw,
        )
        s.execute(stmt.on_duplicate_key_update(
            rank=stmt.inserted.rank,
            nickname=stmt.inserted.nickname,
            follower_count=stmt.inserted.follower_count,
            follower_incr=stmt.inserted.follower_incr,
            gmv_30_num=stmt.inserted.gmv_30_num,
            volume_30_num=stmt.inserted.volume_30_num,
            live_count_30=stmt.inserted.live_count_30,
            aweme_count_30=stmt.inserted.aweme_count_30,
            product_count=stmt.inserted.product_count,
            shop_count=stmt.inserted.shop_count,
            live_amount_30=stmt.inserted.live_amount_30,
            live_volume_30=stmt.inserted.live_volume_30,
            aweme_amount_30=stmt.inserted.aweme_amount_30,
            aweme_volume_30=stmt.inserted.aweme_volume_30,
            main_sale_category=stmt.inserted.main_sale_category,
            raw_json=stmt.inserted.raw_json,
        ))
        return author_id

    # ============================================================
    # 爆款视频采集
    # ============================================================

    def sync_aweme(
        self,
        target_date: date | None = None,
        keyword_limit: int | None = None,
        keyword_pages: int | None = None,
        product_limit: int | None = None,
        product_pages: int | None = None,
        page_size: int | None = None,
        use_collector_lock: bool = True,
    ) -> dict:
        """采集爆款视频：关键词搜索 + 热销商品关联视频。"""
        collector_acquired = False
        if use_collector_lock:
            if not self._try_acquire_collector("aweme"):
                return self._collector_running_response("aweme")
            collector_acquired = True

        if not self._try_acquire_task("aweme"):
            logger.warning("视频同步已在运行，跳过本次触发")
            if collector_acquired:
                self._release_collector()
            return {"status": "skipped", "reason": "aweme task already running"}

        if keyword_limit is None:
            keyword_limit = _env_int("CHANMAMA_AWEME_KEYWORD_LIMIT", 6)
        if keyword_pages is None:
            keyword_pages = _env_int("CHANMAMA_AWEME_KEYWORD_PAGES", 1)
        if product_limit is None:
            product_limit = _env_int("CHANMAMA_AWEME_PRODUCT_LIMIT", 10)
        if product_pages is None:
            product_pages = _env_int("CHANMAMA_AWEME_PRODUCT_PAGES", 1)
        if page_size is None:
            page_size = _env_int("CHANMAMA_AWEME_PAGE_SIZE", 20)
        if target_date is None:
            target_date = _cst_today() - timedelta(days=1)
        scoped = self._date_scope_guard(target_date, "aweme")
        if scoped:
            self._release_task("aweme")
            if collector_acquired:
                self._release_collector()
            return scoped
        rank_date = target_date.isoformat()

        logger.info("=" * 60)
        logger.info("开始同步爆款视频：关键词 %d 个，商品 %d 个", keyword_limit, product_limit)
        logger.info("=" * 60)

        try:
            cooldown = self._cooldown_guard()
            if cooldown:
                return cooldown

            client = self._get_client()
            stats = {"status": "ok", "rank_date": rank_date, "fetched": 0, "saved": 0, "ranked": 0, "groups": 0, "errors": [], "error_summaries": []}
            raw_seen: set[str] = set()
            rank_seen: set[tuple[str, str]] = set()
            rank_candidates: list[dict] = []
            keyword_groups = self._pending_official_category_items(target_date, "aweme", keyword_limit)
            stats["pending_groups"] = len(keyword_groups)

            for category_group, keywords in keyword_groups:
                kw = keywords[0] if keywords else category_group
                log_id = self._log_start("aweme_keyword", category=category_group, keyword=kw)
                t0 = time.time()
                fetched = 0
                saved = 0
                category_rank_candidates: list[dict] = []
                try:
                    for page in range(1, keyword_pages + 1):
                        data = client.aweme_search(
                            kw, page=page, size=page_size,
                            sort_field="like_count", sort_order="desc",
                        )
                        items = data.get("data", {}).get("list", [])
                        if not items:
                            break

                        with self._session() as s:
                            for item in items:
                                fetched += 1
                                aweme_id = self._upsert_aweme_row(s, item, seen=raw_seen)
                                if aweme_id:
                                    saved += 1
                                candidate = self._aweme_rank_candidate(
                                    item,
                                    category_group=category_group,
                                    category_source=CATEGORY_SOURCE_KEYWORD,
                                    category_confidence=Decimal("0.70"),
                                )
                                key = (candidate["category_group"], candidate["aweme_id"]) if candidate else None
                                if candidate and key not in rank_seen:
                                    rank_seen.add(key)
                                    category_rank_candidates.append(candidate)
                            s.commit()

                        page_info = data.get("data", {}).get("page_info", {})
                        if page >= page_info.get("totalPage", 0):
                            break
                        _sleep_with_jitter(_env_float("CHANMAMA_PAGE_DELAY_SECONDS", 0.8), 0.4)

                    with self._session() as s:
                        rank_stats = self._replace_aweme_rank_snapshots(
                            s,
                            date.fromisoformat(rank_date),
                            category_rank_candidates,
                        )
                        s.commit()
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", fetched, saved, ms)
                    stats["fetched"] += fetched
                    stats["saved"] += saved
                    stats["ranked"] += rank_stats["ranked"]
                    stats["groups"] += rank_stats["groups"]
                    logger.info("[%s] 视频采集 fetched=%d saved=%d", kw, fetched, saved)

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 视频关键词触发限流，停止本轮视频同步: %s", kw, e)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(kw)
                    stats["limited_at"] = {
                        "module": "aweme",
                        "source": "keyword",
                        "category": category_group,
                        "keyword": kw,
                    }
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 视频关键词认证失败，停止本轮视频同步: %s", kw, e)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(kw)
                    return stats
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    summary = _short_sync_error(e, "aweme", category_group)
                    self._log_end(log_id, "error", error=summary, duration_ms=ms)
                    logger.exception("[%s] 视频关键词同步失败: %s", kw, e)
                    stats["errors"].append(kw)
                    stats["error_summaries"].append(summary)

                _sleep_between(
                    _env_float("CHANMAMA_GROUP_DELAY_MIN_SECONDS", 20),
                    _env_float("CHANMAMA_GROUP_DELAY_MAX_SECONDS", 60),
                )

            product_ids = self._top_ranked_product_ids(product_limit, target_date)
            for product_ref in product_ids:
                pid = product_ref["promotion_id"]
                category_group = product_ref["category_group"]
                log_id = self._log_start("aweme_product", keyword=pid)
                t0 = time.time()
                fetched = 0
                saved = 0
                try:
                    for page in range(1, product_pages + 1):
                        data = client.product_aweme_list(pid, page=page, size=page_size)
                        items = data.get("data", {}).get("list", [])
                        if not items:
                            break

                        with self._session() as s:
                            for item in items:
                                fetched += 1
                                aweme_id = self._upsert_aweme_row(s, item, seen=raw_seen, fallback_promotion_id=pid)
                                if aweme_id:
                                    saved += 1
                                candidate = self._aweme_rank_candidate(
                                    item,
                                    category_group=category_group,
                                    category_source=CATEGORY_SOURCE_PRODUCT_RANK,
                                    category_confidence=Decimal("0.90"),
                                    fallback_promotion_id=pid,
                                )
                                key = (candidate["category_group"], candidate["aweme_id"]) if candidate else None
                                if candidate and key not in rank_seen:
                                    rank_seen.add(key)
                                    rank_candidates.append(candidate)
                            s.commit()

                        page_info = data.get("data", {}).get("page_info", {})
                        if page >= page_info.get("totalPage", 0):
                            break
                        _sleep_with_jitter(_env_float("CHANMAMA_PAGE_DELAY_SECONDS", 0.8), 0.4)

                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", fetched, saved, ms)
                    stats["fetched"] += fetched
                    stats["saved"] += saved
                    logger.info("[%s] 商品关联视频 fetched=%d saved=%d", pid, fetched, saved)

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 商品视频触发限流，停止本轮视频同步: %s", pid, e)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(pid)
                    stats["limited_at"] = {
                        "module": "aweme",
                        "source": "product_aweme",
                        "category": category_group,
                        "promotion_id": pid,
                    }
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.warning("[%s] 商品视频认证失败，停止本轮视频同步: %s", pid, e)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(pid)
                    return stats
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    summary = _short_sync_error(e, "aweme", category_group)
                    self._log_end(log_id, "error", error=summary, duration_ms=ms)
                    logger.exception("[%s] 商品视频同步失败: %s", pid, e)
                    stats["errors"].append(pid)
                    stats["error_summaries"].append(summary)

                _sleep_between(
                    _env_float("CHANMAMA_GROUP_DELAY_MIN_SECONDS", 20),
                    _env_float("CHANMAMA_GROUP_DELAY_MAX_SECONDS", 60),
                )

            logger.info("视频同步完成: fetched=%d saved=%d errors=%d",
                        stats["fetched"], stats["saved"], len(stats["errors"]))
            if rank_candidates:
                with self._session() as s:
                    rank_stats = self._replace_aweme_rank_snapshots(s, date.fromisoformat(rank_date), rank_candidates)
                    s.commit()
                stats["ranked"] += rank_stats["ranked"]
                stats["groups"] += rank_stats["groups"]
            if stats["saved"] or stats["ranked"]:
                self._reset_rate_limit_backoff("aweme_success")
            if stats["errors"] and stats.get("status") == "ok":
                stats["status"] = "partial"
                if stats["error_summaries"]:
                    stats["last_error"] = stats["error_summaries"][-1]
            return stats
        finally:
            self._release_task("aweme")
            if collector_acquired:
                self._release_collector()

    def _top_ranked_product_ids(self, limit: int, rank_date: date | None = None) -> list[dict]:
        if limit <= 0:
            return []
        with self._session() as s:
            if rank_date is None:
                rank_date = s.query(sa.func.max(ProductRank.rank_date)).scalar()
                if rank_date is None:
                    return []
            rows = (
                s.query(ProductRank.promotion_id, ProductRank.category)
                .filter(ProductRank.rank_date == rank_date)
                .order_by(ProductRank.day30_amount.desc())
                .limit(limit)
                .all()
            )
            return [{"promotion_id": r[0], "category_group": r[1]} for r in rows if r[0]]

    def _keyword_category_group(self, keyword: str) -> str:
        for category_group, keywords in CATEGORY_KEYWORDS.items():
            if keyword == category_group or keyword in keywords:
                return category_group
        return keyword

    def _aweme_rank_candidate(
        self,
        item: dict,
        category_group: str,
        category_source: str,
        category_confidence: Decimal,
        fallback_promotion_id: str = "",
    ) -> dict | None:
        aweme = item.get("aweme_info") or item.get("aweme") or item
        author = item.get("author_info") or item.get("author") or item.get("author_base") or {}
        product = item.get("product_info") or item.get("product") or {}
        aweme_id = str(
            aweme.get("aweme_id")
            or aweme.get("id")
            or item.get("aweme_id")
            or item.get("id")
            or ""
        )
        if not aweme_id or not category_group:
            return None
        product_promotion_id = str(
            product.get("promotion_id")
            or product.get("product_promotion_id")
            or item.get("promotion_id")
            or item.get("product_promotion_id")
            or fallback_promotion_id
            or ""
        )
        return {
            "category_group": category_group,
            "category_source": category_source,
            "category_confidence": category_confidence,
            "category_version": CATEGORY_VERSION,
            "aweme_id": aweme_id,
            "title": _clip_text(aweme.get("aweme_title") or aweme.get("title") or item.get("title") or "", 500),
            "cover": aweme.get("aweme_cover") or aweme.get("cover") or aweme.get("cover_url") or item.get("cover") or "",
            "author_id": str(author.get("author_id") or author.get("uid") or item.get("author_id") or ""),
            "author_nickname": author.get("nickname") or author.get("author_nickname") or item.get("author_nickname") or "",
            "like_count": _count_int(aweme.get("digg_count") or aweme.get("like_count") or item.get("like_count")),
            "comment_count": _count_int(aweme.get("comment_count") or item.get("comment_count")),
            "share_count": _count_int(aweme.get("share_count") or item.get("share_count")),
            "collect_count": _count_int(aweme.get("collect_count") or item.get("collect_count")),
            "play_count": _count_int(aweme.get("play_count") or item.get("play_count")),
            "duration": _int(aweme.get("duration") or item.get("duration")),
            "product_promotion_id": product_promotion_id,
            "product_title": _clip_text(product.get("title") or product.get("product_title") or item.get("product_title") or "", 500),
        }

    def _replace_aweme_rank_snapshots(self, s: Session, rank_date: date, candidates: list[dict]) -> dict:
        if not candidates:
            return {"groups": 0, "ranked": 0}
        top_n = _env_int("CHANMAMA_AWEME_RANK_TOP_N", 100)
        groups = sorted({c["category_group"] for c in candidates if c.get("category_group")})
        s.query(AwemeRank).filter(
            AwemeRank.rank_date == rank_date,
            AwemeRank.category_group.in_(groups),
        ).delete(synchronize_session=False)

        ranked_total = 0
        for category_group in groups:
            group_items = [c for c in candidates if c["category_group"] == category_group]
            group_items.sort(
                key=lambda x: (
                    x["like_count"],
                    x["comment_count"],
                    x["share_count"],
                    x["collect_count"],
                    x["play_count"],
                ),
                reverse=True,
            )
            for rank, c in enumerate(group_items[:top_n], 1):
                s.add(AwemeRank(
                    rank_date=rank_date,
                    category_group=category_group,
                    category_source=c["category_source"],
                    category_confidence=c["category_confidence"],
                    category_version=c["category_version"],
                    rank=rank,
                    aweme_id=c["aweme_id"],
                    title=c["title"],
                    cover=c["cover"],
                    author_id=c["author_id"],
                    author_nickname=c["author_nickname"],
                    like_count=c["like_count"],
                    comment_count=c["comment_count"],
                    share_count=c["share_count"],
                    collect_count=c["collect_count"],
                    play_count=c["play_count"],
                    duration=c["duration"],
                    product_promotion_id=c["product_promotion_id"],
                    product_title=c["product_title"],
                ))
                ranked_total += 1
        return {"groups": len(groups), "ranked": ranked_total}

    def _upsert_aweme_row(
        self,
        s: Session,
        item: dict,
        seen: set[str] | None = None,
        fallback_promotion_id: str = "",
    ) -> str | None:
        from sqlalchemy.dialects.mysql import insert
        import json as _json

        aweme = item.get("aweme_info") or item.get("aweme") or item
        author = item.get("author_info") or item.get("author") or item.get("author_base") or {}
        product = item.get("product_info") or item.get("product") or {}

        aweme_id = str(
            aweme.get("aweme_id")
            or aweme.get("id")
            or item.get("aweme_id")
            or item.get("id")
            or ""
        )
        if not aweme_id:
            return None
        if seen is not None and aweme_id in seen:
            return None
        if seen is not None:
            seen.add(aweme_id)

        author_id = str(
            author.get("author_id")
            or author.get("uid")
            or item.get("author_id")
            or ""
        )
        product_promotion_id = str(
            product.get("promotion_id")
            or product.get("product_promotion_id")
            or item.get("promotion_id")
            or item.get("product_promotion_id")
            or fallback_promotion_id
            or ""
        )

        raw = _json.loads(_json.dumps(item, ensure_ascii=False))
        stmt = insert(Aweme).values(
            aweme_id=aweme_id,
            title=_clip_text(aweme.get("aweme_title") or aweme.get("title") or item.get("title") or "", 500),
            cover=aweme.get("aweme_cover") or aweme.get("cover") or aweme.get("cover_url") or item.get("cover") or "",
            author_id=author_id,
            author_nickname=author.get("nickname") or author.get("author_nickname") or item.get("author_nickname") or "",
            like_count=_count_int(aweme.get("digg_count") or aweme.get("like_count") or item.get("like_count")),
            comment_count=_count_int(aweme.get("comment_count") or item.get("comment_count")),
            share_count=_count_int(aweme.get("share_count") or item.get("share_count")),
            collect_count=_count_int(aweme.get("collect_count") or item.get("collect_count")),
            play_count=_count_int(aweme.get("play_count") or item.get("play_count")),
            duration=_int(aweme.get("duration") or item.get("duration")),
            product_promotion_id=product_promotion_id,
            product_title=_clip_text(product.get("title") or product.get("product_title") or item.get("product_title") or "", 500),
            raw_json=raw,
        )
        s.execute(stmt.on_duplicate_key_update(
            title=stmt.inserted.title,
            cover=stmt.inserted.cover,
            author_id=stmt.inserted.author_id,
            author_nickname=stmt.inserted.author_nickname,
            like_count=stmt.inserted.like_count,
            comment_count=stmt.inserted.comment_count,
            share_count=stmt.inserted.share_count,
            collect_count=stmt.inserted.collect_count,
            play_count=stmt.inserted.play_count,
            duration=stmt.inserted.duration,
            product_promotion_id=stmt.inserted.product_promotion_id,
            product_title=stmt.inserted.product_title,
            raw_json=stmt.inserted.raw_json,
        ))
        return aweme_id

    # ============================================================
    # 店铺数据采集（手动小批量）
    # ============================================================

    def sync_shop(
        self,
        target_date: date | None = None,
        group_limit: int | None = None,
        pages: int | None = None,
        page_size: int | None = None,
        use_collector_lock: bool = True,
    ) -> dict:
        """按业务分组关键词采集店铺榜单快照。"""
        collector_acquired = False
        if use_collector_lock:
            if not self._try_acquire_collector("shop"):
                return self._collector_running_response("shop")
            collector_acquired = True

        if not self._try_acquire_task("shop"):
            logger.warning("店铺同步已在运行，跳过本次触发")
            if collector_acquired:
                self._release_collector()
            return {"status": "skipped", "reason": "shop task already running"}

        if target_date is None:
            target_date = _cst_today() - timedelta(days=1)
        scoped = self._date_scope_guard(target_date, "shop")
        if scoped:
            self._release_task("shop")
            if collector_acquired:
                self._release_collector()
            return scoped
        if group_limit is None:
            group_limit = _env_int("CHANMAMA_SHOP_GROUP_LIMIT", 1)
        if pages is None:
            pages = _env_int("CHANMAMA_SHOP_PAGES", 1)
        if page_size is None:
            page_size = _env_int("CHANMAMA_SHOP_PAGE_SIZE", 20)

        groups = self._pending_official_category_items(target_date, "shop", group_limit)
        stats = {"status": "ok", "rank_date": target_date.isoformat(), "groups": 0, "fetched": 0, "saved": 0, "ranked": 0, "errors": []}
        stats["pending_groups"] = len(groups)

        try:
            cooldown = self._cooldown_guard()
            if cooldown:
                return cooldown

            client = self._get_client()
            rank_seen: set[tuple[str, str]] = set()

            for category_group, keywords in groups:
                keyword = keywords[0] if keywords else category_group
                log_id = self._log_start("shop_search", category=category_group, keyword=keyword)
                t0 = time.time()
                fetched = 0
                saved = 0
                category_rank_candidates: list[dict] = []

                try:
                    for page in range(1, pages + 1):
                        data = client.shop_search(keyword=keyword, page=page, size=page_size)
                        items = data.get("data", {}).get("list", [])
                        if not items:
                            break

                        with self._session() as s:
                            for item in items:
                                fetched += 1
                                shop_id = self._upsert_shop_row(s, item)
                                if shop_id:
                                    saved += 1
                                candidate = self._shop_rank_candidate(item, category_group)
                                key = (candidate["category_group"], candidate["shop_id"]) if candidate else None
                                if candidate and key not in rank_seen:
                                    rank_seen.add(key)
                                    category_rank_candidates.append(candidate)
                            s.commit()

                        page_info = data.get("data", {}).get("page_info", {})
                        if page >= page_info.get("totalPage", 0):
                            break
                        _sleep_with_jitter(_env_float("CHANMAMA_PAGE_DELAY_SECONDS", 0.8), 0.4)

                    with self._session() as s:
                        rank_stats = self._replace_shop_rank_snapshots(s, target_date, category_rank_candidates)
                        s.commit()
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", fetched, saved, ms)
                    stats["groups"] += 1
                    stats["fetched"] += fetched
                    stats["saved"] += saved
                    stats["ranked"] += rank_stats["ranked"]
                    logger.info("[%s] 店铺采集 fetched=%d saved=%d", category_group, fetched, saved)

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(category_group)
                    stats["limited_at"] = {"module": "shop", "category": category_group}
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(category_group)
                    return stats
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    logger.exception("[%s] 店铺同步失败: %s", category_group, e)
                    stats["errors"].append(category_group)

                _sleep_between(
                    _env_float("CHANMAMA_GROUP_DELAY_MIN_SECONDS", 20),
                    _env_float("CHANMAMA_GROUP_DELAY_MAX_SECONDS", 60),
                )

            if stats["saved"] or stats["ranked"]:
                self._reset_rate_limit_backoff("shop_success")
            return stats
        finally:
            self._release_task("shop")
            if collector_acquired:
                self._release_collector()

    def _upsert_shop_row(self, s: Session, item: dict) -> str | None:
        from sqlalchemy.dialects.mysql import insert
        import json as _json

        shop_id = str(item.get("shop_id") or item.get("id") or "")
        if not shop_id:
            return None
        raw = _json.loads(_json.dumps(item, ensure_ascii=False))
        stmt = insert(Shop).values(
            shop_id=shop_id,
            shop_name=item.get("shop_name", ""),
            shop_icon=item.get("shop_icon") or item.get("avatar") or "",
            shop_type=_int(item.get("shop_type")),
            shop_tel=item.get("shop_tel", ""),
            shop_url=item.get("shop_url", ""),
            main_category=str(item.get("main_category") or item.get("category_id") or ""),
            category_per=item.get("category_per") if isinstance(item.get("category_per"), dict) else None,
            brand_tag=item.get("brand_tag", ""),
            guarantee_brand=item.get("guarantee_brand", ""),
            global_purchase=_int(item.get("global_purchase")),
            amount_text=item.get("total_amount_text", "") or item.get("amount_text", ""),
            amount_cmm=_dec(_num(item.get("total_amount_cmm_ind") or item.get("total_amount") or item.get("amount"))),
            amount_30_text=item.get("total_amount_30_text", "") or item.get("amount_30_text", ""),
            amount_30_cmm=self._shop_decimal(item, [
                "total_amount_30_text_cmm_ind",
                "total_amount_30_cmm_ind",
                "total_amount_30",
                "amount_30",
            ]),
            amount_7_cmm=_dec(_num(item.get("total_amount_7_cmm_ind") or item.get("amount_7"))),
            amount_1_cmm=_dec(_num(item.get("total_amount_1_cmm_ind") or item.get("amount_1"))),
            volume_text=item.get("total_volume_text", "") or item.get("volume_text", ""),
            volume_cmm=_dec(_num(item.get("total_volume_cmm_ind") or item.get("total_volume") or item.get("volume"))),
            volume_30_text=item.get("total_volume_30_text", "") or item.get("volume_30_text", ""),
            volume_30_cmm=self._shop_decimal(item, [
                "total_volume_30_text_cmm_ind",
                "total_volume_30_cmm_ind",
                "total_volume_30",
                "volume_30",
            ]),
            product_num=_int(item.get("total_product_num") or item.get("product_num")),
            product_num_30=_int(item.get("product_num_30")),
            product_num_7=_int(item.get("product_num_7")),
            author_count=_int(item.get("author_count")),
            author_count_30=_int(item.get("author_count_30")),
            aweme_count=_int(item.get("aweme_count")),
            aweme_count_30=_int(item.get("aweme_count_30")),
            live_count=_int(item.get("live_count")),
            live_count_30=_int(item.get("live_count_30")),
            avg_price=_dec(_num(item.get("avg_price"))),
            avg_commission=_dec(_num(item.get("avg_commission"))),
            avg_conversion=_dec(_num(item.get("avg_conversion"))),
            per_order_price=_dec(_num(item.get("per_order_price"))),
            expr_score=_dec(_num(item.get("expr_score"))),
            raw_json=raw,
        )
        s.execute(stmt.on_duplicate_key_update(
            shop_name=stmt.inserted.shop_name,
            shop_icon=stmt.inserted.shop_icon,
            shop_type=stmt.inserted.shop_type,
            shop_tel=stmt.inserted.shop_tel,
            shop_url=stmt.inserted.shop_url,
            main_category=stmt.inserted.main_category,
            category_per=stmt.inserted.category_per,
            brand_tag=stmt.inserted.brand_tag,
            guarantee_brand=stmt.inserted.guarantee_brand,
            global_purchase=stmt.inserted.global_purchase,
            amount_text=stmt.inserted.amount_text,
            amount_cmm=stmt.inserted.amount_cmm,
            amount_30_text=stmt.inserted.amount_30_text,
            amount_30_cmm=stmt.inserted.amount_30_cmm,
            volume_text=stmt.inserted.volume_text,
            volume_cmm=stmt.inserted.volume_cmm,
            volume_30_text=stmt.inserted.volume_30_text,
            volume_30_cmm=stmt.inserted.volume_30_cmm,
            product_num=stmt.inserted.product_num,
            author_count=stmt.inserted.author_count,
            author_count_30=stmt.inserted.author_count_30,
            aweme_count=stmt.inserted.aweme_count,
            aweme_count_30=stmt.inserted.aweme_count_30,
            live_count=stmt.inserted.live_count,
            live_count_30=stmt.inserted.live_count_30,
            raw_json=stmt.inserted.raw_json,
        ))
        return shop_id

    def _shop_rank_candidate(self, item: dict, category_group: str) -> dict | None:
        shop_id = str(item.get("shop_id") or item.get("id") or "")
        if not shop_id:
            return None
        return {
            "category_group": category_group,
            "category_source": CATEGORY_SOURCE_KEYWORD,
            "category_confidence": Decimal("0.70"),
            "category_version": CATEGORY_VERSION,
            "shop_id": shop_id,
            "shop_name": item.get("shop_name", ""),
            "shop_icon": item.get("shop_icon") or item.get("avatar") or "",
            "amount_30_cmm": self._shop_decimal(item, [
                "total_amount_30_text_cmm_ind",
                "total_amount_30_cmm_ind",
                "total_amount_30",
                "amount_30",
            ]),
            "volume_30_cmm": self._shop_decimal(item, [
                "total_volume_30_text_cmm_ind",
                "total_volume_30_cmm_ind",
                "total_volume_30",
                "volume_30",
            ]),
            "product_num": _int(item.get("total_product_num") or item.get("product_num")),
            "author_count_30": _int(item.get("author_count_30")),
            "aweme_count_30": _int(item.get("aweme_count_30")),
            "live_count_30": _int(item.get("live_count_30")),
            "raw_json": item,
        }

    def _replace_shop_rank_snapshots(self, s: Session, rank_date: date, candidates: list[dict]) -> dict:
        if not candidates:
            return {"groups": 0, "ranked": 0}
        top_n = _env_int("CHANMAMA_SHOP_RANK_TOP_N", 100)
        groups = sorted({c["category_group"] for c in candidates if c.get("category_group")})
        s.query(ShopRank).filter(ShopRank.rank_date == rank_date, ShopRank.category_group.in_(groups)).delete(synchronize_session=False)
        ranked_total = 0
        for category_group in groups:
            rows = [c for c in candidates if c["category_group"] == category_group]
            rows.sort(key=lambda x: (x["amount_30_cmm"], x["volume_30_cmm"], x["author_count_30"]), reverse=True)
            for rank, c in enumerate(rows[:top_n], 1):
                s.add(ShopRank(rank_date=rank_date, rank=rank, **c))
                ranked_total += 1
        s.flush()
        clean_stats = self._rebuild_shop_clean_rank_for_date(s, rank_date)
        return {"groups": len(groups), "ranked": ranked_total, "clean_ranked": clean_stats["ranked"]}

    @staticmethod
    def _extract_live_rank_categories(payload: dict) -> list[str]:
        raw_categories = []
        if isinstance(payload, dict):
            raw_categories = payload.get("product_category") or payload.get("productCategory") or []
        if isinstance(raw_categories, dict):
            raw_categories = list(raw_categories.values())

        categories: list[str] = []
        seen: set[str] = set()
        for raw in raw_categories if isinstance(raw_categories, list) else []:
            if isinstance(raw, dict):
                category = raw.get("name") or raw.get("label") or raw.get("title") or raw.get("value") or raw.get("category")
            else:
                category = raw
            category = str(category or "").strip()
            if category and category not in seen:
                seen.add(category)
                categories.append(category)
        return categories

    def _live_rank_categories(self, client: ChanmamaClient, rank_timestamp: int) -> list[str]:
        root_category = os.getenv("CHANMAMA_LIVE_RANK_ROOT_CATEGORY", "总榜")
        data = client.live_rank_official(
            product_category=root_category,
            timestamp=rank_timestamp,
            page=1,
            size=1,
            orderby=os.getenv("CHANMAMA_LIVE_RANK_ORDERBY", "score"),
            order=os.getenv("CHANMAMA_LIVE_RANK_ORDER", "desc"),
        )
        payload = data.get("data") or {}
        categories = self._extract_live_rank_categories(payload)
        return categories or list(LIVE_RANK_DEFAULT_PRODUCT_CATEGORIES)

    def _pending_live_category_items(self, rank_date: date, categories: list[str], limit: int | None = None) -> list[str]:
        expected = self._expected_top_n("live")
        counts = self._rank_group_counts(LiveRank, LiveRank.category_group, rank_date)
        pending = [category for category in categories if counts.get(category, 0) < expected]
        if limit is not None and limit > 0:
            pending = pending[:limit]
        return pending

    def _live_rank_timestamp(self, client: ChanmamaClient, target_date: date) -> int | None:
        data = client.live_rank_hours(target_date.isoformat())
        payload = data.get("data")
        if isinstance(payload, dict):
            raw_hours = payload.get("list") or payload.get("hours") or payload.get("data") or []
        elif isinstance(payload, list):
            raw_hours = payload
        else:
            raw_hours = []

        values: list[int] = []
        for raw in raw_hours:
            try:
                values.append(int(float(raw)))
            except (TypeError, ValueError):
                continue
        return max(values) if values else None

    # ============================================================
    # 直播数据采集（手动小批量）
    # ============================================================

    def sync_live(
        self,
        target_date: date | None = None,
        group_limit: int | None = None,
        pages: int | None = None,
        page_size: int | None = None,
        use_collector_lock: bool = True,
    ) -> dict:
        """Collect live-rank snapshots from the captured official live rank API."""
        collector_acquired = False
        if use_collector_lock:
            if not self._try_acquire_collector("live"):
                return self._collector_running_response("live")
            collector_acquired = True

        if not self._try_acquire_task("live"):
            logger.warning("直播同步已在运行，跳过本次触发")
            if collector_acquired:
                self._release_collector()
            return {"status": "skipped", "reason": "live task already running"}

        if target_date is None:
            target_date = _cst_today() - timedelta(days=1)
        scoped = self._date_scope_guard(target_date, "live")
        if scoped:
            self._release_task("live")
            if collector_acquired:
                self._release_collector()
            return scoped
        if group_limit is None:
            group_limit = _env_int("CHANMAMA_LIVE_GROUP_LIMIT", 0)
        if pages is None:
            pages = _env_int("CHANMAMA_LIVE_PAGES", 2)
        if page_size is None:
            page_size = _env_int("CHANMAMA_LIVE_PAGE_SIZE", 50)
        page_size = max(1, min(int(page_size), 50))

        stats = {
            "status": "ok",
            "rank_date": target_date.isoformat(),
            "source": "douyin_live_rank_official",
            "endpoint": "/v5/douyin/live/rank/official",
            "category_taxonomy": "live_rank_product_category",
            "groups": 0,
            "fetched": 0,
            "saved": 0,
            "ranked": 0,
            "errors": [],
            "empty_groups": [],
            "categories": [],
        }

        try:
            cooldown = self._cooldown_guard()
            if cooldown:
                return cooldown

            client = self._get_client()
            hours_log_id = self._log_start("live_rank_hours", category="live", keyword=target_date.isoformat())
            hours_t0 = time.time()
            try:
                rank_timestamp = self._live_rank_timestamp(client, target_date)
                count = 1 if rank_timestamp else 0
                self._log_end(hours_log_id, "success", count, count, int((time.time() - hours_t0) * 1000))
            except RateLimitError as e:
                self._log_end(hours_log_id, "error", error=str(e), duration_ms=int((time.time() - hours_t0) * 1000))
                self._set_cooldown(str(e))
                stats["status"] = "rate_limited"
                stats["errors"].append("live_rank_hours")
                stats["limited_at"] = {"module": "live", "category": "hours"}
                return stats
            except AuthError as e:
                self._log_end(hours_log_id, "error", error=str(e), duration_ms=int((time.time() - hours_t0) * 1000))
                self._set_auth_cooldown(str(e))
                stats["status"] = "auth_failed"
                stats["errors"].append("live_rank_hours")
                stats["last_error"] = str(e)
                return stats
            except Exception as e:
                self._log_end(hours_log_id, "error", error=str(e), duration_ms=int((time.time() - hours_t0) * 1000))
                message = str(e)
                stats["status"] = "unsupported_or_endpoint_not_found" if "404" in message else "error"
                stats["errors"].append("live_rank_hours")
                stats["last_error"] = message
                return stats

            if not rank_timestamp:
                stats["status"] = "unsupported_or_endpoint_not_found"
                stats["last_error"] = "live rank hours endpoint returned no usable timestamp"
                stats["errors"].append("live_rank_hours")
                return stats

            stats["timestamp"] = rank_timestamp

            categories_log_id = self._log_start("live_rank_categories", category="live", keyword=str(rank_timestamp))
            categories_t0 = time.time()
            try:
                live_categories = self._live_rank_categories(client, rank_timestamp)
                self._log_end(categories_log_id, "success", len(live_categories), len(live_categories), int((time.time() - categories_t0) * 1000))
            except RateLimitError as e:
                self._log_end(categories_log_id, "error", error=str(e), duration_ms=int((time.time() - categories_t0) * 1000))
                self._set_cooldown(str(e))
                stats["status"] = "rate_limited"
                stats["errors"].append("live_rank_categories")
                stats["limited_at"] = {"module": "live", "category": "categories"}
                return stats
            except AuthError as e:
                self._log_end(categories_log_id, "error", error=str(e), duration_ms=int((time.time() - categories_t0) * 1000))
                self._set_auth_cooldown(str(e))
                stats["status"] = "auth_failed"
                stats["errors"].append("live_rank_categories")
                stats["last_error"] = str(e)
                return stats
            except Exception as e:
                self._log_end(categories_log_id, "error", error=str(e), duration_ms=int((time.time() - categories_t0) * 1000))
                message = str(e)
                stats["status"] = "unsupported_or_endpoint_not_found" if "404" in message else "error"
                stats["errors"].append("live_rank_categories")
                stats["last_error"] = message
                return stats

            groups = self._pending_live_category_items(target_date, live_categories, group_limit)
            stats["categories"] = live_categories
            stats["pending_groups"] = len(groups)
            rank_seen: set[tuple[str, str]] = set()

            for group_index, category_group in enumerate(groups):
                query_category = category_group
                keyword = query_category[:64]
                log_id = self._log_start("live_rank", category=category_group, keyword=keyword)
                t0 = time.time()
                fetched = 0
                saved = 0
                category_rank_candidates: list[dict] = []

                try:
                    for page in range(1, pages + 1):
                        data = client.live_rank_official(
                            product_category=query_category,
                            timestamp=rank_timestamp,
                            page=page,
                            size=page_size,
                            orderby=os.getenv("CHANMAMA_LIVE_RANK_ORDERBY", "score"),
                            order=os.getenv("CHANMAMA_LIVE_RANK_ORDER", "desc"),
                        )
                        payload = data.get("data") or {}
                        items = payload.get("list", []) if isinstance(payload, dict) else []
                        if not items:
                            break

                        with self._session() as s:
                            for raw_item in items:
                                item = dict(raw_item)
                                item["category_source"] = "live_rank_official"
                                item["category_confidence"] = "1.00"
                                item["category_version"] = LIVE_CATEGORY_VERSION
                                item["live_query_category"] = query_category
                                item["live_rank_timestamp"] = rank_timestamp
                                fetched += 1
                                room_id = self._upsert_live_room(s, item)
                                if room_id:
                                    saved += 1
                                candidate = self._live_rank_candidate(item, category_group)
                                key = (candidate["category_group"], candidate["room_id"]) if candidate else None
                                if candidate and key not in rank_seen:
                                    rank_seen.add(key)
                                    category_rank_candidates.append(candidate)
                            s.commit()

                        page_info = payload.get("page_info") or payload.get("pageInfo") or {}
                        total_page = _count_int(page_info.get("totalPage") or page_info.get("total_page"))
                        if (total_page and page >= total_page) or len(items) < page_size:
                            break
                        _sleep_with_jitter(_env_float("CHANMAMA_PAGE_DELAY_SECONDS", 0.8), 0.4)

                    with self._session() as s:
                        rank_stats = self._replace_live_rank_snapshots(s, target_date, category_rank_candidates)
                        s.commit()
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "success", fetched, saved, ms)
                    stats["groups"] += 1
                    stats["fetched"] += fetched
                    stats["saved"] += saved
                    stats["ranked"] += rank_stats["ranked"]
                    if not fetched:
                        stats["empty_groups"].append(category_group)
                    logger.info("[%s] 直播采集 fetched=%d saved=%d", category_group, fetched, saved)

                except RateLimitError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    self._set_cooldown(str(e))
                    stats["status"] = "rate_limited"
                    stats["errors"].append(category_group)
                    stats["limited_at"] = {"module": "live", "category": category_group}
                    return stats
                except AuthError as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    self._set_auth_cooldown(str(e))
                    stats["status"] = "auth_failed"
                    stats["errors"].append(category_group)
                    return stats
                except Exception as e:
                    ms = int((time.time() - t0) * 1000)
                    self._log_end(log_id, "error", error=str(e), duration_ms=ms)
                    if "404" in str(e) and "douyin/live/rank/official" in str(e):
                        stats["status"] = "unsupported_or_endpoint_not_found"
                        stats["errors"].append(category_group)
                        stats["last_error"] = str(e)
                        return stats
                    logger.exception("[%s] 直播同步失败: %s", category_group, e)
                    stats["errors"].append(category_group)

                if group_index < len(groups) - 1:
                    _sleep_between(
                        _env_float("CHANMAMA_GROUP_DELAY_MIN_SECONDS", 20),
                        _env_float("CHANMAMA_GROUP_DELAY_MAX_SECONDS", 60),
                    )

            if stats["errors"] and not stats["ranked"]:
                stats["status"] = "partial"
            if stats["saved"] or stats["ranked"]:
                self._reset_rate_limit_backoff("live_success")
            return stats
        finally:
            self._release_task("live")
            if collector_acquired:
                self._release_collector()

    def _live_recommendation_item(self, client: ChanmamaClient, room: dict) -> dict | None:
        room_id = str(room.get("room_id") or "")
        if not room_id:
            return None

        item = dict(room)
        item["category_source"] = "live_room_one"
        item["category_confidence"] = "0.50"

        try:
            info = client.live_room_info(room_id).get("data") or {}
            if info:
                item["room_info"] = info
                item.setdefault("room_title", info.get("room_title"))
                item.setdefault("author_id", info.get("author_id"))
                item.setdefault("nickname", info.get("nickname"))
                item.setdefault("avatar", info.get("avatar"))
                item.setdefault("begin_time", info.get("begin_time"))
                item.setdefault("status", info.get("status"))
                if info.get("chart"):
                    item["chart"] = info.get("chart")
        except (RateLimitError, AuthError):
            raise
        except Exception as e:
            item["room_info_error"] = str(e)[:200]

        try:
            status = client.live_room_status(
                room_id,
                is_cj_live=bool(item.get("is_cj_live")),
                is_permanent=bool(item.get("is_permanent")),
            ).get("data") or {}
            if status:
                item["room_status"] = status
                item["status"] = status.get("status", item.get("status"))
        except (RateLimitError, AuthError):
            raise
        except Exception as e:
            item["room_status_error"] = str(e)[:200]

        return item

    @staticmethod
    def _live_online_count(item: dict) -> int:
        for key in ("online_count", "user_count", "watch_count", "viewer_count", "live_hot", "user_peak", "online_user"):
            val = _count_int(item.get(key))
            if val:
                return val
        chart = item.get("chart") or (item.get("room_info") or {}).get("chart")
        if isinstance(chart, list):
            values = [_count_int(row.get("user_count")) for row in chart if isinstance(row, dict) and row.get("user_count") is not None]
            if values:
                return values[-1]
        return 0

    @classmethod
    def _live_metric_decimal(cls, item: dict, keys: list[str]) -> Decimal:
        return _dec(_num(cls._first_present(item, keys)))

    @classmethod
    def _live_metric_int(cls, item: dict, keys: list[str]) -> int:
        return _count_int(_num(cls._first_present(item, keys)))

    def _upsert_live_room(self, s: Session, item: dict) -> str | None:
        from sqlalchemy.dialects.mysql import insert
        import json as _json

        room_id = str(item.get("room_id") or item.get("live_room_id") or item.get("id") or "")
        if not room_id:
            return None
        author = item.get("author_info") or item.get("author") or {}
        shop = item.get("shop_info") or item.get("shop") or {}
        raw = _json.loads(_json.dumps(item, ensure_ascii=False))
        stmt = insert(LiveRoom).values(
            room_id=room_id,
            title=_clip_text(item.get("title") or item.get("room_title") or item.get("live_title") or "", 500),
            cover=_clip_text(item.get("cover") or item.get("room_cover") or item.get("live_cover") or item.get("image") or item.get("avatar") or "", 500),
            author_id=str(author.get("author_id") or item.get("author_id") or ""),
            author_nickname=_clip_text(author.get("nickname") or item.get("author_nickname") or item.get("nickname") or "", 100),
            shop_id=str(shop.get("shop_id") or item.get("shop_id") or ""),
            shop_name=_clip_text(shop.get("shop_name") or item.get("shop_name") or "", 200),
            start_time=str(item.get("start_time") or item.get("live_start_time") or item.get("begin_time") or ""),
            status=str(item.get("status") or item.get("room_status") or item.get("live_room_status") or ""),
            sales_amount=self._live_metric_decimal(item, [
                "amount_text_cmm_ind", "amount_text", "sales_amount", "total_amount", "amount",
            ]),
            sales_volume=self._live_metric_int(item, [
                "volume_text_cmm_ind", "volume_text", "sales_volume", "total_volume", "volume",
            ]),
            online_count=self._live_online_count(item),
            raw_json=raw,
        )
        s.execute(stmt.on_duplicate_key_update(
            title=stmt.inserted.title,
            cover=stmt.inserted.cover,
            author_id=stmt.inserted.author_id,
            author_nickname=stmt.inserted.author_nickname,
            shop_id=stmt.inserted.shop_id,
            shop_name=stmt.inserted.shop_name,
            start_time=stmt.inserted.start_time,
            status=stmt.inserted.status,
            sales_amount=stmt.inserted.sales_amount,
            sales_volume=stmt.inserted.sales_volume,
            online_count=stmt.inserted.online_count,
            raw_json=stmt.inserted.raw_json,
        ))
        return room_id

    def _live_rank_candidate(self, item: dict, category_group: str) -> dict | None:
        room_id = str(item.get("room_id") or item.get("live_room_id") or item.get("id") or "")
        if not room_id:
            return None
        author = item.get("author_info") or item.get("author") or {}
        shop = item.get("shop_info") or item.get("shop") or {}
        category_source = item.get("category_source") or CATEGORY_SOURCE_KEYWORD
        category_confidence = Decimal(str(item.get("category_confidence") or "0.70"))
        return {
            "category_group": category_group,
            "category_source": category_source,
            "category_confidence": category_confidence,
            "category_version": item.get("category_version") or LIVE_CATEGORY_VERSION,
            "room_id": room_id,
            "title": _clip_text(item.get("title") or item.get("room_title") or item.get("live_title") or "", 500),
            "author_id": str(author.get("author_id") or item.get("author_id") or ""),
            "author_nickname": _clip_text(author.get("nickname") or item.get("author_nickname") or item.get("nickname") or "", 100),
            "shop_id": str(shop.get("shop_id") or item.get("shop_id") or ""),
            "shop_name": _clip_text(shop.get("shop_name") or item.get("shop_name") or "", 200),
            "sales_amount": self._live_metric_decimal(item, [
                "amount_text_cmm_ind", "amount_text", "sales_amount", "total_amount", "amount",
            ]),
            "sales_volume": self._live_metric_int(item, [
                "volume_text_cmm_ind", "volume_text", "sales_volume", "total_volume", "volume",
            ]),
            "online_count": self._live_online_count(item),
            "raw_json": item,
        }

    def _replace_live_rank_snapshots(self, s: Session, rank_date: date, candidates: list[dict]) -> dict:
        if not candidates:
            return {"groups": 0, "ranked": 0}
        top_n = _env_int("CHANMAMA_LIVE_RANK_TOP_N", 100)
        groups = sorted({c["category_group"] for c in candidates if c.get("category_group")})
        s.query(LiveRank).filter(LiveRank.rank_date == rank_date, LiveRank.category_group.in_(groups)).delete(synchronize_session=False)
        ranked_total = 0
        for category_group in groups:
            rows = [c for c in candidates if c["category_group"] == category_group]
            rows.sort(key=lambda x: (x["sales_amount"], x["sales_volume"], x["online_count"]), reverse=True)
            for rank, c in enumerate(rows[:top_n], 1):
                s.add(LiveRank(rank_date=rank_date, rank=rank, **c))
                ranked_total += 1
        return {"groups": len(groups), "ranked": ranked_total}

    # ============================================================
    # 日志
    # ============================================================

    def _log_start(self, task: str, category: str = "", keyword: str = "") -> int:
        with self._session() as s:
            log = SyncLog(task=task, category=category, keyword=keyword, status="running")
            s.add(log)
            s.commit()
            return log.id

    def _log_end(self, log_id: int, status: str, fetched: int = 0, saved: int = 0,
                 duration_ms: int = 0, error: str = ""):
        with self._session() as s:
            log = s.get(SyncLog, log_id)
            if log:
                log.status = status
                log.items_fetched = fetched
                log.items_saved = saved
                log.duration_ms = duration_ms
                log.error_msg = error[:1000] if error else None
                log.finished_at = datetime.now()
                s.commit()


# ============================================================
# 定时任务
# ============================================================

_scheduler: BackgroundScheduler = None


def start_scheduler(svc: "ChanmamaSyncService", cron_hour: int | None = None, cron_minute: int | None = None):
    """启动 APScheduler 后台定时任务"""
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    if cron_hour is None:
        cron_hour = _env_int("CHANMAMA_PIPELINE_CRON_HOUR", 1)
    if cron_minute is None:
        cron_minute = _env_int("CHANMAMA_PIPELINE_CRON_MINUTE", 0)
    mode = os.getenv("CHANMAMA_PIPELINE_MODE", "safe")
    watchdog_minutes = max(5, _env_int("CHANMAMA_PIPELINE_WATCHDOG_MINUTES", 30))
    watchdog_enabled = os.getenv("CHANMAMA_PIPELINE_WATCHDOG_ENABLED", "true").lower() in {"1", "true", "yes", "on"}

    _scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    _scheduler.add_job(
        svc.run_daily_pipeline,
        trigger=CronTrigger(hour=cron_hour, minute=cron_minute, timezone="Asia/Shanghai"),
        kwargs={"trigger_type": "cron", "mode": mode},
        id="chanmama_daily_pipeline",
        name="Daily Chanmama serial pipeline",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=21600,
        replace_existing=True,
    )
    if watchdog_enabled:
        _scheduler.add_job(
            svc.ensure_daily_pipeline,
            trigger="interval",
            minutes=watchdog_minutes,
            kwargs={"trigger_type": "watchdog", "mode": mode},
            id="chanmama_daily_pipeline_watchdog",
            name="Daily Chanmama pipeline watchdog",
            coalesce=True,
            max_instances=1,
            misfire_grace_time=3600,
            replace_existing=True,
        )
    _scheduler.start()
    logger.info(
        "Chanmama daily serial pipeline scheduler started: %02d:%02d Beijing, watchdog=%s/%d minutes, mode=%s",
        cron_hour,
        cron_minute,
        "enabled" if watchdog_enabled else "disabled",
        watchdog_minutes,
        mode,
    )
    return _scheduler

    _scheduler.add_job(
        svc.sync_product_rank,
        trigger=CronTrigger(hour=cron_hour, minute=cron_minute),
        id="sync_product_rank_daily",
        name="每日品类热销榜同步",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    _scheduler.add_job(
        svc.sync_daren,
        trigger=CronTrigger(hour=6, minute=30),
        id="sync_daren_daily",
        name="每日达人数据同步",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    _scheduler.add_job(
        svc.sync_aweme,
        trigger=CronTrigger(hour=7, minute=30),
        id="sync_aweme_daily",
        name="每日爆款视频同步",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("定时任务已启动: 热销榜 %02d:%02d, 达人 06:30, 视频 07:30 (北京时间)", cron_hour, cron_minute)
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def scheduler_status() -> dict:
    if _scheduler is None:
        return {"running": False, "jobs": []}
    jobs = []
    for job in _scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
        })
    return {"running": _scheduler.running, "jobs": jobs}


# ============================================================
# CLI
# ============================================================

def main():
    import os

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)]
    )

    db_url = os.getenv("CHANMAMA_DB_URL", "mysql+pymysql://root:root_pass@mysql-readonly:3306/chanmama")
    svc = ChanmamaSyncService(db_url=db_url)
    svc.init_db()

    # 启动定时任务（每天 5:00 北京时间）
    start_scheduler(svc)

    logger.info("服务已启动，等待定时任务... (Ctrl+C 退出)")
    # 阻塞等待
    try:
        signal.pause()
    except (KeyboardInterrupt, AttributeError):
        stop_scheduler()
        logger.info("服务已停止")


if __name__ == "__main__":
    main()
