import os

os.environ.update(
    DATABASE_URL="postgresql://user:password@localhost:5432/test",
    SUPABASE_URL="https://example.supabase.co",
    SUPABASE_ANON_KEY="anon",
    LIVEKIT_URL="wss://example.livekit.cloud",
    LIVEKIT_API_KEY="key",
    LIVEKIT_API_SECRET="secret-that-is-long-enough-for-hs256",
    GEMINI_API_KEY="gemini",
    GROQ_API_KEY="groq",
    OPENROUTER_API_KEY="openrouter",
)
