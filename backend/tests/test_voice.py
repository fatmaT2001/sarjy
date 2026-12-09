import json
from uuid import uuid4

from livekit import api

from sarjy.voice import AGENT_NAME, create_voice_token


def test_token_admits_user_and_dispatches_agent_with_conversation():
    user_id, conversation_id = uuid4(), uuid4()
    result = create_voice_token(user_id, conversation_id)

    claims = api.TokenVerifier("key", "secret-that-is-long-enough-for-hs256").verify(
        result["token"]
    )
    assert result["url"] == "wss://example.livekit.cloud"
    assert claims.identity == f"user-{user_id}"
    assert claims.video.room.startswith(f"sarjy-{conversation_id}-")
    dispatch = claims.room_config.agents[0]
    assert dispatch.agent_name == AGENT_NAME
    assert json.loads(dispatch.metadata) == {
        "user_id": str(user_id),
        "conversation_id": str(conversation_id),
    }


def test_each_call_gets_its_own_room():
    user_id, conversation_id = uuid4(), uuid4()
    first = api.TokenVerifier("key", "secret-that-is-long-enough-for-hs256").verify(
        create_voice_token(user_id, conversation_id)["token"]
    )
    second = api.TokenVerifier("key", "secret-that-is-long-enough-for-hs256").verify(
        create_voice_token(user_id, conversation_id)["token"]
    )
    assert first.video.room != second.video.room
