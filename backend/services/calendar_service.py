"""Google Calendar sync (one-way: app -> Google).

The backend authenticates as a Google service account. Each staff member's calendar
must be shared with the service account's email ("Make changes to events"), and with
the staff member as view-only. The database stays the source of truth.

"""
import asyncio
from datetime import datetime
from functools import lru_cache

from backend.settings import settings

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
TIMEZONE = "Europe/Istanbul"

class CalendarSlotUnavailable(Exception):
    """Raised when a booking slot is already taken in Google Calendar."""


def is_enabled() -> bool:
    return settings.google_service_account_file is not None


@lru_cache(maxsize=1)
def _credentials():
    from google.oauth2 import service_account
    return service_account.Credentials.from_service_account_file(
        settings.google_service_account_file, scopes=SCOPES
    )


def _client():
    # A new client per call: the underlying httplib2 transport isn't thread-safe,
    # and calls run in worker threads via asyncio.to_thread.
    from googleapiclient.discovery import build
    return build("calendar", "v3", credentials=_credentials(), cache_discovery=False)


def _create_event_sync(calendar_id: str, body: dict) -> str:
    event = _client().events().insert(calendarId=calendar_id, body=body).execute()
    return event["id"]


def _delete_event_sync(calendar_id: str, event_id: str) -> None:
    from googleapiclient.errors import HttpError
    try:
        _client().events().delete(calendarId=calendar_id, eventId=event_id).execute()
    except HttpError as e:
        if e.resp.status in (404, 410):  # already deleted, e.g. by hand in Google
            return
        raise

def check_space(calendar_id: str, start: datetime, end: datetime) -> bool:
    """Return True if the given time range is free in the given calendar."""
    events = (
        _client()
        .events()
        .list(
            calendarId=calendar_id,
            timeMin=start.isoformat(),
            timeMax=end.isoformat(),
            singleEvents=True,
        )
        .execute()
    )
    return len(events.get("items", [])) == 0


async def create_event(
    calendar_id: str,
    summary: str,
    description: str,
    start: datetime,
    end: datetime,
) -> str:
    """Create an event and return its Google event id. `start`/`end` are naive clinic-local times."""
    body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start.isoformat(), "timeZone": TIMEZONE},
        "end": {"dateTime": end.isoformat(), "timeZone": TIMEZONE},
    }
    return await asyncio.to_thread(_create_event_sync, calendar_id, body)


async def delete_event(calendar_id: str, event_id: str) -> None:
    await asyncio.to_thread(_delete_event_sync, calendar_id, event_id)
