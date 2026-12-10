# Sarjy: technical documentation

Sarjy is a bilingual (Arabic and English) planning assistant. You talk or type to it, and it plans
your days, weeks and months on a calendar beside the chat, which updates live as it works.

- **Live app:** https://sarjy-voice-fatma.vercel.app
- **Code:** this repository (`frontend/`, `backend/`, `supabase/`)

## Contents

1. [Problem statement](#1-problem-statement)
2. [What Sarjy does](#2-what-sarjy-does)
3. [How the brief is covered](#3-how-the-brief-is-covered)
4. [Architecture](#4-architecture)
5. [Repository layout](#5-repository-layout)
6. [Database design](#6-database-design)
7. [Agent design](#7-agent-design)
8. [Voice pipeline](#8-voice-pipeline)
9. [External API: Google Calendar](#9-external-api-google-calendar)
10. [API reference](#10-api-reference)
11. [Frontend](#11-frontend)
12. [Deep dive: bilingual Arabic and English](#12-deep-dive-bilingual-arabic-and-english)
13. [Decisions and experiments](#13-decisions-and-experiments)
14. [Testing and evaluation](#14-testing-and-evaluation)
15. [Deployment and configuration](#15-deployment-and-configuration)
16. [Known limitations and next steps](#16-known-limitations-and-next-steps)

---

## 1. Problem statement

Planning a week means holding many small things in your head: the gym on Thursday, a call on
Sunday, a trip at the end of the month. Calendar apps make you stop and fill in a form for each
one, so most of these plans never get written down.

Many people also switch between Arabic and English during the day, often inside one sentence
("ضيفلي meeting بكرة الساعة 3"). Most assistants handle one of these languages well and stumble on
the other, or on the mix.

**Sarjy lets you plan by just saying it, in Arabic, English or both, and shows the result on a
real calendar as it happens.** It is a planning assistant with one clear job, not a general
chatbot.

## 2. What Sarjy does

- **Plan by voice or text.** "Add gym Thursday at 7", "ضيف درس سواقة يوم الحد الساعة 5". Sarjy
  checks the calendar, adds the event, and confirms in one short sentence.
- **Change and remove.** "Move it to Friday", "cancel everything on Saturday". Many events change
  in one step.
- **Review.** "What's my week like?" Sarjy reads the calendar back.
- **Repeats.** "Every Friday" adds the next four Fridays; "every day" adds the next two weeks.
- **Live calendar** beside the chat, with Day, Week and Month views. New and changed events glow
  for a moment, so you see exactly what Sarjy did.
- **Memory across conversations.** Sarjy remembers facts you tell it (your name, your work days,
  how you like to plan) and uses them later. You can read and clear the memory.
- **Conversation history.** Every conversation, typed or spoken, is saved and can be reopened.
- **Google Calendar (optional).** Connect it once, and everything Sarjy plans is copied to your
  real Google Calendar, so it reaches your phone.

## 3. How the brief is covered

| Requirement | Where |
|---|---|
| Listens and responds by voice | [Voice pipeline](#8-voice-pipeline): LiveKit, speech to text, the agent, text to speech |
| Remembers facts and preferences across sessions | [Memory](#memory): one memory per user, read on every run, updated by a tool |
| At least one external API that makes it more useful | [Google Calendar](#9-external-api-google-calendar), with the justification there |
| A working public URL with no special setup | https://sarjy-voice-fatma.vercel.app, sign in with Google or email |
| One deep dive done well | [Bilingual Arabic and English](#12-deep-dive-bilingual-arabic-and-english) |

## 4. Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["Next.js app<br/>chat + calendar"]
    end
    subgraph Vercel["Vercel (fra1)"]
        FE["Next.js frontend"]
        API["FastAPI backend<br/>/api/*"]
    end
    subgraph LiveKitCloud["LiveKit Cloud"]
        Room["Room per call"]
        Worker["Voice worker<br/>(same agent code)"]
        Inference["LiveKit Inference<br/>speech to text, text to speech"]
    end
    subgraph Supabase["Supabase (Frankfurt)"]
        Auth["Auth"]
        DB[("Postgres")]
    end
    Models["Chat models<br/>Muse Ember (OpenRouter)<br/>gpt-oss-120b (Groq), Gemini"]
    Google["Google Calendar API"]

    UI --> FE
    UI -- "typed chat (streamed events)" --> API
    UI -- "audio + data messages" --> Room
    Room <--> Worker
    Worker <--> Inference
    API --> DB
    Worker --> DB
    API --> Models
    Worker --> Models
    API --> Google
    Worker --> Google
    UI --> Auth
```

**Three deployable parts:**

- **Frontend** (Next.js) and **API** (FastAPI) run as two services of one Vercel project on the
  same domain. Requests to `/api/*` go to the backend; everything else goes to the frontend.
- **Voice worker** (LiveKit Agents) runs on LiveKit Cloud. It is built from the same `backend/`
  package as the API, so both run the same agent, tools and database code.
- **Supabase** provides sign-in and Postgres.

**One agent, two channels.** Typed chat and voice calls run the same LangChain agent with the same
prompt, tools and memory. Only the transport differs:

- **Typed:** the browser posts a message; the API streams the agent's run back as events (text as
  it is written, tool start and end).
- **Voice:** the browser joins a LiveKit room; the worker turns speech into text, runs the agent,
  and speaks the answer.

**How a typed message flows:**

1. The browser sends the message with the user's Supabase token.
2. The API checks the token, loads the conversation's summary, the messages after it, the user's
   profile (memory, timezone) and whether Google is connected.
3. It saves the user's message and runs the agent, streaming each event to the browser as one JSON
   line.
4. When a calendar tool finishes, the browser reloads the calendar right away.
5. At the end, the API saves the answer and, for long conversations, folds older messages into the
   summary.

**How a voice call flows:**

1. The browser asks the API for a voice token. The API creates a fresh room for this call and
   dispatches the `sarjy` agent into it, with the user and conversation ids.
2. The worker loads the same context as typed chat, so a call continues the conversation.
3. Each turn: speech to text, the agent, text to speech. Every message is saved as soon as it is
   final.
4. When a calendar tool changes something, the worker sends a data message on the room, and the
   page reloads the calendar during the call.
5. When the call ends, the worker waits for the last saves and updates the summary.

## 5. Repository layout

```text
Sarjy/
  vercel.json                     Frontend and backend as two services, one domain
  frontend/                       Next.js app
    middleware.ts                 Sign-in guard (the privacy page is public)
    app/
      page.tsx                    The app: sidebar, chat, streaming, voice controls
      calendar.tsx                Calendar panel (FullCalendar), Google button, resize handle
      voice.tsx                   Call controls and live transcript
      skeleton.tsx                Loading placeholder used by every fetch
      sarjy-avatar.tsx            The compass avatar; its needle follows the cursor
      auth/                       Sign-in page, server actions, OAuth callback
      privacy/page.tsx            Privacy policy (linked from Google's consent screen)
      icon.svg                    Site icon
    lib/
      api.ts                      Authenticated fetch and the event-stream reader
      supabase/                   Browser and server Supabase clients
  backend/                        One Python package for the API and the voice worker
    Dockerfile                    The voice worker image for LiveKit Cloud
    livekit.toml                  Binds this folder to the LiveKit agent
    src/sarjy/
      main.py                     FastAPI routes
      config.py                   Settings from the environment
      voice.py                    Voice token: a room per call, agent dispatch
      calendar_sync.py            Google Calendar: OAuth and one-way sync
      agent/
        graph.py                  The agent (create_agent) and its event stream
        models.py                 Chat models and fallbacks
        prompt.py                 The system prompt
        middleware.py             Load memory, build the prompt, log tools
        tools.py                  Calendar and memory tools
        context.py, state.py      Per-run context and agent state
        summary.py                Running summary of long conversations
        worker.py                 LiveKit voice worker
      data/
        models/                   SQLAlchemy models
        repositories/             Data access, always scoped to the user
        session.py                Async engine for Supabase's pooler
    tests/                        Unit tests (pytest)
    evals/                        Model comparison on full conversations, with results
  supabase/migrations/            Database schema, in order
  docs/                           This documentation and planning notes
```

## 6. Database design

Postgres on Supabase. Every table belongs to a user and has row-level security, so a signed-in
user can only ever reach their own rows. The backend also scopes every query to the verified user.

```mermaid
erDiagram
    profiles ||--o{ conversations : has
    profiles ||--o{ events : has
    profiles ||--o| google_connections : has
    conversations ||--o{ messages : has

    profiles {
        uuid id PK "same id as the Supabase user"
        text display_name
        text long_term_memory "what Sarjy remembers"
        text timezone "IANA name, from the browser"
    }
    conversations {
        uuid id PK
        uuid user_id FK
        text title "generated from the conversation"
        text summary "older messages, folded in"
        timestamptz summarized_until
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        text role "user or assistant"
        text content
        timestamptz created_at
    }
    events {
        uuid id PK
        uuid user_id FK
        text title
        timestamptz starts_at "UTC"
        timestamptz ends_at "UTC"
        boolean all_day
        text notes
        text google_event_id "set once copied to Google"
        timestamptz updated_at "drives the glow on change"
    }
    google_connections {
        uuid user_id PK
        text refresh_token "backend only"
        text calendar_id
    }
```

**Design choices:**

- **Memory is one text field per user**, not a table of facts. The agent rewrites the whole text
  when it learns or corrects something. It is simple, easy for the model to read, and easy for the
  user to inspect.
- **Messages hold only what was said.** Tool calls and results stay inside each agent run. The
  chat history and the model's context are the same thing: the words of the user and Sarjy.
- **Long conversations keep a running summary.** Past 20 messages after the summary, all but the
  last 10 are folded into `conversations.summary`. Each run gets the summary plus the recent
  messages, so cost and latency stay flat however long the conversation gets.
- **Times are stored in UTC** and converted with the user's timezone, which the browser sends on
  load. The agent reads and writes local times only.
- **An all-day event ends at midnight after its last day**, the same rule Google Calendar uses, so
  the sync needs no conversion.
- **The Google token table has row-level security with no policies and no grants.** The browser
  can never read it; only the backend, through its direct database connection, can.
- **A new Supabase user gets a profile row** from a database trigger (`on_auth_user_created`).

**Migrations** (`supabase/migrations/`, run in order):

| File | What it does |
|---|---|
| `001_initial_schema.sql` | Profiles, conversations, messages, `updated_at` triggers, profile on sign-up |
| `002_row_level_security.sql` | Owner-only policies |
| `003_authenticated_api_grants.sql` | Grants for signed-in users |
| `004_drop_langgraph_thread_id.sql` | Removes the LangGraph thread id (no checkpointer; see decisions) |
| `005_backfill_profiles.sql` | Profiles for users created before the trigger |
| `006_agent_history_and_summary.sql` | Summary columns; briefly, tool messages too |
| `007_text_only_messages.sql` | Back to user and assistant text only |
| `008_calendar.sql` | `events` table and `profiles.timezone` |
| `009_google_connections.sql` | Google refresh tokens, backend only |

## 7. Agent design

### Shape

One LangChain agent (`create_agent`, built on LangGraph), in `backend/src/sarjy/agent/graph.py`.
The graph keeps no history of its own: each run is given the conversation's summary and the
messages after it. The database is the single source of truth, so typed chat and calls always see
the same conversation.

**Per-run context** (`SarjyContext`): user id, conversation id, channel (`text` or `voice`), the
user's timezone, whether Google is connected, and, during a call, a callback that tells the page
to reload its calendar.

**Middleware, in order:**

| Middleware | Job |
|---|---|
| `load_memory` | Reads the user's memory before the run (typed chat passes it in instead, to save a query) |
| `sarjy_prompt` | Builds the system prompt for every model call, so a memory update shows up at once |
| `monitor_tool` | Logs each tool call and failure |
| `ToolRetryMiddleware` | Retries a tool up to 3 times, only for database, network and timeout errors |
| `ModelFallbackMiddleware` | If the main model fails, tries the next one |

### Tools

| Tool | What it does |
|---|---|
| `list_events(start_date, end_date)` | Reads the calendar; one line per event with id, title and local time, weekday spelled out |
| `add_events([...])` | Adds every new event for the request in one call |
| `change_events([...])` | Changes any events by id; only the fields given change |
| `remove_events([...])` | Removes events by id |
| `update_memory(memory)` | Replaces the user's whole memory |

**Why the tools are shaped this way:**

- **Lists, not one event per call.** "A check-in every work day" is one tool call, not ten. Each
  extra call is another model round trip, which a caller hears as silence.
- **All or nothing.** If any item in a list is wrong (a bad time, an unknown id), nothing is
  saved, and the tool says exactly what to fix. The calendar never ends up half-changed.
- **Bad input gets a plain answer, not an error.** "No event has this id; call list_events to get
  the ids." The model reads it and fixes its call. Retries are kept for real failures only.
- **Local time in, UTC stored.** The model writes `2026-12-11T19:00`; the tool converts it with
  the user's timezone. Models handle local times far more reliably than offsets.
- **Short, plain results** ("Added: … | Gym | 2026-12-10 (Thursday) 19:00 to 20:00"), so the
  model can confirm out loud in one sentence.
- **After any change,** the tool copies it to Google (if connected) and tells the page to reload.
  A failed Google copy is logged and never fails the tool.

### Prompt

`backend/src/sarjy/agent/prompt.py`. Built as:

1. **Fixed rules first**, the same for every user, so providers can cache them: role, how Sarjy
   works, language, the calendar, memory, what it cannot do, numbered instructions in the order of
   a turn (decide the request type, read the calendar, make the changes, reply), and examples.
2. **This user's part:** the current date, weekday, time and timezone (needed for "Thursday" or
   "next week"), whether Google Calendar is connected, the memory, and the conversation summary.
3. **The key rules again** ("Remember"): answer in the language of the latest message, read the
   calendar before changing it, confirm each change in one sentence, ask when a day or time is
   unclear.
4. **The voice style last**, only during calls, so it wins over the rules for written replies
   (no lists, short sentences, times said the way people say them).

**How the rules are written:** each rule is stated once, literally, with a **Yes:** and a **No:**
example wherever it could be misread. The examples use a made-up person and topics that appear in
no evaluation case, so the prompt is not tuned to the tests.

### Memory

The memory is read at the start of every run and shown in the prompt. When the user says something
worth keeping, the model calls `update_memory` with the whole memory as it should be. The tool
also writes it into the run's state, so the very next model call already sees it. Plans go on the
calendar, not into memory.

Typed chat and calls share the same memory: it lives on the user's profile.

### Models

| Role | Model | Why |
|---|---|---|
| Main | Meta **Muse Ember 1.1**, through OpenRouter | Passed all 15 steps of the calendar evaluation, in English, Arabic and mixed |
| First fallback | **gpt-oss-120b** on Groq, low reasoning | The fastest to the first word |
| Second fallback | **Gemini 3.5 Flash**, minimal reasoning | A different provider, in case two fail together |
| Titles and summaries | gpt-oss-120b on Groq, then Gemini | Keeps these single calls off OpenRouter's daily limit |

Every model has a token limit (4096) and a timeout, so a stuck provider hands over instead of
hanging. The main model is set by the `OPENROUTER_CHAT_MODEL` environment variable, so it can be
changed without code.

### Streaming

The typed answer streams as one JSON object per line:

| Event | Meaning |
|---|---|
| `text` | Part of the answer, as the model writes it |
| `tool_start`, `tool_end` | A tool began or finished (with `ok`) |
| `heartbeat` | Sent after 5 s of quiet, so the browser can tell a long tool from a dead connection |
| `done`, `error` | The run finished, or failed |

**Errors and rate limits.** Every model that fails is logged with its name, including the ones a
fallback recovers from, and a rate limit is logged as such. Unexpected errors in any route are
logged with the request and answered with a plain JSON message (429 for a rate limit, 500
otherwise). A typed reply that fails sends `error` with a reason (`rate_limited` or `failed`); during
a call, Sarjy says a short apology (in English) instead of going silent, and speech-to-
text, voice and model failures are logged by the worker.

Text written before and after a tool call is split by a line break, so two thoughts never run
together. The browser shows "taking longer than usual" after 10 s without progress and gives up
after 30 s without any event.

## 8. Voice pipeline

`backend/src/sarjy/agent/worker.py`, deployed to LiveKit Cloud.

| Stage | Choice |
|---|---|
| Transport | LiveKit WebRTC, a fresh room per call, deleted when the call ends |
| Voice activity | Silero VAD, loaded once per worker process (prewarm) |
| Speech to text | Google `gemini-3.5-transcribe-live` through LiveKit Inference, told to expect Arabic and English |
| End of turn | LiveKit's multilingual turn detector, which handles Arabic |
| Thinking | The same agent, through LiveKit's LangChain adapter |
| Text to speech | Cartesia `sonic-3` through LiveKit Inference |

**Details:**

- **The voice answers in the language you just spoke.** After each final transcript, the worker
  checks for Arabic letters and switches the voice's language to match.
- **A call continues the conversation.** It starts from the saved summary and messages, and every
  message is saved as soon as LiveKit commits it, in spoken order.
- **Typed text during a call** is sent into the room and answered by voice like speech.
- **The calendar updates during a call.** After a change, the worker publishes a `calendar` data
  message on the room; the page reloads the calendar when it arrives.
- **Dispatch by name.** The API dispatches the agent named `sarjy` into each new room, with the
  user and conversation ids as job metadata.

## 9. External API: Google Calendar

To set it up from scratch (Google Cloud, Supabase, Vercel and LiveKit, step by step), see
[`GOOGLE_SETUP.md`](GOOGLE_SETUP.md).

**Why it makes Sarjy more useful:** Sarjy's own calendar works for everyone with no setup, but it
lives only inside Sarjy. Copying the plans into Google Calendar puts them where people already
look, with Google's reminders on their phone. The sync is one way (Sarjy to Google) and opt-in, so
nothing touches a user's real calendar unless they ask.

**Connect flow:**

1. The user clicks **Connect Google Calendar** above the calendar.
2. The API returns Google's consent URL, asking only for `calendar.events` with offline access.
   The `state` value is the user id and an expiry, signed with HMAC, valid for 10 minutes.
3. Google sends the user back to `/api/google/callback`. The API checks the signature, exchanges
   the code for a refresh token, and stores it.
4. The events already planned for the next 90 days are copied at once.

**Sync:** after each change, the backend gets a fresh access token and inserts, patches or deletes
the matching Google events (at most 5 requests at a time). The Google event id is saved on the
event, so a later change patches it instead of copying it again. If the user deleted the event in
Google, a change creates it again.

**Disconnect:** the token is deleted, Google is asked to revoke it, and the saved Google ids are
cleared. Events already in Google stay there.

**Sarjy offers it once.** When Google isn't connected, the prompt tells Sarjy to offer it once per
conversation, after it first adds events, and to point to the button (a tool can't open Google's
consent page; the browser has to).

**Consent screen status:** the Google app is published but not verified. Anyone can connect, after
Google's "unverified app" screen (click **Advanced**, then continue). Verification needs owned,
verified domains, a demo video and a review of days to weeks, which did not fit this project's
timeline.

## 10. API reference

The full reference, with request and response examples for every route and how the tokens work,
is in [`API.md`](API.md).

All routes are under `/api` and need `Authorization: Bearer <Supabase access token>`, except
Google's callback. The token is checked locally against Supabase's published keys
(cached for a day), so no request waits on Supabase Auth.

| Method and path | Purpose |
|---|---|
| `GET /api/conversations` | The user's conversations, newest first |
| `POST /api/conversations` | Create a conversation |
| `DELETE /api/conversations/{id}` | Delete, with its messages |
| `GET /api/conversations/{id}/messages` | The messages |
| `POST /api/conversations/{id}/messages` | Send a typed message; streams the answer as JSON lines |
| `POST /api/conversations/{id}/title` | Generate a title from the conversation |
| `POST /api/conversations/{id}/voice` | A LiveKit URL and token for a new call |
| `GET /api/memory`, `PUT /api/memory` | Read or replace the memory |
| `PUT /api/profile/timezone` | Save the browser's timezone |
| `GET /api/events?start=&end=` | Events overlapping a range (both with a UTC offset) |
| `GET /api/google` | Whether Google Calendar is connected |
| `POST /api/google/connect` | Google's consent URL |
| `GET /api/google/callback` | Google's redirect; saves the connection |
| `DELETE /api/google` | Disconnect |

## 11. Frontend

Next.js 15 and React 19, in `frontend/`. One page after sign-in: conversations on the left, the
chat in the middle, the calendar on the right.

- **Sign-in:** Google or email and password, through Supabase.
- **Streaming that reads smoothly.** Text from the model arrives in bursts. The page keeps what
  has arrived and types it out at a steady pace, faster when it falls behind, so the reply never
  jumps.
- **Status as a pill.** "Thinking…", "Adding to your calendar…" show as a small pill with a
  pulsing dot, and only while Sarjy is really waiting, never under text that is still typing.
- **Skeletons for every fetch.** Conversations, messages, the account, the calendar, the Google
  button and the memory dialog all show shimmering placeholders while they load. One `Skeleton`
  component; each fetch has its own loading flag; no fake data.
- **Calendar.** FullCalendar with Day, Week and Month (Month by default). Read-only: the user
  changes it by asking Sarjy. Clicking an event shows its details and whether it is in Google.
  New and changed events glow for about 2 seconds.
- **Layout controls (desktop).** Collapse the conversation list, hide the calendar, or drag the
  calendar's edge to resize it (340 px to 60% of the window). The choices are remembered.
- **Phone.** The conversation list slides in; the calendar opens full screen from the top bar.
- **Voice.** A call button, mute, end, and a live transcript during the call.
- **Errors are always shown.** An action that fails (send, start a call, delete, clear memory,
  connect Google) shows a short message in the corner. Content that fails to load (conversations,
  a conversation, the calendar, Google's status) shows a message in its place with **Try again**.
  A rate limit from any provider gets its own message ("too many requests, try again in a
  minute"). Saving the title or reloading saved messages after a reply never turns a good reply
  into a failure.
- **Accessibility.** Animations stop when the system asks for reduced motion; the resize handle
  works with the keyboard.

## 12. Deep dive: bilingual Arabic and English

The deep dive is making one assistant equally good in Arabic, English and the mix of both, in
text and in voice.

**Language of the reply.** Sarjy answers in the language of the user's *latest* message, not the
conversation's or the memory's. A mixed message gets the language most of it is in. This rule is
stated with examples in the prompt and repeated at the end of it, because models tend to drift to
the language of the earlier conversation.

**Arabic as people write it.** Sarjy matches the user's dialect (Egyptian, Gulf, Levantine or
formal) and keeps English words the user used in English.

**Event titles in the user's language.** "ضيف درس بيانو" makes an event titled "درس بيانو", not
"Piano lesson". The calendar shows Arabic titles right to left (`dir="auto"`).

**Voice.**

- Speech to text is told to expect both Arabic and English, so a mixed sentence isn't forced into
  one language.
- The turn detector is LiveKit's multilingual model, so Arabic speakers aren't cut off mid-thought.
- The voice switches language after each user turn, so an Arabic question gets an Arabic voice.

**Measured, not assumed.** The model was chosen by running the same calendar conversation in
English, in Arabic and in a mix ([section 14](#14-testing-and-evaluation)). Every step checks the
reply's language as well as the calendar.

**What is still hard:** speech-to-text quality on Egyptian dialect. See
[next steps](#16-known-limitations-and-next-steps).

## 13. Decisions and experiments

Everything tried along the way, what happened, and why the current design looks the way it does.

### Product

| Decision | Options considered | Outcome and why |
|---|---|---|
| What Sarjy is | A general voice assistant; a focused product | **A bilingual planning assistant with its own live calendar.** The first version was a general assistant: it had no clear job, no natural external API, and nothing that stood out. Planning gives every feature a purpose: tools change the calendar, memory holds work days and habits, and Google Calendar is the natural external API. |
| Own calendar or Google's | Edit Google Calendar directly; keep Sarjy's own | **Own calendar, Google optional.** Everyone can use Sarjy with no Google account or setup; Google is an extra. |
| Who edits the calendar | Drag and drop plus Sarjy; Sarjy only | **Sarjy only.** It keeps the product about planning by talking, and avoids two ways of changing the same thing. |
| Repeating events | True recurrence rules; copies | **Copies** (two weeks for daily, four weeks for weekly). Simple to change one occurrence, and Sarjy says how far it added. |
| Weather | Considered as the external API | **Dropped.** Calendar sync is more useful for a planner. |

### Agent and models

| Decision | Options considered | Outcome and why |
|---|---|---|
| Voice approach | Gemini Live (speech to speech); a pipeline | **Pipeline** (speech to text, agent, text to speech). Typed chat and voice share one agent, one prompt and the same tools, and each stage can be chosen for Arabic. |
| Conversation state | LangGraph server with a checkpointer; the database | **The database.** No LangGraph server to host. Each run gets the summary plus recent messages, following LiveKit's pattern for LangChain agents. The thread id column was dropped (migration 004). |
| What history stores | Every message including tool calls (migration 006); text only | **Text only** (migration 007). Tool calls stay inside a run; the saved history is what was said. Simpler, smaller, and the same for typed chat and calls. |
| Long conversations | Send everything; a running summary | **Running summary**: past 20 messages, all but the last 10 fold into the summary. |
| Main model | Gemini Flash, gpt-oss-120b (Groq), Qwen, Llama, Muse Ember | **Muse Ember 1.1.** Gemini's free tier allows only 20 requests a day. gpt-oss is fastest to the first word. Qwen called a tool that does not exist. Llama 3.3 was not available to our Groq key. Muse Ember passed every evaluation step. See [section 14](#14-testing-and-evaluation). |
| Resilience | One provider; fallbacks; a LiteLLM router | **Fallbacks inside the agent** (Muse Ember, then Groq, then Gemini). LiteLLM load balancing across providers was considered and left for later. |
| Prompt examples | Examples from real test cases; made-up examples | **Made-up examples only.** Early examples matched the evaluation inputs, which would make the evaluation meaningless. They were replaced with a made-up person and topics no test uses. |
| Tool shape | One event per call; lists | **Lists, all or nothing.** Fewer round trips, and no half-changed calendar. |
| Groq token limit | Default; explicit | **4096 tokens.** Groq's default of 1024 counts the reasoning too and cut off long `add_events` calls. |

### Voice

| Decision | Options considered | Outcome and why |
|---|---|---|
| Speech to text | Groq Whisper; Google Gemini Transcribe Live | **Gemini Transcribe Live.** Whisper guessed the wrong language on short Arabic clips and returned no language for the turn detector. |
| Text to speech | ElevenLabs; Cartesia | **Cartesia Sonic-3.** It speaks Arabic and English, and it is offered through LiveKit Inference (ElevenLabs is not), so no separate account. |
| Turn detection | Silence only; a turn model | **LiveKit's multilingual turn detector,** so pauses mid-sentence don't end the turn. |
| A room per call | One room per conversation; one per call | **One per call,** deleted at the end, so a call never joins a stale room. |
| Local and cloud workers | Run both | **Never run a local worker with the same agent name as the cloud one.** A local `dev` worker took real calls with old code. It looked like Sarjy "agreed but added nothing". |

### Web app and infrastructure

| Decision | Options considered | Outcome and why |
|---|---|---|
| Hosting | Separate hosts; one Vercel project | **One Vercel project, two services, one domain.** No CORS, one URL. Region `fra1`, next to Supabase in Frankfurt. |
| Database connection on Vercel | Session pooler; transaction pooler | **Transaction pooler** with no client-side pool and no cached prepared statements, as serverless functions need. |
| Voice code on Vercel | One install; an optional extra | **An `agent` extra.** LiveKit Agents is installed only in the worker image, keeping the API under Vercel's size limit. |
| Token checks | Ask Supabase on each request; check locally | **Check locally** with Supabase's public keys, cached for a day. Saves a round trip per request. |
| Streaming display | Show text as it arrives; smooth it | **Smooth it.** Raw bursts looked like glitches: silence, then a block of text. |
| Status display | Plain text line; a pill | **A pill, only while waiting.** A plain status line under typing text looked like more text being appended. |
| Loading states | Empty, then pop in; skeletons | **Skeletons for every fetch.** Empty-then-pop looked broken. |
| Guest sign-in | Anonymous guest button; real accounts | **Removed.** Sign-in is Google or email. |
| Google consent screen | Testing (listed users only); published unverified; verified | **Published, unverified.** Anyone can connect after Google's warning; verification did not fit the timeline. |

## 14. Testing and evaluation

### Unit tests

`backend/tests/`, run with `uv run pytest`:

| File | Covers |
|---|---|
| `test_calendar.py` | Local time to UTC, default end, all-day ranges, tool behaviour |
| `test_calendar_sync.py` | Signed state round trip and tampering, Google event format for timed and all-day events |
| `test_prompt.py` | Memory, summary, date and timezone in the prompt; voice style last; the Google offer only when not connected |
| `test_stream.py` | The event stream: text, tool events, paragraph break after a tool |
| `test_voice.py` | Voice token and dispatch |

### Model evaluation

`backend/evals/calendar_cases.py` runs the real agent through three full conversations: English,
Arabic and mixed. Each has five messages that exercise every kind of change: add three events,
correct one, change two, cancel two, clear a day.

After every message it checks:

- the calendar's actual contents;
- that the reply is in the right language;
- that each kind of change came in one tool call.

Reports are saved in `backend/evals/results/`.

```bash
cd backend
uv run python -m evals.calendar_cases --model openrouter:meta/muse-ember-1.1:free
```

**Results (2026-12-09):**

| Model | Provider | Result | Time per message |
|---|---|---|---|
| Muse Ember 1.1 (Meta) | OpenRouter, free | **15 of 15 passed**, 46 model calls | 5 to 9 s |
| Qwen 3.8 27B | Groq | Failed the first message: called `add_details`, a tool that does not exist | |
| Llama 3.3 70B | Groq | Not available to our key | |

Muse Ember's one slip: an Arabic reply that opened with the English word "Done".

## 15. Deployment and configuration

| Part | Where | How it ships |
|---|---|---|
| Frontend and API | Vercel, `fra1` | Push to `main`; Vercel builds both services from `vercel.json` |
| Voice worker | LiveKit Cloud | `lk agent deploy` from `backend/` (Dockerfile) |
| Database | Supabase, Frankfurt | Run `supabase/migrations/` in order in the SQL editor |

Step-by-step setup guides: [`SUPABASE_SETUP.md`](SUPABASE_SETUP.md) (sign-in and database) and
[`GOOGLE_SETUP.md`](GOOGLE_SETUP.md) (Google Calendar and Google Tasks).

**Environment variables** (see `backend/.env.example` and `frontend/.env.example`):

| Variable | Used by |
|---|---|
| `DATABASE_URL` | API and worker (Supabase transaction pooler) |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | API (token checks) |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Frontend |
| `FRONTEND_URL` | API (CORS, and where Google sends the user back) |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | API (voice tokens) and worker |
| `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` | API and worker (models) |
| `OPENROUTER_CHAT_MODEL` | Optional: the main model |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | API and worker (Google Calendar) |

The worker's secrets are set with `lk agent update-secrets`; they are never in the image.

**Run locally:**

```bash
# backend
cd backend
uv sync --extra agent
uv run uvicorn sarjy.main:app --reload --port 8000
uv run python -m sarjy.agent.worker dev    # only while the cloud worker is not needed

# frontend
cd frontend
npm install
npm run dev
```

## 16. Known limitations and next steps

- **Speech to text on Egyptian Arabic** is the weakest part of the voice. Next: try Speechmatics
  Linden-1 in its `ar_en` mode (built for Arabic and English in the same sentence, and half the
  current price), then Deepgram Nova-3 with `ar-EG`.
- **The main model's free price is a launch offer,** likely ending mid-December 2026. The paid
  version is set by changing one environment variable.
- **Free tiers limit testing:** OpenRouter allows 50 free requests a day (1,000 after buying
  credit); LiveKit's free plan includes about 50 minutes of speech models.
- **The conversation title updates after typed messages,** not yet during a voice call.
- **Google's "unverified app" screen** shows until the app is verified.
- **Not built, by choice:** editing events by hand, reading existing Google events into Sarjy,
  true recurring events, reminders and notifications.
- **Load balancing across providers** (one model through several providers with LiteLLM) to get
  past each provider's free limits.
