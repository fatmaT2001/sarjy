"""Hear what the calls' speech-to-text model understands, from the terminal, without deploying.

    uv run python evals/speech_check.py console

Speak, and each sentence is shown as the model heard it, and saved to
evals/results/speech-speechmatics-<date>.md.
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

from sarjy.agent.speech import LANGUAGE, make_stt

logger = logging.getLogger("speech_check")
server = AgentServer()


@server.rtc_session()
async def speech_check(ctx: JobContext) -> None:
    results = (
        Path(__file__).parent / "results" / f"speech-speechmatics-{datetime.now():%Y-%m-%d-%H%M}.md"
    )
    results.write_text(f"# Speech to text: Speechmatics {LANGUAGE}\n\n", encoding="utf-8")
    logger.warning("Speech to text: Speechmatics %s. Saving to %s", LANGUAGE, results)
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
