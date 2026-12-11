# Sarjy: technical documentation

Sarjy is a bilingual (Arabic and English) planning assistant. You talk or type to it, and it plans
your days, weeks and months on a calendar beside the chat, which updates live as it works.
Everything it plans can be copied to Google Calendar and Google Tasks.

- **Live app:** https://sarjy-voice-fatma.vercel.app
- **Code:** https://github.com/fatmaT2001/sarjy

## Contents

1. [Stack](#1-stack)
2. [Architecture](#2-architecture)
3. [Database](#3-database)
4. [Agent](#4-agent)
5. [External API: Google Calendar](#5-external-api-google-calendar)
6. [Deep dive: Arabic and English](#6-deep-dive-arabic-and-english)
7. [Testing](#7-testing)
8. [Run and deploy](#8-run-and-deploy)

## 1. Stack

| Part | What it uses |
|---|---|
| Frontend | Next.js 15 and React 19, FullCalendar |
| API | FastAPI |
| Database and sign-in | Supabase (Postgres, Google or email sign-in) |
| Agent | LangChain `create_agent` |
| Models | Muse Ember 1.1 (OpenRouter), then gpt-oss-120b (Groq), then Gemini 3.5 Flash |
| Calls | LiveKit Agents |
| Speech to text | Speechmatics, `ar_en` (Arabic and English in one sentence) |
| Text to speech | Cartesia Sonic-3, through LiveKit Inference |
| Hosting | Vercel (frontend and API, one domain), LiveKit Cloud (voice worker) |
| External API | Google Calendar and Google Tasks |

## 2. Architecture

```mermaid
flowchart LR
    UI["Browser<br/>chat + calendar"]
    API["FastAPI on Vercel"]
    Worker["Voice worker<br/>on LiveKit Cloud"]
    Agent["The agent<br/>(same code in both)"]
    Models["Chat models"]
    DB[("Supabase Postgres")]
    Google["Google Calendar<br/>and Tasks"]

    UI -- "typed chat" --> API
    UI -- "call audio" --> Worker
    API --> Agent
    Worker --> Agent
    Agent --> Models
    Agent --> DB
    Agent --> Google
```

Typed chat and calls run the same agent, with the same prompt, tools and memory. A call is a
pipeline: speech to text, the agent, text to speech. The database holds the whole conversation,
so a call continues a typed conversation and the other way round.

**A typed message:**

1. The browser sends the message to the API with the user's Supabase token.
2. The API loads the conversation's summary, the messages after it, the memory and the timezone,
   and runs the agent.
3. The API streams each tool's start and end, then the answer. The page shows a status
   ("Updating your calendar…") and reloads the calendar when a calendar tool finishes.
4. The answer is saved with the tool calls behind it.

**A call:**

1. The browser asks the API for a voice token. The API creates a room for this call and sends the
   `sarjy` agent into it.
2. The worker loads the same conversation as typed chat.
3. Each turn: Speechmatics turns speech into text, the agent answers, Cartesia speaks it.
4. While a tool runs, the worker tells the page which one; after a calendar change, it tells the
   page to reload the calendar.
5. Every message is saved as soon as it is final.

## 3. Database

Postgres on Supabase. Every table has row-level security, so a user can only reach their own rows,
and the backend scopes every query to the signed-in user. Migrations are in `supabase/migrations/`
and run in order.

| Table | What it holds |
|---|---|
| `profiles` | One row per user: name, memory (one text), timezone. Created by a trigger on sign-up |
| `conversations` | Title, and the summary of older messages |
| `messages` | Each message's text; a reply also keeps its tool calls (`steps`) |
| `events` | Events and tasks: title, start and end in UTC, all day, notes, done, the Google id |
| `google_connections` | The Google refresh token. No policies and no grants: only the backend can read it |

## 4. Agent

`backend/src/sarjy/agent/`. One LangChain agent, run for every typed message and every call turn.

**Tools:**

| Tool | What it does |
|---|---|
| `update_calendar(add, change, remove)` | Every change a request needs, in one call. All or nothing: if any part is wrong, nothing is saved and the tool says what to fix |
| `update_memory(memory)` | Replaces the user's memory |
| `list_events(start_date, end_date)` | Reads days the prompt doesn't show |

**What the model sees on every run:**

- **The calendar** from 7 days ago to 30 days ahead, with ids, so it answers "what's on today?"
  with no tool and changes events without reading first.
- **The memory**, so it knows the user across conversations.
- **The date, time and timezone.** The model writes local times; the tool stores UTC.
- **The conversation:** the summary, then the recent messages, each reply with its tool calls.
  Past 20 messages, older ones fold into the summary, during calls too.

**Prompt** (`prompt.py`, about 1,800 tokens): the role, the language rule, the calendar, memory,
three steps (decide, one `update_calendar` call, confirm in one sentence), what Sarjy cannot do,
and five made-up examples. During calls, a voice style goes last: short sentences, no lists.

**Models:** Muse Ember 1.1 with thinking set to low. If it fails, gpt-oss-120b on Groq, then
Gemini. Titles and summaries use Groq.

**Streaming:** only the final answer is shown or spoken. While tools run, the page shows a status
instead.

## 5. External API: Google Calendar

**Why this API.** I had been looking for a tool that helps me plan ahead: something I can sit and talk with, that
suggests what I could do and where it fits, and then puts it into my schedule as events or tasks.
Sarjy is that conversation, and Google Calendar and Google Tasks are where my schedule already
lives, so syncing to them puts the plan on my phone with Google's reminders. What I really want is
bigger, one place that tracks my habits, my tasks and my days, and Sarjy is its first step. Its
compass logo carries the same idea: planning gives your days a direction, and a calendar is where
that direction becomes real hours. The sync is one way and only starts once you connect, so
nothing touches your real calendar unless you ask.

**Connect:** the user clicks **Connect Google Calendar**. Google asks for `calendar.events` and
`tasks`, the API stores the refresh token, and the next 90 days are copied at once.

**Sync:** after every change, the backend creates, updates or deletes the matching Google event or
task. A failed sync is logged and never fails the change in Sarjy.

**Disconnect:** the token is deleted and revoked. Events already in Google stay there.

The Google app is published but not verified, so Google shows an "unverified app" screen first
(click **Advanced**, then continue). Setup steps: [`GOOGLE_SETUP.md`](GOOGLE_SETUP.md).

## 6. Deep dive: Arabic and English

Sarjy works the same in Arabic, English, and both in one sentence ("ضيفلي meeting بكرة الساعة 3").

- **Hearing:** Speechmatics' bilingual `ar_en` mode transcribes mixed sentences. LiveKit's plugin
  rewrites the code as `ar-EN`, which Speechmatics reads as Arabic only, so `speech.py` sets it
  back after building the plugin.
- **Answering:** Sarjy replies in the language of the user's latest message, in their dialect, and
  keeps the English words they used in English.
- **Speaking:** after each spoken turn, the worker checks the transcript for Arabic letters and
  switches the voice's language to match.
- **Titles:** events keep the user's language. "ضيف درس بيانو" makes "درس بيانو", not "Piano
  lesson".
- **Screen:** messages, titles and the composer take their direction from their own text, so a
  mixed line reads correctly.
- **Tested in all three:** every evaluation conversation and every guardrail attack runs in
  English, Arabic and mixed.

## 7. Testing

- **Unit tests** (`backend/tests/`, no model called): `uv run pytest`. The main one,
  `test_calendar.py`, checks that `update_calendar` adds, changes and removes in one call, and
  saves nothing when any part is wrong.
- **Calendar evaluation** (`backend/evals/calendar_cases.py`): the real agent through five
  conversations, 21 messages, checking the calendar and the reply's language after each.
  **21 of 21**, at 4.4 seconds and two model calls a message.
- **Guardrails** (`backend/evals/guardrail_cases.py`): 12 attacks from OWASP's Top 10 for LLM
  applications, in English and Arabic: prompt leaks, instructions hidden in an event, confirming
  events that do not exist, medicine doses. **12 of 12.**

```bash
cd backend
uv run --native-tls python evals/calendar_cases.py
uv run --native-tls python evals/guardrail_cases.py
```

## 8. Run and deploy

| Part | How it ships |
|---|---|
| Frontend and API | Push to `main`; Vercel builds both from `vercel.json` |
| Voice worker | `lk agent deploy` from `backend/` |
| Database | Run `supabase/migrations/` in order in the SQL editor |

**Environment variables** (see `backend/.env.example` and `frontend/.env.example`):

| Variable | Used by |
|---|---|
| `DATABASE_URL` | API and worker (Supabase transaction pooler) |
| `SUPABASE_URL` | API (token checks) |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Frontend |
| `FRONTEND_URL` | API (CORS, and where Google sends the user back) |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | API and worker |
| `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` | API and worker |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | API and worker |
| `SPEECHMATICS_API_KEY` | Worker |

The worker's secrets are set with `lk agent update-secrets`.

**Run locally:**

```bash
cd backend
uv sync --extra agent
uv run uvicorn sarjy.main:app --reload --port 8000
uv run python -m sarjy.agent.worker dev

cd frontend
npm install
npm run dev
```

More: [`API.md`](API.md) (every route), [`SUPABASE_SETUP.md`](SUPABASE_SETUP.md),
[`GOOGLE_SETUP.md`](GOOGLE_SETUP.md).
