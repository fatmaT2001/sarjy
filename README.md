# Sarjy

Sarjy is a voice-first assistant web application. The repository is organized around two deployable parts: a frontend and a backend. The backend owns both the application API and the LiveKit/LangGraph agent.

## Repository layout

```text
Sarjy/
  frontend/       Web application
  backend/        Application API, voice agent, and LangGraph workflows
  supabase/       Database configuration and migrations
  docs/           Product and technical design
```

The agent is a backend component, not a separate top-level application. This keeps authentication, user context, memory, conversation persistence, and agent execution under one backend boundary. Frontend and backend can still be deployed independently.

Product decisions made so far are in [`docs/PRODUCT_PLAN.md`](docs/PRODUCT_PLAN.md). For current implementation status and continuation steps, see [`docs/HANDOFF.md`](docs/HANDOFF.md).
