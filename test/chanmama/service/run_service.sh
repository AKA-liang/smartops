#!/usr/bin/env bash
# 蝉妈妈同步服务 — 启动脚本
# 用法: bash run_service.sh
#
# 默认每天 5:00（北京时间）自动同步前一日品类热销榜。
# POST http://127.0.0.1:8900/sync/product-rank 可手动触发。

set -e
cd "$(dirname "$0")"

# 依赖
pip install -q sqlalchemy pymysql fastapi uvicorn apscheduler

# 启动 FastAPI（uvicorn 在启动时自动注册 APScheduler）
python -c "
from service.sync import ChanmamaSyncService
svc = ChanmamaSyncService()
svc.init_db()
print('数据库表已就绪')
"

exec uvicorn service.server:app --host 127.0.0.1 --port ${CHANMAMA_PORT:-8900}
