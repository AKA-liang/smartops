"""
LLM-based semantic review engine for Douyin content compliance.
Detects violations that lexicon matching cannot catch (exaggerated claims,
medical efficacy, false advertising, etc.) and provides intelligent rewrites.
"""

import json
import structlog
import asyncio
from dataclasses import dataclass, field

from lib.llm_client import LLMClient
from prompts.douyin_rules import DOUYIN_REVIEW_PROMPT

logger = structlog.get_logger()


@dataclass
class LLMIssue:
    original: str       # the problematic text segment
    category: str       # violation category
    severity: str       # high / medium / low
    reason: str         # why it violates rules
    suggestion: str     # safe rewrite


@dataclass
class LLMReviewResult:
    has_violation: bool = False
    summary: str = ""
    issues: list[LLMIssue] = field(default_factory=list)


class SensitiveLLMReviewer:
    """LLM-based semantic content reviewer for Douyin platform rules."""

    def __init__(self):
        self._llm: LLMClient | None = None

    async def _get_client(self) -> LLMClient:
        if self._llm is None:
            self._llm = LLMClient()
            await self._llm._ensure_clients()
        return self._llm

    async def review(self, text: str) -> LLMReviewResult:
        """Send text to LLM for semantic compliance review."""
        if not text or len(text.strip()) < 2:
            return LLMReviewResult()

        client = await self._get_client()

        messages = [
            {"role": "system", "content": DOUYIN_REVIEW_PROMPT},
            {"role": "user", "content": f"请审查以下文本：\n\n{text}"},
        ]

        try:
            full_content = ""
            async for chunk in client.chat_stream(
                messages, tools=None, scenario="negotiation"
            ):
                if chunk["type"] == "token":
                    full_content += chunk.get("content", "")
                elif chunk["type"] == "done":
                    full_content = chunk.get("content", full_content)
                elif chunk["type"] == "error":
                    logger.warning("llm_review_error", error=chunk.get("message", ""))
                    return LLMReviewResult()

            return self._parse_response(full_content)
        except Exception as e:
            logger.error("llm_review_exception", error=str(e))
            return LLMReviewResult()

    def _parse_response(self, raw: str) -> LLMReviewResult:
        """Parse LLM JSON response into structured result."""
        try:
            # Strip markdown code fences if present
            content = raw.strip()
            if content.startswith("```"):
                lines = content.split("\n")
                content = "\n".join(lines[1:]) if len(lines) > 1 else content
                if content.endswith("```"):
                    content = content[:-3]

            data = json.loads(content)

            result = LLMReviewResult(
                has_violation=data.get("has_violation", False),
                summary=data.get("summary", ""),
            )

            for issue_data in data.get("issues", []):
                result.issues.append(LLMIssue(
                    original=issue_data.get("original", ""),
                    category=issue_data.get("category", ""),
                    severity=issue_data.get("severity", "low"),
                    reason=issue_data.get("reason", ""),
                    suggestion=issue_data.get("suggestion", ""),
                ))

            return result
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.warning("llm_parse_error", error=str(e), raw=raw[:200])
            return LLMReviewResult()


async def close(self):
    if self._llm:
        await self._llm.close()


# Singleton
_reviewer: SensitiveLLMReviewer | None = None
_reviewer_lock = asyncio.Lock()


async def get_llm_reviewer() -> SensitiveLLMReviewer:
    global _reviewer
    if _reviewer is None:
        async with _reviewer_lock:
            if _reviewer is None:
                _reviewer = SensitiveLLMReviewer()
    return _reviewer
