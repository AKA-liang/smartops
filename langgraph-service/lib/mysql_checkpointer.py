import json
import asyncio
import structlog
from langgraph.checkpoint.base import BaseCheckpointSaver, CheckpointTuple
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

logger = structlog.get_logger()


class AgentDBCheckpointer(BaseCheckpointSaver):
    """LangGraph checkpoint saver backed by agent_db MySQL."""

    serde = JsonPlusSerializer()

    def __init__(self):
        super().__init__()
        self._pool = None

    async def _ensure_table(self):
        pool = await self._get_pool()
        await pool.execute("""
            CREATE TABLE IF NOT EXISTS LangGraphCheckpoints (
                thread_id VARCHAR(128) NOT NULL,
                checkpoint_ns VARCHAR(256) NOT NULL DEFAULT '',
                checkpoint_id VARCHAR(128) NOT NULL,
                parent_checkpoint_id VARCHAR(128),
                type VARCHAR(32),
                checkpoint LONGBLOB NOT NULL,
                metadata LONGBLOB,
                metadata_type VARCHAR(32) DEFAULT 'msgpack',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        try:
            await pool.execute(
                "ALTER TABLE LangGraphCheckpoints "
                "ADD COLUMN metadata_type VARCHAR(32) DEFAULT 'msgpack' AFTER metadata"
            )
        except Exception as e:
            if "Duplicate column" not in str(e) and "1060" not in str(e):
                raise

    async def _get_pool(self):
        if self._pool is None:
            from lib.agent_pool import get_agent_pool
            self._pool = await get_agent_pool()
        return self._pool

    async def aget_tuple(self, config):
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"].get("checkpoint_id")

        pool = await self._get_pool()

        if checkpoint_id:
            rows = await pool.query(
                "SELECT thread_id, checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata, metadata_type "
                "FROM LangGraphCheckpoints WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s",
                (thread_id, checkpoint_ns, checkpoint_id),
            )
        else:
            rows = await pool.query(
                "SELECT thread_id, checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata, metadata_type "
                "FROM LangGraphCheckpoints WHERE thread_id = %s AND checkpoint_ns = %s "
                "ORDER BY checkpoint_id DESC LIMIT 1",
                (thread_id, checkpoint_ns),
            )

        if not rows or not rows[0]:
            return None

        row = rows[0]
        checkpoint_bytes = row["checkpoint"]
        if isinstance(checkpoint_bytes, str):
            checkpoint_bytes = checkpoint_bytes.encode("utf-8")
        metadata_bytes = row.get("metadata")
        if isinstance(metadata_bytes, str):
            metadata_bytes = metadata_bytes.encode("utf-8")

        return CheckpointTuple(
            config={
                "configurable": {
                    "thread_id": row["thread_id"],
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": row["checkpoint_id"],
                }
            },
            checkpoint=self.serde.loads_typed((row.get("type") or "msgpack", checkpoint_bytes)),
            metadata=self.serde.loads_typed((row.get("metadata_type") or "msgpack", metadata_bytes or b"\x80")),
            parent_config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": row["parent_checkpoint_id"],
                }
            } if row.get("parent_checkpoint_id") else None,
            pending_writes=[],
        )

    async def aput(self, config, checkpoint, metadata, new_versions):
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = checkpoint["id"]
        parent_checkpoint_id = checkpoint.get("parent_checkpoint_id")

        pool = await self._get_pool()
        checkpoint_type, checkpoint_blob = self.serde.dumps_typed(checkpoint)
        metadata_type, metadata_blob = self.serde.dumps_typed(metadata or {})

        await pool.execute(
            "INSERT INTO LangGraphCheckpoints (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata, metadata_type) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE parent_checkpoint_id = VALUES(parent_checkpoint_id), "
            "type = VALUES(type), checkpoint = VALUES(checkpoint), "
            "metadata = VALUES(metadata), metadata_type = VALUES(metadata_type)",
            (
                thread_id,
                checkpoint_ns,
                checkpoint_id,
                parent_checkpoint_id,
                checkpoint_type,
                checkpoint_blob,
                metadata_blob,
                metadata_type,
            ),
        )

    async def aput_writes(self, config, writes, task_id):
        """Pending writes are intentionally not persisted.
        The current Chat Agent graph (guard→call_model→tools→summarize)
        completes each invocation synchronously without interleaved writes
        between successive `astream()` calls. If future graphs add
        human-in-the-loop or multi-step interrupts, this must be implemented
        (see langgraph.checkpoint.base.BaseCheckpointSaver.aput_writes)."""
        pass

    def get_next_version(self, current, channel):
        if isinstance(current, str):
            raise NotImplementedError
        if current is None:
            return 1
        return current + 1


_checkpointer: AgentDBCheckpointer | None = None
_checkpointer_lock = asyncio.Lock()


async def get_checkpointer() -> AgentDBCheckpointer:
    global _checkpointer
    if _checkpointer is None:
        async with _checkpointer_lock:
            if _checkpointer is None:
                _checkpointer = AgentDBCheckpointer()
                await _checkpointer._ensure_table()
                logger.info("agent_db_checkpointer_ready")
    return _checkpointer
