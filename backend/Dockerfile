# Voice agent worker for LiveKit Cloud. The API deploys to Vercel from pyproject.toml.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md* ./
COPY src ./src
RUN pip install --no-cache-dir ".[agent]"
CMD ["python", "-m", "sarjy.agent.worker", "start"]
