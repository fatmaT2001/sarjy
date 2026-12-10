"""Try a speech-to-text model from the terminal, without deploying.

    uv run python evals/speech_check.py console

Speak, and each sentence is shown as the model heard it, and saved to
evals/results/speech-<model>-<date>.md. The model comes from the same settings as the worker, so
set them first to try another, for example in PowerShell:

    $env:STT_MODEL="deepgram/nova-3"; $env:STT_LANGUAGE="multi"
"""

import logging
from datetime import datetime
from pathlib import Path

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    UserInputTranscribedEvent,
    cli,
)
from livekit.plugins import silero

from sarjy.agent.speech import make_stt
from sarjy.config import settings

logger = logging.getLogger("speech_check")
server = AgentServer()


@server.rtc_session()
async def speech_check(ctx: JobContext) -> None:
    name = "speechmatics-direct" if settings.speechmatics_api_key else settings.stt_model
    slug = f"{name}-{settings.stt_language}".replace("/", "-").strip("-")
    results = Path(__file__).parent / "results" / f"speech-{slug}-{datetime.now():%Y-%m-%d-%H%M}.md"
    results.write_text(f"# Speech to text: {name} {settings.stt_language}\n\n", encoding="utf-8")
    logger.warning("Speech to text: %s %s. Saving to %s", name, settings.stt_language, results)
    # No LLM and no voice: the session only listens.
    session = AgentSession(
        vad=silero.VAD.load(),
        stt=make_stt(),
    )

    @session.on("user_input_transcribed")
    def _show(event: UserInputTranscribedEvent) -> None:
        if event.is_final:
            # Through the logger: printing Arabic breaks the console's display on Windows.
            logger.warning("HEARD: %s", event.transcript)
            with results.open("a", encoding="utf-8") as file:
                file.write(f"- {datetime.now():%H:%M:%S} {event.transcript}\n")

    await session.start(agent=Agent(instructions=""), room=ctx.room)


if __name__ == "__main__":
    cli.run_app(server)
