import structlog
from langchain_core.messages import AIMessage
import json

from graph.state import AgentState
from lib.llm_client import LLMClient

logger = structlog.get_logger()
_llm = LLMClient()


async def summarize_node(state: AgentState) -> dict:
    messages = state.get("messages", [])

    openai_msgs = []
    for m in messages:
        role_map = {"system": "system", "human": "user", "ai": "assistant", "tool": "tool"}
        role = role_map.get(m.type, "user")
        msg: dict = {"role": role, "content": m.content or ""}

        if m.type == "ai" and hasattr(m, "tool_calls") and m.tool_calls:
            msg["content"] = m.content or None
            msg["tool_calls"] = []
            for tc in m.tool_calls:
                msg["tool_calls"].append({
                    "id": tc.get("id", ""),
                    "type": "function",
                    "function": {
                        "name": tc.get("name", ""),
                        "arguments": json.dumps(tc.get("args", {}), ensure_ascii=False),
                    },
                })

        if m.type == "tool":
            msg["content"] = (m.content or "")[:500]
            if hasattr(m, "tool_call_id"):
                msg["tool_call_id"] = m.tool_call_id
            if hasattr(m, "name"):
                msg["name"] = m.name

        openai_msgs.append(msg)

    openai_msgs.append({
        "role": "system",
        "content": (
            "你是电商选品谈判助手。基于工具查询结果回复用户。\n"
            "要求：商品信息按基础/价格佣金/销量/服务物流分组展示，数值格式化，所有字段直接呈现，主动询问是否需要统计数据或谈判话术。"
        ),
    })

    full_text = ""
    async for chunk in _llm.chat_stream(openai_msgs, scenario="summary"):
        if chunk["type"] == "token":
            full_text += chunk.get("content", "")
        elif chunk["type"] == "error":
            return {"messages": [AIMessage(content=f"回复生成失败: {chunk.get('message', '')}")]}

    return {"messages": [AIMessage(content=full_text)]}