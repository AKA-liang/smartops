from fastapi import APIRouter
from pydantic import BaseModel
from lib.sensitive_checker import get_checker
from lib.sensitive_llm import get_llm_reviewer

router = APIRouter()


class CensorRequest(BaseModel):
    text: str
    mode: str = "full"
    user_id: str = "anonymous"


@router.post("/censor")
async def censor_text(req: CensorRequest):
    """Dual-engine content review: AC automaton + LLM semantic analysis."""
    result = {"mode": req.mode, "word_lib_size": 0, "has_violation": False}

    if req.mode in ("lexicon", "full"):
        checker = await get_checker()
        lex_result = checker.check(req.text)
        result["word_lib_size"] = checker.word_count
        result["lexicon"] = {
            "has_sensitive": lex_result.has_sensitive,
            "stats": lex_result.stats,
            "word_count": len(lex_result.matches),
            "matches": [
                {
                    "keyword": m.keyword,
                    "category": m.category,
                    "level": m.level,
                    "start": m.start,
                    "end": m.end,
                }
                for m in lex_result.matches
            ],
        }
        if lex_result.has_sensitive:
            result["has_violation"] = True

    if req.mode in ("llm", "full"):
        reviewer = await get_llm_reviewer()
        llm_result = await reviewer.review(req.text)
        result["llm"] = {
            "has_violation": llm_result.has_violation,
            "summary": llm_result.summary,
            "issue_count": len(llm_result.issues),
            "issues": [
                {
                    "original": i.original,
                    "category": i.category,
                    "severity": i.severity,
                    "reason": i.reason,
                    "suggestion": i.suggestion,
                }
                for i in llm_result.issues
            ],
        }
        if llm_result.has_violation:
            result["has_violation"] = True

    return result
