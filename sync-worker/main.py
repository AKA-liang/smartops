"""Milvus Incremental Sync Worker

Three-tier sync strategy:
  Tier 1: Poll every 30s for changes (update_time cursor in Redis)
  Tier 2: Daily full reconciliation at ~3 AM (23h interval)
  Tier 3: Deprecated local snapshot sync (disabled by default)

Handles: INSERT, UPDATE, DELETE, ONLINE, OFFLINE events.
Only re-embeds when description text actually changes.
"""

import os, sys, json, asyncio, hashlib, time, structlog, aiomysql
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, unquote
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))  # root .env fallback

logger = structlog.get_logger()

POLL_INTERVAL_SEC = 300
BATCH_SIZE = 200
FULL_BATCH_SIZE = 2000
EMBED_MODEL = "doubao-embedding-vision-251215"
MAX_CONSECUTIVE_ERRORS = 10

MILVUS_PRODUCTS_COLLECTION = os.environ.get("MILVUS_PRODUCTS_COLLECTION", "products_v2")
MILVUS_SCHEMA_VERSION = os.environ.get(
    "MILVUS_SCHEMA_VERSION",
    "v2" if MILVUS_PRODUCTS_COLLECTION.endswith("_v2") else "v1",
).lower()
if MILVUS_SCHEMA_VERSION not in {"v1", "v2"}:
    raise SystemExit("FATAL: MILVUS_SCHEMA_VERSION must be v1 or v2")
SYNC_KEY_PREFIX = f"sync:{MILVUS_PRODUCTS_COLLECTION}"
CURSOR_KEY = f"{SYNC_KEY_PREFIX}:incremental:cursor"
DESC_HASH_KEY = f"{SYNC_KEY_PREFIX}:desc_hash"
RECONCILE_KEY = f"{SYNC_KEY_PREFIX}:daily:last_reconcile"
RECONCILE_LOCK_KEY = f"{SYNC_KEY_PREFIX}:reconcile:lock"
RECONCILE_TEMP_LOCK_KEY = "sync:reconcile:temp_table_lock"
V2_BACKFILL_KEY = f"{SYNC_KEY_PREFIX}:backfill"
V2_BACKFILL_ON_STARTUP = os.environ.get("V2_BACKFILL_ON_STARTUP", "false").lower() in {"1", "true", "yes"}
V2_BACKFILL_BATCH_SIZE = int(os.environ.get("V2_BACKFILL_BATCH_SIZE", str(FULL_BATCH_SIZE)))
RECONCILE_INTERVAL_HOURS = 6
GHOST_RECONCILE_KEY = "sync:ghost:last_reconcile"
GHOST_RECONCILE_INTERVAL_HOURS = int(os.environ.get("GHOST_RECONCILE_INTERVAL_HOURS", "6"))
STATS_KEY = f"{SYNC_KEY_PREFIX}:stats"
WORKER_HEARTBEAT_KEY = f"{SYNC_KEY_PREFIX}:worker:heartbeat"
WORKER_VERSION = os.environ.get("SYNC_WORKER_VERSION", "dev")
CURSOR_LAG_ALERT_SECONDS = int(os.environ.get("SYNC_CURSOR_LAG_ALERT_SECONDS", "900"))
MILVUS_COMPACTION_RATIO = float(os.environ.get("MILVUS_COMPACTION_RATIO", "1.05"))
MILVUS_COMPACTION_ENABLED = os.environ.get("MILVUS_COMPACTION_ENABLED", "true").lower() in {"1", "true", "yes"}
MILVUS_COMPACTION_HOURS = {
    int(h.strip()) for h in os.environ.get("MILVUS_COMPACTION_HOURS", "2,3,4,5").split(",")
    if h.strip().isdigit()
}
DB_CONNECT_RETRIES = int(os.environ.get("SYNC_DB_CONNECT_RETRIES", "6"))
DB_CONNECT_RETRY_BASE_SECONDS = float(os.environ.get("SYNC_DB_CONNECT_RETRY_BASE_SECONDS", "2"))
LOCAL_SNAPSHOT_KEY = "sync:local_snapshot:last_run"
LOCAL_SNAPSHOT_INTERVAL_HOURS = int(os.environ.get("LOCAL_SNAPSHOT_SYNC_INTERVAL_HOURS", "6"))
LOCAL_CACHE_DB_PASS = os.environ.get("LOCAL_CACHE_DB_PASS")
LOCAL_CACHE_DB_HOST = os.environ.get("LOCAL_CACHE_DB_HOST", "127.0.0.1")
LOCAL_CACHE_DB_PORT = int(os.environ.get("LOCAL_CACHE_DB_PORT", "3307"))
LOCAL_CACHE_DB_USER = os.environ.get("LOCAL_CACHE_DB_USER", "root")
LOCAL_CACHE_DB_NAME = os.environ.get("LOCAL_CACHE_DB_NAME", "ecommerce")
LOCAL_PRODUCT_SYNC_ENABLED = os.environ.get("LOCAL_PRODUCT_SYNC_ENABLED", "false").lower() in {"1", "true", "yes"}

MILVUS_HOST = os.environ.get("MILVUS_HOST", "127.0.0.1")
MILVUS_PORT = int(os.environ.get("MILVUS_PORT", "19530"))
READONLY_DB_URL = os.environ.get("READONLY_DB_URL")
ARK_API_KEY = os.environ.get("ARK_API_KEY")
if not READONLY_DB_URL:
    raise SystemExit("FATAL: READONLY_DB_URL environment variable is required")
if not ARK_API_KEY:
    raise SystemExit("FATAL: ARK_API_KEY environment variable is required")
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379")
AGENT_DB_URL = os.environ.get("AGENT_DB_URL")
if not AGENT_DB_URL:
    raise SystemExit("FATAL: AGENT_DB_URL environment variable is required")

LOCAL_PRODUCT_DB_URL = os.environ.get("LOCAL_PRODUCT_DB_URL", "")
LOCAL_PRODUCT_WRITE_DB_URL = os.environ.get("LOCAL_PRODUCT_WRITE_DB_URL", "")  # sync-worker write user
RECONCILE_DRY_RUN = os.environ.get("RECONCILE_DRY_RUN", "true").lower() == "true"
SYNC_BOOTSTRAP_ON_EMPTY = os.environ.get("SYNC_BOOTSTRAP_ON_EMPTY", "false").lower() in {"1", "yes", "force"}
BOOTSTRAP_ROW_THRESHOLD = int(os.environ.get("BOOTSTRAP_ROW_THRESHOLD", "100"))
BOOTSTRAP_MAX_FAILURES = int(os.environ.get("BOOTSTRAP_MAX_FAILURES", "3"))
BOOTSTRAP_FAILURES_KEY = "sync:bootstrap:failures"

# sync-worker: local product snapshot sync is deprecated. It is only enabled when
# LOCAL_PRODUCT_SYNC_ENABLED=true is set explicitly for a rollback window.
_local_url = (LOCAL_PRODUCT_WRITE_DB_URL or LOCAL_PRODUCT_DB_URL) if LOCAL_PRODUCT_SYNC_ENABLED else ""
if LOCAL_PRODUCT_SYNC_ENABLED and not _local_url:
    _host = os.environ.get("LOCAL_CACHE_DB_HOST", "127.0.0.1")
    _port = os.environ.get("LOCAL_CACHE_DB_PORT", "3307")
    _user = os.environ.get("LOCAL_CACHE_DB_USER", "root")
    _pass = os.environ.get("LOCAL_CACHE_DB_PASS", "") or os.environ.get("MYSQL_READONLY_PASSWORD", "")
    _db = os.environ.get("LOCAL_CACHE_DB_NAME", "ecommerce")
    if _pass:
        _local_url = f"mysql://{_user}:{_pass}@{_host}:{_port}/{_db}"
    else:
        _local_url = ""
LOCAL_PRODUCT_DB_URL = _local_url if LOCAL_PRODUCT_SYNC_ENABLED else ""

V1_SCALAR_FIELDS = [
    "product_id", "product_id_num", "product_name", "category", "sub_category", "brand",
    "status", "list_price", "commission_rate", "sales_volume_30d",
    "positive_rate", "supplier_region", "shelf_time", "description_text",
]
V2_SCALAR_FIELDS = [
    "source_row_id", "product_id", "product_name", "category", "shop_name",
    "status", "source_update_time", "description_hash", "description_text",
]
ALL_SCALAR_FIELDS = V2_SCALAR_FIELDS if MILVUS_SCHEMA_VERSION == "v2" else V1_SCALAR_FIELDS
ALL_FIELDS = ALL_SCALAR_FIELDS + ["description_vec"]
STATUS_ONLINE = "上架"
STATUS_OFFLINE = "下架"
STATUS_DELETED = "删除"
LEGACY_ONLINE_STATUSES = {"online", STATUS_ONLINE}
LEGACY_OFFLINE_STATUSES = {"offline", "已下架", STATUS_OFFLINE}
COMPACTION_KEY = f"{SYNC_KEY_PREFIX}:milvus:last_compaction"
COMPACTION_INTERVAL_HOURS = int(os.environ.get("MILVUS_COMPACTION_INTERVAL_HOURS", "24"))


def _normalize_json_value(value) -> str | None:
    """将空字符串/非法值转为合法 JSON 或 NULL，避免 MySQL JSON 列报错."""
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            json.loads(s)
            return s
        except json.JSONDecodeError:
            logger.warning("invalid_json_coerced_to_null", value=s[:100])
            return None
    return json.dumps(value, ensure_ascii=False)


class IncrementalSync:
    def __init__(self):
        self._ark = None
        self._db_pool = None
        self._milvus = None
        self._redis = None
        self._agent_pool = None
        self._local_snapshot_pool = None
        self._stats = {"upserted": 0, "deleted": 0, "offlined": 0, "skipped": 0, "errors": 0, "last_run": None}
        self._consecutive_errors = 0
        self._local_snapshot_warned = False
        self._started_at = datetime.now().isoformat()
        self._last_success_at = None
        self._last_error = None
        self._reconcile_owner = None
        self._reconcile_temp_owner = None

    # ==================== Init ====================

    async def _create_mysql_pool_with_retry(
        self,
        db_url: str,
        *,
        name: str,
        minsize: int,
        maxsize: int,
        autocommit: bool,
        connect_timeout: int,
    ):
        u = urlparse(db_url)
        last_error = None
        for attempt in range(1, DB_CONNECT_RETRIES + 1):
            try:
                return await aiomysql.create_pool(
                    host=u.hostname,
                    port=u.port or 3306,
                    user=unquote(u.username) if u.username else "",
                    password=unquote(u.password) if u.password else "",
                    db=u.path.lstrip("/"),
                    minsize=minsize,
                    maxsize=maxsize,
                    autocommit=autocommit,
                    connect_timeout=connect_timeout,
                    pool_recycle=3600,
                )
            except Exception as e:
                last_error = e
                if attempt >= DB_CONNECT_RETRIES:
                    break
                delay = min(DB_CONNECT_RETRY_BASE_SECONDS * attempt, 30)
                logger.warning(
                    "mysql_pool_connect_retry",
                    name=name,
                    host=u.hostname,
                    attempt=attempt,
                    max_attempts=DB_CONNECT_RETRIES,
                    delay_sec=delay,
                    error=str(e)[:200],
                )
                await asyncio.sleep(delay)
        logger.error("mysql_pool_connect_failed", name=name, host=u.hostname, error=str(last_error)[:300])
        raise last_error

    async def _init_clients(self):
        import redis.asyncio as aioredis
        from volcenginesdkarkruntime import Ark
        from pymilvus import MilvusClient

        if self._ark is None:
            self._ark = Ark(
                base_url="https://ark.cn-beijing.volces.com/api/v3",
                api_key=ARK_API_KEY,
            )
        if self._redis is None:
            self._redis = aioredis.from_url(REDIS_URL, decode_responses=True)
        if self._milvus is None:
            self._milvus = MilvusClient(uri=f"http://{MILVUS_HOST}:{MILVUS_PORT}")
            self._milvus.load_collection(MILVUS_PRODUCTS_COLLECTION)
            await self._validate_milvus_schema()
        if self._db_pool is None:
            self._db_pool = await self._create_mysql_pool_with_retry(
                READONLY_DB_URL,
                name="source",
                minsize=1,
                maxsize=5,
                autocommit=True,
                connect_timeout=15,
            )
        if self._agent_pool is None:
            self._agent_pool = await self._create_mysql_pool_with_retry(
                AGENT_DB_URL,
                name="agent",
                minsize=1,
                maxsize=3,
                autocommit=True,
                connect_timeout=10,
            )
        if self._local_snapshot_pool is None and LOCAL_PRODUCT_DB_URL:
            try:
                u = urlparse(LOCAL_PRODUCT_DB_URL)
                self._local_snapshot_pool = await self._create_mysql_pool_with_retry(
                    LOCAL_PRODUCT_DB_URL,
                    name="local_snapshot",
                    minsize=1,
                    maxsize=3,
                    autocommit=False,
                    connect_timeout=10,
                )
                await self._check_local_snapshot_schema()
                logger.info("local_snapshot_pool_ready", db=u.path.lstrip("/"))
            except Exception as e:
                logger.warning("local_snapshot_pool_unavailable", error=str(e)[:200])
                if self._local_snapshot_pool:
                    self._local_snapshot_pool.close()
                    await self._local_snapshot_pool.wait_closed()
                    self._local_snapshot_pool = None
        elif self._local_snapshot_pool is None and not self._local_snapshot_warned:
            logger.warning(
                "local_snapshot_sync_disabled",
                reason="LOCAL_PRODUCT_SYNC_ENABLED is false" if not LOCAL_PRODUCT_SYNC_ENABLED else "LOCAL_PRODUCT_DB_URL not set",
            )
            self._local_snapshot_warned = True

    async def _close(self):
        if self._db_pool:
            self._db_pool.close()
            await self._db_pool.wait_closed()
        if self._agent_pool:
            self._agent_pool.close()
            await self._agent_pool.wait_closed()
        if self._local_snapshot_pool:
            self._local_snapshot_pool.close()
            await self._local_snapshot_pool.wait_closed()
        if self._redis:
            await self._redis.close()

    async def _validate_milvus_schema(self):
        """Fail fast when the active products collection cannot be reconciled safely."""
        try:
            desc = self._milvus.describe_collection(MILVUS_PRODUCTS_COLLECTION)
        except Exception as e:
            await self._write_heartbeat("schema_error", error=f"describe_collection failed: {e}")
            raise

        fields = desc.get("fields", []) if isinstance(desc, dict) else []
        names = {f.get("name") for f in fields if isinstance(f, dict)}
        required = "source_row_id" if MILVUS_SCHEMA_VERSION == "v2" else "product_id_num"
        if required not in names:
            msg = f"Milvus {MILVUS_PRODUCTS_COLLECTION} schema missing required INT64 {required}"
            logger.error("milvus_schema_invalid", fields=sorted(n for n in names if n))
            await self._write_heartbeat("schema_error", error=msg)
            raise RuntimeError(msg)
        logger.info(
            "milvus_schema_ok",
            collection=MILVUS_PRODUCTS_COLLECTION,
            schema_version=MILVUS_SCHEMA_VERSION,
            required_field=required,
        )

    # ==================== Logging ====================

    async def _write_sync_log(self, module: str, op_type: str, latency_ms: int, row_count: int, success: bool, error_msg: str = ""):
        if not self._agent_pool:
            return
        try:
            async with self._agent_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "INSERT INTO SqlQueryLog (module, operationType, latencyMs, rowCount, success, errorMsg) VALUES (%s,%s,%s,%s,%s,%s)",
                        (module, op_type, latency_ms, row_count, success, error_msg or None))
                    await conn.commit()
        except Exception:
            logger.warning("sync_log_write_failed", module=module, op=op_type)

    async def _write_milvus_log(self, op_type: str, collection: str, latency_ms: int, result_count: int, success: bool, params: str = ""):
        if not self._agent_pool:
            return
        try:
            async with self._agent_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "INSERT INTO MilvusOpLog (operationType, collectionName, latencyMs, resultCount, success, paramsJson, errorMsg) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (op_type, collection, latency_ms, result_count, success, params or None, ""))
                    await conn.commit()
        except Exception:
            logger.warning("milvus_log_write_failed", op=op_type)

    async def _write_heartbeat(self, phase: str, cursor: dict | None = None, error: str | None = None, extra: dict | None = None):
        if not self._redis:
            return
        if error:
            self._last_error = str(error)[:500]
        payload = {
            "phase": phase,
            "started_at": self._started_at,
            "last_success_at": self._last_success_at,
            "last_error": self._last_error,
            "cursor": cursor,
            "stats": self._stats,
            "version": WORKER_VERSION,
            "updated_at": datetime.now().isoformat(),
        }
        if extra:
            payload.update(extra)
        try:
            await self._redis.set(WORKER_HEARTBEAT_KEY, json.dumps(payload, ensure_ascii=False), ex=3600)
        except Exception:
            logger.warning("heartbeat_write_failed", phase=phase)

    # ==================== Helpers ====================

    @staticmethod
    def _build_description(r: dict) -> str:
        parts = [
            str(r.get(k, "") or "")
            for k in (
                "product_name",
                "sub_product_name",
                "category_name",
                "sub_category_name",
                "brand_name",
                "shop_name",
                "logistics_info",
                "promotion_step",
                "free_sample_condition",
            )
        ]
        text = " | ".join(p for p in parts if p and p != "None")
        return text if text.strip() else "unknown"

    @staticmethod
    def _description_hash(text: str) -> str:
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    @staticmethod
    def _to_epoch_seconds(value) -> int:
        if value is None:
            return 0
        if isinstance(value, datetime):
            return int(value.timestamp())
        try:
            return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
        except Exception:
            try:
                return int(datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S").timestamp())
            except Exception:
                return 0

    @staticmethod
    def _row_status(r: dict) -> str:
        if int(r.get("deleted", 0) or 0) == 1:
            return STATUS_DELETED
        if int(r.get("product_online", 0) or 0) == 1:
            return STATUS_ONLINE
        return STATUS_OFFLINE

    async def _embed_text(self, text: str) -> list[float]:
        loop = asyncio.get_running_loop()
        resp = await loop.run_in_executor(
            None,
            lambda: self._ark.multimodal_embeddings.create(
                model=EMBED_MODEL, input=[{"type": "text", "text": text}],
            ),
        )
        return list(resp.data.embedding)

    @staticmethod
    def _parse_commission(raw) -> float:
        try: return abs(float(str(raw or "0"))) / 10000
        except (ValueError, TypeError): return 0.0

    @staticmethod
    def _parse_dsr(raw) -> float:
        try:
            v = float(str(raw or "0"))
            return v if v > 5 else v * 20
        except (ValueError, TypeError): return 0.0

    async def _check_local_snapshot_schema(self):
        """启动检查：验证本地 snapshot 表结构完整，缺表/缺列则 fail fast."""
        if not self._local_snapshot_pool:
            return

        required_tables = [
            "seller_snapshot",
            "detail_snapshot",
            "sku_snapshot",
            "product_cache",
        ]
        required_columns = {
            "seller_snapshot": ["id", "product_name", "deleted", "product_online", "update_time", "synced_at"],
            "product_cache": ["id", "data_json", "source_synced_at"],
        }

        errors = []
        async with self._local_snapshot_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                for table in required_tables:
                    await cur.execute(
                        "SELECT COUNT(*) AS cnt FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                        (table,),
                    )
                    row = await cur.fetchone()
                    if not row or row["cnt"] == 0:
                        errors.append(f"MISSING TABLE: {table}")
                        continue

                    if table in required_columns:
                        await cur.execute(
                            "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                            (table,),
                        )
                        existing_cols = {r["COLUMN_NAME"] for r in await cur.fetchall()}
                        missing = [c for c in required_columns[table] if c not in existing_cols]
                        if missing:
                            errors.append(f"MISSING COLUMNS in {table}: {missing}")

        if errors:
            logger.error("local_product_schema_not_ready", errors=errors)
            logger.error(
                "schema_fix_suggestion",
                suggestion="Run: python langgraph-service/scripts/run_migrations.py",
            )
            raise RuntimeError(f"Local product schema not ready: {'; '.join(errors)}")

        logger.info("local_product_schema_ok")

    async def _bootstrap_local_snapshot(self) -> bool:
        """Bootstrap: 双条件判断 + 分布式锁 + 失败阈值."""
        if not SYNC_BOOTSTRAP_ON_EMPTY:
            return True

        done_raw = await self._redis.get("sync:bootstrap:done")
        if done_raw == "true":
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot")
                    row = await cur.fetchone()
            if row and row["cnt"] >= BOOTSTRAP_ROW_THRESHOLD:
                logger.info("bootstrap_already_done")
                return True
            else:
                logger.warning("bootstrap_marked_done_but_empty", rows=row["cnt"] if row else 0)
                await self._redis.delete("sync:bootstrap:done")

        acquired = await self._redis.set(
            "sync:bootstrap:lock", "1", nx=True, ex=3600
        )
        if not acquired:
            logger.info("bootstrap_lock_held_by_other")
            return False

        try:
            fail_count_raw = await self._redis.get(BOOTSTRAP_FAILURES_KEY)
            fail_count = int(fail_count_raw) if fail_count_raw else 0
            if fail_count >= BOOTSTRAP_MAX_FAILURES:
                logger.error("bootstrap_failed_permanently", failures=fail_count)
                await self._redis.set("sync:bootstrap:failed", "true")
                return False

            try:
                logger.info("bootstrap_started")

                # 查本地三表行数
                async with self._local_snapshot_pool.acquire() as conn:
                    async with conn.cursor(aiomysql.DictCursor) as cur:
                        await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot")
                        seller_row = await cur.fetchone()
                        await cur.execute("SELECT COUNT(*) AS cnt FROM detail_snapshot")
                        detail_row = await cur.fetchone()
                        await cur.execute("SELECT COUNT(*) AS cnt FROM sku_snapshot")
                        sku_row = await cur.fetchone()

                # 查云端三表总数做对标
                cloud_seller = cloud_detail = cloud_sku = 0
                try:
                    async with self._db_pool.acquire() as conn:
                        async with conn.cursor(aiomysql.DictCursor) as cur:
                            await cur.execute("SELECT COUNT(*) AS cnt FROM regimental_activity_seller")
                            cloud_seller = (await cur.fetchone())["cnt"]
                            await cur.execute("SELECT COUNT(*) AS cnt FROM regimental_seller_detail")
                            cloud_detail = (await cur.fetchone())["cnt"]
                            await cur.execute("SELECT COUNT(*) AS cnt FROM regimental_goods_sku")
                            cloud_sku = (await cur.fetchone())["cnt"]
                except Exception as e:
                    logger.warning("bootstrap_cloud_counts_failed", error=str(e)[:200])

                def _is_complete(local_cnt: int, cloud_cnt: int) -> bool:
                    if cloud_cnt <= 0:
                        return False
                    return local_cnt >= min(cloud_cnt * 0.99, cloud_cnt - 1000)

                seller_local = seller_row["cnt"] if seller_row else 0
                detail_local = detail_row["cnt"] if detail_row else 0
                sku_local = sku_row["cnt"] if sku_row else 0

                if _is_complete(seller_local, cloud_seller):
                    logger.info("bootstrap_skip_seller", rows=seller_local, cloud=cloud_seller)
                    seller = seller_local
                else:
                    seller = await self._sync_seller_snapshot()

                if _is_complete(detail_local, cloud_detail):
                    logger.info("bootstrap_skip_detail", rows=detail_local, cloud=cloud_detail)
                    detail = detail_local
                else:
                    detail = await self._sync_detail_snapshot()

                if _is_complete(sku_local, cloud_sku):
                    logger.info("bootstrap_skip_sku", rows=sku_local, cloud=cloud_sku)
                    sku = sku_local
                else:
                    sku = await self._sync_sku_snapshot()

                logger.info("bootstrap_data_done", seller=seller, detail=detail, sku=sku)

                if seller == 0:
                    raise RuntimeError("bootstrap: seller_snapshot is empty after full sync")
                if detail == 0:
                    raise RuntimeError("bootstrap: detail_snapshot is empty after full sync")
                if sku == 0:
                    raise RuntimeError("bootstrap: sku_snapshot is empty after full sync")

                await self._init_milvus_from_local()
                logger.info("bootstrap_milvus_done")

                await self._redis.set("sync:bootstrap:done", "true")
                await self._redis.delete(BOOTSTRAP_FAILURES_KEY)
                logger.info("bootstrap_complete")
                return True
            except Exception as e:
                fail_count += 1
                await self._redis.set(BOOTSTRAP_FAILURES_KEY, str(fail_count))
                logger.error("bootstrap_attempt_failed", attempt=fail_count, max=BOOTSTRAP_MAX_FAILURES, error=str(e)[:200])
                if fail_count >= BOOTSTRAP_MAX_FAILURES:
                    await self._redis.set("sync:bootstrap:failed", "true")
                return False
        finally:
            await self._redis.delete("sync:bootstrap:lock")

    async def _should_sync_local_snapshot(self) -> bool:
        if not self._local_snapshot_pool:
            return False
        last_raw = await self._redis.get(LOCAL_SNAPSHOT_KEY)
        if not last_raw:
            return True
        return (datetime.now() - datetime.fromisoformat(last_raw)) > timedelta(hours=LOCAL_SNAPSHOT_INTERVAL_HOURS)

    async def _sync_local_snapshot(self):
        if not self._local_snapshot_pool:
            return
        logger.info("local_snapshot_sync_start")
        t0 = time.time()
        try:
            seller_count = await self._sync_seller_snapshot()
            detail_count = await self._sync_detail_snapshot()
            sku_count = await self._sync_sku_snapshot()
            await self._redis.set(LOCAL_SNAPSHOT_KEY, datetime.now().isoformat())
            logger.info(
                "local_snapshot_sync_done",
                seller=seller_count,
                detail=detail_count,
                sku=sku_count,
                elapsed_sec=round(time.time() - t0, 1),
            )
        except Exception as e:
            logger.warning("local_snapshot_sync_failed", error=str(e)[:200])

    async def _sync_seller_snapshot(self) -> int:
        cols = [
            "id", "product_id", "product_name", "sub_product_name", "category_name",
            "shop_name", "shop_id", "product_online", "deleted", "product_price",
            "highest_price", "lowest_price", "cos_fee", "product_stock_num",
            "commission_rate", "common_commission_rate", "service_rate", "sales",
            "payment_num", "payment_amount", "settlement_num", "settlement_amount",
            "dsr", "logistics_info", "product_img", "activity_name", "free_sample",
            "free_sample_condition", "data_from", "update_time", "create_time",
        ]
        placeholders = ",".join(["%s"] * len(cols))
        insert_sql = f"REPLACE INTO seller_snapshot ({','.join(cols)}) VALUES ({placeholders})"
        total = 0
        last_id = 0
        while True:
            async with self._db_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        f"SELECT {','.join(cols)} FROM regimental_activity_seller "
                        "WHERE id > %s ORDER BY id LIMIT %s",
                        (last_id, FULL_BATCH_SIZE),
                    )
                    rows = await cur.fetchall()
            if not rows:
                break
            vals = [tuple(r.get(c) for c in cols) for r in rows]
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    try:
                        await cur.executemany(insert_sql, vals)
                        await conn.commit()
                    except Exception:
                        await conn.rollback()
                        raise
            total += len(rows)
            last_id = int(rows[-1]["id"])
            if total % 100000 < len(rows):
                logger.info("seller_snapshot_progress", rows=total, last_id=last_id)
        return total

    async def _sync_seller_snapshot_incremental(self) -> int:
        """增量同步 seller_snapshot（300s 调用）."""
        cols = [
            "id", "product_id", "product_name", "sub_product_name", "category_name",
            "shop_name", "shop_id", "product_online", "deleted", "product_price",
            "highest_price", "lowest_price", "cos_fee", "product_stock_num",
            "commission_rate", "common_commission_rate", "service_rate", "sales",
            "payment_num", "payment_amount", "settlement_num", "settlement_amount",
            "dsr", "logistics_info", "product_img", "activity_name", "free_sample",
            "free_sample_condition", "data_from", "update_time", "create_time",
            "promotion_url", "product_stock", "promotion_step", "promotion_price",
            "shop_phone",
        ]
        cursor_ts, cursor_id = await self._read_cursor()
        total = 0

        while True:
            await self._write_heartbeat("incremental_poll", {"ts": str(cursor_ts), "id": str(cursor_id)})
            async with self._db_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        f"SELECT {','.join(cols)} FROM regimental_activity_seller "
                        "WHERE (update_time > %s OR (update_time = %s AND id > %s)) "
                        "ORDER BY update_time, id LIMIT 200",
                        (cursor_ts, cursor_ts, cursor_id),
                    )
                    rows = await cur.fetchall()
            if not rows:
                break

            batch_start = {"ts": str(cursor_ts), "id": str(cursor_id)}
            vals = [tuple(r.get(c) for c in cols) for r in rows]
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    try:
                        placeholders = ",".join(["%s"] * len(cols))
                        update_parts = ", ".join(f"{c}=VALUES({c})" for c in cols if c != "id")
                        sql = f"INSERT INTO seller_snapshot ({','.join(cols)}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {update_parts}"
                        await cur.executemany(sql, vals)
                        await conn.commit()
                    except Exception:
                        await conn.rollback()
                        raise

            ids_to_invalidate = [(r["id"],) for r in rows]
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.executemany(
                        "DELETE FROM product_cache WHERE id = %s",
                        ids_to_invalidate,
                    )
                    await conn.commit()

            hard_errors = []
            actions = {"upserted": 0, "deleted": 0, "offlined": 0, "skipped": 0}
            for r in rows:
                result = await self._process_row(r)
                action = result.get("action")
                if action in actions:
                    actions[action] += 1
                if not result.get("ok"):
                    hard_errors.append(result)

            if hard_errors:
                self._stats["errors"] += len(hard_errors)
                first_error = hard_errors[0]
                error_msg = (
                    f"incremental hard failure at product_id={first_error.get('product_id')} "
                    f"action={first_error.get('action')}: {first_error.get('error')}"
                )
                await self._write_sync_log("sync", "incremental", 0, len(rows), False, error_msg)
                await self._write_heartbeat("incremental_error", batch_start, error=error_msg, extra={"batch_actions": actions})
                raise RuntimeError(error_msg)

            total += len(rows)
            last = rows[-1]
            cursor_ts = last["update_time"]
            cursor_id = last["id"]

            new_cursor = {"ts": str(cursor_ts) if not isinstance(cursor_ts, str) else cursor_ts, "id": str(cursor_id)}
            await self._save_cursor(new_cursor)
            await self._write_heartbeat("incremental_ok", new_cursor, extra={"batch_actions": actions})

        return total

    async def _sync_detail_snapshot(self) -> int:
        cols = [
            "product_id", "base_info", "shop_info", "brand_info", "comment_info",
            "promotion_info", "coupon_info", "presell_info", "rights_info",
            "logistics_info", "month_sale_data", "update_time",
        ]
        json_cols = {"base_info", "shop_info", "brand_info", "comment_info",
                     "promotion_info", "coupon_info", "presell_info", "rights_info",
                     "logistics_info", "month_sale_data"}
        placeholders = ",".join(["%s"] * len(cols))
        insert_sql = (
            f"INSERT INTO detail_snapshot ({','.join(cols)}) VALUES ({placeholders}) "
            "ON DUPLICATE KEY UPDATE base_info=VALUES(base_info), shop_info=VALUES(shop_info), "
            "brand_info=VALUES(brand_info), comment_info=VALUES(comment_info), "
            "promotion_info=VALUES(promotion_info), coupon_info=VALUES(coupon_info), "
            "presell_info=VALUES(presell_info), rights_info=VALUES(rights_info), "
            "logistics_info=VALUES(logistics_info), month_sale_data=VALUES(month_sale_data), "
            "update_time=VALUES(update_time)"
        )
        total = 0
        last_id = 0
        while True:
            async with self._db_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        f"SELECT id,{','.join(cols)} FROM regimental_seller_detail "
                        "WHERE id > %s ORDER BY id LIMIT %s",
                        (last_id, FULL_BATCH_SIZE),
                    )
                    rows = await cur.fetchall()
            if not rows:
                break
            vals = [
                tuple(
                    _normalize_json_value(r.get(c)) if c in json_cols else r.get(c)
                    for c in cols
                )
                for r in rows
            ]
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    try:
                        await cur.executemany(insert_sql, vals)
                        await conn.commit()
                    except Exception:
                        await conn.rollback()
                        raise
            total += len(rows)
            last_id = int(rows[-1]["id"])
            if total % 100000 < len(rows):
                logger.info("detail_snapshot_progress", rows=total, last_id=last_id)
        return total

    async def _sync_sku_snapshot(self) -> int:
        cols = ["seller_id", "product_id", "sku", "price", "stock", "status", "update_time"]
        placeholders = ",".join(["%s"] * len(cols))

        async with self._local_snapshot_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("DROP TABLE IF EXISTS sku_snapshot_next")
                await cur.execute(
                    "CREATE TABLE sku_snapshot_next ("
                    "id BIGINT PRIMARY KEY AUTO_INCREMENT,"
                    "seller_id BIGINT NOT NULL,"
                    "product_id VARCHAR(128),"
                    "sku JSON,"
                    "price BIGINT,"
                    "stock INT,"
                    "status TINYINT DEFAULT 1,"
                    "update_time DATETIME,"
                    "synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,"
                    "INDEX idx_seller_id (seller_id),"
                    "INDEX idx_product_id (product_id)"
                    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                )
                await conn.commit()

        insert_sql = f"INSERT INTO sku_snapshot_next ({','.join(cols)}) VALUES ({placeholders})"
        total = 0
        last_id = 0
        while True:
            async with self._db_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT id, seller_id, product_id, sku, "
                        "NULL AS price, NULL AS stock, "
                        "CASE WHEN deleted = 0 THEN 1 ELSE 0 END AS status, "
                        "update_time "
                        "FROM regimental_goods_sku "
                        "WHERE id > %s ORDER BY id LIMIT %s",
                        (last_id, FULL_BATCH_SIZE),
                    )
                    rows = await cur.fetchall()
            if not rows:
                break
            json_cols = {"sku"}
            vals = [
                tuple(
                    _normalize_json_value(r.get(c)) if c in json_cols else r.get(c)
                    for c in cols
                )
                for r in rows
            ]
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    try:
                        await cur.executemany(insert_sql, vals)
                        await conn.commit()
                    except Exception:
                        await conn.rollback()
                        raise
            total += len(rows)
            last_id = int(rows[-1]["id"])
            if total % 100000 < len(rows):
                logger.info("sku_snapshot_progress", rows=total, last_id=last_id)

        async with self._local_snapshot_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("DROP TABLE IF EXISTS sku_snapshot_prev")
                await cur.execute(
                    "RENAME TABLE sku_snapshot TO sku_snapshot_prev,"
                    " sku_snapshot_next TO sku_snapshot"
                )
                await cur.execute("DROP TABLE IF EXISTS sku_snapshot_prev")
                await conn.commit()
        return total

    async def _get_existing_vector(self, pid: str, source_row_id: int):
        """Read existing vector from Milvus, or None if not found."""
        def read_once():
            if MILVUS_SCHEMA_VERSION == "v2":
                return self._milvus.get(
                    collection_name=MILVUS_PRODUCTS_COLLECTION,
                    ids=[int(source_row_id)],
                    output_fields=["description_vec"],
                )
            existing = self._milvus.get(
                collection_name=MILVUS_PRODUCTS_COLLECTION,
                ids=[pid],
                output_fields=["description_vec"],
            )
            if existing:
                return existing
            return self._milvus.query(
                collection_name=MILVUS_PRODUCTS_COLLECTION,
                filter=f"product_id_num == {int(source_row_id)}",
                output_fields=["description_vec"],
                limit=1,
            )

        try:
            existing = read_once()
        except Exception as e:
            if "collection not loaded" not in str(e).lower():
                raise
            logger.warning("milvus_collection_not_loaded_retry", collection=MILVUS_PRODUCTS_COLLECTION)
            self._milvus.load_collection(MILVUS_PRODUCTS_COLLECTION)
            existing = read_once()
        if existing and "description_vec" in existing[0]:
            return existing[0]["description_vec"]
        return None

    async def _mark_existing_milvus_status(
        self,
        pid: str,
        pid_int: int,
        status: str,
        action: str,
        stat_key: str | None = None,
    ) -> dict:
        """Soft-update an existing Milvus vector status without creating embeddings."""
        try:
            if MILVUS_SCHEMA_VERSION == "v2":
                existing = self._milvus.get(
                    collection_name=MILVUS_PRODUCTS_COLLECTION,
                    ids=[pid_int],
                    output_fields=ALL_FIELDS,
                )
            else:
                existing = self._milvus.get(
                    collection_name=MILVUS_PRODUCTS_COLLECTION,
                    ids=[pid],
                    output_fields=ALL_FIELDS,
                )
                if not existing:
                    existing = self._milvus.query(
                        collection_name=MILVUS_PRODUCTS_COLLECTION,
                        filter=f"product_id_num == {pid_int}",
                        output_fields=ALL_FIELDS,
                        limit=1,
                    )
            if not existing:
                self._stats["skipped"] += 1
                reason = f"{action}_not_in_milvus"
                logger.info("row_skipped", product_id=pid, source_row_id=pid_int, reason=reason, target_status=status)
                await self._write_sync_log("sync", "skipped", 0, 1, True, f"{reason}: {pid_int}")
                return {"ok": True, "action": "skipped", "product_id": pid, "source_row_id": pid_int, "reason": reason}

            entity = existing[0]
            entity["product_id"] = str(entity.get("product_id") or pid)
            entity["source_row_id"] = pid_int
            if MILVUS_SCHEMA_VERSION == "v1":
                entity["product_id_num"] = pid_int
                entity["update_time"] = int(time.time())
            entity["status"] = status
            self._milvus.upsert(collection_name=MILVUS_PRODUCTS_COLLECTION, data=[entity])
            if stat_key:
                self._stats[stat_key] += 1
            if status == STATUS_DELETED:
                await self._redis.hdel(DESC_HASH_KEY, str(pid_int) if MILVUS_SCHEMA_VERSION == "v2" else pid)
            return {"ok": True, "action": action, "product_id": pid, "source_row_id": pid_int}
        except Exception as e:
            logger.warning(f"{action}_failed", product_id=pid, error=str(e))
            self._stats["errors"] += 1
            return {"ok": False, "action": action, "product_id": pid, "error": str(e)}

    # ==================== Row Processing ====================

    async def _process_row(self, r: dict) -> dict:
        if MILVUS_SCHEMA_VERSION == "v1":
            return await self._process_row_v1(r)
        return await self._process_row_v2(r)

    async def _process_row_v1(self, r: dict) -> dict:
        try:
            pid_int = int(r["id"])
        except Exception as e:
            return {"ok": False, "action": "error", "product_id": r.get("id"), "error": f"invalid id: {e}"}

        pid = str(r.get("product_id") or "").strip()
        if not pid:
            self._stats["skipped"] += 1
            reason = "empty_platform_product_id"
            logger.warning("row_skipped", source_row_id=pid_int, reason=reason)
            await self._write_sync_log("sync", "skipped", 0, 1, True, f"{reason}: {pid_int}")
            return {"ok": True, "action": "skipped", "product_id": str(pid_int), "reason": reason}

        status = self._row_status(r)
        if status == STATUS_DELETED:
            return await self._mark_existing_milvus_status(
                pid, pid_int, STATUS_DELETED, "deleted", stat_key="deleted"
            )
        if status == STATUS_OFFLINE:
            return await self._mark_existing_milvus_status(
                pid, pid_int, STATUS_OFFLINE, "offlined", stat_key="offlined"
            )

        product_name = str(r.get("product_name", "") or "").strip()
        if not product_name:
            self._stats["skipped"] += 1
            reason = "empty_product_name"
            logger.warning("row_skipped", product_id=pid, source_row_id=pid_int, reason=reason)
            await self._write_sync_log("sync", "skipped", 0, 1, True, f"{reason}: {pid_int}")
            return {"ok": True, "action": "skipped", "product_id": pid, "source_row_id": pid_int, "reason": reason}

        try:
            list_price = float(r.get("product_price") or r.get("lowest_price") or 0) / 100
        except (TypeError, ValueError) as e:
            self._stats["skipped"] += 1
            reason = f"invalid_price: {e}"
            logger.warning("row_skipped", product_id=pid, reason=reason)
            await self._write_sync_log("sync", "skipped", 0, 1, True, f"{reason}: {pid}")
            return {"ok": True, "action": "skipped", "product_id": pid, "reason": reason}

        description = self._build_description(r)
        new_hash = self._description_hash(description)
        hash_key = pid
        old_hash_raw = await self._redis.hget(DESC_HASH_KEY, hash_key)
        old_hash = old_hash_raw if isinstance(old_hash_raw, str) else ""

        entity = {
            "product_id": pid,
            "product_id_num": pid_int,
            "source_row_id": pid_int,
            "product_name": product_name,
            "category": str(r.get("category_name", "") or ""),
            "sub_category": "",
            "brand": str(r.get("shop_name", "") or ""),
            "status": STATUS_ONLINE,
            "list_price": list_price,
            "commission_rate": self._parse_commission(r.get("commission_rate", "0")),
            "sales_volume_30d": int(r.get("sales", 0) or 0),
            "positive_rate": self._parse_dsr(r.get("dsr", "0")),
            "supplier_region": "",
            "shelf_time": 0,
            "description_text": description,
            "update_time": int(time.time()),
        }

        if new_hash != old_hash or not old_hash:
            try:
                entity["description_vec"] = await self._embed_text(description)
                await self._redis.hset(DESC_HASH_KEY, hash_key, new_hash)
            except Exception as e:
                logger.warning("embed_failed", product_id=pid, error=str(e))
                return {"ok": False, "action": "upserted", "product_id": pid, "error": f"embed_failed: {e}"}
        else:
            vec = await self._get_existing_vector(pid, pid_int)
            if vec:
                entity["description_vec"] = vec
            else:
                try:
                    entity["description_vec"] = await self._embed_text(description)
                    await self._redis.hset(DESC_HASH_KEY, hash_key, new_hash)
                except Exception as e:
                    logger.warning("embed_failed", product_id=pid, error=str(e))
                    return {"ok": False, "action": "upserted", "product_id": pid, "error": f"embed_failed: {e}"}

        try:
            self._milvus.upsert(collection_name=MILVUS_PRODUCTS_COLLECTION, data=[entity])
            self._stats["upserted"] += 1
        except Exception as e:
            logger.warning("upsert_failed", product_id=pid, error=str(e))
            self._stats["errors"] += 1
            return {"ok": False, "action": "upserted", "product_id": pid, "error": f"upsert_failed: {e}"}
        return {"ok": True, "action": "upserted", "product_id": pid, "source_row_id": pid_int}

    async def _process_row_v2(self, r: dict) -> dict:
        try:
            pid_int = int(r["id"])
        except Exception as e:
            return {"ok": False, "action": "error", "product_id": r.get("id"), "error": f"invalid id: {e}"}

        pid = str(r.get("product_id") or "").strip() or str(pid_int)
        status = self._row_status(r)
        product_name = str(r.get("product_name") or r.get("sub_product_name") or pid).strip()

        semantic_row = dict(r)
        semantic_row["product_name"] = product_name
        description = self._build_description(semantic_row)
        new_hash = self._description_hash(description)
        hash_key = str(pid_int)

        old_hash_raw = await self._redis.hget(DESC_HASH_KEY, hash_key)
        old_hash = old_hash_raw if isinstance(old_hash_raw, str) else ""

        entity = {
            "source_row_id": pid_int,
            "product_id": pid,
            "product_name": product_name,
            "category": str(r.get("category_name", "") or ""),
            "shop_name": str(r.get("shop_name", "") or ""),
            "status": status,
            "source_update_time": self._to_epoch_seconds(r.get("update_time")),
            "description_hash": new_hash,
            "description_text": description,
        }

        if new_hash != old_hash or not old_hash:
            # New hash or first time: generate embedding
            try:
                entity["description_vec"] = await self._embed_text(description)
                await self._redis.hset(DESC_HASH_KEY, hash_key, new_hash)
            except Exception as e:
                logger.warning("embed_failed", product_id=pid, error=str(e))
                return {"ok": False, "action": "upserted", "product_id": pid, "error": f"embed_failed: {e}"}
        else:
            # Description unchanged: reuse existing vector
            vec = await self._get_existing_vector(pid, pid_int)
            if vec:
                entity["description_vec"] = vec
            else:
                try:
                    entity["description_vec"] = await self._embed_text(description)
                    await self._redis.hset(DESC_HASH_KEY, hash_key, new_hash)
                except Exception as e:
                    logger.warning("embed_failed", product_id=pid, error=str(e))
                    return {"ok": False, "action": "upserted", "product_id": pid, "error": f"embed_failed: {e}"}

        try:
            self._milvus.upsert(collection_name=MILVUS_PRODUCTS_COLLECTION, data=[entity])
            self._stats["upserted"] += 1
        except Exception as e:
            logger.warning("upsert_failed", product_id=pid, error=str(e))
            self._stats["errors"] += 1
            return {"ok": False, "action": "upserted", "product_id": pid, "error": f"upsert_failed: {e}"}
        return {"ok": True, "action": "upserted", "product_id": pid, "source_row_id": pid_int}

    async def _process_row_for_milvus(self, r: dict):
        """Wrapper around _process_row for Milvus upserts from local snapshot data."""
        r.setdefault("deleted", 0)
        r.setdefault("product_online", 1)
        return await self._process_row(r)

    async def _init_milvus_from_local(self):
        """从本地 snapshot 全量初始化 Milvus."""
        offset = 0
        while True:
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT id, product_id, product_name, sub_product_name, category_name, "
                        "shop_name, logistics_info, promotion_step, "
                        "free_sample_condition, product_price, "
                        "lowest_price, commission_rate, sales, dsr, product_online, deleted, "
                        "create_time "
                        "FROM seller_snapshot "
                        "ORDER BY id LIMIT 500 OFFSET %s",
                        (offset,),
                    )
                    rows = await cur.fetchall()
            if not rows:
                break
            for r in rows:
                result = await self._process_row_for_milvus(r)
                if not result.get("ok"):
                    raise RuntimeError(f"bootstrap milvus failed at {result.get('product_id')}: {result.get('error')}")
            offset += len(rows)
            if offset % 5000 == 0:
                logger.info("bootstrap_milvus_progress", rows=offset)

    async def _upsert_milvus_from_local(self, rows: list[dict]):
        """增量更新 Milvus（基于本地 snapshot 行）."""
        for r in rows:
            result = await self._process_row_for_milvus(r)
            if not result.get("ok"):
                raise RuntimeError(f"local milvus upsert failed at {result.get('product_id')}: {result.get('error')}")

    async def _reconcile_ghost_rows(self):
        """对账：清理本地和 Milvus 中云端已不存在的行."""
        from datetime import datetime as _dt

        async with self._db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id FROM regimental_activity_seller"
                )
                cloud_ids = {r["id"] for r in await cur.fetchall()}

        async with self._local_snapshot_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id FROM seller_snapshot"
                )
                local_rows = await cur.fetchall()
                local_ids = {r["id"] for r in local_rows}

        local_only = local_ids - cloud_ids
        stale_count = len(local_only)
        local_id_list = list(local_only)[:100]

        report = {
            "type": "ghost_reconcile",
            "dry_run": RECONCILE_DRY_RUN,
            "timestamp": str(_dt.now()),
            "cloud_total": len(cloud_ids),
            "local_total": len(local_ids),
            "ghost_in_local": stale_count,
            "would_delete_local_ids": local_id_list,
        }

        logger.info("ghost_reconcile", **report)

        if not RECONCILE_DRY_RUN and local_only:
            batch = []
            for gid in local_only:
                batch.append((gid,))
                if len(batch) >= 200:
                    async with self._local_snapshot_pool.acquire() as conn:
                        async with conn.cursor() as cur:
                            await cur.executemany(
                                "UPDATE seller_snapshot SET deleted=1 WHERE id=%s", batch
                            )
                            await conn.commit()
                    logger.info("ghost_batch_cleaned", count=len(batch))
                    batch = []
            if batch:
                async with self._local_snapshot_pool.acquire() as conn:
                    async with conn.cursor() as cur:
                        await cur.executemany(
                            "UPDATE seller_snapshot SET deleted=1 WHERE id=%s", batch
                        )
                        await conn.commit()

        await self._write_reconcile_report(report)
        await self._mark_ghost_reconcile_done()
        return report

    async def _write_reconcile_report(self, report: dict):
        """将对账报告写入 agent_db."""
        import json as _json
        try:
            report = dict(report)
            report.setdefault("status", "failed" if report.get("error") else "success")
            report_type = str(report.get("type") or "reconcile")
            async with self._agent_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "INSERT INTO reconcile_report (report_type, report_data, created_at) VALUES (%s, %s, NOW())",
                        (report_type, _json.dumps(report, ensure_ascii=False)),
                    )
                    await conn.commit()
        except Exception as e:
            logger.warning("reconcile_report_write_failed", error=str(e)[:100], hint="Ensure reconcile_report table exists in agent_db via migrations")

    # ==================== V2 Backfill ====================

    async def _latest_source_cursor(self) -> dict:
        async with self._db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id, update_time FROM regimental_activity_seller "
                    "ORDER BY update_time DESC, id DESC LIMIT 1"
                )
                row = await cur.fetchone()
        if not row:
            return {"ts": "1970-01-01 00:00:00", "id": "0"}
        ts = row.get("update_time")
        return {
            "ts": str(ts) if isinstance(ts, str) else ts.strftime("%Y-%m-%d %H:%M:%S"),
            "id": str(row.get("id") or "0"),
        }

    async def _read_v2_backfill_state(self) -> dict:
        raw = await self._redis.get(V2_BACKFILL_KEY)
        try:
            return json.loads(raw) if raw else {}
        except Exception:
            return {}

    async def _write_v2_backfill_state(self, state: dict):
        await self._redis.set(V2_BACKFILL_KEY, json.dumps(state, ensure_ascii=False))

    async def _ensure_v2_backfill_ready(self):
        if MILVUS_SCHEMA_VERSION != "v2":
            return
        state = await self._read_v2_backfill_state()
        if state.get("status") == "complete":
            return
        if not V2_BACKFILL_ON_STARTUP:
            cursor_raw = await self._redis.get(CURSOR_KEY)
            if cursor_raw:
                return
            msg = "products_v2 backfill is required before incremental sync; set V2_BACKFILL_ON_STARTUP=true"
            await self._write_heartbeat("v2_backfill_required", error=msg)
            raise RuntimeError(msg)
        await self._run_v2_backfill(state)

    async def _run_v2_backfill(self, state: dict):
        if state.get("status") not in {"running", "paused"}:
            high_water = await self._latest_source_cursor()
            async with self._db_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute("SELECT MAX(id) AS max_id FROM regimental_activity_seller")
                    row = await cur.fetchone()
            state = {
                "status": "running",
                "started_at": datetime.now().isoformat(),
                "last_id": 0,
                "max_id": int((row or {}).get("max_id") or 0),
                "high_water_cursor": high_water,
                "processed": 0,
            }
            await self._write_v2_backfill_state(state)
        else:
            state["status"] = "running"
            await self._write_v2_backfill_state(state)

        max_id = int(state.get("max_id") or 0)
        last_id = int(state.get("last_id") or 0)
        processed = int(state.get("processed") or 0)
        high_water = state.get("high_water_cursor") or await self._latest_source_cursor()
        logger.info("v2_backfill_start", last_id=last_id, max_id=max_id, high_water=high_water)

        while last_id < max_id:
            await self._write_heartbeat("v2_backfill", {"id": str(last_id)}, extra={"backfill": state})
            upper = min(last_id + V2_BACKFILL_BATCH_SIZE, max_id)
            async with self._db_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT id, product_id, product_name, sub_product_name, category_name, "
                        "shop_name, product_online, deleted, product_price, lowest_price, "
                        "commission_rate, sales, dsr, logistics_info, promotion_step, "
                        "free_sample_condition, update_time "
                        "FROM regimental_activity_seller "
                        "WHERE id > %s AND id <= %s ORDER BY id LIMIT %s",
                        (last_id, upper, V2_BACKFILL_BATCH_SIZE),
                    )
                    rows = await cur.fetchall()
            if not rows:
                last_id = upper
            else:
                hard_errors = []
                for r in rows:
                    result = await self._process_row_v2(r)
                    if not result.get("ok"):
                        hard_errors.append(result)
                if hard_errors:
                    err = hard_errors[0]
                    msg = f"v2 backfill failed at source_row_id={err.get('source_row_id') or err.get('product_id')}: {err.get('error')}"
                    state.update({"status": "failed", "last_error": msg, "updated_at": datetime.now().isoformat()})
                    await self._write_v2_backfill_state(state)
                    await self._write_heartbeat("v2_backfill_error", {"id": str(last_id)}, error=msg)
                    raise RuntimeError(msg)
                processed += len(rows)
                last_id = int(rows[-1]["id"])

            state.update({
                "status": "running",
                "last_id": last_id,
                "processed": processed,
                "updated_at": datetime.now().isoformat(),
            })
            await self._write_v2_backfill_state(state)

        await self._save_cursor(high_water)
        state.update({
            "status": "complete",
            "last_id": max_id,
            "processed": processed,
            "completed_at": datetime.now().isoformat(),
            "cursor": high_water,
        })
        await self._write_v2_backfill_state(state)
        logger.info("v2_backfill_complete", processed=processed, cursor=high_water)

    # ==================== Cursor ====================

    async def _load_cursor(self) -> dict:
        default = {"ts": "1970-01-01 00:00:00", "id": "0"}
        raw = await self._redis.get(CURSOR_KEY)
        if raw:
            return json.loads(raw)
        if MILVUS_SCHEMA_VERSION == "v2":
            logger.warning(
                "cursor_empty_v2",
                hint="Run v2 backfill before incremental sync; MySQL global cursor is intentionally ignored.",
            )
            await self._redis.set(CURSOR_KEY, json.dumps(default))
            return default
        # Redis missing — try MySQL
        if self._agent_pool:
            try:
                async with self._agent_pool.acquire() as conn:
                    async with conn.cursor(aiomysql.DictCursor) as cur:
                        await cur.execute("SELECT cursor_ts, cursor_id FROM sync_cursor WHERE id = 1")
                        row = await cur.fetchone()
                        if row and row["cursor_ts"]:
                            cursor = {"ts": str(row["cursor_ts"]), "id": str(row["cursor_id"])}
                            await self._redis.set(CURSOR_KEY, json.dumps(cursor))
                            logger.info("cursor_loaded_from_mysql", cursor=cursor)
                            return cursor
            except Exception:
                logger.warning("cursor_mysql_fallback_failed")
        # Both empty — degraded start
        logger.warning("cursor_empty_degraded_start",
                       hint="Full reconciliation will fill gaps within 6 hours")
        await self._redis.set(CURSOR_KEY, json.dumps(default))
        return default

    async def _save_cursor(self, cursor: dict):
        await self._redis.set(CURSOR_KEY, json.dumps(cursor))
        if MILVUS_SCHEMA_VERSION == "v2":
            return
        if self._agent_pool:
            try:
                async with self._agent_pool.acquire() as conn:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            "INSERT INTO sync_cursor (id, cursor_ts, cursor_id) VALUES (1, %s, %s) "
                            "ON DUPLICATE KEY UPDATE cursor_ts = VALUES(cursor_ts), cursor_id = VALUES(cursor_id)",
                            (cursor["ts"], int(cursor["id"])))
                        await conn.commit()
            except Exception:
                logger.warning("cursor_mysql_save_failed")

    async def _read_cursor(self) -> tuple:
        """Return (cursor_ts, cursor_id) tuple from Redis."""
        c = await self._load_cursor()
        return c["ts"], c["id"]

    async def _save_stats(self):
        self._stats["last_run"] = datetime.now().isoformat()
        await self._redis.set(STATS_KEY, json.dumps(self._stats))
        await self._write_heartbeat("idle")

    # ==================== Tier 1: Incremental ====================

    async def _poll_batch(self, cursor: dict) -> dict:
        ts, cid = cursor["ts"], cursor["id"]
        async with self._db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id, product_id, product_name, sub_product_name, category_name, "
                    "shop_name, product_online, product_price, lowest_price, commission_rate, "
                    "sales, dsr, logistics_info, promotion_step, free_sample_condition, "
                    "update_time, deleted "
                    "FROM regimental_activity_seller "
                    "WHERE (update_time > %s OR (update_time = %s AND id > %s)) "
                    "ORDER BY update_time, id LIMIT %s",
                    (ts, ts, cid, BATCH_SIZE),
                )
                rows = await cur.fetchall()

        if not rows:
            return cursor

        logger.info("incr_batch", count=len(rows), cursor_ts=ts)
        for r in rows:
            await self._process_row(r)

        last = rows[-1]
        ut = last["update_time"]
        new_cursor = {
            "ts": str(ut) if isinstance(ut, str) else ut.strftime("%Y-%m-%d %H:%M:%S"),
            "id": str(last["id"]),
        }

        if len(rows) >= BATCH_SIZE:
            return await self._poll_batch(new_cursor)
        return new_cursor

    # ==================== Tier 2: Reconciliation ====================

    async def _should_reconcile(self) -> bool:
        last_raw = await self._redis.get(RECONCILE_KEY)
        if not last_raw:
            return True
        return (datetime.now() - datetime.fromisoformat(last_raw)) > timedelta(hours=RECONCILE_INTERVAL_HOURS)

    async def _should_ghost_reconcile(self) -> bool:
        last_raw = await self._redis.get(GHOST_RECONCILE_KEY)
        if not last_raw:
            return True
        return (datetime.now() - datetime.fromisoformat(last_raw)) > timedelta(hours=GHOST_RECONCILE_INTERVAL_HOURS)

    async def _mark_ghost_reconcile_done(self):
        await self._redis.set(GHOST_RECONCILE_KEY, datetime.now().isoformat())

    async def _try_acquire_reconcile_lock(self) -> bool:
        owner = f"{WORKER_VERSION}:{hashlib.md5(str(time.time()).encode()).hexdigest()[:12]}"
        acquired = await self._redis.set(RECONCILE_LOCK_KEY, owner, ex=300, nx=True)
        if not acquired:
            return False
        temp_acquired = await self._redis.set(RECONCILE_TEMP_LOCK_KEY, owner, ex=300, nx=True)
        if not temp_acquired:
            await self._redis.delete(RECONCILE_LOCK_KEY)
            logger.info("reconcile_skipped_temp_table_locked")
            return False
        self._reconcile_owner = owner
        self._reconcile_temp_owner = owner
        return True

    async def _renew_reconcile_lock(self) -> bool:
        current = await self._redis.get(RECONCILE_LOCK_KEY)
        if current != self._reconcile_owner:
            logger.warning("reconcile_lock_owner_mismatch", current=current, owner=self._reconcile_owner)
            return False
        temp_current = await self._redis.get(RECONCILE_TEMP_LOCK_KEY)
        if temp_current != self._reconcile_temp_owner:
            logger.warning("reconcile_temp_lock_owner_mismatch", current=temp_current, owner=self._reconcile_temp_owner)
            return False
        await self._redis.expire(RECONCILE_LOCK_KEY, 300)
        await self._redis.expire(RECONCILE_TEMP_LOCK_KEY, 300)
        return True

    async def _release_reconcile_lock(self):
        current = await self._redis.get(RECONCILE_LOCK_KEY)
        if current == self._reconcile_owner:
            await self._redis.delete(RECONCILE_LOCK_KEY)
        temp_current = await self._redis.get(RECONCILE_TEMP_LOCK_KEY)
        if temp_current == self._reconcile_temp_owner:
            await self._redis.delete(RECONCILE_TEMP_LOCK_KEY)
        self._reconcile_owner = None
        self._reconcile_temp_owner = None

    async def _full_reconcile(self):
        """Bidirectional reconciliation: Phase A (diff) -> Phase B (soft status) -> Phase C (upsert)."""
        if not await self._try_acquire_reconcile_lock():
            logger.info("reconcile_skipped_locked")
            return

        logger.info("reconcile_start")
        t0 = time.time()
        stage = "start"
        cloud_ids = set()
        milvus_ids = set()
        stale_ids = set()
        missing_ids = set()
        deleted = 0
        upserted = 0

        async def write_report(status: str, error: str | None = None):
            elapsed = time.time() - t0
            report = {
                "type": "full_reconcile",
                "status": status,
                "stage": stage,
                "error": error,
                "dry_run": RECONCILE_DRY_RUN,
                "cloud_total": len(cloud_ids),
                "cloud_target": len(cloud_ids),
                "schema_version": MILVUS_SCHEMA_VERSION,
                "milvus_logical": len(milvus_ids),
                "stale": len(stale_ids),
                "missing": len(missing_ids),
                "deleted": deleted,
                "upserted": upserted,
                "elapsed_sec": round(elapsed, 1),
            }
            await self._write_reconcile_report(report)
            return report

        try:
            # Phase A: read both sides, write temp table.
            stage = "phase_a"
            async with self._agent_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("TRUNCATE TABLE reconcile_temp")
                    await conn.commit()

            # A1: cloud target source row IDs via primary-key pagination.
            last_id = 0
            batch = 50000
            while True:
                async with self._db_pool.acquire() as conn:
                    async with conn.cursor() as cur:
                        if MILVUS_SCHEMA_VERSION == "v2":
                            await cur.execute(
                                "SELECT id FROM regimental_activity_seller "
                                "WHERE id > %s "
                                "ORDER BY id LIMIT %s",
                                (last_id, batch))
                        else:
                            await cur.execute(
                                "SELECT id FROM regimental_activity_seller "
                                "WHERE deleted=0 AND product_online=1 AND id > %s "
                                "ORDER BY id LIMIT %s",
                                (last_id, batch))
                        rows = await cur.fetchall()
                if not rows:
                    break
                cloud_ids.update(str(r[0]) for r in rows)
                last_id = int(rows[-1][0])

            # A2: Milvus target ids by numeric range.
            max_cloud_id = max((int(pid) for pid in cloud_ids), default=0)
            step = int(os.environ.get("MILVUS_SCAN_RANGE_SIZE", "10000"))
            query_limit = int(os.environ.get("MILVUS_SCAN_QUERY_LIMIT", "16384"))
            start = 0
            while start <= max_cloud_id + step:
                end = start + step
                id_field = "source_row_id" if MILVUS_SCHEMA_VERSION == "v2" else "product_id_num"
                results = self._milvus.query(
                    collection_name=MILVUS_PRODUCTS_COLLECTION,
                    filter=f"{id_field} >= {start} and {id_field} < {end}",
                    output_fields=[id_field],
                    limit=query_limit,
                )
                if len(results) >= query_limit:
                    raise RuntimeError(f"Milvus scan range [{start}, {end}) reached query limit; lower MILVUS_SCAN_RANGE_SIZE")
                milvus_ids.update(str(r[id_field]) for r in results if r.get(id_field) is not None)
                start = end

            stale_ids = milvus_ids - cloud_ids
            missing_ids = cloud_ids - milvus_ids

            async with self._agent_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    if stale_ids:
                        data = [(int(pid), 0, 0) for pid in stale_ids]
                        for i in range(0, len(data), 5000):
                            await cur.executemany(
                                "INSERT INTO reconcile_temp (product_id, action, batch_seq) VALUES (%s, %s, %s)",
                                data[i:i+5000])
                    if missing_ids:
                        data = [(int(pid), 1, i // 200) for i, pid in enumerate(missing_ids)]
                        for i in range(0, len(data), 5000):
                            await cur.executemany(
                                "INSERT INTO reconcile_temp (product_id, action, batch_seq) VALUES (%s, %s, %s)",
                                data[i:i+5000])
                    await conn.commit()

            logger.info("reconcile_phase_a_done",
                        cloud_target=len(cloud_ids), milvus=len(milvus_ids),
                        schema_version=MILVUS_SCHEMA_VERSION,
                        stale=len(stale_ids), missing=len(missing_ids),
                        dry_run=RECONCILE_DRY_RUN)

            if RECONCILE_DRY_RUN:
                stage = "dry_run"
                report = await write_report("success")
                logger.info("reconcile_dry_run_skipping_phases_bc", **report)
                return

            # Phase B: soft-status stale vectors instead of physically deleting them.
            stage = "phase_b"
            if not await self._renew_reconcile_lock():
                raise RuntimeError("lost reconcile lock before phase_b")
            async with self._agent_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT product_id FROM reconcile_temp WHERE action=0 AND handled=0 ORDER BY id LIMIT 5000")
                    rows = await cur.fetchall()
                    while rows:
                        batch_ids = [int(r["product_id"]) for r in rows]
                        placeholders = ",".join(["%s"] * len(batch_ids))
                        cloud_status = {}
                        cloud_platform_ids = {}
                        async with self._db_pool.acquire() as source_conn:
                            async with source_conn.cursor(aiomysql.DictCursor) as source_cur:
                                await source_cur.execute(
                                    "SELECT id, product_id, deleted, product_online FROM regimental_activity_seller "
                                    f"WHERE id IN ({placeholders})",
                                    batch_ids,
                                )
                                for row in await source_cur.fetchall():
                                    cloud_platform_ids[int(row["id"])] = str(row.get("product_id") or row["id"])
                                    if int(row.get("deleted") or 0) == 1:
                                        cloud_status[int(row["id"])] = STATUS_DELETED
                                    elif int(row.get("product_online") or 0) == 1:
                                        cloud_status[int(row["id"])] = STATUS_ONLINE
                                    else:
                                        cloud_status[int(row["id"])] = STATUS_OFFLINE
                        for pid_int in batch_ids:
                            target_status = cloud_status.get(pid_int, STATUS_DELETED)
                            action = "deleted" if target_status == STATUS_DELETED else "offlined"
                            result = await self._mark_existing_milvus_status(
                                cloud_platform_ids.get(pid_int, str(pid_int)),
                                pid_int,
                                target_status,
                                action,
                                stat_key="deleted" if action == "deleted" else "offlined",
                            )
                            if not result.get("ok"):
                                raise RuntimeError(f"soft status update failed for {pid_int}: {result.get('error')}")
                            if action == "deleted":
                                deleted += 1
                        await cur.execute(
                            "UPDATE reconcile_temp SET handled=1 WHERE action=0 AND handled=0 LIMIT %s", (len(batch_ids),))
                        await conn.commit()
                        await cur.execute(
                            "SELECT product_id FROM reconcile_temp WHERE action=0 AND handled=0 ORDER BY id LIMIT 5000")
                        rows = await cur.fetchall()
                    if not await self._renew_reconcile_lock():
                        raise RuntimeError("lost reconcile lock during phase_b")
            logger.info("reconcile_phase_b_done", deleted=deleted)

            # Phase C: upsert missing.
            stage = "phase_c"
            if not await self._renew_reconcile_lock():
                raise RuntimeError("lost reconcile lock before phase_c")
            while True:
                async with self._agent_pool.acquire() as conn:
                    async with conn.cursor(aiomysql.DictCursor) as cur:
                        await cur.execute(
                            "SELECT product_id, batch_seq FROM reconcile_temp "
                            "WHERE action=1 AND handled=0 ORDER BY batch_seq LIMIT 200")
                        rows = await cur.fetchall()
                        if not rows:
                            break
                        batch_ids = [r["product_id"] for r in rows]
                        await self._embed_and_upsert_batch([int(pid) for pid in batch_ids])
                        upserted += len(batch_ids)
                        await cur.execute(
                            "UPDATE reconcile_temp SET handled=1 WHERE action=1 AND handled=0 LIMIT %s", (len(batch_ids),))
                        await conn.commit()
                    if not await self._renew_reconcile_lock():
                        raise RuntimeError("lost reconcile lock during phase_c")
            logger.info("reconcile_phase_c_done", upserted=upserted)

            stage = "complete"
            elapsed = time.time() - t0
            await self._redis.set(RECONCILE_KEY, datetime.now().isoformat())
            await write_report("success")
            logger.info("reconcile_done", elapsed_sec=round(elapsed, 1))
            await self._write_milvus_log(
                "verify", MILVUS_PRODUCTS_COLLECTION, int(elapsed * 1000), deleted + upserted, True,
                json.dumps({"deleted": deleted, "upserted": upserted, "elapsed": round(elapsed, 1)}),
            )
            await self._maybe_compact_milvus()
            return True
        except Exception as e:
            error = str(e)[:500]
            logger.error("reconcile_failed", stage=stage, error=error)
            await write_report("failed", error)
            await self._write_milvus_log(
                "verify", MILVUS_PRODUCTS_COLLECTION, int((time.time() - t0) * 1000), deleted + upserted, False,
                json.dumps({"stage": stage, "error": error, "deleted": deleted, "upserted": upserted}),
            )
        finally:
            try:
                async with self._agent_pool.acquire() as conn:
                    async with conn.cursor() as cur:
                        await cur.execute("TRUNCATE TABLE reconcile_temp")
                        await conn.commit()
            except Exception as e:
                logger.warning("reconcile_temp_truncate_failed", error=str(e)[:100])
            await self._release_reconcile_lock()

    async def _maybe_compact_milvus(self):
        started_at = datetime.now()

        async def record(status: str, *, reason: str | None = None, error: str | None = None,
                         physical: int = 0, logical: int = 0, ratio: float = 0.0, result: str | None = None):
            await self._redis.set(
                COMPACTION_KEY,
                json.dumps({
                    "status": status,
                    "reason": reason,
                    "error": error,
                    "started_at": started_at.isoformat(),
                    "physical_row_count": physical,
                    "logical_count": logical,
                    "ratio": round(ratio, 6),
                    "result": result,
                }, ensure_ascii=False),
            )

        try:
            last_raw = await self._redis.get(COMPACTION_KEY)
            last = json.loads(last_raw) if last_raw else {}
            last_started = last.get("started_at")
            if last_started:
                try:
                    last_dt = datetime.fromisoformat(str(last_started))
                    if datetime.now() - last_dt < timedelta(hours=COMPACTION_INTERVAL_HOURS):
                        return
                except Exception:
                    pass
            if not MILVUS_COMPACTION_ENABLED:
                await record("skipped", reason="disabled")
                return
            if RECONCILE_DRY_RUN:
                await record("skipped", reason="reconcile_dry_run")
                return
            local_hour = datetime.now(timezone(timedelta(hours=8))).hour
            if local_hour not in MILVUS_COMPACTION_HOURS:
                return
            if await self._redis.get(RECONCILE_LOCK_KEY):
                await record("skipped", reason="reconcile_lock_active")
                return
            stats = self._milvus.get_collection_stats(MILVUS_PRODUCTS_COLLECTION)
            physical = int(stats.get("row_count", 0) or 0)
            count_rows = self._milvus.query(
                collection_name=MILVUS_PRODUCTS_COLLECTION,
                filter="",
                output_fields=["count(*)"],
            )
            logical = int((count_rows[0] or {}).get("count(*)", 0)) if count_rows else 0
            ratio = physical / logical if logical > 0 else 0.0
            if logical <= 0 or ratio < MILVUS_COMPACTION_RATIO:
                await record("skipped", reason="below_threshold", physical=physical, logical=logical, ratio=ratio)
                return
            if not hasattr(self._milvus, "compact"):
                logger.warning("milvus_compaction_unavailable", physical=physical, logical=logical)
                await record("failed", error="milvus compact API unavailable", physical=physical, logical=logical, ratio=ratio)
                return
            result = self._milvus.compact(collection_name=MILVUS_PRODUCTS_COLLECTION)
            self._milvus.load_collection(MILVUS_PRODUCTS_COLLECTION)
            await record("success", physical=physical, logical=logical, ratio=ratio, result=str(result)[:500])
            logger.info("milvus_compaction_started", physical=physical, logical=logical, ratio=ratio)
        except Exception as e:
            logger.warning("milvus_compaction_failed", error=str(e)[:200])
            try:
                await record("failed", error=str(e)[:500])
            except Exception:
                pass

    async def _embed_and_upsert_batch(self, product_ids: list[int]):
        """Fetch product data from the cloud source, embed, and upsert to Milvus."""
        if not product_ids:
            return
        placeholders = ",".join(["%s"] * len(product_ids))
        async with self._db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id, product_id, product_name, sub_product_name, category_name, "
                    "shop_name, product_online, deleted, product_price, lowest_price, "
                    "commission_rate, sales, dsr, logistics_info, promotion_step, "
                    "free_sample_condition, update_time "
                    "FROM regimental_activity_seller WHERE id IN ({})".format(placeholders),
                    product_ids,
                )
                rows = await cur.fetchall()
        if not rows:
            return
        for r in rows:
            result = await self._process_row(r)
            if not result.get("ok"):
                raise RuntimeError(f"batch upsert failed at {r.get('id')}: {result.get('error')}")

    # ==================== Main Loop ====================

    async def run(self):
        await self._init_clients()
        await self._ensure_v2_backfill_ready()

        if self._local_snapshot_pool and SYNC_BOOTSTRAP_ON_EMPTY:
            ok = await self._bootstrap_local_snapshot()
            if not ok:
                failed = await self._redis.get("sync:bootstrap:failed")
                if failed == "true":
                    logger.error("bootstrap_failed_waiting_for_manual_intervention")
                    while True:
                        await asyncio.sleep(60)

        milvus_stats = self._milvus.get_collection_stats(MILVUS_PRODUCTS_COLLECTION)
        async with self._db_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT COUNT(*) FROM regimental_activity_seller"
                )
                row = await cur.fetchone()
                cloud_total = row[0] if row else 0

        logger.info("sync_started", milvus=milvus_stats, cloud_total=cloud_total)
        await self._write_heartbeat("started", extra={"milvus": milvus_stats, "cloud_total": cloud_total})

        while True:
            try:
                if self._local_snapshot_pool:
                    try:
                        local_upserted = await self._sync_seller_snapshot_incremental()
                        if local_upserted > 0:
                            logger.info("local_incremental_sync_done", upserted=local_upserted)
                    except Exception as e:
                        logger.error("local_incremental_sync_failed", error=str(e)[:200])
                        raise
                else:
                    cursor = await self._load_cursor()
                    new_cursor = await self._poll_batch(cursor)
                    if new_cursor != cursor:
                        await self._save_cursor(new_cursor)

                if await self._should_reconcile():
                    await self._full_reconcile()

                if await self._should_sync_local_snapshot():
                    await self._sync_local_snapshot()

                if self._local_snapshot_pool and await self._should_ghost_reconcile():
                    try:
                        await self._reconcile_ghost_rows()
                    except Exception as e:
                        logger.error("ghost_reconcile_failed", error=str(e)[:200])

                await self._maybe_compact_milvus()

                self._last_success_at = datetime.now().isoformat()
                self._last_error = None
                await self._save_stats()
                self._consecutive_errors = 0
                stats = self._stats
                if stats["upserted"] > 0 or stats["deleted"] > 0 or stats["offlined"] > 0 or stats["skipped"] > 0:
                    await self._write_sync_log("sync", "incremental", int(POLL_INTERVAL_SEC * 1000),
                                                stats["upserted"] + stats["deleted"] + stats["offlined"] + stats["skipped"], True)
                    self._stats = {"upserted": 0, "deleted": 0, "offlined": 0, "skipped": 0, "errors": 0, "last_run": datetime.now().isoformat()}
            except Exception as e:
                logger.exception("poll_cycle_error")
                self._stats["errors"] += 1
                await self._write_heartbeat("poll_cycle_error", error=str(e)[:500])
                self._consecutive_errors += 1
                if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    logger.error("too_many_errors", count=self._consecutive_errors)
                    self._db_pool = None
                    self._milvus = None
                    await self._init_clients()
                    self._consecutive_errors = 0

            await asyncio.sleep(POLL_INTERVAL_SEC)


async def _main():
    worker = IncrementalSync()
    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("shutdown")
    finally:
        await worker._close()


if __name__ == "__main__":
    asyncio.run(_main())

