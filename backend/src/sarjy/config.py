from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    supabase_url: str
    supabase_anon_key: str
    frontend_url: str = "http://localhost:3000"
    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    gemini_api_key: str
    gemini_chat_model: str = "gemini-3.5-flash"
    groq_api_key: str
    groq_chat_model: str = "openai/gpt-oss-120b"
    openrouter_api_key: str
    openrouter_chat_model: str = "meta/muse-ember-1.1:free"
    # Through LiveKit Inference, so the LiveKit keys pay for them. Both handle Arabic and English.
    # With a Speechmatics key, calls use Speechmatics directly, in Arabic and English together.
    speechmatics_api_key: str = ""
    stt_model: str = "google/gemini-3.5-transcribe-live"
    # Empty lets the model detect the language. Gemini gets Arabic and English as a hint instead.
    stt_language: str = ""
    # Gemini reads the language from each reply itself, Egyptian Arabic included.
    tts_model: str = "google/gemini-3.8-flash-tts"
    tts_voice: str = "Sulafat"
    # How Gemini delivers the words; models without a style ignore it.
    tts_style: str = (
        "A warm, friendly planning friend. Arabic in a natural Egyptian (Cairo) accent, English in "
        "a natural accent, at a relaxed conversational pace."
    )
    # For a model that needs the language of each reply, the code for an Arabic one: "ar", or a
    # dialect such as "arz". Empty leaves it to the model.
    tts_arabic_language: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/google/callback"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
