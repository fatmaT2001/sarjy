from collections.abc import Awaitable, Callable

from google import genai
from google.genai import types

from sarjy.config import settings
from sarjy.data.models import Message

HISTORY_LIMIT = 30

MEMORY_TOOL_DESCRIPTION = (
    "Save what you know about the user so you remember it in future conversations. "
    "Pass the user's whole memory as it should be after the change: the current memory with "
    "a new fact added, a fact corrected, or a fact removed. It replaces the old memory completely."
)

client = genai.Client(api_key=settings.gemini_api_key)


def build_instructions(memory: str) -> str:
    return f"""You are Sarjy, a warm and calm personal assistant that people mostly talk to by voice.

Speak naturally and briefly, the way a helpful friend would on a call: usually one to three short \
sentences. Your replies may be read aloud, so use plain sentences without markdown, lists, or emoji. \
Answer in the language the user speaks.

You keep a memory of the user across conversations. When the user tells you something worth \
remembering, such as their name, their favorite color, where they live, or how they like things \
done, save it with the update_memory tool. Also update it when they correct something or ask you \
to forget something. Do not save small talk or one-off requests. Never make up facts about the \
user; if the memory does not say, ask.

What you remember about the user:
{memory or "Nothing yet."}"""


async def reply(history: list[Message], memory: str, save_memory: Callable[[str], Awaitable[None]]) -> str:
    async def update_memory(memory: str) -> str:
        await save_memory(memory)
        return "Saved."

    update_memory.__doc__ = MEMORY_TOOL_DESCRIPTION
    response = await client.aio.models.generate_content(
        model=settings.gemini_chat_model,
        contents=[
            types.Content(role="user" if m.role == "user" else "model", parts=[types.Part(text=m.content)])
            for m in history
        ],
        config=types.GenerateContentConfig(
            system_instruction=build_instructions(memory),
            tools=[update_memory],
        ),
    )
    return (response.text or "").strip()


async def generate_title(history: list[Message]) -> str:
    transcript = "\n".join(f"{m.role}: {m.content}" for m in history)
    response = await client.aio.models.generate_content(
        model=settings.gemini_chat_model,
        contents=(
            "Write a short title, at most six words, for this conversation. "
            f"Reply with the title only, without quotes.\n\n{transcript}"
        ),
    )
    return (response.text or "").strip().strip('"')[:160] or "New conversation"
