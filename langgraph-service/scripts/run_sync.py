"""Run sync-worker directly on host (no Docker needed)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sync-worker"))
from main import IncrementalSync
import asyncio

if __name__ == "__main__":
    worker = IncrementalSync()
    try:
        asyncio.run(worker.run())
    except KeyboardInterrupt:
        print("Shutting down...")
