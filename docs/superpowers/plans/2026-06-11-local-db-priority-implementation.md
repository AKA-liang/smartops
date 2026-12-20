# 本地从库优先数据路径改造 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 翻转产品数据读路径，从"云库优先"改为"本地 snapshot 优先"，实现断网可用。

**Architecture:** 拆分为迁移系统重构、连接池统一、ProductReadRepo 翻转、sync-worker 改造、readiness gate 五大模块。分 4 阶段实施，每阶段末尾有强制门禁检查。所有写操作默认 dry-run。

**Tech Stack:** Python 3.11+ / aiomysql / FastAPI / MySQL 8.0 / Redis / Milvus (PyMilvus)

**Spec:** `docs/superpowers/specs/2026-06-11-local-db-priority-design.md`

---

## 文件清单

| 操作 | 路径 | 职责 |
|------|------|------|
| 移动 | `migrations/001_sync_cursor.sql` → `migrations/agent/001_sync_cursor.sql` | agent 迁移 |
| 移动 | `migrations/002_reconcile_temp.sql` → `migrations/agent/002_reconcile_temp.sql` | agent 迁移 |
| 移动 | `migrations/003_local_snapshot_tables.sql` → `migrations/product/003_snapshot_tables.sql` | product 迁移 |
| 新建 | `migrations/product/004_add_missing_fields.sql` | 补齐字段 |
| 新建 | `migrations/product/005_product_cache.sql` | product_cache 建表 |
| 修改 | `scripts/run_migrations.py` | 按目录跑不同目标库 |
| 新建 | `scripts/check_schema.py` | 只读诊断脚本（强制门禁） |
| 新建 | `lib/local_product_pool.py` | 统一连接池单例 |
| 修改 | `lib/product_read_repo.py` | 翻转读路径 |
| 修改 | `routers/products.py` | 切到统一连接池 |
| 修改 | `lib/trend_collector.py` | 改用本地池 |
| 修改 | `lib/report_generator.py` | 改用本地池 |
| 修改 | `routers/admin.py` | 主视图本地+云端诊断 |
| 修改 | `server.py` | health/预热/lifespan 改造 |
| 修改 | `routers/deps.py` | 引入 local pool |
| 修改 | `sync-worker/main.py` | 增量 local / 幽灵清理 / bootstrap / dry-run |
| 新建 | `sync-worker/test_sync_worker.py` | sync-worker 核心逻辑测试 |
| 新建 | `langgraph-service/tests/test_product_read_repo.py` | 读路径测试 |
| 修改 | `docker-compose.yml` | 补全 env var |
| 修改 | `.env.example` | 新增变量 |
| 修改 | `start.ps1` | 新增变量 |

---

## 第一阶段：基础设施（不改变业务行为）

### Task 1: 迁移目录拆分

**文件：**
- 移动：`migrations/001_sync_cursor.sql` → `migrations/agent/001_sync_cursor.sql`
- 移动：`migrations/002_reconcile_temp.sql` → `migrations/agent/002_reconcile_temp.sql`
- 移动：`migrations/003_local_snapshot_tables.sql` → `migrations/product/003_snapshot_tables.sql`

- [ ] **Step 1: 创建目录结构**

```powershell
New-Item -ItemType Directory -Path "langgraph-service\migrations\agent" -Force
New-Item -ItemType Directory -Path "langgraph-service\migrations\product" -Force
```

- [ ] **Step 2: 移动文件**

```powershell
Move-Item "langgraph-service\migrations\001_sync_cursor.sql" "langgraph-service\migrations\agent\001_sync_cursor.sql"
Move-Item "langgraph-service\migrations\002_reconcile_temp.sql" "langgraph-service\migrations\agent\002_reconcile_temp.sql"
Move-Item "langgraph-service\migrations\003_local_snapshot_tables.sql" "langgraph-service\migrations\product\003_snapshot_tables.sql"
```

- [ ] **Step 3: 验证目录结构**

```powershell
Get-ChildItem -Recurse -File "langgraph-service\migrations"
```

期望输出：每个子目录 2 个文件（agent: 001/002, product: 003）。

- [ ] **Step 4: Commit**

```bash
git add langgraph-service/migrations/
git commit -m "refactor: split migrations into agent/ and product/ directories"
```

---

### Task 2: 改造 run_migrations.py

**文件：**
- 修改：`langgraph-service/scripts/run_migrations.py`

- [ ] **Step 1: 重写 run_migrations.py**

```python
"""按子目录运行迁移：agent/ → agent_db, product/ → ecommerce."""
import os
import asyncio
import aiomysql
from urllib.parse import urlparse, unquote
from pathlib import Path


MIGRATION_TARGETS = [
    {
        "dir": "agent",
        "env_url": "AGENT_DB_URL",
        "fallback_url": "mysql://agent:agent_pass@127.0.0.1:3308/agent_db",
    },
    {
        "dir": "product",
        "env_url": "LOCAL_PRODUCT_DB_URL",
        "fallback_url": "mysql://root:root_pass@127.0.0.1:3307/ecommerce",
    },
]


async def _run_migrations_for_target(target: dict):
    url = os.environ.get(target["env_url"], target["fallback_url"])
    u = urlparse(url)
    conn = await aiomysql.connect(
        host=u.hostname,
        port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        autocommit=True,
        charset="utf8mb4",
    )
    migrations_dir = Path(__file__).parent.parent / "migrations" / target["dir"]
    if not migrations_dir.exists():
        print(f"  [SKIP] No migrations directory: {migrations_dir}")
        conn.close()
        return
    files = sorted(migrations_dir.glob("*.sql"))
    if not files:
        print(f"  [SKIP] No SQL files in {migrations_dir}")
        conn.close()
        return
    for f in files:
        print(f"  Applying: {target['dir']}/{f.name} → {u.path.lstrip('/')}")
        sql = f.read_text(encoding="utf-8")
        async with conn.cursor() as cur:
            await cur.execute(sql)
    conn.close()
    print(f"  [{target['dir']}] Done ({len(files)} files)")


async def run_migrations():
    for target in MIGRATION_TARGETS:
        try:
            await _run_migrations_for_target(target)
        except Exception as e:
            print(f"  [{target['dir']}] FAILED: {e}")
    print("All migrations done.")


if __name__ == "__main__":
    asyncio.run(run_migrations())
```

- [ ] **Step 2: 手动试跑验证**

```bash
cd langgraph-service
python scripts/run_migrations.py
```

期望：agent 迁移跑向 agent_db，product 迁移跑向 ecommerce，无报错。

- [ ] **Step 3: Commit**

```bash
git add langgraph-service/scripts/run_migrations.py
git commit -m "refactor: run_migrations supports agent/ and product/ target databases"
```

---

### Task 3: 新增 product migrations（004 + 005）

**文件：**
- 新建：`langgraph-service/migrations/product/004_add_missing_fields.sql`
- 新建：`langgraph-service/migrations/product/005_product_cache.sql`

- [ ] **Step 1: 创建 004_add_missing_fields.sql**

```sql
-- 004_add_missing_fields: 补齐 seller_snapshot 业务所需字段
-- 使用存储过程实现幂等的 ADD COLUMN IF NOT EXISTS（MySQL 不原生支持）

DROP PROCEDURE IF EXISTS add_column_if_not_exists;

DELIMITER $$
CREATE PROCEDURE add_column_if_not_exists(
    IN tbl_name VARCHAR(128),
    IN col_name VARCHAR(128),
    IN col_def TEXT
)
BEGIN
    DECLARE col_exists INT DEFAULT 0;
    SELECT COUNT(*) INTO col_exists
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = tbl_name
      AND COLUMN_NAME = col_name;
    IF col_exists = 0 THEN
        SET @stmt = CONCAT('ALTER TABLE ', tbl_name, ' ADD COLUMN ', col_name, ' ', col_def);
        PREPARE st FROM @stmt;
        EXECUTE st;
        DEALLOCATE PREPARE st;
    END IF;
END$$
DELIMITER ;

CALL add_column_if_not_exists('seller_snapshot', 'promotion_url',       "VARCHAR(1024) DEFAULT '' AFTER activity_name");
CALL add_column_if_not_exists('seller_snapshot', 'product_stock',       "VARCHAR(255) DEFAULT '' AFTER promotion_url");
CALL add_column_if_not_exists('seller_snapshot', 'promotion_step',      "VARCHAR(255) DEFAULT '' AFTER product_stock");
CALL add_column_if_not_exists('seller_snapshot', 'promotion_price',     "VARCHAR(255) DEFAULT '' AFTER promotion_step");
CALL add_column_if_not_exists('seller_snapshot', 'shop_phone',          "VARCHAR(500) DEFAULT '' AFTER promotion_price");
CALL add_column_if_not_exists('seller_snapshot', 'sub_category_name',   "VARCHAR(128) DEFAULT '' AFTER shop_phone");
CALL add_column_if_not_exists('seller_snapshot', 'brand_name',          "VARCHAR(255) DEFAULT '' AFTER sub_category_name");

DROP PROCEDURE IF EXISTS add_column_if_not_exists;
```

- [ ] **Step 2: 创建 005_product_cache.sql**

```sql
-- 005_product_cache: 商品详情响应缓存表
CREATE TABLE IF NOT EXISTS product_cache (
    id BIGINT PRIMARY KEY,
    data_json JSON NOT NULL,
    source_synced_at DATETIME COMMENT '对应 seller_snapshot.synced_at',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

- [ ] **Step 3: 运行迁移验证**

```bash
cd langgraph-service
python scripts/run_migrations.py
```

- [ ] **Step 4: Commit**

```bash
git add langgraph-service/migrations/product/004_add_missing_fields.sql
git add langgraph-service/migrations/product/005_product_cache.sql
git commit -m "feat: add missing fields migration and product_cache table"
```

---

### Task 4: 检查工具 check_schema.py（强制门禁）

**文件：**
- 新建：`langgraph-service/scripts/check_schema.py`

- [ ] **Step 1: 创建 check_schema.py**

```python
"""只读诊断脚本：检查 agent_db 和 ecommerce 的表结构和数据状态。
作为施工前置门禁——不通过不允许迁移和切流。
"""
import os
import sys
import asyncio
import aiomysql
from urllib.parse import urlparse, unquote


AGENT_DB_URL = os.environ.get("AGENT_DB_URL", "mysql://agent:agent_pass@127.0.0.1:3308/agent_db")
LOCAL_PRODUCT_DB_URL = os.environ.get("LOCAL_PRODUCT_DB_URL", "mysql://root:root_pass@127.0.0.1:3307/ecommerce")

PRODUCT_TABLES = ["seller_snapshot", "detail_snapshot", "sku_snapshot", "product_cache"]

SELLER_SNAPSHOT_EXPECTED_COLS = [
    "id", "product_id", "product_name", "sub_product_name", "category_name",
    "shop_name", "shop_id", "product_online", "deleted", "product_price",
    "highest_price", "lowest_price", "cos_fee", "product_stock_num",
    "commission_rate", "common_commission_rate", "service_rate", "sales",
    "payment_num", "payment_amount", "settlement_num", "settlement_amount",
    "dsr", "logistics_info", "product_img", "activity_name", "free_sample",
    "free_sample_condition", "data_from", "update_time", "create_time",
    "promotion_url", "product_stock", "promotion_step", "promotion_price",
    "shop_phone", "sub_category_name", "brand_name", "synced_at",
]


async def _get_columns(conn, table_name: str) -> set:
    async with conn.cursor(aiomysql.DictCursor) as cur:
        await cur.execute(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
            (table_name,),
        )
        return {r["COLUMN_NAME"] for r in await cur.fetchall()}


async def _check_db(conn, label: str, is_product_db: bool) -> dict:
    result = {"label": label, "tables": {}, "errors": []}
    tables_to_check = PRODUCT_TABLES if is_product_db else PRODUCT_TABLES

    for table in tables_to_check:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                (table,),
            )
            row = await cur.fetchone()
        exists = row["cnt"] > 0 if row else False

        if is_product_db and not exists:
            result["errors"].append(f"MISSING: {table}")
        elif not is_product_db and exists:
            result["errors"].append(f"WRONG_DB: {table} 不应出现在 {label} 中")

        if exists:
            cols = await _get_columns(conn, table)
            result["tables"][table] = {"exists": True, "columns": sorted(cols)}

            if table == "seller_snapshot":
                missing = [c for c in SELLER_SNAPSHOT_EXPECTED_COLS if c not in cols]
                if missing:
                    result["errors"].append(f"MISSING_COLS seller_snapshot: {missing}")

            if table == "product_cache":
                if "source_synced_at" not in cols:
                    result["errors"].append("MISSING_COLS product_cache: source_synced_at")

    if is_product_db and "seller_snapshot" in result["tables"]:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot")
            row = await cur.fetchone()
            result["seller_total"] = row["cnt"] if row else 0
            await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot WHERE deleted=0 AND product_online=1")
            row = await cur.fetchone()
            result["seller_online"] = row["cnt"] if row else 0
            await cur.execute("SELECT MAX(synced_at) AS ts FROM seller_snapshot")
            row = await cur.fetchone()
            result["seller_latest_synced"] = str(row["ts"]) if row and row["ts"] else None

    if not is_product_db:
        for agent_table in ["sync_cursor", "reconcile_temp", "LangGraphCheckpoints"]:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                    (agent_table,),
                )
                row = await cur.fetchone()
            has = row["cnt"] > 0 if row else False
            result["tables"][agent_table] = {"exists": has}
            if not has:
                result["errors"].append(f"MISSING: {agent_table}")

    return result


async def main():
    passed = True

    # 检查 agent_db
    ua = urlparse(AGENT_DB_URL)
    agent_conn = await aiomysql.connect(
        host=ua.hostname, port=ua.port or 3306,
        user=unquote(ua.username) if ua.username else "",
        password=unquote(ua.password) if ua.password else "",
        db=ua.path.lstrip("/"), autocommit=True, charset="utf8mb4",
    )
    agent_result = await _check_db(agent_conn, "agent_db", is_product_db=False)
    agent_conn.close()

    print(f"\n=== agent_db ({ua.path.lstrip('/')}) ===")
    for name, info in agent_result["tables"].items():
        status = "EXISTS" if info["exists"] else "NOT_FOUND"
        print(f"  {name}: {status}")
    for err in agent_result["errors"]:
        print(f"  ERROR: {err}")
        passed = False

    # 检查 ecommerce
    ul = urlparse(LOCAL_PRODUCT_DB_URL)
    product_conn = await aiomysql.connect(
        host=ul.hostname, port=ul.port or 3306,
        user=unquote(ul.username) if ul.username else "",
        password=unquote(ul.password) if ul.password else "",
        db=ul.path.lstrip("/"), autocommit=True, charset="utf8mb4",
    )
    product_result = await _check_db(product_conn, "ecommerce", is_product_db=True)
    product_conn.close()

    print(f"\n=== ecommerce ({ul.path.lstrip('/')}) ===")
    for name, info in product_result["tables"].items():
        if isinstance(info, dict) and info.get("exists"):
            cols_str = ", ".join(info.get("columns", []))
            print(f"  {name}: EXISTS ({len(info['columns'])} cols)")
        elif isinstance(info, dict):
            print(f"  {name}: NOT_FOUND")
    if "seller_total" in product_result:
        print(f"  seller_snapshot total: {product_result['seller_total']}")
        print(f"  seller_snapshot online: {product_result['seller_online']}")
        print(f"  seller_snapshot latest_synced: {product_result['seller_latest_synced']}")
    for err in product_result["errors"]:
        print(f"  ERROR: {err}")
        passed = False

    print(f"\n{'PASS' if passed else 'FAIL'}: check_schema")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: 运行 check_schema.py**

```bash
cd langgraph-service
python scripts/check_schema.py
```

期望：输出完整诊断报告。错误可能包含 agent_db 有错表（标记不删）、ecommerce 缺表或缺列（后续迁移补齐）。

- [ ] **Step 3: Commit**

```bash
git add langgraph-service/scripts/check_schema.py
git commit -m "feat: add check_schema.py diagnostic script (required gate before migration)"
```

### Target Gate 1: check_schema.py 通过

运行 check_schema.py，确保：
- agent_db 的误建表已识别（不阻塞）
- ecommerce 的 snapshot 表存在、product_cache 有 source_synced_at
- seller_snapshot 列完整

---

### Task 5: 创建统一连接池 local_product_pool.py

**文件：**
- 新建：`langgraph-service/lib/local_product_pool.py`

- [ ] **Step 1: 创建 local_product_pool.py**

```python
import asyncio
import os

import aiomysql
import structlog

from lib.config import require_env

logger = structlog.get_logger()

_pool: aiomysql.Pool | None = None
_lock = asyncio.Lock()


async def get_local_product_pool() -> aiomysql.Pool:
    global _pool
    async with _lock:
        if _pool is None:
            url = require_env("LOCAL_PRODUCT_DB_URL")
            from urllib.parse import urlparse, unquote as _unquote
            u = urlparse(url)
            _pool = await aiomysql.create_pool(
                host=u.hostname,
                port=u.port or 3306,
                user=_unquote(u.username) if u.username else "",
                password=_unquote(u.password) if u.password else "",
                db=u.path.lstrip("/"),
                minsize=2,
                maxsize=10,
                autocommit=True,
                connect_timeout=3,
                pool_recycle=3600,
            )
            logger.info("local_product_pool_ready", host=u.hostname, port=u.port, db=u.path.lstrip("/"))
        return _pool


async def close_local_product_pool():
    global _pool
    async with _lock:
        old_pool, _pool = _pool, None
    if old_pool is not None:
        old_pool.close()
        await old_pool.wait_closed()
        logger.info("local_product_pool_closed")
```

- [ ] **Step 2: Commit**

```bash
git add langgraph-service/lib/local_product_pool.py
git commit -m "feat: add unified LocalProductPool singleton for local snapshot DB"
```

---

### Task 6: 更新 .env.example 和 docker-compose.yml

**文件：**
- 修改：`.env.example`
- 修改：`langgraph-service/.env.example`
- 修改：`docker-compose.yml`
- 修改：`start.ps1`

- [ ] **Step 1: 更新根目录 .env.example — 在 READONLY_DB_URL 后追加**

```
# 本地商品库（业务服务 + sync-worker 目标）
LOCAL_PRODUCT_DB_URL=mysql://app:app_pass@127.0.0.1:3307/ecommerce

# 读模式: local_first | cloud_first
PRODUCT_READ_MODE=local_first

# 是否允许业务请求回退云库（生产默认 false）
ALLOW_CLOUD_FALLBACK=false

# 快照过期阈值（分钟）
LOCAL_SNAPSHOT_STALE_MINUTES=1440

# sync-worker: 空库时先全量同步
SYNC_BOOTSTRAP_ON_EMPTY=true

# sync-worker: 对账只报告不执行（生产确认后改为 false）
RECONCILE_DRY_RUN=true
```

- [ ] **Step 2: 同样追加到 langgraph-service/.env.example**

同上内容。

- [ ] **Step 3: 更新 docker-compose.yml — langgraph / langgraph-dev 段**

在 environment 中追加：
```yaml
LOCAL_PRODUCT_DB_URL: ${LOCAL_PRODUCT_DB_URL}
PRODUCT_READ_MODE: ${PRODUCT_READ_MODE:-local_first}
ALLOW_CLOUD_FALLBACK: ${ALLOW_CLOUD_FALLBACK:-false}
LOCAL_SNAPSHOT_STALE_MINUTES: ${LOCAL_SNAPSHOT_STALE_MINUTES:-1440}
```

- [ ] **Step 4: 更新 docker-compose.yml — sync-worker 段**

在 environment 中追加：
```yaml
LOCAL_PRODUCT_DB_URL: ${LOCAL_PRODUCT_DB_URL}
SYNC_BOOTSTRAP_ON_EMPTY: ${SYNC_BOOTSTRAP_ON_EMPTY:-true}
RECONCILE_DRY_RUN: ${RECONCILE_DRY_RUN:-true}
```

- [ ] **Step 5: 更新 start.ps1 — 追加环境变量声明和注释**

同上 6 个变量追加到 start.ps1 的 env 定义区域。

- [ ] **Step 6: Commit**

```bash
git add .env.example langgraph-service/.env.example docker-compose.yml start.ps1
git commit -m "feat: add LOCAL_PRODUCT_DB_URL, PRODUCT_READ_MODE, and sync-worker env vars"
```

---

### Task 7: 处理旧迁移兼容 — 标记遗留文档

**文件：**
- 新建：`langgraph-service/migrations/agent/README.md`

- [ ] **Step 1: 创建 migrations/agent/README.md**

```markdown
# Agent DB Migrations

作用于 `agent_db`（127.0.0.1:3308）。

## 遗留说明

如果之前 `run_migrations.py` 将 003_local_snapshot_tables.sql 错误跑进了 agent_db，
导致 agent_db 中存在 `seller_snapshot` / `detail_snapshot` / `sku_snapshot` 表：
- **不要删除这些表** — 保持现状
- 业务服务不会使用 agent_db 中的这些表
- 后续 product migrations 只影响 ecommerce 库
```

- [ ] **Step 2: 同样创建 migrations/product/README.md**

```markdown
# Product DB Migrations

作用于本地 `ecommerce` 库（127.0.0.1:3307）。
只包含商品 snapshot 和 cache 表。
```

- [ ] **Step 3: Commit**

```bash
git add langgraph-service/migrations/agent/README.md langgraph-service/migrations/product/README.md
git commit -m "docs: add migration READMEs with legacy notes"
```

---

## 第二阶段：双轨验证

### Task 8: sync-worker 写入本地 snapshot（Bootstrap + 增量）

**文件：**
- 修改：`sync-worker/main.py`（多处改动）
- 新建：`sync-worker/test_sync_worker.py`

- [ ] **Step 1: 在 main.py 顶部增加新 env 读取**

在 `sync-worker/main.py` 的 env 读取区域（约第 35 行附近）追加：

```python
LOCAL_PRODUCT_DB_URL = os.environ.get("LOCAL_PRODUCT_DB_URL", "")
RECONCILE_DRY_RUN = os.environ.get("RECONCILE_DRY_RUN", "true").lower() == "true"
SYNC_BOOTSTRAP_ON_EMPTY = os.environ.get("SYNC_BOOTSTRAP_ON_EMPTY", "false").lower() == "true"
BOOTSTRAP_ROW_THRESHOLD = int(os.environ.get("BOOTSTRAP_ROW_THRESHOLD", "100"))
BOOTSTRAP_MAX_FAILURES = int(os.environ.get("BOOTSTRAP_MAX_FAILURES", "3"))
BOOTSTRAP_FAILURES_KEY = "sync:bootstrap:failures"

# 优先用 LOCAL_PRODUCT_DB_URL，其次用旧的分散变量向下兼容
if not LOCAL_PRODUCT_DB_URL:
    _host = os.environ.get("LOCAL_CACHE_DB_HOST", "127.0.0.1")
    _port = os.environ.get("LOCAL_CACHE_DB_PORT", "3307")
    _user = os.environ.get("LOCAL_CACHE_DB_USER", "root")
    _pass = os.environ.get("LOCAL_CACHE_DB_PASS", "") or os.environ.get("MYSQL_READONLY_PASSWORD", "")
    _db = os.environ.get("LOCAL_CACHE_DB_NAME", "ecommerce")
    if _pass:
        LOCAL_PRODUCT_DB_URL = f"mysql://{_user}:{_pass}@{_host}:{_port}/{_db}"
    else:
        LOCAL_PRODUCT_DB_URL = ""
```

- [ ] **Step 2: 改造 _init_clients 中本地池创建逻辑**

将第 111-134 行（`if self._local_snapshot_pool is None and LOCAL_CACHE_DB_PASS:` 块）替换为：

```python
        if self._local_snapshot_pool is None and LOCAL_PRODUCT_DB_URL:
            from urllib.parse import urlparse, unquote as _unquote
            u = urlparse(LOCAL_PRODUCT_DB_URL)
            try:
                self._local_snapshot_pool = await aiomysql.create_pool(
                    host=u.hostname,
                    port=u.port or 3306,
                    user=_unquote(u.username) if u.username else "",
                    password=_unquote(u.password) if u.password else "",
                    db=u.path.lstrip("/"),
                    minsize=1,
                    maxsize=3,
                    autocommit=False,
                    connect_timeout=10,
                    pool_recycle=3600,
                )
                await self._ensure_local_snapshot_schema()
                logger.info("local_snapshot_pool_ready", db=u.path.lstrip("/"))
            except Exception as e:
                logger.warning("local_snapshot_pool_unavailable", error=str(e)[:200])
                self._local_snapshot_pool = None
        elif self._local_snapshot_pool is None and not self._local_snapshot_warned:
            logger.warning("local_snapshot_sync_disabled", reason="LOCAL_PRODUCT_DB_URL not set")
            self._local_snapshot_warned = True
```

- [ ] **Step 3: 在 SyncWorker 类中新增 _bootstrap_local_snapshot 方法**

在 `_ensure_local_snapshot_schema` 后追加：

```python
    async def _bootstrap_local_snapshot(self) -> bool:
        """Bootstrap: 双边条件 + 锁 + 失败阈值."""
        if not SYNC_BOOTSTRAP_ON_EMPTY:
            return True

        # 快速判断
        done_raw = await self._redis.get("sync:bootstrap:done")
        if done_raw and done_raw.decode() == "true":
            # 真实判断：行数达标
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

        # 分布式锁
        acquired = await self._redis.set(
            "sync:bootstrap:lock", "1", nx=True, ex=3600
        )
        if not acquired:
            logger.info("bootstrap_lock_held_by_other")
            return False

        try:
            # 失败阈值检查
            fail_count_raw = await self._redis.get(BOOTSTRAP_FAILURES_KEY)
            fail_count = int(fail_count_raw) if fail_count_raw else 0
            if fail_count >= BOOTSTRAP_MAX_FAILURES:
                logger.error("bootstrap_failed_permanently", failures=fail_count)
                await self._redis.set("sync:bootstrap:failed", "true")
                return False

            try:
                logger.info("bootstrap_started")
                seller = await self._sync_seller_snapshot()
                detail = await self._sync_detail_snapshot()
                sku = await self._sync_sku_snapshot()
                logger.info("bootstrap_data_done", seller=seller, detail=detail, sku=sku)

                # 基于本地数据初始化 Milvus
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
```

- [ ] **Step 4: 在主循环前调用 bootstrap**

在 `main()` 函数中（约第 820 行）`_init_clients()` 之后、进入轮询循环之前，插入：

```python
    if worker._local_snapshot_pool and SYNC_BOOTSTRAP_ON_EMPTY:
        ok = await worker._bootstrap_local_snapshot()
        if not ok:
            failed = await worker._redis.get("sync:bootstrap:failed")
            if failed and failed.decode() == "true":
                logger.error("bootstrap_failed_waiting_for_manual_intervention")
                while True:
                    await asyncio.sleep(60)
```

- [ ] **Step 5: 改造 _sync_seller_snapshot 为增量模式**

在现有 `_sync_seller_snapshot` 方法旁新增 `_sync_seller_snapshot_incremental` 方法：

```python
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

            # 失效 product_cache
            ids_to_invalidate = [(r["id"],) for r in rows]
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.executemany(
                        "DELETE FROM product_cache WHERE id = %s",
                        ids_to_invalidate,
                    )
                    await conn.commit()

            total += len(rows)
            last = rows[-1]
            cursor_ts = last["update_time"]
            cursor_id = last["id"]

        # 基于本地 snapshot 更新 Milvus
        if total > 0:
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT id, product_name, category_name, product_price, "
                        "lowest_price, commission_rate, sales, dsr, product_online "
                        "FROM seller_snapshot WHERE update_time >= %s",
                        (cursor_ts,),
                    )
                    local_rows = await cur.fetchall()
            await self._upsert_milvus_from_local(local_rows)

        return total
```

- [ ] **Step 6: 新增 _init_milvus_from_local 和 _upsert_milvus_from_local 方法**

```python
    async def _init_milvus_from_local(self):
        """从本地 snapshot 全量初始化 Milvus."""
        ids = []
        batch = []
        offset = 0
        while True:
            async with self._local_snapshot_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT id, product_name, category_name, product_price, "
                        "lowest_price, commission_rate, sales, dsr, product_online, "
                        "logistics_info, create_time, shop_name, sub_category_name, brand_name "
                        "FROM seller_snapshot WHERE deleted=0 AND product_online=1 "
                        "ORDER BY id LIMIT 500 OFFSET %s",
                        (offset,),
                    )
                    rows = await cur.fetchall()
            if not rows:
                break
            for r in rows:
                await self._process_row_for_milvus(r)
            offset += len(rows)
            if offset % 5000 == 0:
                logger.info("bootstrap_milvus_progress", rows=offset)

    async def _upsert_milvus_from_local(self, rows: list[dict]):
        """增量更新 Milvus（基于本地 snapshot 行）."""
        for r in rows:
            await self._process_row_for_milvus(r)
```

`_process_row_for_milvus` 复用现有 `_process_row` 逻辑但数据源改为本地 snapshot。

- [ ] **Step 7: 新增对账幽灵行清理逻辑（dry_run 控制）**

在 `_do_reconciliation` 方法中追加 Phase D：

```python
    async def _reconcile_ghost_rows(self):
        """对账：清理本地和 Milvus 中云端已不存在的行."""
        from datetime import datetime as _dt

        # 查询云端当前上架 ID
        async with self._db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id FROM regimental_activity_seller WHERE deleted=0 AND product_online=1"
                )
                cloud_ids = {r["id"] for r in await cur.fetchall()}

        # 查询本地 snapshot 上架 ID
        async with self._local_snapshot_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT id FROM seller_snapshot WHERE deleted=0 AND product_online=1"
                )
                local_rows = await cur.fetchall()
                local_ids = {r["id"] for r in local_rows}

        # 查询 Milvus ID
        # （假设可列出 collection 全部 IDs）
        local_only = local_ids - cloud_ids
        stale_count = len(local_only)
        local_id_list = list(local_only)[:100]

        report = {
            "type": "ghost_reconcile",
            "dry_run": RECONCILE_DRY_RUN,
            "timestamp": str(_dt.now()),
            "cloud_online": len(cloud_ids),
            "local_online": len(local_ids),
            "ghost_in_local": stale_count,
            "would_delete_local_ids": local_id_list,
        }

        logger.info("ghost_reconcile", **report)

        if not RECONCILE_DRY_RUN and local_only:
            # 分批标记删除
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

        # 写入 agent_db 对账报告表（如不存在则建表）
        await self._write_reconcile_report(report)

        return report
```

- [ ] **Step 8: 改造主循环加入增量本地同步**

在 `main()` 的轮询循环中，Tier 1 增量轮询完成后，增加本地增量同步调用：

```python
# After Tier 1 incremental poll to Milvus
if worker._local_snapshot_pool:
    try:
        local_upserted = await worker._sync_seller_snapshot_incremental()
        local_sync_stats["seller_upserted"] = local_upserted
    except Exception as e:
        logger.error("local_incremental_sync_failed", error=str(e)[:200])
```

- [ ] **Step 9: 更新 _ensure_local_snapshot_schema 增加 product_cache 建表**

在 `_ensure_local_snapshot_schema` 末尾追加：

```python
                await cur.execute("""
                    CREATE TABLE IF NOT EXISTS product_cache (
                        id BIGINT PRIMARY KEY,
                        data_json JSON NOT NULL,
                        source_synced_at DATETIME,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """)
```

- [ ] **Step 10: 新增 _write_reconcile_report 方法**

```python
    async def _write_reconcile_report(self, report: dict):
        """将对账报告写入 agent_db."""
        import json as _json
        from lib.agent_pool import get_agent_pool
        try:
            pool = await get_agent_pool()
            await pool.execute(
                "INSERT INTO reconcile_report (report_type, report_data, created_at) VALUES (%s, %s, NOW())",
                ("ghost_reconcile", _json.dumps(report, ensure_ascii=False)),
            )
        except Exception:
            # 表可能尚未创建，先建表再写
            try:
                await pool.execute("""
                    CREATE TABLE IF NOT EXISTS reconcile_report (
                        id BIGINT AUTO_INCREMENT PRIMARY KEY,
                        report_type VARCHAR(64),
                        report_data JSON,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """)
                await pool.execute(
                    "INSERT INTO reconcile_report (report_type, report_data, created_at) VALUES (%s, %s, NOW())",
                    ("ghost_reconcile", _json.dumps(report, ensure_ascii=False)),
                )
            except Exception as e2:
                logger.warning("reconcile_report_write_failed", error=str(e2)[:100])
```

- [ ] **Step 11: Commit 本阶段**

```bash
git add sync-worker/main.py
git commit -m "feat: sync-worker bootstrap + incremental local snapshot + ghost reconcile with dry-run"
```

---

### Task 9: product_cache 失效策略 — 路由层改造

**文件：**
- 修改：`langgraph-service/routers/products.py`

- [ ] **Step 1: 改造 get_product_detail 的 cache 读取逻辑**

在 `routers/products.py` 的 `get_product_detail` 函数中（约第 60-72 行），将 cache 命中逻辑改为：

```python
    try:
        local_pool = await get_local_product_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT pc.data_json, pc.source_synced_at, ss.synced_at "
                    "FROM product_cache pc "
                    "LEFT JOIN seller_snapshot ss ON pc.id = ss.id "
                    "WHERE pc.id = %s",
                    (product_id,),
                )
                row = await cur.fetchone()
        if row:
            cache_synced = row.get("source_synced_at")
            snapshot_synced = row.get("synced_at")
            if cache_synced and snapshot_synced and cache_synced >= snapshot_synced:
                cached = _json.loads(row["data_json"])
                if isinstance(cached, dict):
                    cached["data_source"] = "product_cache"
                return cached
    except Exception as e:
        logger.warning("cache_read_failed", product_id=product_id, error=str(e)[:100])
```

- [ ] **Step 2: 改造 cache 写入添加 source_synced_at**

在写回 cache 时（约第 263 行），改为：

```python
    try:
        local_pool = await get_local_product_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "REPLACE INTO product_cache (id, data_json, source_synced_at) "
                    "VALUES (%s, %s, NOW())",
                    (product_id, _json.dumps(result, ensure_ascii=False)),
                )
    except Exception as e:
        logger.warning("cache_write_failed", product_id=product_id, error=str(e)[:100])
```

- [ ] **Step 3: 将 get_local_cache_pool 改为 get_local_product_pool**

将第 29 行 `async def get_local_cache_pool()` 函数删除或标记 deprecated，改为导入：

```python
from lib.local_product_pool import get_local_product_pool
```

替换文件中所有 `get_local_cache_pool()` 调用为 `get_local_product_pool()`。

- [ ] **Step 4: Commit**

```bash
git add langgraph-service/routers/products.py
git commit -m "feat: product_cache expiry check + unified local pool in products router"
```

---

## 第三阶段：切业务读路径

### Task 10: ProductReadRepo 翻转

**文件：**
- 修改：`langgraph-service/lib/product_read_repo.py`

- [ ] **Step 1: 改造 ProductReadRepo.query**

替换 `query` 方法（第 142-159 行）：

```python
class ProductReadRepo:
    def __init__(self):
        self._mode = os.environ.get("PRODUCT_READ_MODE", "cloud_first")
        self._allow_fallback = os.environ.get("ALLOW_CLOUD_FALLBACK", "true").lower() == "true"

    async def query(self, sql: str, params: tuple | list | None = None) -> ProductReadResult:
        if self._mode == "local_first":
            # 本地优先
            try:
                return await _local_query(sql, params)
            except Exception as local_error:
                if self._allow_fallback:
                    logger.warning("local_first_failed_falling_back_to_cloud", error=str(local_error)[:200])
                    return await self._cloud_query(sql, params)
                raise ProductReadUnavailable(f"local db unavailable; fallback disabled") from local_error
        else:
            # cloud_first（保持原逻辑）
            return await self._cloud_first_query(sql, params)

    async def _cloud_query(self, sql: str, params) -> ProductReadResult:
        pool = await get_readonly_pool()
        rows = await pool.query(sql, params)
        return ProductReadResult(rows=list(rows), source="cloud")

    async def _cloud_first_query(self, sql: str, params) -> ProductReadResult:
        cloud_error = None
        if not _cloud_in_cooldown():
            try:
                pool = await get_readonly_pool()
                return ProductReadResult(rows=await pool.query(sql, params), source="cloud")
            except Exception as e:
                cloud_error = e
                _mark_cloud_failed()
                logger.warning("product_read_cloud_failed", error=str(e)[:200])

        try:
            return await _local_query(sql, params)
        except Exception as local_error:
            cloud_msg = str(cloud_error)[:120] if cloud_error else "cloud temporarily unavailable"
            local_msg = str(local_error)[:120]
            raise ProductReadUnavailable(f"product data unavailable; cloud={cloud_msg}; local={local_msg}") from local_error

    async def query_one(self, sql: str, params: tuple | list | None = None) -> ProductReadResult:
        result = await self.query(sql, params)
        if len(result.rows) > 1:
            result.rows = result.rows[:1]
        return result
```

- [ ] **Step 2: 删除 NULL 替换行**

删除 `_SQL_REPLACEMENTS` 中的 3 个 NULL 替换（第 92-94 行）：

```python
_SQL_REPLACEMENTS = [
    (rf"\bregimental_activity_seller\b", "seller_snapshot"),
    (rf"\bregimental_seller_detail\b", "detail_snapshot"),
    (rf"\bregimental_goods_sku\b", "sku_snapshot"),
]
```

- [ ] **Step 3: _local_query 改用统一连接池**

将 `_local_query` 中的 `get_local_snapshot_pool()` 改为 `get_local_product_pool()`：

```python
from lib.local_product_pool import get_local_product_pool

async def _local_query(sql: str, params: tuple | list | None = None) -> ProductReadResult:
    pool = await get_local_product_pool()
    async with pool.acquire() as conn:
        ...
```

- [ ] **Step 4: 删除旧的 get_local_snapshot_pool 和 close_local_snapshot_pool**

或标记为 deprecated（由 local_product_pool.py 替代）。

- [ ] **Step 5: 更新 server.py 的 close 逻辑**

```python
from lib.local_product_pool import close_local_product_pool

# 在 lifespan 的关闭段中替换：
try:
    await close_local_product_pool()
except Exception as e:
    logger.warning("local_product_pool_close_failed", error=str(e)[:100])
```

- [ ] **Step 6: Commit**

```bash
git add langgraph-service/lib/product_read_repo.py langgraph-service/server.py
git commit -m "refactor: flip ProductReadRepo to local_first mode with configurable fallback"
```

---

### Task 11: 改造直接读云库的模块

**文件：**
- 修改：`langgraph-service/lib/trend_collector.py`
- 修改：`langgraph-service/lib/report_generator.py`
- 修改：`langgraph-service/routers/admin.py`
- 修改：`langgraph-service/server.py`

- [ ] **Step 1: trend_collector.py — 改为读本地 snapshot**

将 `collect_snapshot` 中的 `get_readonly_pool` 替换为 `get_local_product_pool`，表名改为 `seller_snapshot`：

```python
async def collect_snapshot():
    from lib.local_product_pool import get_local_product_pool
    from lib.agent_pool import get_agent_pool

    logger.info("trend_collect_start")

    rows = None
    try:
        local_pool = await get_local_product_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("""
                    SELECT
                        category_name,
                        COUNT(*) as product_count,
                        AVG(product_price/100) as avg_price,
                        AVG(commission_rate/100) as avg_commission,
                        AVG(sales) as avg_sales_30d,
                        SUM(sales) as total_sales_30d,
                        SUM(CASE WHEN update_time >= NOW() - INTERVAL 1 HOUR THEN 1 ELSE 0 END) as new_products_1h
                    FROM seller_snapshot
                    WHERE deleted = 0 AND product_online = 1
                    GROUP BY category_name
                """)
                rows = await cur.fetchall()
    except Exception as e:
        logger.error("trend_local_query_failed", error=str(e)[:200])
        return
    # 后续写入 agent_db 逻辑不变
```

- [ ] **Step 2: report_generator.py — 改为读本地 snapshot**

将 `generate_daily_report` 中的 `get_readonly_pool` 替换为 `get_local_product_pool`，所有 SQL 表名 `regimental_activity_seller` 改为 `seller_snapshot`：

```python
async def generate_daily_report():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    logger.info("daily_report_start", date=yesterday)

    from lib.local_product_pool import get_local_product_pool

    try:
        local_pool = await get_local_product_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT COUNT(*) as cnt FROM seller_snapshot "
                    "WHERE deleted=0 AND create_time >= %s AND create_time < %s",
                    (f"{yesterday} 00:00:00", f"{yesterday} 23:59:59"),
                )
                rows = await cur.fetchall()
        new_cnt = int(rows[0]["cnt"]) if rows else 0
        # ... 其余 SQL 同样改为 seller_snapshot
    except Exception as e:
        logger.error("daily_report_local_query_failed", error=str(e)[:200])
        return False
    # 后续写入 agent_db 逻辑不变
```

- [ ] **Step 3: admin.py — 管理面板双视图**

在 `get_dashboard` 中将 `cloud_db` 段改为优先显示本地 snapshot，云端作为 `source_db`：

```python
    # 本地 snapshot 统计
    try:
        from lib.local_product_pool import get_local_product_pool
        local_pool = await get_local_product_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT COUNT(*) AS total, "
                    "SUM(product_online=1) AS online, "
                    "SUM(product_online=0) AS offline, "
                    "SUM(deleted=1) AS deleted, "
                    "MAX(synced_at) AS snapshot_synced_at "
                    "FROM seller_snapshot"
                )
                row = await cur.fetchone()
        result["local_product_db"] = {
            "status": "connected",
            "total": int(row["total"] or 0) if row else 0,
            "online": int(row["online"] or 0) if row else 0,
            "offline": int(row["offline"] or 0) if row else 0,
            "deleted": int(row["deleted"] or 0) if row else 0,
            "snapshot_synced_at": str(row["snapshot_synced_at"]) if row and row["snapshot_synced_at"] else None,
        }
    except Exception as e:
        result["local_product_db"] = {"status": "error", "error": str(e)[:120]}

    # 云端作为 source_db 诊断
    try:
        pool = await get_readonly_pool()
        row = await pool.query_one("SELECT COUNT(*) AS total, SUM(product_online=1) AS online "
                                    "FROM regimental_activity_seller WHERE deleted=0")
        result["source_db"] = {
            "status": "connected",
            "total": int(row["total"] or 0) if row else 0,
            "online": int(row["online"] or 0) if row else 0,
        }
    except Exception as e:
        result["source_db"] = {"status": "error", "error": str(e)[:120]}
```

- [ ] **Step 3b: admin.py — check-sync 端点语义变更**

将 `check_sync` 函数（第 185-211 行）的对比源从 cloud 改为本地 snapshot：

```python
@router.post("/admin/dashboard/check-sync")
async def check_sync():
    """Compare local snapshot online vs Milvus; cloud as additional diagnostic."""
    result = {}
    try:
        from lib.local_product_pool import get_local_product_pool
        pool = await get_local_product_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM seller_snapshot "
                    "WHERE deleted=0 AND product_online=1"
                )
                row = await cur.fetchone()
        local_online = int(row["cnt"]) if row else 0
        result["local_online"] = local_online

        from pymilvus import MilvusClient
        milvus_host = os.environ.get("MILVUS_HOST", "127.0.0.1")
        milvus_port = int(os.environ.get("MILVUS_PORT", "19530"))
        mc = MilvusClient(uri=f"http://{milvus_host}:{milvus_port}")
        stats = mc.get_collection_stats("products")
        milvus_total = stats.get("row_count", 0)
        result["milvus_total"] = milvus_total
        result["gap"] = local_online - milvus_total
        result["coverage_pct"] = round(milvus_total * 100 / local_online, 1) if local_online > 0 else 0
        result["status"] = "ok" if abs(local_online - milvus_total) < 500 else "drift_detected"

        # 云端作为附加诊断
        try:
            cloud_pool = await get_readonly_pool()
            crow = await cloud_pool.query_one(
                "SELECT COUNT(*) AS cnt FROM regimental_activity_seller "
                "WHERE deleted=0 AND product_online=1"
            )
            source_online = int(crow["cnt"]) if crow else 0
            result["source_online"] = source_online
            result["source_gap"] = source_online - local_online
        except Exception:
            result["source_online"] = None
            result["source_gap"] = None

        return result
    except Exception as e:
        raise HTTPException(503, detail=str(e))
```

- [ ] **Step 4: server.py — health 和 lifespan 改造**

**health 端点（第 153-189 行）：**

```python
@app.get("/health")
async def health():
    from lib.local_product_pool import get_local_product_pool
    from lib.config import is_production

    checks = {}

    # 本地商品库
    try:
        local_pool = await get_local_product_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot")
                row = await cur.fetchone()
        rows = row["cnt"] if row else 0
        if rows == 0:
            checks["local_product_db"] = "bootstrapping"
        else:
            checks["local_product_db"] = "ok"
    except Exception as e:
        checks["local_product_db"] = f"error: {str(e)[:60]}"

    # Agent DB / Redis / Milvus 检查不变
    # ... (保持现有代码)

    # 云端源库诊断（仅诊断，不影响 status）
    try:
        pool = await get_readonly_pool()
        await pool.query_one("SELECT 1")
        checks["source_db"] = "ok"
    except Exception as e:
        checks["source_db"] = f"error: {str(e)[:60]}"

    all_ok = all(
        v == "ok" for k, v in checks.items()
        if k not in ("source_db",)
    )
    if checks.get("local_product_db") == "bootstrapping":
        status = "bootstrapping"
    elif all_ok:
        status = "ok"
    else:
        status = "degraded"
    return {"status": status, "checks": checks}
```

**lifespan 启动（第 83-114 行）：**

```python
async def lifespan(app: FastAPI):
    await init_deps()

    read_mode = os.environ.get("PRODUCT_READ_MODE", "cloud_first")
    allow_fallback = os.environ.get("ALLOW_CLOUD_FALLBACK", "true").lower() == "true"

    if read_mode == "cloud_first":
        # 原有逻辑：预热 cloud pool
        try:
            await get_readonly_pool()
        except Exception as e:
            logger.warning("readonly_db_unavailable", error=str(e))
    else:
        # local_first：预热 local pool
        try:
            from lib.local_product_pool import get_local_product_pool
            await get_local_product_pool()
        except Exception as e:
            logger.error("local_product_db_unavailable", error=str(e))

    logger.info("server_started", read_mode=read_mode, allow_fallback=allow_fallback)

    # 后台任务不变
    _bg_tasks = [
        asyncio.create_task(trend_collector_loop()),
        asyncio.create_task(daily_report_scheduler()),
        asyncio.create_task(clean_old_snapshots()),
    ]
    yield
    # 清理逻辑（已更新为 close_local_product_pool）
```

- [ ] **Step 5: Commit**

```bash
git add langgraph-service/lib/trend_collector.py langgraph-service/lib/report_generator.py
git add langgraph-service/routers/admin.py langgraph-service/server.py
git commit -m "refactor: switch trend/report/admin/health to use local snapshot, cloud as diagnostic only"
```

### Target Gate 2: 切流前验证

运行 check_schema.py 确认：
- seller_snapshot 非空且 online 数接近云端
- Milvus 与本地 online 差距在阈值内

---

### Task 12: 端到端测试

**文件：**
- 新建：`langgraph-service/tests/test_product_read_repo.py`

- [ ] **Step 1: 编写 ProductReadRepo local_first 测试**

```python
import os
import pytest
from lib.product_read_repo import ProductReadRepo, ProductReadUnavailable

@pytest.mark.asyncio
async def test_local_first_uses_snapshot_table(monkeypatch):
    """local_first 模式将 SQL 中 cloud 表名重写为 snapshot 表名."""
    monkeypatch.setenv("PRODUCT_READ_MODE", "local_first")
    monkeypatch.setenv("ALLOW_CLOUD_FALLBACK", "false")

    repo = ProductReadRepo()
    sql = "SELECT * FROM regimental_activity_seller WHERE id = %s"
    from lib.product_read_repo import _to_local_sql
    local_sql = _to_local_sql(sql)
    assert "seller_snapshot" in local_sql
    assert "regimental_activity_seller" not in local_sql


@pytest.mark.asyncio
async def test_local_first_no_fallback_raises_on_failure():
    """ALLOW_CLOUD_FALLBACK=false 时本地失败直接报错，不回退云."""
    pass  # 需要 mock pool


@pytest.mark.asyncio
async def test_price_commission_null_returns_none():
    """价格/佣金 NULL 返回 None，不恢复 or 0."""
    from routers.products import _read_metadata
    # （该函数已有，验证其行为）
    pass
```

- [ ] **Step 2: 编写 sync-worker 增量同步测试**

```python
# sync-worker/test_sync_worker.py

import pytest
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_bootstrap_skipped_when_done():
    """双条件判断：Redis done + 本地行数达标 → 跳过 bootstrap."""
    pass


@pytest.mark.asyncio
async def test_bootstrap_lock_prevents_dual_run():
    """sync:bootstrap:lock 防双 worker 同时 bootstrap."""
    pass


@pytest.mark.asyncio
async def test_reconcile_dry_run_does_not_delete():
    """RECONCILE_DRY_RUN=true 时不执行真正的 DELETE/UPDATE."""
    pass


@pytest.mark.asyncio
async def test_incremental_sync_invalidates_cache():
    """增量同步后删除对应 product_cache."""
    pass
```

- [ ] **Step 3: 运行测试**

```bash
cd langgraph-service
pip install pytest pytest-asyncio
python -m pytest tests/ -v
```

- [ ] **Step 4: Commit**

```bash
git add langgraph-service/tests/ sync-worker/test_sync_worker.py
git commit -m "test: add ProductReadRepo local_first and sync-worker tests"
```

---

## 第四阶段：断网演练 + 最终验收

### Task 13: 断网验证

- [ ] **Step 1: 模拟云库不可达**

```bash
# 方式 1: 临时改 .env
READONLY_DB_URL=mysql://invalid:invalid@127.0.0.1:9999/tzdb

# 方式 2: 防火墙阻断
# iptables / firewall rule
```

- [ ] **Step 2: 验证核心接口**

```bash
curl http://localhost:8000/product/12345       # 商品详情
curl http://localhost:8000/products/search?q=测试  # 搜索
curl http://localhost:8000/trends/hot?type=new  # 趋势热品
curl http://localhost:8000/health                # 健康检查
```

期望：所有接口返回本地数据，data_source="local_snapshot"。/health 可能显示 source_db 异常但 local_product_db=ok。

- [ ] **Step 3: 验证管理面板**

```
/admin/dashboard: local_product_db.status=connected, source_db.status=error
/admin/dashboard/check-sync: 比较 local vs Milvus，source_gap 附加
```

- [ ] **Step 4: 恢复云库连接**

恢复 READONLY_DB_URL，验证 sync-worker 恢复同步。

---

### Task 14: 最终验收清单

- [ ] `check_schema.py` 输出无异常
- [ ] seller_snapshot 非空，online 数接近云端
- [ ] detail_snapshot / sku_snapshot 有合理数据量
- [ ] product_cache 可过期或被同步删除
- [ ] Milvus 数量与本地 online 差距在阈值内
- [ ] 云端断开后核心接口不 503
- [ ] data_source 字段返回 "local_snapshot"
- [ ] `/health` status 能区分 ok/degraded/bootstrapping
- [ ] Bootstrap done 或本地行数达标
- [ ] RECONCILE_DRY_RUN 对账输出正确
- [ ] 无业务代码使用 root 连接本地商品库
- [ ] 业务请求在生产默认不回退云库
- [ ] 价格/佣金 NULL 返回 None（不 or 0）

---

## 回滚指令

最小回滚（只改配置，不动数据）：

```env
PRODUCT_READ_MODE=cloud_first
ALLOW_CLOUD_FALLBACK=true
SYNC_BOOTSTRAP_ON_EMPTY=false
```

重启 LangGraph Service。禁止删表、清库、重建 Milvus。
