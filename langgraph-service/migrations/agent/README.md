# Agent DB Migrations

作用于 `agent_db`（127.0.0.1:3308）。

## 遗留说明

如果之前 `run_migrations.py` 将 003_local_snapshot_tables.sql 错误跑进了 agent_db，
导致 agent_db 中存在 `seller_snapshot` / `detail_snapshot` / `sku_snapshot` 表：
- **不要删除这些表** — 保持现状
- 业务服务不会使用 agent_db 中的这些表
- 后续 product migrations 只影响 ecommerce 库
