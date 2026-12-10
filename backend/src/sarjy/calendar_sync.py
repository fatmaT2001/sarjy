"""Copies Sarjy's calendar into Google, one way, once the user connects it: events to Google
Calendar, tasks to Google Tasks.

Google's client libraries are synchronous; four REST endpoints through httpx are enough.
"""

import asyncio
import hashlib
import hmac
import logging
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx

from sarjy.config import settings
from sarjy.data.models import Event
from sarjy.data.repositories.events import EventRepository
from sarjy.data.repositories.google_connections import GoogleConnectionRepository
from sarjy.data.session import SessionFactory

logger = logging.getLogger(__name__)

event_repository = EventRepository()
connection_repository = GoogleConnectionRepository()

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/{calendar}/events"
TASKS_URL = "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks"
TASKS_SCOPE = "https://www.googleapis.com/auth/tasks"
SCOPE = f"https://www.googleapis.com/auth/calendar.events {TASKS_SCOPE}"
STATE_TTL = 10 * 60
# Google limits requests per user per minute; a long list of new events goes a few at a time.
PARALLEL = 5
# How far ahead the events already planned are copied when the user connects.
COPY_AHEAD = timedelta(days=90)


def sign(text: str) -> str:
    return hmac.new(
        settings.google_client_secret.encode(), text.encode(), hashlib.sha256
    ).hexdigest()


def make_state(user_id: UUID) -> str:
    """Ties Google's redirect back to the user who started it, for ten minutes."""
    payload = f"{user_id}.{int(time.time()) + STATE_TTL}"
    return f"{payload}.{sign(payload)}"


def read_state(state: str) -> UUID | None:
    payload, _, signature = state.rpartition(".")
    user_id, _, expires = payload.partition(".")
    if not hmac.compare_digest(sign(payload), signature) or not expires.isdigit():
        return None
    if int(expires) < time.time():
        return None
    try:
        return UUID(user_id)
    except ValueError:
        return None


def consent_url(user_id: UUID) -> str:
    # Offline access with a fresh consent always returns a refresh token.
    return f"{AUTH_URL}?" + urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": make_state(user_id),
        }
    )


async def exchange_code(code: str) -> str:
    """The refresh token for the code Google sends back after consent."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        response.raise_for_status()
        return response.json()["refresh_token"]


async def revoke(refresh_token: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(REVOKE_URL, params={"token": refresh_token})
    except httpx.HTTPError:
        logger.exception("revoking the Google token failed")


def to_google(event: Event, timezone: str) -> dict:
    zone = ZoneInfo(timezone)

    # Sarjy and Google both end an all-day event at the start of the day after it.
    def when(moment: datetime) -> dict:
        if event.all_day:
            return {"date": f"{moment.astimezone(zone):%Y-%m-%d}"}
        return {"dateTime": moment.isoformat(), "timeZone": timezone}

    return {
        "summary": event.title,
        "description": event.notes,
        "start": when(event.starts_at),
        "end": when(event.ends_at),
    }


def to_google_task(event: Event, timezone: str) -> dict:
    # Google keeps only the date of a task's due time.
    day = event.starts_at.astimezone(ZoneInfo(timezone))
    return {
        "title": event.title,
        "notes": event.notes,
        "due": f"{day:%Y-%m-%d}T00:00:00.000Z",
        "status": "completed" if event.done else "needsAction",
        # Undoing a task clears its completion time as well.
        **({} if event.done else {"completed": None}),
    }


async def sync(
    user_id: UUID, timezone: str, saved: Sequence[Event] = (), removed: Sequence[Event] = ()
) -> None:
    """Copies added and changed events to Google and deletes removed ones there. Sarjy's own
    calendar is already saved, so a failure is logged and never reaches the user."""
    try:
        async with SessionFactory() as db:
            connection = await connection_repository.get(db, user_id)
            if connection is None:
                return
            async with httpx.AsyncClient(timeout=10) as client:
                token = await client.post(
                    TOKEN_URL,
                    data={
                        "refresh_token": connection.refresh_token,
                        "client_id": settings.google_client_id,
                        "client_secret": settings.google_client_secret,
                        "grant_type": "refresh_token",
                    },
                )
                token.raise_for_status()
                granted = token.json()
                headers = {"Authorization": f"Bearer {granted['access_token']}"}
                # Connected before tasks existed, or unticked on Google's consent screen.
                if TASKS_SCOPE not in granted.get("scope", "").split():
                    if any(event.kind == "task" for event in [*saved, *removed]):
                        logger.warning("Tasks not synced: Google Tasks access was not granted")
                    saved = [event for event in saved if event.kind != "task"]
                    removed = [event for event in removed if event.kind != "task"]
                events_url = EVENTS_URL.format(calendar=quote(connection.calendar_id))
                limit = asyncio.Semaphore(PARALLEL)

                async def push(event: Event) -> str | None:
                    """The new Google id, when the event is created there."""
                    if event.kind == "task":
                        url, body = TASKS_URL, to_google_task(event, timezone)
                    else:
                        url, body = events_url, to_google(event, timezone)
                    async with limit:
                        if event.google_event_id:
                            response = await client.patch(
                                f"{url}/{event.google_event_id}", headers=headers, json=body
                            )
                            # Deleted on Google's side: it is created again.
                            if response.status_code not in (404, 410):
                                response.raise_for_status()
                                return None
                        response = await client.post(url, headers=headers, json=body)
                        response.raise_for_status()
                        return response.json()["id"]

                async def drop(event: Event) -> None:
                    url = TASKS_URL if event.kind == "task" else events_url
                    async with limit:
                        response = await client.delete(
                            f"{url}/{event.google_event_id}", headers=headers
                        )
                        if response.status_code not in (404, 410):
                            response.raise_for_status()

                pushed = await asyncio.gather(*map(push, saved), return_exceptions=True)
                dropped = await asyncio.gather(
                    *(drop(event) for event in removed if event.google_event_id),
                    return_exceptions=True,
                )
            for failure in [r for r in [*pushed, *dropped] if isinstance(r, Exception)]:
                logger.error("Google Calendar sync of one event failed: %r", failure)
            # Saved even when others failed, so a later change patches instead of copying again.
            new_ids = {
                event.id: google_id
                for event, google_id in zip(saved, pushed, strict=True)
                if isinstance(google_id, str)
            }
            if new_ids:
                await event_repository.set_google_ids(db, new_ids)
    except Exception:
        logger.exception("Google Calendar sync failed")


async def copy_upcoming(user_id: UUID, timezone: str) -> None:
    """Copies the events already planned, from now on, right after the user connects."""
    now = datetime.now(UTC)
    async with SessionFactory() as db:
        events = await event_repository.list_between(db, user_id, now, now + COPY_AHEAD)
    await sync(user_id, timezone, saved=[event for event in events if not event.google_event_id])
