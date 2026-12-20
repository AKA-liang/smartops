"""日志归档：将 90 天前的日志从 MySQL 迁移到 JSON 文件"""
import os
import sys
import json
import re
import asyncio
import aiomysql
from datetime import datetime, timedelta

KEEP_DAYS = 90
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "logs")
AGENT_DB_URL = os.environ.get("AGENT_DB_URL", "mysql://agent:agent_pass@127.0.0.1:3308/agent_db")

TABLES = [
    {"name": "SqlQueryLog", "col": "createdAt"},
    {"name": "MilvusOpLog", "col": "createdAt"},
    {"name": "ModuleCallLog", "col": "createdAt"},
    {"name": "UserActivityLog", "col": "createdAt"},
]


def parse_url(url: str) -> dict:
    from urllib.parse import urlparse, unquote
    u = urlparse(url)
    return {
        "host": u.hostname or "localhost",
        "port": u.port or 3306,
        "user": unquote(u.username) if u.username else "",
        "password": unquote(u.password) if u.password else "",
        "db": u.path.lstrip("/"),
    }


async def archive_table(pool: aiomysql.Pool, table: str, date_col: str, cutoff: str, date_str: str):
    """导出并删除一张表的过期数据。
    表名和列名通过 f-string 拼入 SQL，但已被上方的 re.match 校验，
    且 TABLES 常量是硬编码的受信数据，不存在注入风险。"""
    if not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', table):
        raise ValueError(f"Invalid table name: {table}")
    if not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', date_col):
        raise ValueError(f"Invalid column name: {date_col}")
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(f"SELECT COUNT(*) AS c FROM `{table}` WHERE {date_col} < %s", (cutoff,))
            row = await cur.fetchone()
            count = row["c"] if row else 0
            if count == 0:
                print(f"  {table}: 0 rows to archive")
                return

            await cur.execute(f"SELECT * FROM `{table}` WHERE {date_col} < %s ORDER BY {date_col} LIMIT 5000", (cutoff,))
            rows = await cur.fetchall()

        if not rows:
            return

        output_file = os.path.join(OUTPUT_DIR, f"{table}_{date_str}.json")
        os.makedirs(OUTPUT_DIR, exist_ok=True)

        existing = []
        if os.path.exists(output_file):
            with open(output_file, "r", encoding="utf-8") as f:
                existing = json.load(f)

        for r in rows:
            if isinstance(r.get(date_col), datetime):
                r[date_col] = r[date_col].isoformat()
            if "id" in r:
                r["id"] = str(r["id"])
            if "userId" in r and r["userId"]:
                r["userId"] = str(r["userId"])
        existing.extend(rows)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, default=str)

        ids = [r["id"] for r in rows]
        placeholders = ",".join(["%s"] * len(ids))
        async with conn.cursor() as cur:
            await cur.execute(f"DELETE FROM `{table}` WHERE id IN ({placeholders})", tuple(ids))

        print(f"  {table}: archived {len(rows)} rows → {output_file}")


async def main():
    cutoff = (datetime.now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    date_str = datetime.now().strftime("%Y%m%d")

    parsed = parse_url(AGENT_DB_URL)
    pool = await aiomysql.create_pool(
        host=parsed["host"], port=parsed["port"],
        user=parsed["user"], password=parsed["password"],
        db=parsed["db"], minsize=1, maxsize=3, autocommit=True,
    )

    print(f"Archiving logs older than {cutoff} (keep {KEEP_DAYS} days)")
    for t in TABLES:
        await archive_table(pool, t["name"], t["col"], cutoff, date_str)

    pool.close()
    await pool.wait_closed()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
