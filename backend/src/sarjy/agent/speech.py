"""The speech-to-text model for calls, picked by the settings. Only the voice worker imports this."""

from livekit.agents import inference, stt
from livekit.plugins import speechmatics

from sarjy.config import settings


def make_stt() -> stt.STT:
    if settings.speechmatics_api_key:
        # Speechmatics directly, in its bilingual mode: Arabic and English in the same sentence.
        language = settings.stt_language or "ar_en"
        model = speechmatics.STT(api_key=settings.speechmatics_api_key, language=language)
        # The plugin rewrites the code as a standard tag (ar_en becomes ar-EN), which Speechmatics
        # reads as Arabic alone; the bilingual code has to reach it as written.
        model._stt_options.language = language
        return model
    options = {"language": settings.stt_language} if settings.stt_language else {}
    if settings.stt_model.startswith("google/"):
        # Gemini takes the expected languages as a list instead of one code.
        options["extra_kwargs"] = {"language_codes": ["ar", "en"]}
    return inference.STT(
        model=settings.stt_model,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        **options,
    )
