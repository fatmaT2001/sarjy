from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from sarjy.config import settings

# Groq answers first because it is the fastest to the first word; low reasoning keeps it so.
groq = ChatGroq(
    model=settings.groq_chat_model, api_key=settings.groq_api_key, reasoning_effort="low"
)
gemini = ChatGoogleGenerativeAI(
    model=settings.gemini_chat_model, api_key=settings.gemini_api_key, reasoning_effort="minimal"
)

# For single calls outside the agent loop: titles and summaries.
chat_model = groq.with_fallbacks([gemini])
