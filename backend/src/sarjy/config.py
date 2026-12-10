from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    supabase_url: str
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
    # Calls hear through Speechmatics; the typed API runs without it.
    speechmatics_api_key: str = ""
    # The voice comes through LiveKit Inference, so the LiveKit keys pay for it.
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
