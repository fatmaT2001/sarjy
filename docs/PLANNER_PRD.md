# Sarjy Planner: product and technical design

## Problem

Planning a week means holding many small things in your head: the gym on Thursday, a call on
Sunday, a trip at the end of the month. Calendar apps make you click through forms to write them
down. People who switch between Arabic and English during the day also find that most assistants
handle only one of those languages well.

## Persona

Sarjy is a warm, bilingual planning friend. You talk or type to it in Arabic or English, and it
plans your days, weeks and months with you. It answers in the language you just used, keeps its
replies short, and remembers what matters about you across conversations.

## What the user sees

- **Chat** on one side: a typed chat, plus a voice call button.
- **Calendar** on the other side, with Day, Week and Month views. Sarjy fills it and changes it
  while you talk, and you watch it update live. New or changed events glow for a moment.
- **Memory** that you can open, read and clear.
- **Connect Google Calendar**, which is optional. Once connected, everything Sarjy plans is also
  copied to your real Google Calendar.

You change the calendar only by asking Sarjy. Clicking an event shows its details.

## Main flows

1. **Plan by voice.** "Add gym Thursday at 7." Sarjy checks the calendar, adds the event, and
   says "Added gym, Thursday 7 to 8 pm." The event appears in the calendar during the call.
2. **Change or remove.** "Move it to Friday." "Cancel Sunday's call." Sarjy finds the event,
   changes it, and confirms in one sentence.
3. **Review.** "What's my week like?" Sarjy reads the week back.
4. **Sync.** After the first event in a conversation, Sarjy offers once to copy events to Google
   Calendar. If the user connects, every later change syncs on its own.

## External API: Google Calendar

Sarjy keeps its own calendar, so the product works for every user with no Google account or
setup. Google Calendar is where people already live, so connecting it turns what you planned with
Sarjy into reminders on your phone. The sync is one way (Sarjy to Google) and opt-in, so nothing
touches a user's real calendar unless they ask for it.

On connecting, the events already planned for the next 90 days are copied. After that, each add,
change and removal is copied as Sarjy makes it. Disconnecting stops the copying; the events
already in Google stay there. A failed copy is logged and never fails Sarjy's own change.

## Architecture

- **Frontend:** Next.js on Vercel. The calendar uses FullCalendar.
- **Backend API:** FastAPI on Vercel (Frankfurt), with Supabase Auth and Postgres.
- **Agent:** one LangChain agent that typed chat and voice both run. Meta's Muse Ember 1.1
  answers first, through OpenRouter. Groq `gpt-oss-120b` is the first fallback and Gemini the
  second. Muse Ember was chosen because it passed every calendar eval flow (English, Arabic and a
  mix of both); see the model comparison below.
- **Voice:** a LiveKit worker on LiveKit Cloud. Speech to text is Speechmatics in its Arabic and
  English mode; text to speech is Cartesia through LiveKit Inference.
- **Live updates:** typed chat streams tool events, so the page reloads the calendar when a
  calendar tool finishes. During a call, the worker sends a data message on the room, and the
  page reloads the calendar when it arrives.

## Data model

- `profiles`: the user's memory and timezone.
- `conversations` and `messages`: the chat history, with a running summary of older messages.
- `events`: title, start, end, all-day flag, notes, kind (`event` or `task`), done, and the
  Google id once synced (a Calendar event id, or a Google Tasks id for a task). A task covers one
  whole day. Times are stored in UTC and shown in the user's timezone.
- `google_connections`: the Google refresh token. Only the backend can read it.

## Agent tools

- `update_calendar(add, change, remove)`: every change for a request in one call. A task gives
  only its day; `done` is for tasks only.
- `update_memory(memory)`
- `list_events(start_date, end_date)`: only for days outside the calendar in the prompt.

The prompt already shows the calendar from a week ago to a month ahead, with ids, so questions
need no tool and changes need no read first. The model gives times in the user's local time; the
tools convert them to UTC.

One call carries every change ("move the dentist, cancel the meeting and add yoga"), because each
extra call is a model round trip, which a voice call hears as silence. A call is saved all at
once: if any part has a problem, nothing is saved, and the model fixes it and calls again.

The calendar has no repeating events. Sarjy adds a repeat as copies: two weeks ahead for daily,
four weeks for weekly. Work days differ by person (Sunday to Thursday in Egypt, Monday to Friday
in many places), so Sarjy takes them from its memory, or asks once and saves the answer.

## Model comparison

`backend/evals/calendar_cases.py` runs the real agent through three conversations, in English, in
Arabic and in a mix, five messages each: add three events, correct one, change two, cancel two,
clear a day. After every message it checks the calendar, the reply's language, and that each kind
of change came in one tool call. Results on 2026-12-09:

| Model | Provider | Result | Time per message |
|---|---|---|---|
| Muse Ember 1.1 (Meta) | OpenRouter, free | 15 of 15 passed, 46 model calls | 5 to 9 s |
| Qwen 3.8 27B | Groq | Failed the first message: called `add_details`, a tool that does not exist | |
| Llama 3.3 70B | Groq | Not run: the model is not available to our key | |
| gpt-oss-120b | Groq | Not run yet on these conversations | |

Muse Ember's one slip: an Arabic reply that opened with the English word "Done".

## Out of scope

- Editing events by hand, and drag and drop.
- Reading existing Google events into Sarjy (two-way sync).
- True recurring events (repeats are added as copies), reminders and notifications.
- Weather.

## Deep dive

Bilingual Arabic and English voice. It's written up separately.
