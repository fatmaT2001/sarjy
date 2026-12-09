# Sarjy progress

One place to see what is set up, built, tested and deployed. Update the tables as things move.

Marks: ✅ done · 🟡 in progress · ⬜ not started · ❌ needs rework · — does not apply

## Architecture

Sarjy uses a voice pipeline: speech-to-text, then a LangGraph graph with Gemini Flash, then text-to-speech, all inside a LiveKit agent worker. Typed messages go through the same LangGraph graph. LangGraph runs inside our own code, so there is no LangGraph server to host.

| Part | Where it runs | Cost |
|---|---|---|
| Frontend (Next.js) | Vercel, `/` | free |
| API (FastAPI) | Vercel, `/api` | free |
| Voice agent worker (LiveKit Agents + LangGraph) | LiveKit Cloud | free, 1,000 agent minutes a month |
| Auth and database | Supabase | free |
| Model | Gemini API | free tier |
| Speech-to-text and text-to-speech | to decide | to decide |

## Open decisions

| Decision | Status |
|---|---|
| Voice approach | ✅ Pipeline with LangGraph, not Gemini Live |
| Speech-to-text and text-to-speech provider | ⬜ |
| Where conversation context lives: LangGraph checkpoints, or our `messages` table plus a summary | ⬜ |
| External API | ⬜ |
| Deep dive | ⬜ leaning toward multistep workflows |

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
| 9 | Speech-to-text and text-to-speech account and API key | You | ⬜ waits on the provider decision |
| 10 | Add `vercel.json` (frontend and API as one Vercel project), move health check to `/api/health`, refresh `uv.lock` | Claude | ✅ |
| 11 | Vercel: import the repo as a multi-service project and add the environment variables (list below) | You | ✅ https://sarjy-voice-fatma.vercel.app (LiveKit vars to add) |
| 12 | Supabase: add the Vercel URL as Site URL and to Redirect URLs | You | ⬜ |
| 13 | Google OAuth consent screen: publish the app, or only listed test users can sign in with Google. Guests work either way. | You | ⬜ |
| 14 | Install the LiveKit CLI (`winget install LiveKit.LiveKitCLI`) and run `lk cloud auth` | You | ⬜ |
| 15 | Deploy the agent worker to LiveKit Cloud (`lk agent create` from `backend/`) with its secrets | Claude gives the command, you run it | ⬜ |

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
| `GEMINI_API_KEY` | from `backend/.env` |

## Build status

| Part | Written | Unit tests | Tested locally | Deployed | Tested in production |
|---|---|---|---|---|---|
| Sign in: email, Google | ✅ | — | ✅ | ⬜ | ⬜ |
| Sign in: guest button | ✅ | — | ⬜ | ⬜ | ⬜ |
| API: conversations list, create, rename, delete | ✅ | ⬜ | ⬜ | ⬜ | ⬜ |
| API: messages list | ✅ | ⬜ | ⬜ | ⬜ | ⬜ |
| API: memory get and clear | ✅ | ⬜ | ⬜ | ⬜ | ⬜ |
| API: typed message and answer | ❌ moves to the LangGraph graph | ⬜ | ⬜ | ⬜ | ⬜ |
| API: voice token (room per call, agent dispatch) | ✅ | 🟡 written, not run | ⬜ | ⬜ | ⬜ |
| API: conversation title generation | ✅ | ⬜ | ⬜ | ⬜ | ⬜ |
| Database connection for Vercel (transaction pooler) | ✅ | — | ⬜ | ⬜ | ⬜ |
| LangGraph graph: Gemini Flash, prompt, memory tool | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| Conversation context (history and summary) | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |
| Voice worker: speech-to-text, turn detection, graph, text-to-speech | ❌ written for Gemini Live, to redo | ⬜ | ⬜ | ⬜ | ⬜ |
| Voice worker: save every turn to `messages` | ✅ | ⬜ | ⬜ | ⬜ | ⬜ |
| Frontend: conversation list, open, new, delete | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend: typed chat | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend: voice call with mute, end, live transcript | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend: "What Sarjy remembers" with clear | ✅ | — | ⬜ | ⬜ | ⬜ |
| Frontend production build | ✅ | — | 🟡 passed before today's changes | ⬜ | ⬜ |
| External API tool | ⬜ | ⬜ | ⬜ | ⬜ | ⬜ |

## What the task asks for

| # | Requirement | Status |
|---|---|---|
| 1 | Listens and responds by voice (any voice layer) | 🟡 |
| 2 | Remembers facts and preferences across sessions ("What's my favorite color?") | 🟡 |
| 3 | Calls at least one external API that makes it more useful, with a 2 to 3 sentence justification in the writeup | ⬜ |
| 4 | A working public URL the reviewer opens with no special setup | 🟡 |
| 5 | One deep dive done well: latency, UI/UX and multimodal, guardrails and reliability, multistep workflows, multiplayer, or something else | ⬜ |
| 6 | Presentation: live demo, questions, a walk through the code. Send a short Loom or PDF before the meeting. | ⬜ |
