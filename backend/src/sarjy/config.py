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
    tts_model: str = "cartesia/sonic-3"
    tts_voice: str = "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"
    # The code the voice uses for an Arabic reply: "ar", or a dialect such as "arz" (Egyptian)
    # where the model has one.
    tts_arabic_language: str = "ar"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/google/callback"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
