# 本地从库优先数据路径改造 — 设计规格 + 施工安全手册

**日期：** 2026-06-11
**版本：** v2.0
**状态：** 已确认

---

## 目标

云端只读库仅作同步源；所有业务服务默认读取本地 `mysql-readonly`（ecommerce）；断网/云库不可达时本地业务仍可用。

## 当前架构 vs 目标架构

**当前：** LangGraph Service 产品查询优先走云端 RDS，失败后回退本地 snapshot。sync-worker Tier 3（本地快照）可选且 6h 间隔。17 处代码直读云库（product_read_repo、trend_collector、report_generator、admin.py、health check、tools、script 等）。

**目标：** 业务服务不连云端。只有 sync-worker 和 admin 诊断接口允许。

```
云端 RDS (tzdb)            ← 只读 SELECT，仅 sync-worker 使用
    │
    ▼ sync-worker (300s 增量 + 6h 全量对账)
    │
本地 ecommerce (3307)      ← 所有业务读库
    │
    ├── seller_snapshot  ← 商品主表（含字段补齐）
    ├── detail_snapshot  ← 商品详情 JSON
    ├── sku_snapshot     ← SKU 数据
    └── product_cache    ← 响应缓存（非权威源）
    │
    ▼ sync-worker（从本地读数据构造 embedding）
    │
Milvus (19530)             ← 向量检索
```

---

# 第一部分：设计规格

## 一、配置层

| 变量 | 用途 | 默认值 | 使用者 |
|------|------|--------|--------|
| `READONLY_DB_URL` | sync-worker 同步源（保留不变） | — | sync-worker |
| `LOCAL_PRODUCT_DB_URL` | 业务服务、sync-worker 目标库 | `mysql://app:app_pass@127.0.0.1:3307/ecommerce` | 全体 |
| `PRODUCT_READ_MODE` | 读模式切换 | `local_first` | LangGraph |
| `ALLOW_CLOUD_FALLBACK` | 是否允许业务回退云库 | `false` | LangGraph |
| `LOCAL_SNAPSHOT_STALE_MINUTES` | 快照过期阈值 | `1440` | LangGraph |
| `SYNC_BOOTSTRAP_ON_EMPTY` | 空库时先全量同步 | `true` | sync-worker |
| `RECONCILE_DRY_RUN` | 对账仅报告不执行清理 | `true` | sync-worker |

### 权限拆分

| 角色 | 连接用户 | 权限 | 用途 |
|------|----------|------|------|
| 业务服务 | `app_readwrite` | `SELECT` + `INSERT/UPDATE product_cache` | LangGraph Service |
| sync-worker | `sync_worker` | `SELECT/INSERT/UPDATE/DELETE` on snapshot 表 + `CREATE/DROP` on sku staging 表 | 同步 |
| migration | `root` | DDL | `run_migrations.py` |

- **禁止**业务服务使用 root 连接本地商品库
- docker-compose 中 mysql-readonly 容器创建两个非 root 用户并赋权

### 环境变量更新清单

- `.env.example` — 新增上述变量
- `docker-compose.yml` — sync-worker 段补全 `LOCAL_PRODUCT_DB_URL`、`RECONCILE_DRY_RUN`、`SYNC_BOOTSTRAP_ON_EMPTY`
- `start.ps1` — 同上

## 二、迁移系统重构

### 当前问题

`run_migrations.py` 无差别把 `migrations/*.sql` 全跑进 `agent_db`。`003_local_snapshot_tables.sql` 可能已错跑到 agent_db。

sync-worker 的 `_ensure_local_snapshot_schema()` 又独立定义了一套相同 DDL，两份重复。

### 新结构

```
migrations/
  agent/
    001_sync_cursor.sql      → agent_db
    002_reconcile_temp.sql   → agent_db
  product/
    003_snapshot_tables.sql  → ecommerce
    004_add_missing_fields.sql → ecommerce
    005_product_cache.sql    → ecommerce
```

### run_migrations.py 改造

- 读取 `AGENT_DB_URL` 跑 `migrations/agent/*.sql`
- 读取 `LOCAL_PRODUCT_DB_URL` 跑 `migrations/product/*.sql`
- sync-worker 的 `_ensure_local_snapshot_schema()` 删除（依赖迁移脚本）

### 旧迁移兼容

1. 检查 `agent_db` 是否错误存在 snapshot 表 → 有则标记为遗留、文档记录、不删除
2. 检查 `ecommerce` 是否有正确 snapshot 表 → 无则运行 product 迁移创建
3. 所有 Create 语句使用 `CREATE TABLE IF NOT EXISTS`，幂等安全

## 三、Schema 变更

### 003_snapshot_tables.sql（从原 migrations/ 移入）

seller_snapshot（31 列）、detail_snapshot（12 列，JSON 型）、sku_snapshot（7 列）。保持现有定义不变。所有 Create 语句使用 `CREATE TABLE IF NOT EXISTS`。

### 004_add_missing_fields.sql（新增）

seller_snapshot 新增列：
- `promotion_url VARCHAR(1024) DEFAULT ''`
- `product_stock VARCHAR(255) DEFAULT ''`
- `promotion_step VARCHAR(255) DEFAULT ''`
- `promotion_price VARCHAR(255) DEFAULT ''`
- `shop_phone VARCHAR(500) DEFAULT ''`
- `sub_category_name VARCHAR(128) DEFAULT ''`
- `brand_name VARCHAR(255) DEFAULT ''`

实现：使用存储过程判断 `information_schema.COLUMNS` 再 ALTER（MySQL 不直接支持 `ADD COLUMN IF NOT EXISTS`）。

### 005_product_cache.sql（新增）

```sql
CREATE TABLE IF NOT EXISTS product_cache (
  id BIGINT PRIMARY KEY,
  data_json JSON NOT NULL,
  source_synced_at DATETIME COMMENT '对应 seller_snapshot.synced_at，用于判断缓存是否过期',
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 副作用清理

完成后删除 `product_read_repo.py:92-94` 的 3 行 NULL 替换：
- `promotion_step AS spec_info → NULL AS spec_info`
- `promotion_price → NULL AS promotion_price`
- `shop_phone → NULL AS shop_phone`

## 四、连接池统一

新建 `langgraph-service/lib/local_product_pool.py`：

- 从 `LOCAL_PRODUCT_DB_URL` 解析连接参数
- minsize=2, maxsize=10, autocommit=True
- 提供 `get_local_product_pool()` 和 `close_local_product_pool()` 单例

替代两处独立池：

| 文件 | 旧函数 | 改为 |
|------|--------|------|
| `product_read_repo.py` | `get_local_snapshot_pool()` | `from lib.local_product_pool import get_local_product_pool` |
| `routers/products.py` | `get_local_cache_pool()` | 同上 |

## 五、ProductReadRepo 翻转

**当前逻辑（cloud_first）：**
```
→ 尝试云端 pool → 成功返回（source="cloud"）
→ 失败 → 30s cooldown → 回退本地
→ 双失败 → ProductReadUnavailable
```

**新逻辑：**

```
if PRODUCT_READ_MODE == "local_first":
    → 直接走本地 _local_query()（source="local_snapshot"）
    → 如果 ALLOW_CLOUD_FALLBACK==true 且本地失败 → 尝试云端
    → 如果 ALLOW_CLOUD_FALLBACK==false → 本地失败 → ProductReadUnavailable
elif PRODUCT_READ_MODE == "cloud_first":
    → 保持原逻辑（仅排障用）
```

`_cloud_cooldown_until` 逻辑移到 `cloud_first` 分支内部。

## 六、同步 Worker 改造

### 6.1 增量同步 local snapshot（300s）

**seller_snapshot 增量：**
1. 读游标 `(update_time, id)` from Redis → MySQL fallback → epoch default
2. `SELECT <cols> FROM regimental_activity_seller WHERE (update_time > %s OR (update_time = %s AND id > %s)) ORDER BY update_time, id LIMIT 200`
3. `INSERT ... ON DUPLICATE KEY UPDATE` 写入本地
4. 更新游标 → Redis + MySQL 双写
5. 翻页直到批次不足 200

**detail_snapshot：** 先保持 6h 全量 `INSERT ... ON DUPLICATE KEY UPDATE`，后续按需要加独立游标。
**sku_snapshot：** 保持 6h staging table (`sku_snapshot_next` → `RENAME TABLE`) 原子替换。

### 6.2 Milvus 同步链条统一（关键变更）

**旧流程：** 云端 SELECT → 构造 embedding → upsert Milvus

**新流程：**
```
云端 SELECT → REPLACE INTO seller_snapshot（本地）→ 提交
           → SELECT description_text FROM seller_snapshot（本地）
           → 构造/复用 embedding → upsert Milvus
```

**红线：** sync-worker 在本地 snapshot 写入失败后，不允许继续更新 Milvus。

### 6.3 幽灵行清理（新增）

6h 全量对账时：
1. 从本地 `seller_snapshot` 查询 `deleted=0 AND product_online=1` 的 `id` 列表
2. 从云端查询上架 ID 列表
3. 本地有、云端无 → 标记 `deleted=1` 或物理删除（受 `RECONCILE_DRY_RUN` 控制）
4. `detail_snapshot` 同理按 `product_id` 清理
5. 从 Milvus 删除云端不存在的产品向量

### 6.4 Bootstrap（新增）

```
if SYNC_BOOTSTRAP_ON_EMPTY:
    # 双条件判断
    快速判断: Redis sync:bootstrap:done == "true"
    真实判断: SELECT COUNT(*) FROM seller_snapshot > 阈值
    
    if not done and count == 0:
        # 分布式锁
        acquire sync:bootstrap:lock
        
        _sync_seller_snapshot()   # 全量
        _sync_detail_snapshot()   # 全量
        _sync_sku_snapshot()      # 全量
        _init_milvus_from_local() # 从本地构建 Milvus
        
        release lock
        SET sync:bootstrap:done = true
        
        如果失败累计到阈值:
            SET sync:bootstrap:failed = true
            停止重试，等待人工处理
```

- 重启时：Redis `done` + 本地行数 > 阈值 → 跳过 bootstrap
- 锁：`sync:bootstrap:lock` 防双 worker 同时 bootstrap
- 失败阈值：避免无限重试

### 6.5 Docker Compose

sync-worker 段增加：
```yaml
environment:
  LOCAL_PRODUCT_DB_URL: ${LOCAL_PRODUCT_DB_URL}
  RECONCILE_DRY_RUN: "true"
  SYNC_BOOTSTRAP_ON_EMPTY: "true"
```

### 6.6 运行时日志

每次同步循环记录：
- cloud rows pulled
- local rows upserted
- cache rows invalidated
- Milvus upsert/delete count
- cursor before/after

每次对账记录：
- cloud online count
- local online count
- Milvus total count
- stale local count
- stale Milvus count
- missing Milvus count

## 七、Readiness Gate

### LangGraph 启动（`server.py:lifespan`）

```
if PRODUCT_READ_MODE == "local_first" and not ALLOW_CLOUD_FALLBACK:
    pool = await get_local_product_pool()
    row = await pool.query_one("SELECT COUNT(*) AS cnt FROM seller_snapshot")
    
    if row["cnt"] == 0:
        logger.warning("local_snapshot_empty", status="waiting_for_bootstrap")
        # 轮询等待 bootstrap 完成
        while True:
            await asyncio.sleep(10)
            row = await pool.query_one(...)
            if row["cnt"] > 0:
                break
    else:
        logger.info("local_snapshot_ready", rows=row["cnt"])
```

### /health 端点

```json
{
  "status": "ok" | "degraded" | "bootstrapping",
  "checks": {
    "local_product_db": {"status": "ok", "rows": 12345, "online": 10000, "latest_update": "..."},
    "agent_db": "ok",
    "redis": "ok",
    "milvus": "ok",
    "source_db": {"status": "ok", "host": "rm-..."}
  }
}
```

- `bootstrapping`：seller_snapshot 为空且在等待初同步
- `degraded`：部分组件异常但不影响核心
- **红线：** seller_snapshot 为空时不允许 /health 返回 ok

## 八、Product Cache 失效策略

1. `product_cache.source_synced_at` 记录缓存写入时对应的 snapshot 时间
2. 读取时比较 cache 的 `source_synced_at` vs 该商品的 `seller_snapshot.synced_at`：
   - cache 旧 → 过期，重新查询
   - 相同 → 命中
3. sync-worker 增量同步某 seller 后，主动删除对应 `product_cache`：
   ```sql
   DELETE FROM product_cache WHERE id = %s
   ```
4. 写入 cache 时填入 `source_synced_at = NOW()`

## 九、业务接口

### 所有商品接口附加

- `data_source: "local_snapshot" | "cloud"`
- `snapshot_synced_at: str | null`
- `is_stale: bool | null`

### 数据规范

- 价格/佣金字段 `NULL` 返回 `None`，**禁止** `or 0` 兜底
- 保持现有字段结构不变

## 十、管理面板重构

### 新增字段

| 字段 | 来源 |
|------|------|
| `local_product_db.status` | 本地 snapshot 健康 |
| `local_product_db.total` | seller_snapshot 总行数 |
| `local_product_db.online` | 上架数 |
| `local_product_db.latest_update` | 最近同步时间 |
| `local_product_db.snapshot_synced_at` | snapshot 快照时间 |
| `sync_worker.local_snapshot_last_run` | 上次本地同步时间 |
| `source_db.status` | 云端诊断 |

### check-sync 语义变更

默认：**本地 snapshot online vs Milvus**（主视图）
附加：`source_gap`（云端差异，仅诊断）

## 十一、业务模块改造清单

通过 `ProductReadRepo` 自动获得本地优先的模块（无需单独改造）：
- `routers/products.py` → 全部接口（/product/{id}, /compare, /similar, /products/search）
- `routers/trends.py` → /trends/categories/{name}/products, /trends/hot
- `routers/script.py` → 话术生成
- `tools/search_internal.py` → 多模态搜索
- `tools/get_stats.py` → 数据统计
- `tools/generate_negotiation.py` → 谈判建议

需要单独改造（当前直读 `get_readonly_pool`）：
- `lib/trend_collector.py` → 改为 `get_local_product_pool()` + 读 snapshot 表
- `lib/report_generator.py` → 同上
- `routers/admin.py` → 主视图用本地、source_db 诊断用云端
- `server.py` → /health 改本地、启动预热改 local pool

### 启动预热（server.py:87）

```
local_first 模式：只预热 local_pool
cloud_first 模式：预热 cloud_pool
cloud pool 懒加载，仅在 sync/诊断/显式 cloud mode 时初始化
```

## 十二、运维脚本

已有脚本（`sync_online.py`、`sync_data.py`、`fix_milvus_prices.py`、`sync_local_full.py`、`clean_milvus.py` 等）保留云库直连能力，标注"仅诊断/运维用途"，不自动运行。

---

# 第二部分：施工安全手册

## 核心原则

### 原则 1：先双轨，后切流

新本地读路径先做到可运行、可观测、可回退，再把默认模式切到 `local_first`。**不要一边改同步一边直接让所有业务依赖它。**

### 原则 2：默认只读验证，写操作显式确认

所有涉及清理、删除、重建、rename、truncate、Milvus delete 的逻辑，必须先有 dry-run 输出影响数量。真正执行必须由配置或参数显式开启。

### 原则 3：不删除旧路径，只降级为排障路径

`cloud_first` 和旧云端诊断脚本先保留，标注"只用于排障/恢复"。等本地从库稳定运行一段时间后再考虑清理。

### 原则 4：迁移只前进，不回滚数据

禁止通过 drop/truncate 当作回滚手段。回滚只能是配置回滚（如 `PRODUCT_READ_MODE=cloud_first` 或关闭新 worker 功能）。

## 施工红线

| # | 红线 | 后果 |
|---|------|------|
| 1 | 禁止业务服务使用 root 连接本地商品库 | 安全风险 |
| 2 | 禁止业务请求在生产默认回退云库（除非显式 `ALLOW_CLOUD_FALLBACK=true`） | 违背离线可用原则 |
| 3 | 禁止 sync-worker 在本地 snapshot 写入失败后继续更新 Milvus | 数据不一致 |
| 4 | 禁止 seller_snapshot 为空时 /health 返回 ok | 误导服务状态 |
| 5 | 禁止无 dry-run 的 Milvus 批量 delete | 误删向量数据 |
| 6 | 禁止新增货币字段 `or 0` 兜底 | 掩盖真实 NULL 语义 |
| 7 | 禁止把 product migrations 再跑进 agent_db | 表建错库 |
| 8 | 禁止通过 drop/truncate 回滚数据 | 数据丢失 |

## 三个强制门禁

### 门禁 1：check_schema.py 通过才允许迁移

**第一阶段第一件事——跑 check_schema.py（只读诊断）：**

输出：
- agent_db 是否错误存在 snapshot/product_cache 表
- ecommerce 是否存在上述各表
- 每张表是否缺列
- product_cache 是否有 `source_synced_at` 列
- seller_snapshot 总数、online 数、最新 `synced_at`
- sync_cursor、reconcile_temp 是否在正确库

不通过 → 不允许执行任何迁移。

### 门禁 2：Bootstrap done 或本地行数达标才允许切 local_first

双条件：
- Redis `sync:bootstrap:done` 为 true（快速判断）
- `SELECT COUNT(*) FROM seller_snapshot > 阈值`（真实判断）

不通过 → 不允许切 `PRODUCT_READ_MODE=local_first`。

### 门禁 3：RECONCILE_DRY_RUN 人工确认后才允许清理

- 默认 `RECONCILE_DRY_RUN=true`
- 输出格式：

```json
{
  "dry_run": true,
  "stale_in_local": 23,
  "stale_in_milvus": 15,
  "missing_in_milvus": 8,
  "would_delete_local": [...前100个ID],
  "would_delete_milvus": [...前100个ID]
}
```

- `would_delete_*` 列表最多 100 个 ID，完整结果写 agent_db 对账报告表
- 人工确认差异合理 → 设置 `RECONCILE_DRY_RUN=false` → 下次对账才执行
- 即使 dry_run=false，也分批执行并记录每批影响数量

**此开关控制所有清理动作：** 本地幽灵行标记、detail 清理、Milvus delete。

## 四阶段施工节奏

### 第一阶段：基础设施（不改变业务行为）

| 步骤 | 内容 | 产出 |
|------|------|------|
| 1.1 | 迁移目录拆分 → `migrations/agent/` + `migrations/product/` | 新目录结构 |
| 1.2 | 改造 `run_migrations.py` 按目录跑不同目标库 | 脚本 |
| 1.3 | 新增 004、005 migration | DDL 文件 |
| 1.4 | 编写并运行 `check_schema.py` | 诊断报告 |
| 1.5 | 处理旧迁移兼容（agent_db 中错误表不删，标记遗留） | 文档 |
| 1.6 | 创建 `local_product_pool.py` 单例 | 新文件 |
| 1.7 | 保留旧读逻辑，只加配置 env var 和本地连接能力 | 配置更新 |

**门禁：** check_schema.py 通过。

### 第二阶段：双轨验证

| 步骤 | 内容 | 产出 |
|------|------|------|
| 2.1 | 更新 docker-compose → sync-worker 补全 env var | 配置 |
| 2.2 | 启动 sync-worker，bootstrap 写入本地 snapshot | 本地数据 |
| 2.3 | 管理面板显示 cloud/local/Milvus 三方差异 | 可观测 |
| 2.4 | 连续跑几轮增量（300s）+ 一次 6h 对账 | 验证 |
| 2.5 | 验证 snapshot 行数、online 数、latest_update | 数据质量报告 |
| 2.6 | 验证 Milvus 数量差距在可解释范围 | 对比 |
| 2.7 | 业务仍可保持旧读模式（cloud_first），未切流 | — |

**门禁：** seller_snapshot 非空、online 数接近云端、Milvus 差距在阈值内。

### 第三阶段：切业务读路径

| 步骤 | 内容 | 风险 |
|------|------|------|
| 3.1 | ProductReadRepo 翻转（local_first 逻辑） | 中 |
| 3.2 | 先对非核心接口验证：`/products/search`、`/compare` | 低 |
| 3.3 | 再覆盖 chat tools：search_internal、get_stats、generate_negotiation | 低 |
| 3.4 | 改造 trend_collector → 读本地 | 低 |
| 3.5 | 改造 report_generator → 读本地 | 低 |
| 3.6 | 改造 admin.py → 主视图本地、source_db 云端诊断 | 低 |
| 3.7 | 改造 `/health` → 检查本地 + 添加 bootstrapping 状态 | 中 |
| 3.8 | 添加 readiness gate（启动检查） | 中 |

### 第四阶段：断网演练 + 清理

| 步骤 | 内容 |
|------|------|
| 4.1 | 临时使 `READONLY_DB_URL` 不可用 |
| 4.2 | 验证：商品详情/搜索/对比/话术/谈判/趋势热品仍可用 |
| 4.3 | 验证：管理面板显示 source_db 异常但本地服务 ok |
| 4.4 | 验证：`/health` 准确返回 ok/degraded/bootstrapping |
| 4.5 | 确认稳定 → 逐步清理旧路径（后续版本） |

## 对账 Dry-run 设计

### 开关

```
RECONCILE_DRY_RUN=true    # 默认：只报告差异，不删
RECONCILE_DRY_RUN=false   # 确认后才真正执行
```

### 输出格式

```json
{
  "dry_run": true,
  "stale_in_local": 23,
  "stale_in_milvus": 15,
  "missing_in_milvus": 8,
  "would_delete_local": [前100个ID],
  "would_delete_milvus": [前100个ID]
}
```

- `would_delete_*` 列表限制 100 个 ID，完整结果写入 agent_db 对账报告表
- `RECONCILE_DRY_RUN=false` 时也分批执行并记录每批影响数量

### 覆盖范围

此开关控制：本地幽灵行标记、detail 清理、Milvus delete。

## Bootstrap 启动保护

### 双条件判断

1. **快速判断：** Redis `sync:bootstrap:done == "true"`
2. **真实判断：** `SELECT COUNT(*) FROM seller_snapshot > 阈值`

两个都满足 → 跳过 bootstrap。

### 分布式锁

`sync:bootstrap:lock` 防双 worker 同时 bootstrap。

### 完成条件

seller/detail/sku 全量完成 → Milvus 初始化至少一轮 → 写 `sync:bootstrap:done`。

### 失败阈值

连续失败达阈值 → `sync:bootstrap:failed = true` → 停止重试 → 等人工处理。

## 回滚策略

### 最小回滚（只改配置，不动数据）

```
PRODUCT_READ_MODE=cloud_first
ALLOW_CLOUD_FALLBACK=true
SYNC_BOOTSTRAP_ON_EMPTY=false
```

重启 LangGraph。

### 禁止项

- 不要立刻删表、清库、重建 Milvus
- 不要 drop/truncate 任何表
- 先恢复服务，再分析数据

## 验收门槛

切到 `local_first` 前，至少满足：

1. seller_snapshot 非空，且 online 数量接近云端（差距在可解释范围内）
2. detail_snapshot、sku_snapshot 有合理数据量
3. product_cache 可过期或被同步删除
4. Milvus 数量与本地 online 差距在阈值内
5. 云端断开后核心业务接口不 503
6. `/health` 能准确区分 ok/degraded/bootstrapping
7. check_schema.py 输出无异常
8. Bootstrap done 或本地行数达标

---

**核心原则：** 每一步都可验证、可暂停、可回退。只要坚持双轨验证和配置切流，就能把底层改造的风险压到可控范围内。
