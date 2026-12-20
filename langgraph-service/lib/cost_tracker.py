import os
import asyncio
import threading
import structlog
from datetime import datetime, timedelta

logger = structlog.get_logger()


class CostTracker:
    PRICING = {
        "doubao-seed-2-0-pro-260215": {"input": 3.2, "output": 16.0},
        "doubao-embedding-vision-251215": {"input": 0.7, "output": 0},
        "MiniMax-M2.7": {"input": 1.0, "output": 1.0},
    }

    DAILY_BUDGET_CNY = float(os.environ.get("DAILY_BUDGET_CNY", "100"))
    WARN_THRESHOLD = 0.8

    def __init__(self):
        self._daily_totals: dict[str, float] = {}
        self._warned = False
        self._reset_task: asyncio.Task | None = None

    def _start_daily_reset(self):
        if self._reset_task is None or self._reset_task.done():
            self._reset_task = asyncio.create_task(self._daily_reset_loop())

    async def _daily_reset_loop(self):
        while True:
            now = datetime.now()
            midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            sleep_seconds = (midnight - now).total_seconds()
            await asyncio.sleep(sleep_seconds)
            self._daily_totals.clear()
            self._warned = False
            logger.info("cost_tracker_daily_reset")

    def calculate(self, model: str, prompt_tokens: int, completion_tokens: int = 0) -> float:
        pricing = self.PRICING.get(model, {"input": 0.001, "output": 0.001})
        cost = (prompt_tokens * pricing["input"] + completion_tokens * pricing["output"]) / 1_000_000
        return round(cost, 6)

    def estimate_chars(self, text: str) -> int:
        """粗略估算 token 数：中文 ≈ 字符数×1.5，英文 ≈ 字符数/4"""
        chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        other_chars = len(text) - chinese_chars
        return int(chinese_chars * 1.5 + other_chars / 4)

    def track(self, model: str, prompt_tokens: int, completion_tokens: int = 0):
        cost = self.calculate(model, prompt_tokens, completion_tokens)
        date_key = "today"
        self._daily_totals[date_key] = self._daily_totals.get(date_key, 0) + cost

        if self._daily_totals[date_key] > self.DAILY_BUDGET_CNY * self.WARN_THRESHOLD and not self._warned:
            self._warned = True
            logger.warning(
                "budget_warning",
                daily_total=round(self._daily_totals[date_key], 4),
                budget=self.DAILY_BUDGET_CNY,
                percent=round(self._daily_totals[date_key] / self.DAILY_BUDGET_CNY * 100, 1),
            )

        logger.info("api_cost", model=model, tokens=prompt_tokens + completion_tokens, cost=cost)
        return cost

    @property
    def daily_total(self) -> float:
        return self._daily_totals.get("today", 0)

    @property
    def over_budget(self) -> bool:
        return self.daily_total >= self.DAILY_BUDGET_CNY


_cost_tracker: CostTracker | None = None
_cost_tracker_lock = threading.Lock()


def get_cost_tracker() -> CostTracker:
    global _cost_tracker
    if _cost_tracker is None:
        with _cost_tracker_lock:
            if _cost_tracker is None:
                _cost_tracker = CostTracker()
                _cost_tracker._start_daily_reset()
    return _cost_tracker
