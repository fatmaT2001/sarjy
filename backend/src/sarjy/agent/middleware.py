"""Middleware for Sarjy's agent: load the user's memory before the run, build the prompt for
each model call, and log tool calls."""

import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from langchain.agents.middleware import ModelRequest, before_agent, dynamic_prompt, wrap_tool_call
from langchain.tools.tool_node import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Command

from sarjy.agent.context import SarjyContext
from sarjy.agent.prompt import build_prompt
from sarjy.agent.state import SarjyState
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory

logger = logging.getLogger(__name__)

profile_repository = ProfileRepository()


@before_agent(state_schema=SarjyState)
async def load_memory(state: SarjyState, runtime: Runtime[SarjyContext]) -> dict:
    # Read every run: a voice call can last many turns, and the memory may change in any of them.
    async with SessionFactory() as db:
        profile = await profile_repository.get_by_id(db, UUID(runtime.context.user_id))
    return {"memory": profile.long_term_memory if profile else ""}


@dynamic_prompt
def sarjy_prompt(request: ModelRequest) -> str:
    return build_prompt(
        request.state.get("memory", ""),
        request.state.get("summary", ""),
        request.runtime.context.channel,
    )


@wrap_tool_call
async def monitor_tool(
    request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]
) -> ToolMessage | Command:
    name = request.tool_call["name"]
    logger.info("[tool] %s started", name)
    try:
        result = await handler(request)
    except Exception:
        logger.exception("[tool] %s failed", name)
        raise
    logger.info("[tool] %s done", name)
    return result
