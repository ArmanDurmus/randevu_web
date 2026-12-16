"""Booking flow:

    client requests  ->  PENDING  --admin accepts-->  CONFIRMED (event on Google Calendar)
                                  --admin rejects-->  REJECTED
    client cancels (PENDING or CONFIRMED)       -->  CANCELLED (event removed)
    client reschedules a CONFIRMED booking      -->  back to PENDING (event removed until re-accepted)
"""
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.database import DBSession
from backend.models.db_booking import ACTIVE_STATUSES, Booking, BookingStatus
from backend.models.db_procedure import Procedure
from backend.models.db_staff import Staff
from backend.schemas.booking_schema import (
    AdminBookingView,
    BookingRequest,
    ClientBookingUpdate,
    PublicBookingView,
)
from backend.services import calendar_service
from backend.services import sms_service as sms_sender
from backend.settings import settings
from backend import messages as msg

logger = logging.getLogger(__name__)

BOOKING_DURATION = timedelta(minutes=15)
MAX_ADVANCE_BOOKING = timedelta(days=14)
# Offered start times: work_day_start, +15 min, +30 min, ... (last one must still
# finish by work_day_end).
SLOT_STEP = timedelta(minutes=15)

# Booking times are stored as naive clinic-local datetimes (UTC+3), so everything is
# normalised to this zone before comparing.
CLINIC_TZ = calendar_service.CLINIC_TZ


class StaffNotFoundError(Exception):
    pass

class ProcedureNotFoundError(Exception):
    pass

class BookingNotFoundError(Exception):
    pass

class BookingConflictError(Exception):
    pass

class BookingWindowError(Exception):
    """Start time is in the past, too far ahead, or not an offered slot within working hours."""

class InvalidBookingStateError(Exception):
    """The action isn't allowed in the booking's current status (or it has already started)."""


# ---------- helpers ----------

def _now() -> datetime:
    return datetime.now(CLINIC_TZ).replace(tzinfo=None)


def _to_clinic_time(dt: datetime) -> datetime:
    """Aware datetimes are converted to clinic time; naive ones are assumed to be clinic time already."""
    if dt.tzinfo is not None:
        return dt.astimezone(CLINIC_TZ).replace(tzinfo=None)
    return dt


def _working_slots(day: date) -> list[datetime]:
    """Every start time offered on `day` within working hours, ignoring existing bookings."""
    if day.weekday() not in settings.work_days:
        return []
    
    if day.weekday() == settings.work_day_saturday:
        slot = datetime.combine(day, settings.work_day_weekend_start)
        day_end = datetime.combine(day, settings.work_day_weekend_end)
    else:
        slot = datetime.combine(day, settings.work_day_start)
        day_end = datetime.combine(day, settings.work_day_end)
    slots = []
    while slot + BOOKING_DURATION <= day_end:
        slots.append(slot)
        slot += SLOT_STEP
    return slots


def _validate_window(start_time: datetime) -> None:
    now = _now()
    if start_time <= now:
        raise BookingWindowError(msg.TIME_IN_PAST)
    if start_time > now + MAX_ADVANCE_BOOKING:
        raise BookingWindowError(msg.TOO_FAR_AHEAD.format(days=MAX_ADVANCE_BOOKING.days))
    # Enforced here too, not just by what the frontend shows, so a hand-crafted
    # request can't book 03:00 or 10:07.
    if start_time not in _working_slots(start_time.date()):
        raise BookingWindowError(msg.OUTSIDE_WORKING_HOURS)


def _require_status(booking: Booking, *allowed: BookingStatus) -> None:
    if booking.status not in allowed:
        raise InvalidBookingStateError(
            msg.ACTION_NOT_ALLOWED_FOR_STATUS.format(status=msg.STATUS_LABELS[booking.status.value])
        )
    if booking.start_time <= _now():
        raise InvalidBookingStateError(msg.BOOKING_ALREADY_STARTED)


async def _get_staff_for_update(staff_id: int, session: DBSession) -> Staff:
    # Locking the staff row serialises concurrent bookings for the same staff member,
    # so two requests can't both pass the conflict check for the same slot.
    staff = await session.scalar(
        select(Staff)
        .where(Staff.id == staff_id, Staff.is_active.is_(True))
        .with_for_update()
    )
    if staff is None:
        raise StaffNotFoundError(msg.STAFF_NOT_FOUND)
    return staff


async def _get_procedure(procedure_id: int, session: DBSession) -> Procedure:
    procedure = await session.get(Procedure, procedure_id)
    if procedure is None:
        raise ProcedureNotFoundError(msg.PROCEDURE_NOT_FOUND)
    return procedure


async def _check_conflict(
    staff_id: int,
    start_time: datetime,
    end_time: datetime,
    session: DBSession,
    ignore_booking_id: int | None = None,
) -> None:
    # Pending requests hold their slot too, so the admin never has to choose
    # between two overlapping requests.
    conflict_query = (
        select(Booking.id)
        .where(
            Booking.staff_id == staff_id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.start_time < end_time,
            Booking.end_time > start_time,
        )
        .limit(1)
    )
    if ignore_booking_id is not None:
        conflict_query = conflict_query.where(Booking.id != ignore_booking_id)

    if await session.scalar(conflict_query) is not None:
        raise BookingConflictError(msg.SLOT_TAKEN)


async def _calendar_busy_periods(
    staff: Staff, start: datetime, end: datetime
) -> list[calendar_service.BusyPeriod]:
    """Events added by hand to the staff member's Google Calendar (leave, breaks...).

    Returns [] when calendar sync is off, the staff member has no calendar, or Google
    can't be reached. Failing open keeps the booking page working during a Google
    outage; the database check still prevents double bookings, and the admin reviews
    every request anyway.
    """
    if not calendar_service.is_enabled() or not staff.google_calendar_id:
        return []
    try:
        return await calendar_service.list_busy_periods(staff.google_calendar_id, start, end)
    except Exception:
        logger.exception("Could not read Google Calendar for staff %s", staff.id)
        return []


def _overlaps(start: datetime, end: datetime, periods) -> bool:
    return any(p.start < end and p.end > start for p in periods)


async def _check_calendar(staff: Staff, start_time: datetime, end_time: datetime) -> None:
    if _overlaps(start_time, end_time, await _calendar_busy_periods(staff, start_time, end_time)):
        raise calendar_service.CalendarSlotUnavailable(msg.CALENDAR_BUSY)


def _with_relations(query):
    return query.options(selectinload(Booking.staff), selectinload(Booking.procedure))


async def _get_booking_for_update(session: DBSession, *where) -> Booking:
    booking = await session.scalar(
        _with_relations(select(Booking)).where(*where).with_for_update(of=Booking)
    )
    if booking is None:
        raise BookingNotFoundError(msg.BOOKING_NOT_FOUND)
    return booking


def _manage_link(booking: Booking) -> str:
    return f"{settings.frontend_base_url}/manage/{booking.manage_token}"


def _admin_link(booking: Booking) -> str:
    return f"{settings.frontend_base_url}/admin/bookings/{booking.id}"


async def _notify(phone_number: str, message: str) -> None:
    # The booking is already saved, so an SMS failure should not fail the request.
    try:
        await sms_sender.send_sms_call(phone_number, message)
    except Exception:
        logger.exception("Failed to send SMS to %s", phone_number)


def _to_public_view(booking: Booking) -> PublicBookingView:
    return PublicBookingView(
        procedure_id=booking.procedure_id,
        procedure_name=booking.procedure.operation,
        staff_id=booking.staff_id,
        staff_name=f"{booking.staff.first_name} {booking.staff.last_name}",
        start_time=booking.start_time,
        end_time=booking.end_time,
        status=booking.status,
    )


def _to_admin_view(booking: Booking) -> AdminBookingView:
    return AdminBookingView(
        **_to_public_view(booking).model_dump(),
        id=booking.id,
        phone_number=booking.phone_number,
        first_name=booking.first_name,
        last_name=booking.last_name,
        created_at=booking.created_at,
        calendar_synced=booking.google_event_id is not None,
    )


# ---------- Google Calendar ----------
# Calendar calls happen after the DB commit and never fail the request: the booking
# is what matters. A failed sync shows up as calendar_synced=false in the admin
# view, and the admin can retry it with POST /booking/{id}/calendar-sync.

async def _add_to_calendar(booking: Booking, session: DBSession) -> None:
    calendar_id = booking.staff.google_calendar_id
    if not calendar_service.is_enabled() or calendar_id is None:
        return
    try:
        # No phone number in the event: calendars are visible to staff and stored at
        # Google. The admin link opens the admin page, which shows the contact details.
        event_id = await calendar_service.create_event(
            calendar_id,
            summary=f"{booking.first_name} {booking.last_name} - {booking.procedure.operation} - {booking.staff.first_name} {booking.staff.last_name}",
            description=(
                f"Islem: {booking.procedure.operation}\n"
                f"Randevu detayi (yonetici): {_admin_link(booking)}\n"
                f"Degistir / iptal et: {_manage_link(booking)}"
            ),
            start=booking.start_time,
            end=booking.end_time,
            booking_id=booking.id,
        )
    except Exception:
        # Don't fail the request: the booking is already CONFIRMED in the DB and the
        # client still needs their SMS. The admin page shows calendar_synced=false
        # and a retry button.
        logger.exception("Failed to create calendar event for booking %s", booking.id)
        return
    booking.google_calendar_id = calendar_id
    booking.google_event_id = event_id
    await session.commit()  # commit the new event id so retry_calendar_sync doesn't try again


async def _remove_from_calendar(calendar_id: str | None, event_id: str | None) -> None:
    if not calendar_service.is_enabled() or calendar_id is None or event_id is None:
        return
    try:
        await calendar_service.delete_event(calendar_id, event_id)
    except Exception:
        logger.exception("Failed to delete calendar event %s", event_id)


def _detach_calendar_event(booking: Booking) -> tuple[str | None, str | None]:
    """Clear the event ids on the booking (before commit) and return them for deletion (after commit)."""
    ids = (booking.google_calendar_id, booking.google_event_id)
    booking.google_calendar_id = None
    booking.google_event_id = None
    return ids


# ---------- client ----------

async def get_available_slots(staff_id: int, day: date, session: DBSession) -> list[datetime]:
    """Start times a client can pick for this staff member on `day`.

    Hidden: times outside working hours, in the past, beyond the 14-day limit, and any
    time that overlaps a PENDING or CONFIRMED booking. Pending requests never appear on
    Google Calendar, but their slot is still not offered to anyone else.
    """
    staff = await session.get(Staff, staff_id)
    if staff is None or not staff.is_active:
        raise StaffNotFoundError(msg.STAFF_NOT_FOUND)

    now = _now()
    candidates = [s for s in _working_slots(day) if now < s <= now + MAX_ADVANCE_BOOKING]
    if not candidates:
        return []

    day_start = datetime.combine(day, datetime.min.time())
    booked = (await session.execute(
        select(Booking.start_time, Booking.end_time).where(
            Booking.staff_id == staff_id,
            Booking.status.in_(ACTIVE_STATUSES),
            Booking.start_time < day_start + timedelta(days=1),
            Booking.end_time > day_start,
        )
    )).all()

    # One Google request per day, not per slot.
    calendar_busy = await _calendar_busy_periods(
        staff, candidates[0], candidates[-1] + BOOKING_DURATION
    )

    return [
        s for s in candidates
        if not any(b_start < s + BOOKING_DURATION and b_end > s for b_start, b_end in booked)
        and not _overlaps(s, s + BOOKING_DURATION, calendar_busy)
    ]


async def create_booking(data: BookingRequest, session: DBSession) -> PublicBookingView:
    """Client submits a booking request. It waits as PENDING until an admin decides."""
    start_time = _to_clinic_time(data.start_time)
    _validate_window(start_time)

    procedure = await _get_procedure(data.procedure_id, session)
    staff = await _get_staff_for_update(data.staff_id, session)

    end_time = start_time + BOOKING_DURATION
    await _check_conflict(data.staff_id, start_time, end_time, session)
    await _check_calendar(staff, start_time, end_time)

    booking = Booking(
        procedure_id=data.procedure_id,
        phone_number=data.phone_number,
        first_name=data.first_name,
        last_name=data.last_name,
        staff_id=data.staff_id,
        start_time=start_time,
        end_time=end_time,
    )
    booking.procedure = procedure
    booking.staff = staff
    session.add(booking)
    await session.commit()

    await _notify(
        booking.phone_number,
        msg.SMS_REQUEST_RECEIVED.format(link=_manage_link(booking)),
    )
    return _to_public_view(booking)


async def get_by_manage_token(token: str, session: DBSession) -> PublicBookingView:
    booking = await session.scalar(_with_relations(select(Booking)).where(Booking.manage_token == token))
    if booking is None:
        raise BookingNotFoundError(msg.BOOKING_NOT_FOUND)
    return _to_public_view(booking)


async def update_by_token(token: str, data: ClientBookingUpdate, session: DBSession) -> PublicBookingView:
    """Client reschedules. The new time needs admin approval again, so the booking
    goes back to PENDING and any calendar event is removed."""
    booking = await _get_booking_for_update(session, Booking.manage_token == token)
    _require_status(booking, *ACTIVE_STATUSES)

    start_time = _to_clinic_time(data.start_time)
    _validate_window(start_time)
    procedure = await _get_procedure(data.procedure_id, session)
    staff = await _get_staff_for_update(data.staff_id, session)
    end_time = start_time + BOOKING_DURATION
    await _check_conflict(staff.id, start_time, end_time, session, ignore_booking_id=booking.id)
    # The booking's own event (if confirmed) is created by the app, so it's ignored here.
    await _check_calendar(staff, start_time, end_time)

    booking.procedure = procedure
    booking.staff = staff
    booking.start_time = start_time
    booking.end_time = end_time
    booking.status = BookingStatus.PENDING
    old_event = _detach_calendar_event(booking)
    await session.commit()

    await _remove_from_calendar(*old_event)
    await _notify(
        booking.phone_number,
        msg.SMS_RESCHEDULE_RECEIVED.format(link=_manage_link(booking)),
    )
    return _to_public_view(booking)


async def cancel_by_token(token: str, session: DBSession) -> PublicBookingView:
    booking = await _get_booking_for_update(session, Booking.manage_token == token)
    _require_status(booking, *ACTIVE_STATUSES)

    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = _now()
    old_event = _detach_calendar_event(booking)
    await session.commit()

    await _remove_from_calendar(*old_event)
    await _notify(booking.phone_number, msg.SMS_CANCELLED)
    return _to_public_view(booking)


# ---------- admin ----------

async def list_pending(session: DBSession) -> list[AdminBookingView]:
    bookings = await session.scalars(
        _with_relations(select(Booking))
        .where(Booking.status == BookingStatus.PENDING)
        .order_by(Booking.start_time)
    )
    return [_to_admin_view(b) for b in bookings]


async def get_for_admin(booking_id: int, session: DBSession) -> AdminBookingView:
    booking = await session.scalar(_with_relations(select(Booking)).where(Booking.id == booking_id))
    if booking is None:
        raise BookingNotFoundError(msg.BOOKING_NOT_FOUND)
    return _to_admin_view(booking)


async def accept(booking_id: int, session: DBSession) -> AdminBookingView:
    booking = await _get_booking_for_update(session, Booking.id == booking_id)
    _require_status(booking, BookingStatus.PENDING)
    # Someone may have blocked this time in Google after the request came in.
    await _check_calendar(booking.staff, booking.start_time, booking.end_time)

    booking.status = BookingStatus.CONFIRMED
    await session.commit()

    await _add_to_calendar(booking, session)
    await _notify(
        booking.phone_number,
        msg.SMS_CONFIRMED.format(
            when=f"{booking.start_time:%d.%m.%Y %H:%M}", link=_manage_link(booking)
        ),
    )
    return _to_admin_view(booking)


async def reject(booking_id: int, reason: str | None, session: DBSession) -> AdminBookingView:
    booking = await _get_booking_for_update(session, Booking.id == booking_id)
    _require_status(booking, BookingStatus.PENDING)

    booking.status = BookingStatus.REJECTED
    await session.commit()

    message = msg.SMS_REJECTED
    if reason:
        message += msg.SMS_REJECTED_REASON.format(reason=reason)
    await _notify(booking.phone_number, message)
    return _to_admin_view(booking)


async def retry_calendar_sync(booking_id: int, session: DBSession) -> AdminBookingView:
    """Create the calendar event for a confirmed booking whose sync failed earlier."""
    booking = await _get_booking_for_update(session, Booking.id == booking_id)
    _require_status(booking, BookingStatus.CONFIRMED)
    if booking.google_event_id is None:
        await _add_to_calendar(booking, session)
    return _to_admin_view(booking)


async def delete_booking(booking_id: int, session: DBSession) -> None:
    """Permanently remove a booking (and its calendar event)."""
    booking = await _get_booking_for_update(session, Booking.id == booking_id)
    should_notify = booking.status in ACTIVE_STATUSES and booking.start_time > _now()
    phone_number = booking.phone_number
    old_event = (booking.google_calendar_id, booking.google_event_id)

    await session.delete(booking)
    await session.commit()

    await _remove_from_calendar(*old_event)
    # Deleting an upcoming appointment is effectively a cancellation, so tell the client.
    if should_notify:
        await _notify(phone_number, msg.SMS_CANCELLED)
