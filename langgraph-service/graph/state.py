from typing import Annotated, TypedDict, Literal
import operator
from langchain_core.messages import BaseMessage


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]
    user_id: str
    user_role: Literal["purchaser", "admin", "superadmin"]
    session_id: str
    circuit_breaker_open: bool
