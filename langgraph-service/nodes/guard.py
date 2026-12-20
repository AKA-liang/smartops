import structlog
from langchain_core.messages import SystemMessage

from graph.state import AgentState
from prompts.system import build_system_prompt

logger = structlog.get_logger()


async def guard_node(state: AgentState) -> dict:
    system_content = build_system_prompt(state.get("user_role", "purchaser"))
    system_msg = SystemMessage(content=system_content)

    existing = state.get("messages", [])
    return {"messages": [system_msg] + [m for m in existing if not isinstance(m, SystemMessage)]}
