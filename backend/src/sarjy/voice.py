import json
from uuid import UUID, uuid4

from livekit import api

from sarjy.config import settings

AGENT_NAME = "sarjy"


def create_voice_token(user_id: UUID, conversation_id: UUID) -> dict[str, str]:
    """Admit the user to a fresh room for this conversation and dispatch the voice agent into it."""
    room = f"sarjy-{conversation_id}-{uuid4().hex[:8]}"
    metadata = json.dumps({"user_id": str(user_id), "conversation_id": str(conversation_id)})
    token = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(f"user-{user_id}")
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME, metadata=metadata)]
            )
        )
        .to_jwt()
    )
    return {"url": settings.livekit_url, "token": token}
