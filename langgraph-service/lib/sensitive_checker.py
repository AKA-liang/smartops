import os
import asyncio
from pathlib import Path
from collections import defaultdict, deque
from dataclasses import dataclass, field

# ── File → Category & Risk Level ──────────────────────────────────────────

_FILE_CATEGORY_MAP = {
    "政治类型.txt": ("政治敏感", "high"),
    "暴恐词库.txt": ("暴恐违禁", "high"),
    "色情词库.txt": ("色情违禁", "high"),
    "色情类型.txt": ("色情违禁", "high"),
    "涉枪涉爆.txt": ("涉枪涉爆", "high"),
    "反动词库.txt": ("反动言论", "high"),
    "非法网址.txt": ("非法网址", "high"),
    "贪腐词库.txt": ("贪腐相关", "medium"),
    "民生词库.txt": ("民生敏感", "medium"),
    "GFW补充词库.txt": ("GFW补充", "medium"),
    "零时-Tencent.txt": ("临时补充", "medium"),
    "网易前端过滤敏感词库.txt": ("通用过滤", "medium"),
    "广告类型.txt": ("广告违禁", "low"),
    "COVID-19词库.txt": ("疫情相关", "low"),
    "补充词库.txt": ("补充词库", "low"),
    "其他词库.txt": ("其他", "low"),
    "新思想启蒙.txt": ("其他", "low"),
}

_RISK_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass
class SensitiveMatch:
    keyword: str
    category: str
    level: str
    start: int
    end: int


@dataclass
class CensorResult:
    text: str
    matches: list = field(default_factory=list)

    @property
    def has_sensitive(self) -> bool:
        return len(self.matches) > 0

    @property
    def stats(self) -> dict:
        s = {"high": 0, "medium": 0, "low": 0}
        for m in self.matches:
            s[m.level] += 1
        return s


# ── Aho-Corasick Automaton ────────────────────────────────────────────────

class _ACNode:
    __slots__ = ("children", "fail", "output")

    def __init__(self):
        self.children: dict = {}
        self.fail = None
        self.output: list = []  # (keyword, category, level)


class SensitiveChecker:
    """Aho-Corasick based sensitive word checker."""

    def __init__(self, lexicon_dir: str | None = None):
        if lexicon_dir is None:
            lexicon_dir = os.path.join(os.path.dirname(__file__), "..", "lexicon")
        self._lexicon_dir = Path(lexicon_dir)
        self._root = _ACNode()
        self._word_count = 0
        self._ready = False

    def build(self):
        """Load all lexicon files and build the AC automaton."""
        seen: set = set()
        self._root = _ACNode()
        self._word_count = 0

        for filepath in self._lexicon_dir.glob("*.txt"):
            category, level = _FILE_CATEGORY_MAP.get(filepath.name, ("其他", "low"))
            try:
                with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        word = line.strip()
                        if not word or len(word) < 1:
                            continue
                        if len(word) <= 2 and word.isascii():
                            continue
                        if word in seen:
                            continue
                        seen.add(word)
                        self._insert(word, category, level)
                        self._word_count += 1
            except Exception:
                pass

        self._build_failure_links()
        self._ready = True

    def _insert(self, word: str, category: str, level: str):
        node = self._root
        for ch in word:
            if ch not in node.children:
                node.children[ch] = _ACNode()
            node = node.children[ch]
        node.output.append((word, category, level))

    def _build_failure_links(self):
        queue = deque()

        for ch, child in self._root.children.items():
            child.fail = self._root
            queue.append(child)

        while queue:
            current = queue.popleft()
            for ch, child in current.children.items():
                queue.append(child)
                fail = current.fail
                while fail is not None and ch not in fail.children:
                    fail = fail.fail
                child.fail = fail.children[ch] if fail else self._root
                if child.fail:
                    child.output.extend(child.fail.output)

    def check(self, text: str) -> CensorResult:
        """Scan text and return all sensitive matches."""
        if not self._ready:
            self.build()

        result = CensorResult(text=text)
        node = self._root

        for i, ch in enumerate(text):
            while node is not None and ch not in node.children:
                node = node.fail
            if node is None:
                node = self._root
                continue

            node = node.children[ch]

            for keyword, category, level in node.output:
                end = i + 1
                start = end - len(keyword)
                result.matches.append(
                    SensitiveMatch(
                        keyword=keyword,
                        category=category,
                        level=level,
                        start=start,
                        end=end,
                    )
                )

        result.matches = _deduplicate_matches(result.matches)
        return result

    def replace(self, text: str, replacement: str = "*") -> str:
        """Replace all sensitive words with the given character."""
        result = self.check(text)
        if not result.has_sensitive:
            return text

        chars = list(text)
        for m in result.matches:
            for i in range(m.start, m.end):
                chars[i] = replacement
        return "".join(chars)

    @property
    def word_count(self) -> int:
        return self._word_count


# ── Helpers ───────────────────────────────────────────────────────────────

def _deduplicate_matches(matches: list) -> list:
    if not matches:
        return []

    matches.sort(key=lambda m: (m.start, -(m.end - m.start), _RISK_ORDER.get(m.level, 99)))

    kept = []
    for m in matches:
        covered = any(k.start <= m.start and k.end >= m.end for k in kept)
        if not covered:
            kept.append(m)

    return kept


# ── Singleton ─────────────────────────────────────────────────────────────

_checker: SensitiveChecker | None = None
_checker_lock = asyncio.Lock()


async def get_checker() -> SensitiveChecker:
    global _checker
    if _checker is None:
        async with _checker_lock:
            if _checker is None:
                _checker = SensitiveChecker()
                _checker.build()
    return _checker
