# Sarjy Handoff

This document records the product decisions, repository references, and implementation status so work can continue in a new session without repeating discovery.

## Product direction

Sarjy is a voice-first personal assistant delivered as a web application. The first milestone is a complete working application with a polished frontend, backend, Supabase authentication, persistent conversations, memory, and an agent. External APIs are deferred until the core application works. Agent behavior can be iterated on afterward.

The selected stack is Next.js, Supabase Auth and Postgres, LiveKit, LangGraph, and Gemini. The agent belongs to the backend project. It may run as a separately deployed worker, but it is not a separate top-level repo project.

## Product and design decisions

- After login, users land in one chat page with a conversation list on the left and the active conversation in the main area.
- Users can start conversations, reopen history, and continue an earlier conversation.
- Voice is the primary interaction. Text entry is available as a fallback.
- Use the existing calm, warm visual direction with the muted yellow/olive accent that the user liked.
- Sarjy gets its own small original animated avatar. The current compass is a placeholder direction, not a final logo. The logo should have a wordmark and an independent icon/favicon, following Edulga's asset organization.
- Keep only features already in the agreed initial scope. Search, Plus/upgrade, “Personal” workspace labels, and unsupported privacy claims were removed from the UI.
- Account actions live behind the three-dot menu beside the user profile. Sign out is one menu action, leaving room for future account actions.
- Conversation titles can be generated from the first message and improved after several messages, following the Edulga approach.

## Data model decisions

The first version has three application tables:

- `profiles`, linked to `auth.users`, holds user profile fields and one `long_term_memory TEXT` field.
- `conversations` belongs to a profile and stores the title, timestamps, and optional LangGraph thread id.
- `messages` belongs to a conversation and stores role, content, and timestamp.

Long-term memory is one plain string. At a new conversation, load it into agent context. A memory tool will replace the whole string after adding, improving, updating, or removing information. Do not add automatic summarization or one-row-per-fact storage in the initial version.

Conversation history in Postgres powers the UI. LangGraph thread/checkpoint storage preserves graph state. A LiveKit room is a temporary connection and should reconnect to the same conversation/thread.

Do not add workflow, booking, attachment, or external API result tables until those features have been selected.

## Repository map

```text
Sarjy/
  frontend/                   Next.js application
    app/page.tsx              Chat interface and account display
    app/auth/                  Sign-in, sign-up, OAuth actions and callback
    lib/supabase/              Browser and server Supabase clients
    middleware.ts              Auth session refresh and route guard
  backend/                    FastAPI API and future LiveKit/LangGraph agent
    src/sarjy/main.py          API routes and Supabase token verification
    src/sarjy/config.py        Environment settings
    src/sarjy/data/base.py     SQLAlchemy declarative base
    src/sarjy/data/models/     ORM models
    src/sarjy/data/repositories/ Async SQLAlchemy data access
    src/sarjy/data/session.py  Async engine and AsyncSession dependency
    src/sarjy/agent/           Placeholder for agent implementation
  supabase/migrations/         Initial schema, RLS and API grants
  docs/PRODUCT_PLAN.md         Product decisions and open questions
  docs/HANDOFF.md              This handoff
```

## Reference projects to mimic

### Edulga

Use Edulga for the style of SQLAlchemy model definitions, relationships, and repository CRUD patterns:

- `Edulga_Backend_V3/services/shared/postgres/models/user.py`
- `Edulga_Backend_V3/services/shared/postgres/models/conversation.py`
- `Edulga_Backend_V3/services/shared/postgres/models/message.py`
- `Edulga_Backend_V3/services/shared/postgres/base.py`
- `Edulga_Backend_V3/services/shared/postgres/repositories/conversation_repository.py`
- `Edulga_Backend_V3/services/conversations/logic/conversation_service.py`
- `Edulga_Backend_V3/services/websocket/logic/lula_service.py`
- `resource_processing/graphs/lula_v5/agent.py`
- `resource_processing/graphs/lula_v5/middleware.py`
- `resource_processing/prompts/voice.py`
- `lula-voice/README.md`

LULA's pattern is a useful guide for keeping voice transport, assistant graph behavior, dynamic context, prompts, tools, and data access distinct.

### AskTube

The user's public repository is [fatmaT2001/AskTube](https://github.com/fatmaT2001/AskTube). Its server demonstrates the async SQLAlchemy style Sarjy is adopting:

- `server/src/app.py` creates the async engine/session factory and checks the database connection.
- `server/src/models/db_scheme/base_scheme.py` defines the declarative base.
- `server/src/models/db_scheme/chat.py` and `message.py` define ORM models and relationships.
- `server/src/models/db_models/` holds separate database operation classes using an async session factory.

Sarjy uses the same separation, with SQLAlchemy 2 typed models and repositories. Do not copy unrelated AskTube video, vector database, or LLM-provider features.

## Supabase and secrets

- Supabase project is named `sarjy`, project reference `dzrivbeejgkslzljvbjz`, region Central EU (Frankfurt).
- Google sign-in is enabled and was tested successfully. Google OAuth's callback belongs in Google Cloud as the Supabase callback URL shown in the provider settings. The application callback `http://localhost:3000/auth/callback` is separately configured in Supabase redirect URLs.
- Frontend uses `frontend/.env.local` with the project URL and Publishable key.
- Backend uses `backend/.env`, which contains the Project URL, Publishable key, and Postgres `DATABASE_URL`. Never print or commit these values.
- The session-pooler connection was tested with SQLAlchemy async and `asyncpg`. It connected successfully as database `postgres`, role `postgres`.
- Supabase tables were created and are visible in Table Editor: `profiles`, `conversations`, and `messages`.
- RLS policies were applied. Authenticated API grants were added separately because automatic grants were disabled at project creation.
- A REST request using only the Publishable key got permission denied as role `anon`. That is expected with grants limited to `authenticated`, and does not mean the table is missing. The SQLAlchemy backend connects with the database URL and explicitly scopes repository operations to the verified authenticated user id.

## Current implementation status

### Frontend

- Initial responsive chat design exists in `frontend/app/page.tsx` and `frontend/app/globals.css`.
- The sidebar uses sample conversations and the chat composer only updates local React state. Conversation CRUD and messages are not yet connected to the backend.
- The microphone button changes the UI state only. It does not connect to LiveKit yet.
- Supabase email/password and Google sign-in/sign-up actions, OAuth callback, auth middleware, and account sign-out menu exist.
- The account name and Google avatar are read from Supabase Auth metadata, with initials as a fallback.
- Google OAuth requests `prompt=select_account` to show the account picker.

### Backend

- FastAPI exposes `/health`, conversation list/create/update/delete, message list/create, and memory get/update routes.
- Supabase bearer tokens are verified through Supabase Auth before using user id from the verified response.
- SQLAlchemy async engine uses `asyncpg`. ORM models map to the existing `profiles`, `conversations`, and `messages` tables. Repositories use `AsyncSession` and scope access by user id.
- The async Postgres connection and model imports were checked successfully.
- The agent package remains a placeholder. Gemini, LiveKit Agents, LangGraph graph/checkpointing, real-time voice, and agent memory tool have not been implemented.
- The API has not yet been exercised end-to-end with an authenticated browser session.

### Build/deployment

- Frontend `npm run build` succeeded before the latest Google account-picker parameter change. Re-run after resuming.
- Frontend dependencies are installed and `frontend/package-lock.json` exists.
- No deployment has been performed and no GitHub remote is configured for the Sarjy repo yet.
- LangGraph hosting is undecided. A managed deployment was discussed, but the provider/plan and persistence arrangement have not been selected.

## Next steps

1. Re-run frontend build and start the dev server without running `next build` concurrently with `next dev` because both use `.next/`.
2. Replace sample conversation state with backend API calls using the Supabase access token. Load saved conversations and messages, create a conversation, save user and assistant messages, update generated titles, and delete conversations.
3. Add a backend dependency/setup workflow (`uv` or another chosen tool) and install the declared `backend/pyproject.toml` dependencies in the backend environment.
4. Run FastAPI and verify `/health` reports database `ok`.
5. Exercise authenticated conversation and memory endpoints from the signed-in frontend. Confirm RLS grants and owner scoping.
6. Implement the LiveKit worker and LangGraph assistant inside `backend/src/sarjy/agent/`, using Gemini and the chosen LangGraph hosting/checkpointing plan.
7. Add the memory tool that replaces the user's full `long_term_memory` string, loading that string at the start of a new conversation.
8. Finalize the custom Sarjy wordmark/avatar, then prepare deployment and demo materials.

## Important scope notes

- Do not add an external API now. The user explicitly deferred it until the core app works.
- Do not add speculative features to the UI. Ask the user before expanding product scope.
- Keep the agent nested under backend, even if deployed as a separate worker.
- Do not put Supabase Secret/service-role keys, database passwords, or connection URLs in source control or chat messages.
