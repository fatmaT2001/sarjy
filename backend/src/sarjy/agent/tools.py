from uuid import UUID

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from sarjy.agent.context import SarjyContext
from sarjy.data.repositories.profiles import ProfileRepository
from sarjy.data.session import SessionFactory

profile_repository = ProfileRepository()


@tool
async def update_memory(memory: str, runtime: ToolRuntime[SarjyContext]) -> Command:
    """Save what you know about the user so you remember it in future conversations. Pass the
    user's whole memory as it should be after the change: the current memory with a new fact
    added, a fact corrected, or a fact removed. It replaces the old memory completely."""
    async with SessionFactory() as db:
        await profile_repository.update_memory(db, UUID(runtime.context.user_id), memory)
    # The prompt is rebuilt from state on the next model call, so it sees the new memory at once.
    return Command(
        update={
            "memory": memory,
            "messages": [ToolMessage("Saved.", tool_call_id=runtime.tool_call_id)],
        }
    )
