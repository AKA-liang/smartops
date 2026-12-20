from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import ToolMessage
import asyncio
import os
import structlog
import time as _time

import tools.search_internal
import tools.get_stats
import tools.generate_negotiation

from graph.state import AgentState
from nodes.guard import guard_node
from nodes.call_model import call_model
from nodes.summarize import summarize_node
from tools.registry import get_tool

logger = structlog.get_logger()


async def tool_executor(state: AgentState) -> dict:
    messages = state["messages"]
    if not messages:
        return {"messages": []}

    last = messages[-1]
    tool_calls = getattr(last, "tool_calls", None)
    if not tool_calls:
        return {"messages": []}

    tool_messages = []
    pairs = []  # (tool_call, task_or_None, tool_call_index)

    for i, tc in enumerate(tool_calls):
        tool_def = get_tool(tc["name"])
        if tool_def:
            pairs.append((tc, _exec_tool(tc, tool_def, state), i))
        else:
            pairs.append((tc, None, i))

    if pairs:
        tasks = [task for _, task, _ in pairs if task is not None]
        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []
        result_idx = 0
        for tc, task, idx in pairs:
            if task is None:
                tool_messages.append(ToolMessage(
                    content=f"未知工具: {tc.get('name', 'unknown')}",
                    tool_call_id=tc.get("id", f"call_{idx}"),
                    name=tc.get("name", "unknown"),
                ))
            else:
                result = results[result_idx]
                result_idx += 1
                if isinstance(result, Exception):
                    tool_messages.append(ToolMessage(
                        content=f"工具执行失败: {str(result)}",
                        tool_call_id=tc.get("id", f"call_{idx}"),
                        name=tc.get("name", "unknown"),
                    ))
                else:
                    summary = str(result)
                    if len(summary) > 2000:
                        summary = summary[:2000] + "...(truncated)"
                    tool_messages.append(ToolMessage(
                        content=summary,
                        tool_call_id=tc.get("id", f"call_{idx}"),
                        name=tc.get("name", "unknown"),
                    ))

    return {"messages": tool_messages}


async def _exec_tool(tc: dict, tool_def, state: dict) -> dict:
    import json as _json

    try:
        if isinstance(tc, dict) and "args" in tc:
            args = tc["args"]
        elif isinstance(tc, dict):
            args = _json.loads(tc.get("function", {}).get("arguments", "{}"))
        else:
            args = {}
    except (_json.JSONDecodeError, TypeError, KeyError):
        args = {}

    if isinstance(args, str):
        try:
            args = _json.loads(args)
        except _json.JSONDecodeError:
            args = {}

    args["_viewer_role"] = state.get("user_role", "purchaser")
    args["_user_id"] = state.get("user_id", "")

    result = await tool_def["handler"](args)

    asyncio.ensure_future(_log_tool(
        user_id=state.get("user_id", ""),
        tool_name=tc.get("name", ""),
        input_str=str(args)[:500],
    ))

    return result


async def _log_tool(user_id: str, tool_name: str, input_str: str):
    from lib.module_logger import log_module_call
    await log_module_call(user_id=user_id, module="chat", action="tool_exec", tool_name=tool_name, input_preview=input_str)


def _route_after_llm(state: AgentState) -> str:
    messages = state["messages"]
    if not messages:
        return END
    last = messages[-1]
    if hasattr(last, "tool_calls") and last.tool_calls:
        return "tools"
    return END


def _build_graph_structure(builder: StateGraph):
    builder.add_node("guard", guard_node)
    builder.add_node("call_model", call_model)
    builder.add_node("tools", tool_executor)
    builder.add_node("summarize", summarize_node)

    builder.set_entry_point("guard")
    builder.add_edge("guard", "call_model")
    builder.add_conditional_edges("call_model", _route_after_llm, {
        "tools": "tools", END: END,
    })
    builder.add_edge("tools", "call_model")
    builder.add_edge("summarize", END)


def build_graph():
    builder = StateGraph(AgentState)
    _build_graph_structure(builder)
    return builder.compile(checkpointer=MemorySaver())


_graph = None


async def async_get_graph():
    """Get or build the graph with async checkpointer initialization.
    When CHECKPOINTER=db is set in environment, uses MySQL-backed persistence.
    Otherwise falls back to in-memory MemorySaver."""
    global _graph
    if _graph is not None:
        return _graph

    checkpointer_type = os.environ.get("CHECKPOINTER", "memory")
    if checkpointer_type == "db":
        from lib.mysql_checkpointer import get_checkpointer
        checkpointer = await get_checkpointer()
        builder = StateGraph(AgentState)
        _build_graph_structure(builder)
        _graph = builder.compile(checkpointer=checkpointer)
    else:
        _graph = build_graph()
    return _graph


def get_tool_defs() -> list[dict]:
    from tools.registry import get_all_defs
    return get_all_defs()
