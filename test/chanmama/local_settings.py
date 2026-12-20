"""Local configuration for the standalone Chanmama experiments."""
import json
import os


def session_cookies():
    raw = os.getenv("CHANMAMA_COOKIES", "")
    try:
        values = json.loads(raw)
    except json.JSONDecodeError:
        values = None
    if not isinstance(values, dict) or not values or not all(
        isinstance(key, str) and key and isinstance(value, str) for key, value in values.items()
    ):
        raise SystemExit("请将 CHANMAMA_COOKIES 设置为已授权的 Cookie 名称和值组成的 JSON 对象。")
    return values


def browser_cookies():
    return [
        {"name": key, "value": value, "domain": ".chanmama.com", "path": "/"}
        for key, value in session_cookies().items()
    ]


def client_identifiers():
    return {
        name: value
        for name, variable in (
            ("x-client-hash", "CHANMAMA_CLIENT_HASH"),
            ("x-client-id", "CHANMAMA_CLIENT_ID"),
        )
        if (value := os.getenv(variable))
    }
