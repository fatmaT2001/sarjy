# Sarjy API reference

The backend is a FastAPI app. In production it runs on the same domain as the web app, so every
route is under `https://sarjy-voice-fatma.vercel.app/api/...`. Locally it runs on
`http://localhost:8000/api/...`.

All bodies are JSON. Times are ISO 8601 with a UTC offset, for example `2026-12-11T17:00:00Z`.

## Contents

- [Authentication](#authentication)
- [Errors](#errors)
- [Conversations](#conversations)
- [Messages and the streamed answer](#messages-and-the-streamed-answer)
- [Voice calls](#voice-calls)
- [Memory](#memory)
- [Profile](#profile)
- [Calendar](#calendar)
- [Google Calendar and Google Tasks](#google-calendar-and-google-tasks)

---

## Authentication

Every route needs the user's Supabase access token, except `GET /api/google/callback`.

### How the token travels

1. **Sign-in.** The user signs in with Google or with email and password through Supabase. Supabase
   gives the browser a session with an **access token**: a JWT signed by Supabase. The
   `@supabase/ssr` client keeps the session in cookies, and `frontend/middleware.ts` refreshes it
   before it expires.
2. **Each request.** `request()` in `frontend/lib/api.ts` reads the current session and sends the
   token in a header:
   ```http
   Authorization: Bearer eyJhbGciOiJFUzI1NiIsImtpZCI6...
   ```
3. **The check.** `get_current_user` in `backend/src/sarjy/main.py` checks the token itself, with
   no call to Supabase per request:
   - the signature, against Supabase's public keys from
     `https://<project>.supabase.co/auth/v1/.well-known/jwks.json` (fetched once, cached for a day,
     fetched again when a token is signed with a new key);
   - the algorithm, `ES256`;
   - the audience, `authenticated`;
   - the expiry.
4. **The user.** The user id is the token's `sub` claim. Every route works only with that user's
   data: each database query filters by it.

### Authorization

A user can only reach their own rows. Asking for another user's conversation answers
**404 Not Found**, the same as a conversation that does not exist, so nothing about it leaks.

The database also has row-level security on every table, as a second lock for any direct
Supabase access. The backend's own connection bypasses it, so the filtering in the backend is what
protects the data.

### Two other kinds of token

- **LiveKit token, for voice calls.** `POST /api/conversations/{id}/voice` returns a token signed
  with the LiveKit API secret. It lets the browser join only that call's room, and it carries the
  user and conversation ids for the voice worker. The browser cannot change them without breaking
  the signature.
- **Google's `state`, for the Google callback.** Google's redirect carries no Supabase token, so
  the backend signs the user id and a 10-minute expiry with HMAC and sends it to Google as `state`.
  The callback accepts only a `state` with a valid signature that has not expired.

---

## Errors

Every error is JSON with a `detail` message:

```json
{ "detail": "Conversation not found" }
```

**Any signed-in route can answer:**

| Status | When | `detail` |
|---|---|---|
| 401 | No token, or the token is invalid or expired | `"Sign in required"` or `"Invalid session"` |
| 422 | The body or the query parameters are wrong | FastAPI's list of the invalid fields |
| 429 | A provider (model, Google) refused for too many requests | `"Sarjy is getting too many requests right now. Please try again in a minute."` |
| 500 | Anything unexpected; logged with its request | `"Something went wrong on our side. Please try again."` |

Each route below lists only its own extra errors.

---

## Conversations

### `GET /api/conversations`

The user's conversations, most recently updated first.

**Response** `200`
```json
[
  {
    "id": "6f1c2a3e-8b0d-4a51-9a5e-2f0c7d9b1e42",
    "title": "Planning the week",
    "created_at": "2026-12-10T09:12:03.512Z",
    "updated_at": "2026-12-10T09:20:41.004Z"
  }
]
```

### `POST /api/conversations`

Creates a conversation. The title is optional; the page sends `{}` and generates a title later.

**Request**
```json
{}
```
```json
{ "title": "Trip to Alexandria" }
```

**Response** `201`
```json
{
  "id": "6f1c2a3e-8b0d-4a51-9a5e-2f0c7d9b1e42",
  "title": "New conversation",
  "created_at": "2026-12-10T09:12:03.512Z",
  "updated_at": "2026-12-10T09:12:03.512Z"
}
```

### `DELETE /api/conversations/{id}`

Deletes the conversation and its messages.

**Response** `204`, no body.

**Errors:** `404` `"Conversation not found"`.

### `POST /api/conversations/{id}/title`

Writes a short title, at most six words, from the conversation's messages, and saves it.

**Request:** no body.

**Response** `200`, the updated conversation:
```json
{
  "id": "6f1c2a3e-8b0d-4a51-9a5e-2f0c7d9b1e42",
  "title": "Gym and dinner plans",
  "created_at": "2026-12-10T09:12:03.512Z",
  "updated_at": "2026-12-10T09:21:10.380Z"
}
```

**Errors:** `404` `"Conversation not found"`; `409` `"Conversation has no messages yet"`.

---

## Messages and the streamed answer

### `GET /api/conversations/{id}/messages`

The conversation's messages, oldest first. Typed and spoken messages are both here.

**Response** `200`
```json
[
  {
    "id": "a8d3e1f0-1c2b-4f6a-8e9d-0b1c2d3e4f50",
    "conversation_id": "6f1c2a3e-8b0d-4a51-9a5e-2f0c7d9b1e42",
    "role": "user",
    "content": "Add gym Thursday at 7pm",
    "created_at": "2026-12-10T09:20:30.100Z"
  },
  {
    "id": "b9e4f2a1-2d3c-4a7b-9f0e-1c2d3e4f5a61",
    "conversation_id": "6f1c2a3e-8b0d-4a51-9a5e-2f0c7d9b1e42",
    "role": "assistant",
    "content": "Added gym on Thursday, 7 to 8 pm.",
    "created_at": "2026-12-10T09:20:36.420Z"
  }
]
```

**Errors:** `404` `"Conversation not found"`.

### `POST /api/conversations/{id}/messages`

Sends a typed message. The backend saves it, runs Sarjy, and **streams what Sarjy does**: each
tool as it starts and ends, then the answer. When the stream ends, the answer is saved too, with
the tool calls behind it, so the next message knows what Sarjy did.

**Request**
```json
{ "content": "Add gym Thursday at 7pm" }
```

`content` is 1 to 20,000 characters.

**Response** `200`, `Content-Type: application/x-ndjson`: one JSON object per line, sent as they
happen.
```json
{"type": "tool_start", "name": "update_calendar"}
{"type": "tool_end", "name": "update_calendar", "ok": true}
{"type": "text", "text": "Added gym on Thursday, 7 to 8 pm."}
{"type": "done"}
```

| Event | Fields | Meaning |
|---|---|---|
| `text` | `text` | The answer. Only the last model call's words are sent: what the model writes before a tool call is not. |
| `tool_start` | `name` | A tool began: `update_calendar`, `update_memory`, or `list_events` (for days outside the calendar the prompt shows). |
| `tool_end` | `name`, `ok` | The tool finished. After a successful calendar tool, reload the calendar. |
| `heartbeat` | | Sent after 5 seconds of quiet, so the connection is known to be alive. |
| `done` | | The answer is complete. |
| `error` | `reason`: `"rate_limited"` or `"failed"` | The answer failed. Nothing more comes. |

**Errors:** `404` `"Conversation not found"`, before the stream starts. Once the stream has
started, its status is already `200`, so a failure arrives as an `error` event instead:
```json
{"type": "error", "reason": "rate_limited"}
```

---

## Voice calls

### `POST /api/conversations/{id}/voice`

Starts a voice call for the conversation. The backend creates a new LiveKit room for this call and
dispatches the `sarjy` voice agent into it. The browser connects to the room with the returned URL
and token.

**Request:** no body.

**Response** `200`
```json
{
  "url": "wss://sarjy-xxxxxxxx.livekit.cloud",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

**Errors:** `404` `"Conversation not found"`.

During the call, the voice agent saves every message to the conversation, so
`GET /api/conversations/{id}/messages` shows them. When Sarjy changes the calendar, the agent sends
a data message with topic `calendar` on the room; the page reloads the calendar when it arrives.

---

## Memory

What Sarjy remembers about the user, across all conversations.

### `GET /api/memory`

**Response** `200`
```json
{ "long_term_memory": "Name: Mona. Lives in Amman. Works Sunday to Thursday." }
```

An empty memory is `""`.

**Errors:** `404` `"User profile not found"`.

### `PUT /api/memory`

Replaces the whole memory. The page uses it to clear the memory.

**Request**
```json
{ "long_term_memory": "" }
```

`long_term_memory` is up to 12,000 characters.

**Response** `200`
```json
{ "long_term_memory": "" }
```

**Errors:** `404` `"User profile not found"`.

---

## Profile

### `PUT /api/profile/timezone`

Saves the user's timezone. The page sends the browser's timezone on every load. Sarjy reads and
writes every time in it, and converts to UTC for storage.

**Request**
```json
{ "timezone": "Africa/Cairo" }
```

`timezone` is an IANA name.

**Response** `204`, no body.

**Errors:** `422` `"Unknown timezone"`.

---

## Calendar

### `GET /api/events?start=...&end=...`

The events and tasks that overlap a time range: the range the calendar is showing.

**Query parameters**

| Name | Example | Notes |
|---|---|---|
| `start` | `2026-12-06T00:00:00Z` | Must have a UTC offset |
| `end` | `2026-12-13T00:00:00Z` | Must have a UTC offset |

```http
GET /api/events?start=2026-12-06T00:00:00Z&end=2026-12-13T00:00:00Z
```

**Response** `200`
```json
[
  {
    "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
    "title": "Gym",
    "start": "2026-12-10T17:00:00Z",
    "end": "2026-12-10T18:00:00Z",
    "all_day": false,
    "notes": "",
    "kind": "event",
    "done": false,
    "synced": true,
    "updated_at": "2026-12-10T09:20:35.900Z"
  },
  {
    "id": "d2e3f4a5-b6c7-4d8e-9f0a-1b2c3d4e5f60",
    "title": "Pay the electricity bill",
    "start": "2026-12-11T22:00:00Z",
    "end": "2026-12-12T22:00:00Z",
    "all_day": true,
    "notes": "",
    "kind": "task",
    "done": false,
    "synced": false,
    "updated_at": "2026-12-10T09:25:02.115Z"
  }
]
```

| Field | Meaning |
|---|---|
| `kind` | `"event"`, or `"task"`: a to-do on one day that can be marked done |
| `all_day` | An all-day item ends at midnight after its last day, in the user's timezone |
| `synced` | It has been copied to Google Calendar (events) or Google Tasks (tasks) |
| `updated_at` | Changes when Sarjy changes the item; the page uses it to make changed items glow |

**Errors:** `422` `"start and end need a UTC offset"`.

The calendar is changed only by Sarjy, through its tools, so there are no routes to create, change
or delete events.

---

## Google Calendar and Google Tasks

### `GET /api/google`

Whether the user has connected Google.

**Response** `200`
```json
{ "connected": true }
```

### `POST /api/google/connect`

Returns Google's consent page. The browser goes to it; after the user agrees, Google sends them to
`/api/google/callback`.

**Request:** no body.

**Response** `200`
```json
{
  "url": "https://accounts.google.com/o/oauth2/v2/auth?client_id=...&redirect_uri=https%3A%2F%2Fsarjy-voice-fatma.vercel.app%2Fapi%2Fgoogle%2Fcallback&response_type=code&scope=https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fcalendar.events+https%3A%2F%2Fwww.googleapis.com%2Fauth%2Ftasks&access_type=offline&prompt=consent&state=..."
}
```

The scopes asked for: `calendar.events` (the user's calendar events) and `tasks` (Google Tasks).

**Errors:** `503` `"Google Calendar is not set up"` when the server has no Google client id.

### `GET /api/google/callback?code=...&state=...`

Called by Google, not by the page. No Supabase token: the signed `state` says which user it is.

The backend checks `state`, exchanges `code` for a refresh token, saves it, and copies the events
and tasks of the next 90 days to Google. Then it **redirects** the browser back to the app:

| Outcome | Redirect |
|---|---|
| Connected | `https://sarjy-voice-fatma.vercel.app/?google=connected` |
| Bad or expired `state`, no `code`, the user refused, or Google refused the code | `https://sarjy-voice-fatma.vercel.app/?google=failed` |

It never answers with an error status; the page reads `google=failed` and shows a message.

### `DELETE /api/google`

Disconnects Google. The backend deletes the saved token, asks Google to revoke it, and forgets which
Google items Sarjy's items were copied to. Events and tasks already in Google stay there.

**Request:** no body.

**Response** `204`, no body. Safe to call when Google is not connected.
