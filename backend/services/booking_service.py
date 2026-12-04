import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.database import DBSession
from backend.models.db_booking import Booking, BookingStatus
from backend.models.db_procedure import Procedure
from backend.models.db_staff import Staff
from backend.schemas.booking_schema import (
    BookingRequest,
    BookingView,
    ClientBookingUpdate,
    PublicBookingView,
)
from backend.services import sms_service as sms_sender
from backend.settings import settings

logger = logging.getLogger(__name__)

BOOKING_DURATION = timedelta(minutes=30)
MAX_ADVANCE_BOOKING = timedelta(days=14)

# Türkiye is UTC+3 all year (no DST since 2016). Booking times are stored as naive
# clinic-local datetimes, so everything is normalised to this zone before comparing.
CLINIC_TZ = timezone(timedelta(hours=3))


class StaffNotFoundError(Exception):
    pass

class ProcedureNotFoundError(Exception):
    pass

class BookingNotFoundError(Exception):
    pass

class BookingConflictError(Exception):
    pass

class BookingWindowError(Exception):
    """Start time is in the past or further ahead than MAX_ADVANCE_BOOKING."""

class BookingNotActiveError(Exception):
    """Booking is already cancelled or has already started."""

class NotAllowedError(Exception):
    pass


# ---------- helpers ----------

def _now() -> datetime:
    return datetime.now(CLINIC_TZ).replace(tzinfo=None)


def _to_clinic_time(dt: datetime) -> datetime:
    """Aware datetimes are converted to clinic time; naive ones are assumed to be clinic time already."""
    if dt.tzinfo is not None:
        return dt.astimezone(CLINIC_TZ).replace(tzinfo=None)
    return dt


def _validate_window(start_time: datetime) -> None:
    now = _now()
    if start_time <= now:
        raise BookingWindowError("Gecmis bir saat icin randevu alinamaz")
    if start_time > now + MAX_ADVANCE_BOOKING:
        raise BookingWindowError(
            f"Randevular en fazla {MAX_ADVANCE_BOOKING.days} gun sonrasi icin alinabilir"
        )


def _ensure_modifiable(booking: Booking) -> None:
    """Only upcoming, active bookings can be changed or cancelled."""
    if booking.status == BookingStatus.CANCELLED:
        raise BookingNotActiveError("Bu randevu iptal edilmis")
    if booking.start_time <= _now():
        raise BookingNotActiveError("Baslamis veya gecmis bir randevu degistirilemez")


async def _get_staff_for_update(staff_id: int, session: DBSession) -> Staff:
    # Locking the staff row serialises concurrent bookings for the same staff member,
    # so two requests can't both pass the conflict check for the same slot.
    staff = await session.scalar(
        select(Staff)
        .where(Staff.id == staff_id)
        .with_for_update()
    )
    if staff is None:
        raise StaffNotFoundError(f"Staff member {staff_id} does not exist")
    return staff


async def _get_procedure(procedure_id: int, session: DBSession) -> Procedure:
    procedure = await session.get(Procedure, procedure_id)
    if procedure is None:
        raise ProcedureNotFoundError(f"Procedure {procedure_id} does not exist")
    return procedure


async def _check_conflict(
    staff_id: int,
    start_time: datetime,
    end_time: datetime,
    session: DBSession,
    ignore_booking_id: int | None = None,
) -> None:
    conflict_query = (
        select(Booking.id)
        .where(
            Booking.staff_id == staff_id,
            Booking.status == BookingStatus.ACTIVE,  # cancelled bookings free up the slot
            Booking.start_time < end_time,
            Booking.end_time > start_time,
        )
        .limit(1)
    )
    # When updating, the booking must not conflict with itself.
    if ignore_booking_id is not None:
        conflict_query = conflict_query.where(Booking.id != ignore_booking_id)

    if await session.scalar(conflict_query) is not None:
        raise BookingConflictError("This staff member is already booked during that time")


async def _get_booking_for_update(session: DBSession, *where) -> Booking:
    booking = await session.scalar(
        select(Booking)
        .options(selectinload(Booking.staff), selectinload(Booking.procedure))
        .where(*where)
        .with_for_update(of=Booking)
    )
    if booking is None:
        raise BookingNotFoundError("Booking not found")
    return booking


def _manage_link(booking: Booking) -> str:
    return f"{settings.frontend_base_url}/manage/{booking.manage_token}"


async def _notify(phone_number: str, message: str) -> None:
    # The booking is already saved, so an SMS failure should not fail the request.
    try:
        await sms_sender.send_sms_call(phone_number, message)
    except Exception:
        logger.exception("Failed to send SMS to %s", phone_number)


def _to_view(booking: Booking) -> BookingView:
    return BookingView(
        id=booking.id,
        phone_number=booking.phone_number,
        first_name=booking.first_name,
        last_name=booking.last_name,
        procedure_id=booking.procedure_id,
        staff_id=booking.staff_id,
        staff_name=f"{booking.staff.first_name} {booking.staff.last_name}",
        start_time=booking.start_time,
        end_time=booking.end_time,
        status=booking.status,
    )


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


async def _reschedule(
    booking: Booking,
    procedure_id: int,
    staff_id: int,
    start_time: datetime,
    session: DBSession,
) -> None:
    """Validate and apply a new procedure / staff / time to a locked booking. Does not commit."""
    _ensure_modifiable(booking)

    start_time = _to_clinic_time(start_time)
    _validate_window(start_time)

    procedure = await _get_procedure(procedure_id, session)
    staff = await _get_staff_for_update(staff_id, session)

    end_time = start_time + BOOKING_DURATION
    await _check_conflict(staff_id, start_time, end_time, session, ignore_booking_id=booking.id)

    # Assign the related objects (not just the ids) so booking.staff / booking.procedure
    # are up to date for the response without another query.
    booking.procedure = procedure
    booking.staff = staff
    booking.start_time = start_time
    booking.end_time = end_time


async def _cancel(booking: Booking, session: DBSession) -> None:
    _ensure_modifiable(booking)

    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = _now()
    await session.commit()

    await _notify(booking.phone_number, "Randevunuz iptal edilmistir")


# ---------- create ----------

async def create_booking(data: BookingRequest, session: DBSession) -> BookingView:
    start_time = _to_clinic_time(data.start_time)
    _validate_window(start_time)

    procedure = await _get_procedure(data.procedure_id, session)
    staff = await _get_staff_for_update(data.staff_id, session)

    end_time = start_time + BOOKING_DURATION
    await _check_conflict(data.staff_id, start_time, end_time, session)

    new_booking = Booking(
        procedure_id=data.procedure_id,
        phone_number=data.phone_number,
        first_name=data.first_name,
        last_name=data.last_name,
        staff_id=data.staff_id,
        start_time=start_time,
        end_time=end_time,
    )
    new_booking.procedure = procedure
    new_booking.staff = staff

    session.add(new_booking)
    await session.commit()

    # Change the sms message later on
    await _notify(
        new_booking.phone_number,
        f"Randevunuz basariyla olusturulmustur. Degistirmek veya iptal etmek icin: {_manage_link(new_booking)}",
    )

    return _to_view(new_booking)


# ---------- client: manage via SMS link ----------

async def get_by_manage_token(token: str, session: DBSession) -> PublicBookingView:
    booking = await session.scalar(
        select(Booking)
        .options(selectinload(Booking.staff), selectinload(Booking.procedure))
        .where(Booking.manage_token == token)
    )
    if booking is None:
        raise BookingNotFoundError("Booking not found")
    return _to_public_view(booking)


async def update_by_token(token: str, data: ClientBookingUpdate, session: DBSession) -> PublicBookingView:
    booking = await _get_booking_for_update(session, Booking.manage_token == token)
    await _reschedule(booking, data.procedure_id, data.staff_id, data.start_time, session)
    await session.commit()

    await _notify(
        booking.phone_number,
        f"Randevunuz guncellendi. Degistirmek veya iptal etmek icin: {_manage_link(booking)}",
    )
    return _to_public_view(booking)


async def cancel_by_token(token: str, session: DBSession) -> PublicBookingView:
    booking = await _get_booking_for_update(session, Booking.manage_token == token)
    await _cancel(booking, session)
    return _to_public_view(booking)


# ---------- staff / admin ----------

async def list_bookings(
    session: DBSession,
    staff_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    status: BookingStatus | None = None,
) -> list[BookingView]:
    query = select(Booking).options(selectinload(Booking.staff)).order_by(Booking.start_time)
    if staff_id is not None:
        query = query.where(Booking.staff_id == staff_id)
    if date_from is not None:
        query = query.where(Booking.start_time >= _to_clinic_time(date_from))
    if date_to is not None:
        query = query.where(Booking.start_time < _to_clinic_time(date_to))
    if status is not None:
        query = query.where(Booking.status == status)

    bookings = await session.scalars(query)
    return [_to_view(b) for b in bookings]


async def _get_own_booking_for_update(
    booking_id: int, current: Staff, is_admin: bool, session: DBSession
) -> Booking:
    booking = await _get_booking_for_update(session, Booking.id == booking_id)
    if not is_admin and booking.staff_id != current.id:
        raise NotAllowedError("You can only manage your own bookings")
    return booking


async def update_booking(
    booking_id: int, data: BookingRequest, current: Staff, is_admin: bool, session: DBSession
) -> BookingView:
    """The assigned staff member or an admin can change any field, including reassigning
    the booking to another staff member (after which the original staff member loses access)."""
    booking = await _get_own_booking_for_update(booking_id, current, is_admin, session)
    await _reschedule(booking, data.procedure_id, data.staff_id, data.start_time, session)
    booking.phone_number = data.phone_number
    booking.first_name = data.first_name
    booking.last_name = data.last_name
    await session.commit()

    # Change the message later on
    await _notify(
        booking.phone_number,
        f"Randevunuz guncellendi. Degistirmek veya iptal etmek icin: {_manage_link(booking)}",
    )
    return _to_view(booking)


async def cancel_booking(booking_id: int, current: Staff, is_admin: bool, session: DBSession) -> BookingView:
    """Staff can cancel bookings made for them; admins can cancel any booking."""
    booking = await _get_own_booking_for_update(booking_id, current, is_admin, session)
    await _cancel(booking, session)
    return _to_view(booking)


async def delete_booking(booking_id: int, session: DBSession) -> None:
    """Admin only: permanently remove a booking."""
    booking = await _get_booking_for_update(session, Booking.id == booking_id)
    should_notify = booking.status == BookingStatus.ACTIVE and booking.start_time > _now()
    phone_number = booking.phone_number

    await session.delete(booking)
    await session.commit()

    # Deleting an upcoming appointment is effectively a cancellation, so tell the client.
    if should_notify:
        await _notify(phone_number, "Randevunuz iptal edilmistir")
