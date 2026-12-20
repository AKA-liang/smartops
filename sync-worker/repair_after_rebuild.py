"""Repair sync state after a Milvus collection rebuild.

This is a one-shot maintenance entrypoint:
1. Refresh local seller_snapshot from the cloud source.
2. Run non-dry-run full reconcile against the active Milvus collection.
3. Advance the incremental cursor to the latest cloud source row.
"""

import asyncio
import json
import os
from datetime import datetime

os.environ["SYNC_BOOTSTRAP_ON_EMPTY"] = "false"
os.environ["RECONCILE_DRY_RUN"] = "false"

from main import IncrementalSync  # noqa: E402


async def main():
    worker = IncrementalSync()
    await worker._init_clients()
    try:
        if os.environ.get("REPAIR_REFRESH_SNAPSHOT", "true").lower() == "true":
            seller_rows = await worker._sync_seller_snapshot()
            print(json.dumps({"event": "seller_snapshot_refreshed", "rows": seller_rows}), flush=True)
        else:
            print(json.dumps({"event": "seller_snapshot_refresh_skipped"}), flush=True)

        if not await worker._full_reconcile():
            raise RuntimeError("Reconciliation incomplete, leaving cursor unchanged")
        print(json.dumps({"event": "full_reconcile_invoked"}), flush=True)

        async with worker._db_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT update_time, id FROM regimental_activity_seller "
                    "ORDER BY update_time DESC, id DESC LIMIT 1"
                )
                row = await cur.fetchone()

        if row:
            cursor_ts = row[0]
            cursor_id = int(row[1])
            if isinstance(cursor_ts, datetime):
                cursor_ts = cursor_ts.strftime("%Y-%m-%d %H:%M:%S")
            else:
                cursor_ts = str(cursor_ts)
            await worker._save_cursor({"ts": cursor_ts, "id": str(cursor_id)})
            print(
                json.dumps({"event": "cursor_advanced", "ts": cursor_ts, "id": cursor_id}),
                flush=True,
            )
    finally:
        await worker._close()


if __name__ == "__main__":
    asyncio.run(main())
