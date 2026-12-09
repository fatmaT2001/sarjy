from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from sarjy.config import settings

# Groq answers first because it is the fastest to the first word; low reasoning keeps it so.
groq = ChatGroq(
    model=settings.groq_chat_model, api_key=settings.groq_api_key, reasoning_effort="low"
)
# Gemini can stall for over a minute, so it gives up quickly instead of holding the reply.
gemini = ChatGoogleGenerativeAI(
    model=settings.gemini_chat_model,
    api_key=settings.gemini_api_key,
    reasoning_effort="minimal",
    timeout=15,
    max_retries=1,
)

# For single calls outside the agent loop: titles and summaries.
chat_model = groq.with_fallbacks([gemini])
