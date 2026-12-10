"""The conversation's running summary: old messages fold into it, so the agent gets the summary
plus the recent messages instead of the whole conversation."""

import logging
from uuid import UUID

from sarjy.agent.models import chat_model
from sarjy.data.models import Conversation
from sarjy.data.repositories.conversations import ConversationRepository
from sarjy.data.repositories.messages import MessageRepository
from sarjy.data.session import SessionFactory

logger = logging.getLogger(__name__)

conversation_repository = ConversationRepository()
message_repository = MessageRepository()

# Past this many messages after the summary, all but the most recent ones go into it.
SUMMARIZE_AFTER = 20
KEEP_RECENT = 10


async def summarize_old_messages(conversation_id: UUID) -> tuple[str, int] | None:
    """Folds the old messages into the summary. Returns the new summary and how many of the
    oldest messages it now covers, or None when nothing was folded."""
    async with SessionFactory() as db:
        conversation = await db.get(Conversation, conversation_id)
        if conversation is None:
            return None
        rows = await message_repository.list_after(
            db, conversation_id, conversation.summarized_until
        )
    if len(rows) <= SUMMARIZE_AFTER:
        return None
    old = rows[:-KEEP_RECENT]
    transcript = "\n".join(f"{row.role}: {row.content}" for row in old)
    try:
        response = await chat_model.ainvoke(
            "Update the running summary of a conversation between a user and Sarjy, their voice "
            "assistant. Keep what matters for continuing it: topics, decisions, open questions, "
            "and what Sarjy did. Write a few short sentences in English.\n\n"
            f"Summary so far:\n{conversation.summary or 'None yet.'}\n\n"
            f"Newer messages:\n{transcript}"
        )
    except Exception:
        # The next check tries again.
        logger.exception("[summary] failed")
        return None
    summary = response.text.strip()
    async with SessionFactory() as db:
        await conversation_repository.update_summary(
            db, conversation_id, summary, old[-1].created_at
        )
    logger.info("[summary] folded %d messages into the summary", len(old))
    return summary, len(old)
