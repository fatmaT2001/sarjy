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

Sarjy keeps its own calendar, so the product works for every visitor, including guests, with no
setup. Google Calendar is where people already live, so connecting it turns what you planned with
Sarjy into reminders on your phone. The sync is one way (Sarjy to Google) and opt-in, so nothing
touches a user's real calendar unless they ask for it.

## Architecture

- **Frontend:** Next.js on Vercel. The calendar uses FullCalendar.
- **Backend API:** FastAPI on Vercel (Frankfurt), with Supabase Auth and Postgres.
- **Agent:** one LangChain agent that typed chat and voice both run. Groq `gpt-oss-120b` answers
  first, and Gemini is the fallback.
- **Voice:** a LiveKit worker on LiveKit Cloud. Speech to text and text to speech come through
  LiveKit Inference, and both handle Arabic and English.
- **Live updates:** typed chat streams tool events, so the page reloads the calendar when a
  calendar tool finishes. During a call, the worker sends a data message on the room, and the
  page reloads the calendar when it arrives.

## Data model

- `profiles`: the user's memory and timezone.
- `conversations` and `messages`: the chat history, with a running summary of older messages.
- `events`: title, start, end, all-day flag, notes, and the Google event id once synced. Times
  are stored in UTC and shown in the user's timezone.
- `google_connections`: the Google refresh token. Only the backend can read it.

## Agent tools

- `list_events(start_date, end_date)`
- `add_event(title, start, end, all_day, notes)`
- `change_event(event_id, title, start, end, notes)`
- `remove_event(event_id)`
- `update_memory(memory)`

The model gives times in the user's local time. The tools convert them to UTC.

## Out of scope

- Editing events by hand, and drag and drop.
- Reading existing Google events into Sarjy (two-way sync).
- Recurring events, reminders and notifications.
- Weather.

## Deep dive

Bilingual Arabic and English voice. It's written up separately.
