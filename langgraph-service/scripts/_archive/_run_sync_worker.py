from dotenv import load_dotenv
import os, sys
load_dotenv(r"C:\liangtao\opencode\Yewu\langgraph-service\.env")
sys.path.insert(0, r"C:\liangtao\opencode\Yewu\sync-worker")
from main import IncrementalSync
import asyncio
asyncio.run(IncrementalSync().run())