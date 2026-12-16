"""Google Calendar sync (app -> Google), plus reading manually added events.

The backend authenticates as a Google service account. Each staff member's calendar
must be shared with the service account's email ("Make changes to events"), and with
the staff member as view-only. The database stays the source of truth.

All datetimes passed in and returned are naive clinic-local times (UTC+3), like the
ones stored on bookings. Google requires an explicit offset, which is added here.
"""
import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from backend.settings import settings

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
TIMEZONE = "Europe/Istanbul"
# Türkiye is UTC+3 all year (no DST since 2016).
CLINIC_TZ = timezone(timedelta(hours=3))

# Events created by this app carry this private property, so they can be told apart
# from events added by hand. App bookings are already checked against the database.
BOOKING_ID_PROPERTY = "estetik_booking_id"


class CalendarSlotUnavailable(Exception):
    """Raised when a booking slot overlaps an event added by hand in Google Calendar."""


@dataclass(frozen=True)
class BusyPeriod:
    start: datetime  # naive clinic-local
    end: datetime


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


def _to_rfc3339(dt: datetime) -> str:
    """Naive clinic-local -> '2026-12-16T10:00:00+03:00' (Google rejects times without an offset)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CLINIC_TZ)
    return dt.isoformat()


def _parse_event_time(value: dict) -> datetime:
    """Google event start/end -> naive clinic-local datetime."""
    if "dateTime" in value:  # timed event, e.g. '2026-12-16T10:00:00+03:00' or '...Z'
        return datetime.fromisoformat(value["dateTime"]).astimezone(CLINIC_TZ).replace(tzinfo=None)
    # All-day event: {'date': '2026-12-16'}; the end date is exclusive.
    return datetime.combine(date.fromisoformat(value["date"]), datetime.min.time())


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


def _list_busy_sync(calendar_id: str, start: datetime, end: datetime) -> list[BusyPeriod]:
    events = _client().events()
    busy: list[BusyPeriod] = []
    page_token = None
    while True:
        page = events.list(
            calendarId=calendar_id,
            timeMin=_to_rfc3339(start),
            timeMax=_to_rfc3339(end),
            singleEvents=True,  # expand recurring events into single occurrences
            pageToken=page_token,
        ).execute()
        for event in page.get("items", []):
            if event.get("status") == "cancelled":
                continue
            if event.get("transparency") == "transparent":  # marked "Free" in Google
                continue
            private = event.get("extendedProperties", {}).get("private", {})
            if BOOKING_ID_PROPERTY in private:  # created by this app
                continue
            busy.append(BusyPeriod(_parse_event_time(event["start"]), _parse_event_time(event["end"])))
        page_token = page.get("nextPageToken")
        if not page_token:
            return busy


async def list_busy_periods(calendar_id: str, start: datetime, end: datetime) -> list[BusyPeriod]:
    """Events added by hand (leave, breaks, holidays...) overlapping [start, end).

    Events created by this app and events marked as "Free" are left out.
    """
    return await asyncio.to_thread(_list_busy_sync, calendar_id, start, end)


async def create_event(
    calendar_id: str,
    summary: str,
    description: str,
    start: datetime,
    end: datetime,
    booking_id: int,
) -> str:
    """Create an event and return its Google event id."""
    body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": _to_rfc3339(start), "timeZone": TIMEZONE},
        "end": {"dateTime": _to_rfc3339(end), "timeZone": TIMEZONE},
        "extendedProperties": {"private": {BOOKING_ID_PROPERTY: str(booking_id)}},
    }
    return await asyncio.to_thread(_create_event_sync, calendar_id, body)


async def delete_event(calendar_id: str, event_id: str) -> None:
    await asyncio.to_thread(_delete_event_sync, calendar_id, event_id)
