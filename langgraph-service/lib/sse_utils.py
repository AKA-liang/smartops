import json
import structlog
from fastapi.responses import StreamingResponse

logger = structlog.get_logger()


def sse_event(event: str, data: dict | None = None) -> str:
    """Format a Server-Sent Event line."""
    payload = json.dumps(data or {}, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def sse_error(message: str) -> str:
    return sse_event("error", {"message": message})


def sse_done(data: dict | None = None) -> str:
    return sse_event("done", data)


def sse_token(content: str) -> str:
    return sse_event("token", {"content": content})


def sse_response(generator, headers: dict | None = None):
    """Wrap a streaming generator in a StreamingResponse with SSE headers."""
    default_headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    if headers:
        default_headers.update(headers)
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers=default_headers,
    )
