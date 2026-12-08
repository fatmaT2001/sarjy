# Sarjy Product Plan

This document records the decisions made so far. It is intentionally a working plan, not a locked implementation specification.

## Product goal

Build a polished web application for a voice-first assistant named Sarjy. A reviewer should be able to sign in, talk with Sarjy, return to previous conversations, and see the assistant use persistent user memory.

## Initial user journey

1. The user opens Sarjy and signs in with Google or email and password.
2. Sarjy opens a single application page.
3. The page shows the user's conversations in a side panel and the selected conversation in the main chat area.
4. The user starts a new conversation or resumes an earlier one.
5. The user talks to Sarjy using voice, or types a message as a fallback.
6. The conversation transcript remains visible and is saved so it can be reopened later.

## Interface direction

- A single-page application after authentication.
- Conversation list in a side panel, with an obvious new-conversation action.
- Main chat area with a familiar message history and composer.
- Voice is the primary action. Show microphone, mute, and end-session controls with clear connection and listening states.
- Text entry remains available if the user prefers typing or audio is unavailable.
- A small original avatar, perhaps a compass or another search/exploration motif. It should have simple states for listening, thinking, and speaking and stay secondary to the conversation.
- The interface can feel familiar, while using Sarjy's own visual identity rather than reproducing another product's exact interface.

## Data decisions

### Core records

- `users`: authenticated account and profile fields. Include one `long_term_memory` text field for the assistant's current memory of that user.
- `conversations`: user-owned conversation metadata, including title and timestamps, plus the identifier used to resume the LangGraph thread.
- `messages`: ordered user and assistant messages belonging to a conversation, with timestamps and any small metadata needed to render the transcript.

### Long-term memory behavior

At the start of a new conversation, load the user's current memory text and provide it to the assistant as context. The assistant can call a memory tool to replace the full text after adding, updating, improving, or removing information at the user's request. The app should make the memory inspectable and give the user a way to clear it. Memory remains a plain string for the first version. No automatic summarization or fact-by-fact memory table is planned.

### Conversation behavior

Conversation history is user-visible and persists in the app database. A LiveKit voice connection is a temporary transport session. If it disconnects, the user can reconnect to the same conversation. LangGraph thread/checkpoint persistence supports continuing the assistant's state, while the app's `messages` records power the history UI.

### Deferred data

No separate workflow, booking, attachment, or external-tool result tables are in the initial database scope. Add records when the selected workflow and API require them.

## Repository and architecture direction

The repository has two main application areas: `frontend/` for the web app, and `backend/` for the application API and the voice agent. The LiveKit worker and LangGraph graph live inside the backend project. Supabase schema and migrations remain in a root-level `supabase/` directory, and planning documents remain in `docs/`.

The backend owns trusted user identity/context, database access, conversation persistence, memory tools, and agent invocation. The frontend authenticates the user and talks to the backend for application operations. LiveKit carries realtime audio between the client and the backend agent.

## Technology direction

- **Web app**: Next.js frontend.
- **Voice transport and agent runtime**: LiveKit, with the worker code housed in the backend.
- **Conversation orchestration and resumable graph state**: LangGraph.
- **Model**: Gemini.
- **Authentication and application database**: Supabase Auth and Postgres.

The exact LangGraph hosting arrangement remains open. The agent is part of the backend project whether it runs in the same service or as a separately deployed worker. Supabase remains the source of truth for users, visible conversation history, messages, and long-term memory.

## Initial build scope

The first goal is a complete, polished application: frontend, backend, authentication, conversation persistence, voice sessions, and a working agent with memory. An external API is explicitly deferred while we get the core application working. We can iterate on the agent's capabilities after the full product flow works.

Conversation titles can be generated automatically from the first message and improved after several messages, following the approach already used in Edulga.

## Open questions

- Which managed LangGraph hosting option and plan will be used?
- How should the reviewer enter the demo, and should there be a guest/demo account?
- What visual style, colors, and avatar form should the design use? This will be explored together before implementation.
- How much transcript history should be sent to the model when continuing a conversation, given LangGraph already stores thread state?

## Next planning conversation

Choose a visual direction and settle the LangGraph hosting approach, then turn this working plan into a technical design and implementation sequence. Build the complete core application first, then iterate on the agent and optional integrations.
