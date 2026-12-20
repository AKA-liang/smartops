import structlog
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from lib.llm_client import LLMClient
from tools.registry import get_all_defs
import json

logger = structlog.get_logger()
_llm = LLMClient()


async def call_model(state: dict) -> dict:
    messages = state.get("messages", [])
    tools = get_all_defs() if get_all_defs() else None

    openai_messages = _convert_messages(messages)

    accumulated_text = ""
    tool_calls: list[dict] = []

    async for chunk in _llm.chat_stream(openai_messages, tools, scenario="tool_calling"):
        if chunk["type"] == "token":
            accumulated_text += chunk.get("content", "")
        elif chunk["type"] == "tool_calls":
            tool_calls = chunk.get("tool_calls", [])
        elif chunk["type"] == "error":
            return {"messages": [AIMessage(content=f"系统繁忙: {chunk.get('message', '')}")]}

    if tool_calls:
        return {"messages": [AIMessage(content=accumulated_text or "", tool_calls=tool_calls)]}

    return {"messages": [AIMessage(content=accumulated_text)]}


def _convert_messages(messages: list) -> list[dict]:
    openai_msgs = []
    for m in messages:
        role_map = {"system": "system", "human": "user", "ai": "assistant", "tool": "tool"}
        role = role_map.get(m.type, "user")
        msg: dict = {"role": role, "content": m.content or ""}

        if m.type == "ai" and hasattr(m, "tool_calls") and m.tool_calls:
            msg["content"] = m.content or None
            msg["tool_calls"] = []
            for tc in m.tool_calls:
                openai_tc = {
                    "id": tc.get("id", ""),
                    "type": "function",
                    "function": {
                        "name": tc.get("name", ""),
                        "arguments": json.dumps(tc.get("args", {}), ensure_ascii=False),
                    },
                }
                msg["tool_calls"].append(openai_tc)

        if m.type == "tool" and hasattr(m, "tool_call_id"):
            msg["tool_call_id"] = m.tool_call_id
            msg["name"] = getattr(m, "name", "")

        openai_msgs.append(msg)

    if not openai_msgs:
        return []
    if openai_msgs[0]["role"] != "system":
        from prompts.system import build_system_prompt
        openai_msgs.insert(0, {"role": "system", "content": build_system_prompt("purchaser")})

    return openai_msgs
