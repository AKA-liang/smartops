# 数据同步 — 快速参考

> 📖 **完整手册请查看**: [SYNC_STRATEGY.md](../doc/SYNC_STRATEGY.md)

## 快速命令

```bash
# 启动增量同步
cd langgraph-service && .venv\Scripts\python.exe scripts\run_sync.py

# 查看同步状态
docker exec yewu-redis-1 redis-cli GET sync:stats

# 检查覆盖度
.venv\Scripts\python.exe scripts\check_sync.py

# 全量补全（20线程）
.venv\Scripts\python.exe scripts\sync_online.py 20

# 清理脏数据
.venv\Scripts\python.exe scripts\sync_cleanup.py --dry-run  # 预览
.venv\Scripts\python.exe scripts\sync_cleanup.py             # 执行
```
