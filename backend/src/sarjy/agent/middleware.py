"""Middleware for Sarjy's agent: load the user's calendar and memory before the run, build the prompt for
each model call, and log tool calls and model failures."""

import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from langchain.agents.middleware import (
    ModelRequest,
    ModelResponse,
    before_agent,
    dynamic_prompt,
    wrap_model_call,
    wrap_tool_call,
)
from langchain.tools.tool_node import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Command

from sarjy.agent.context import SarjyContext
from sarjy.agent.prompt import build_prompt
from sarjy.agent.state import SarjyState
from sarjy.agent.tools import calendar_snapshot
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory
from sarjy.errors import is_rate_limited

logger = logging.getLogger(__name__)

profile_repository = ProfileRepository()


@before_agent(state_schema=SarjyState)
async def load_user(state: SarjyState, runtime: Runtime[SarjyContext]) -> dict:
    """Reads the calendar around today, and the memory when the caller did not give it."""
    context = runtime.context
    user_id = UUID(context.user_id)
    async with SessionFactory() as db:
        loaded = {"calendar": await calendar_snapshot(db, user_id, context.timezone)}
        if "memory" not in state:
            profile = await profile_repository.get_by_id(db, user_id)
            loaded["memory"] = profile.long_term_memory if profile else ""
    return loaded


@dynamic_prompt
def sarjy_prompt(request: ModelRequest) -> str:
    return build_prompt(
        request.state.get("memory", ""),
        request.state.get("summary", ""),
        request.runtime.context.channel,
        request.runtime.context.timezone,
        request.runtime.context.google_connected,
        request.state.get("calendar", ""),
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


@wrap_model_call
async def log_model_errors(
    request: ModelRequest, handler: Callable[[ModelRequest], Awaitable[ModelResponse]]
) -> ModelResponse:
    # Inside the fallback, so every model that fails is logged, even when the next one answers.
    try:
        return await handler(request)
    except Exception as error:
        model = getattr(request.model, "model_name", None) or getattr(request.model, "model", "")
        if is_rate_limited(error):
            logger.warning("[model] %s is rate limited: %s", model, error)
        else:
            logger.exception("[model] %s failed", model)
        raise
