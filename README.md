# Sarjy

A bilingual (Arabic and English) planning assistant. Talk or type to it, and it plans your days,
weeks and months on a calendar beside the chat, which updates live as it works. It remembers you
across conversations, and can copy your plans to Google Calendar.

**Try it:** https://sarjy-voice-fatma.vercel.app (sign in with Google or email)

![Planning in English and Arabic: the calendar fills up as Sarjy works](docs/images/main.png)

- Ask "Plan my week", "Add gym Thursday at 7", or "ضيف درس سواقة يوم الحد الساعة 5".
- Press the microphone to talk instead of typing.
- Connecting Google Calendar shows Google's "unverified app" screen: click **Advanced**, then
  continue.

| During a call | A conversation in Egyptian Arabic |
|---|---|
| ![During a call](docs/images/call.png) | ![A conversation in Egyptian Arabic](docs/images/arabic.png) |
| **Signing in** | **The same plans in Google Calendar** |
| ![Signing in](docs/images/signin.png) | ![The same plans in Google Calendar](docs/images/google.png) |

## Documentation

| Document | What it covers |
|---|---|
| [`DOCUMENTATION.md`](docs/DOCUMENTATION.md) | How it works: stack, architecture, database, agent, testing, deployment |
| [`PLANNER_PRD.md`](docs/PLANNER_PRD.md) | The plan written before building |
| [`API.md`](docs/API.md) | Every API route |
| [`SUPABASE_SETUP.md`](docs/SUPABASE_SETUP.md), [`GOOGLE_SETUP.md`](docs/GOOGLE_SETUP.md) | Setting it up from scratch |

## Stack

| Part | Technology |
|---|---|
| Frontend | Next.js 15, React 19, FullCalendar, LiveKit Components |
| API | FastAPI, SQLAlchemy (async) |
| Agent | LangChain `create_agent` (LangGraph); Meta Muse Ember 1.1 with Groq and Gemini fallbacks |
| Voice | LiveKit Agents on LiveKit Cloud; Speechmatics speech to text (Arabic and English together), Cartesia text to speech |
| Data and sign-in | Supabase (Postgres, Auth) |
| External API | Google Calendar and Google Tasks |
| Hosting | Vercel (frontend and API), LiveKit Cloud (voice worker) |

## Repository layout

```text
frontend/            Next.js app
backend/             FastAPI API and the LiveKit voice worker (one package, one agent)
supabase/migrations/ Database schema
docs/                Documentation
```
