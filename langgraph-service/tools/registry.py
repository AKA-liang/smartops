"""工具注册表 — 单例，线程安全"""

from __future__ import annotations

from typing import TypedDict, Any, Callable, Awaitable

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class ToolDefinition(TypedDict):
    name: str
    description: str
    parameters: dict
    handler: ToolHandler


class ToolResult(TypedDict):
    success: bool
    data: Any
    error: str | None


_registry: dict[str, ToolDefinition] = {}


def register(
    name: str,
    description: str,
    parameters: dict,
    handler: ToolHandler,
):
    _registry[name] = {
        "name": name,
        "description": description,
        "parameters": parameters,
        "handler": handler,
    }


def get_tool(name: str) -> ToolDefinition | None:
    return _registry.get(name)


def get_all_defs() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            },
        }
        for t in _registry.values()
    ]


def get_all_handlers() -> dict[str, ToolHandler]:
    return {t["name"]: t["handler"] for t in _registry.values()}
