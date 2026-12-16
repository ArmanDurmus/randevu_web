from datetime import date
from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from backend.database import DBSession
from backend.routers.dependencies import CurrentAdmin
from backend.schemas.booking_schema import (
    AdminBookingView,
    AvailabilityView,
    BookingRequest,
    ClientBookingUpdate,
    PublicBookingView,
    RejectRequest,
)
from backend.services import booking_service
from backend.services.calendar_service import CalendarSlotUnavailable
from backend.services.booking_service import (
    BookingConflictError,
    BookingNotFoundError,
    BookingWindowError,
    InvalidBookingStateError,
    ProcedureNotFoundError,
    StaffNotFoundError,
)

router = APIRouter(prefix="/booking", tags=["Booking"])

# NOTE: fixed paths (/availability, /manage/..., /requests) are declared before /{booking_id} routes.

_SERVICE_ERRORS = (
    BookingNotFoundError, StaffNotFoundError, ProcedureNotFoundError,
    BookingWindowError, BookingConflictError, InvalidBookingStateError,
    CalendarSlotUnavailable,
)


def _to_http(e: Exception) -> HTTPException:
    """Map booking service errors to HTTP responses in one place."""
    match e:
        case BookingNotFoundError() | StaffNotFoundError() | ProcedureNotFoundError():
            status = HTTPStatus.NOT_FOUND
        case BookingWindowError():
            status = HTTPStatus.UNPROCESSABLE_ENTITY
        case _:  # BookingConflictError, CalendarSlotUnavailable, InvalidBookingStateError
            status = HTTPStatus.CONFLICT
    return HTTPException(status_code=status, detail=str(e))


# ---------- Public: clients ----------

@router.get("/availability", response_model=AvailabilityView)
async def get_availability(staff_id: int, date: date, session: DBSession):
    """Free start times for a staff member on a given day (YYYY-MM-DD)."""
    try:
        slots = await booking_service.get_available_slots(staff_id, date, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)
    return AvailabilityView(date=date, slots=[f"{s:%H:%M}" for s in slots])


@router.post("/", status_code=HTTPStatus.CREATED, response_model=PublicBookingView)
async def request_booking(data: BookingRequest, session: DBSession):
    """Creates a PENDING booking request for an admin to accept or reject."""
    try:
        return await booking_service.create_booking(data, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


# The SMS link opens a frontend page at /manage/{token}. That page calls GET to show
# the booking, then PUT or POST .../cancel only when the client presses a button.
# Never change anything on GET: SMS apps and link scanners open links in the
# background to build previews.

@router.get("/manage/{token}", response_model=PublicBookingView)
async def get_booking_by_token(token: str, session: DBSession):
    try:
        return await booking_service.get_by_manage_token(token, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.put("/manage/{token}", response_model=PublicBookingView)
async def reschedule_booking_by_token(token: str, data: ClientBookingUpdate, session: DBSession):
    """Reschedule. The booking goes back to PENDING until an admin accepts the new time."""
    try:
        return await booking_service.update_by_token(token, data, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.post("/manage/{token}/cancel", response_model=PublicBookingView)
async def cancel_booking_by_token(token: str, session: DBSession):
    try:
        return await booking_service.cancel_by_token(token, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


# ---------- Admin ----------

@router.get("/requests", response_model=list[AdminBookingView])
async def list_booking_requests(_: CurrentAdmin, session: DBSession):
    """Pending requests waiting for a decision, soonest first."""
    return await booking_service.list_pending(session)


@router.get("/{booking_id}", response_model=AdminBookingView)
async def get_booking(booking_id: int, _: CurrentAdmin, session: DBSession):
    """Booking details incl. the client's phone number. Linked from the calendar event."""
    try:
        return await booking_service.get_for_admin(booking_id, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.post("/{booking_id}/accept", response_model=AdminBookingView)
async def accept_booking(booking_id: int, _: CurrentAdmin, session: DBSession):
    try:
        return await booking_service.accept(booking_id, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.post("/{booking_id}/reject", response_model=AdminBookingView)
async def reject_booking(
    booking_id: int, _: CurrentAdmin, session: DBSession, data: RejectRequest | None = None
):
    try:
        return await booking_service.reject(booking_id, data.reason if data else None, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.post("/{booking_id}/calendar-sync", response_model=AdminBookingView)
async def retry_calendar_sync(booking_id: int, _: CurrentAdmin, session: DBSession):
    """Retry creating the Google Calendar event if it failed when the booking was accepted."""
    try:
        return await booking_service.retry_calendar_sync(booking_id, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.delete("/{booking_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_booking(booking_id: int, _: CurrentAdmin, session: DBSession) -> None:
    try:
        await booking_service.delete_booking(booking_id, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)
