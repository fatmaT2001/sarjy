# Voice agent worker for LiveKit Cloud. The API deploys to Vercel from pyproject.toml.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md* ./
COPY src ./src
RUN pip install --no-cache-dir ".[agent]"
# LiveKit Cloud runs agents as an unprivileged user.
RUN useradd --create-home appuser
USER appuser
# Baked into the image so a call does not wait for the VAD and turn detector models.
# Importing the worker reads the settings, so the build gives placeholders; LiveKit Cloud gives the real ones.
RUN DATABASE_URL=postgresql://build@localhost/build SUPABASE_URL=https://build SUPABASE_ANON_KEY=build \
    GEMINI_API_KEY=build GROQ_API_KEY=build OPENROUTER_API_KEY=build python -m sarjy.agent.worker download-files
CMD ["python", "-m", "sarjy.agent.worker", "start"]
