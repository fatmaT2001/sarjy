"""The speech-to-text model for calls. Only the voice worker imports this."""

from livekit.plugins import speechmatics

from sarjy.config import settings

# Speechmatics' bilingual pack: Arabic and English in the same sentence.
LANGUAGE = "ar_en"


def make_stt() -> speechmatics.STT:
    model = speechmatics.STT(api_key=settings.speechmatics_api_key, language=LANGUAGE)
    # The plugin rewrites the code as a standard tag (ar_en becomes ar-EN), which Speechmatics
    # reads as Arabic alone; the bilingual code has to reach it as written.
    model._stt_options.language = LANGUAGE
    return model
