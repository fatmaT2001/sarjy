# Sarjy progress

One place to see what is set up, built, tested and deployed. Update the tables as things move.

Marks: ✅ done · 🟡 in progress · ⬜ not started · ❌ needs rework · — does not apply

## Architecture

Sarjy uses a voice pipeline: speech-to-text, then one LangChain agent (`create_agent` with middleware) on Gemini Flash, then text-to-speech, all inside a LiveKit agent worker. Typed messages go through the same agent. The agent runs inside our own code, so there is no LangGraph server to host.

| Part | Where it runs | Cost |
|---|---|---|
| Frontend (Next.js) | Vercel, `/` | free |
| API (FastAPI) | Vercel, `/api` | free |
| Voice agent worker (LiveKit Agents + LangGraph) | LiveKit Cloud | free, 1,000 agent minutes a month |
| Auth and database | Supabase | free |
| Model | Gemini API | free tier |
| Speech-to-text and text-to-speech | Groq Whisper; voice through LiveKit Inference (Cartesia to try) | Groq free tier; LiveKit Build credit ($2.50) for voice trials |

## Open decisions

| Decision | Status |
|---|---|
| Voice approach | ✅ Pipeline with LangGraph, not Gemini Live |
| Speech-to-text | ✅ Google `gemini-3.5-transcribe-live` through LiveKit Inference, Arabic and English. Groq Whisper guessed the wrong language on short Arabic clips and gave no language for the turn detector |
| Text-to-speech | 🟡 Cartesia `sonic-3` through LiveKit Inference (speaks Arabic and English; ElevenLabs is not offered there); move to Cartesia's own key when the LiveKit credit runs out |
| Where conversation context lives | ✅ LiveKit's pattern for LangChain agents, no checkpointer: the graph gets the conversation's summary plus the messages after it, from `messages` for typed chat and from LiveKit's chat context during a call. Only user and assistant text is saved; tool calls stay inside each run. Past 20 messages after the summary, all but the last 10 fold into `conversations.summary` (after a typed reply and at the end of a call) |
| Product | ✅ A bilingual planning friend with its own calendar beside the chat (Day, Week, Month), changed only through Sarjy. See `docs/PLANNER_PRD.md` |
| External API | 🟡 Google Calendar and Google Tasks, opt-in, one way (Sarjy to Google): events go to Calendar, tasks to Tasks; Sarjy offers it once per conversation, then every change syncs |
| Chat model | ✅ Meta `muse-ember-1.1:free` through OpenRouter: 15 of 15 eval messages passed, 5 to 9 s a message. Fallbacks: Groq `openai/gpt-oss-120b` at low reasoning, then `gemini-3.5-flash` with a 15 s timeout. The free price is a launch offer, likely until 2026-12-15 |
| Deep dive | 🟡 bilingual Arabic and English voice, planned separately |

## Technical setup

| # | Step | Who | Status |
|---|---|---|---|
| 1 | Supabase project, tables, row-level security, API grants | You | ✅ |
| 2 | Google sign-in through Supabase | You | ✅ |
| 3 | GitHub repo `fatmaT2001/sarjy`, first push | You | ✅ |
| 4 | Gemini API key in `backend/.env` | You | ✅ (key not tested yet) |
| 5 | LiveKit Cloud project, URL and keys in `backend/.env` | You | ✅ (keys not tested yet) |
| 6 | Backend dependencies installed with uv | Claude | ✅ |
| 7 | Supabase: turn on **Allow anonymous sign-ins** (for the guest button) | You | ⬜ |
| 8 | Supabase: run migration `004_drop_langgraph_thread_id.sql` in the SQL editor | You | ✅ |
| 9 | Speech-to-text and text-to-speech account and API key | You | 🟡 Groq key ✅; voice key after choosing by ear |
| 10 | Add `vercel.json` (frontend and API as one Vercel project), move health check to `/api/health`, refresh `uv.lock` | Claude | ✅ |
| 11 | Vercel: import the repo as a multi-service project and add the environment variables (list below) | You | ✅ https://sarjy-voice-fatma.vercel.app (LiveKit vars to add) |
| 12 | Supabase: add the Vercel URL as Site URL and to Redirect URLs | You | ⬜ |
| 13 | Google OAuth consent screen: publish the app, or only listed test users can sign in with Google. Guests work either way. | You | ⬜ |
| 14 | Install the LiveKit CLI (`winget install LiveKit.LiveKitCLI`) and run `lk cloud auth` | You | ⬜ |
| 15 | Deploy the agent worker to LiveKit Cloud (`lk agent create` from `backend/`) with its secrets | Claude gives the command, you run it | ⬜ |
| 16 | Supabase: run migration `006_agent_history_and_summary.sql` in the SQL editor | You | ✅ |
| 17 | Vercel: add `GROQ_API_KEY` | You | ✅ |
| 18 | Supabase: run migration `007_text_only_messages.sql`, before pushing the new backend | You | ✅ |
| 19 | Supabase: run migration `008_calendar.sql` (events table, `profiles.timezone`), before pushing the calendar backend | You | ✅ |
| 20 | Supabase: run migration `009_google_connections.sql` | You | ✅ |
| 21 | Add `OPENROUTER_API_KEY` to Vercel and to the LiveKit agent's secrets, before pushing the Muse Ember backend | You | ✅ |
| 22 | Google Cloud Console, on the project of the sign-in OAuth client: enable the **Google Calendar API**; add the `calendar.events` scope to the consent screen; add test users (you, and the reviewer's Gmail) | You | ⬜ |
| 23 | Same OAuth client: add the redirect URIs `https://sarjy-voice-fatma.vercel.app/api/google/callback` and `http://localhost:8000/api/google/callback` | You | ⬜ |
| 24 | Add `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` to `backend/.env`, Vercel and the LiveKit agent's secrets; on Vercel also `GOOGLE_REDIRECT_URI=https://sarjy-voice-fatma.vercel.app/api/google/callback` | You | ⬜ |
| 25 | Same Google Cloud project: enable the **Google Tasks API**; add the `https://www.googleapis.com/auth/tasks` scope to the consent screen. Users already connected disconnect and connect again once, or their tasks stay out of Google | You | ⬜ |
| 26 | Supabase: run migration `010_tasks.sql` (`events.kind`, `events.done`), before pushing the tasks backend | You | ⬜ |

### Vercel environment variables

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | from `frontend/.env.local` |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | from `frontend/.env.local` |
| `NEXT_PUBLIC_API_URL` | do not add it: the API is on the same domain |
| `DATABASE_URL` | Supabase **transaction pooler** URL (port 6543) |
| `SUPABASE_URL` | from `backend/.env` |
| `SUPABASE_ANON_KEY` | from `backend/.env` |
| `FRONTEND_URL` | the Vercel URL |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | from `backend/.env` |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | from `backend/.env` |

## Build status

| Part | Written | Unit tests | Tested locally | Deployed | Tested in production |
|---|---|---|---|---|---|
| Sign in: email, Google | ✅ | — | ✅ | ✅ | ✅ Google |
| Sign in: guest button | ✅ | — | ⬜ | ✅ | ⬜ |
| API: conversations list, create, rename, delete | ✅ | ⬜ | ⬜ | ✅ | 🟡 list and create pass |
| API: messages list | ✅ | ⬜ | ⬜ | ✅ | ✅ |
| API: memory get and clear | ✅ | ⬜ | ⬜ | ✅ | ⬜ |
| API: typed message and answer through the agent | ✅ | — | ⬜ | ⬜ | ⬜ |
| API: voice token (room per call, agent dispatch) | ✅ | 🟡 written, not run | ⬜ | ✅ | ✅ room connects |
| API: conversation title generation | ✅ | ⬜ | ⬜ | ✅ | ✅ |
| Database connection for Vercel (transaction pooler) | ✅ | — | ✅ | ✅ | ✅ |
| Agent: `create_agent`, Muse Ember with Groq and Gemini fallbacks, prompt, memory tool, tool retry | ✅ | ✅ prompt | ⬜ | ⬜ | ⬜ |
| Conversation context: summary plus recent messages, running summary | ✅ | ⬜ | ⬜ | ⬜ | ⬜ |
| Voice worker: LiveKit LangChain adapter, Google speech-to-text, turn detection, Cartesia voice | ✅ | — | 🟡 first version answered by voice | ⬜ | ⬜ |
| Voice worker: save every message as LiveKit commits it | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend: conversation list, open, new, delete | ✅ | — | ⬜ | ✅ | 🟡 list, open, new pass |
| Frontend: typed chat | ✅ | — | ⬜ | ✅ | ✅ |
| Frontend: voice call with mute, end, live transcript | ✅ | — | ⬜ | ✅ | 🟡 connects; waits for the worker |
| Frontend: "What Sarjy remembers" with clear | ✅ | — | ⬜ | ✅ | ⬜ |
| API: typed answer as events (text, tool start and end, heartbeat, done, error) | ✅ | ✅ | ⬜ | ⬜ | ⬜ |
| Frontend: status line (thinking, tool label, slow after 10 s, broken after 30 s of silence) | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend: message times, conversation title in the top bar, auto-scroll to the newest message | ✅ | — | 🟡 | ⬜ | ⬜ |
| Frontend: 3D compass avatar that follows the cursor | ✅ | — | 🟡 | ⬜ | ⬜ |
| Frontend: buttons dim while their request runs, loading placeholders when opening a chat | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend production build | ✅ | — | ✅ | ✅ | ✅ |
| Calendar: events table, `GET /api/events`, `PUT /api/profile/timezone` | ✅ | — | ⬜ | ⬜ | ⬜ |
| Agent: calendar tools (list, add, change, remove) in the user's local time | ✅ | ✅ time conversion | ⬜ | ⬜ | ⬜ |
| Agent: planning-friend prompt (rules, steps, examples, Remember, voice last) | ✅ | ✅ | ⬜ | ⬜ | ⬜ |
| Frontend: calendar panel (FullCalendar), glow on change, event details, mobile switch | ✅ | — | ⬜ | ⬜ | ⬜ |
| Live calendar refresh: tool events (typed), room data message (voice) | ✅ | — | ⬜ | ⬜ | ⬜ |
| External API: Google Calendar sync | ✅ | ✅ state signing, event format | ⬜ | ⬜ | ⬜ |
| Calendar: tasks (one day, done state), lighter in the calendar, synced to Google Tasks | ✅ | ✅ task day, done, Google Tasks format | ⬜ | ⬜ | ⬜ |

## What the task asks for

| # | Requirement | Status |
|---|---|---|
| 1 | Listens and responds by voice (any voice layer) | 🟡 |
| 2 | Remembers facts and preferences across sessions ("What's my favorite color?") | 🟡 |
| 3 | Calls at least one external API that makes it more useful, with a 2 to 3 sentence justification in the writeup | ⬜ |
| 4 | A working public URL the reviewer opens with no special setup | 🟡 |
| 5 | One deep dive done well: latency, UI/UX and multimodal, guardrails and reliability, multistep workflows, multiplayer, or something else | ⬜ |
| 6 | Presentation: live demo, questions, a walk through the code. Send a short Loom or PDF before the meeting. | ⬜ |
