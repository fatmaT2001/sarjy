from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from sarjy.config import settings

# Muse Ember runs the agent: it passed every calendar eval flow, in English, Arabic and a mix.
# Thinking shares max_tokens with the answer: unlimited, it can use all of it and answer nothing,
# and it is most of the wait before the first word.
muse = ChatOpenAI(
    model=settings.openrouter_chat_model,
    api_key=settings.openrouter_api_key,
    base_url="https://openrouter.ai/api/v1",
    max_tokens=4096,
    timeout=30,
    max_retries=1,
    extra_body={"reasoning": {"effort": "low"}},
)
# Groq is the fastest to the first word; low reasoning keeps it so.
# Groq's default limit of 1024 tokens counts the reasoning too, and can cut off a long update_calendar call.
groq = ChatGroq(
    model=settings.groq_chat_model,
    api_key=settings.groq_api_key,
    reasoning_effort="low",
    max_tokens=4096,
)
# Gemini can stall for over a minute, so it gives up quickly instead of holding the reply.
gemini = ChatGoogleGenerativeAI(
    model=settings.gemini_chat_model,
    api_key=settings.gemini_api_key,
    reasoning_effort="minimal",
    timeout=15,
    max_retries=1,
)

# For single calls outside the agent loop: titles and summaries. Groq keeps them off
# OpenRouter's request limit.
chat_model = groq.with_fallbacks([gemini])
