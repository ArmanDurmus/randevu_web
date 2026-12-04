from datetime import datetime
from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from backend.database import DBSession
from backend.models.db_booking import BookingStatus
from backend.models.db_staff import Role
from backend.routers.dependencies import CurrentAdmin, CurrentStaff
from backend.schemas.booking_schema import (
    BookingRequest,
    BookingView,
    ClientBookingUpdate,
    PublicBookingView,
)
from backend.services import booking_service
from backend.services.booking_service import (
    BookingConflictError,
    BookingNotActiveError,
    BookingNotFoundError,
    BookingWindowError,
    NotAllowedError,
    ProcedureNotFoundError,
    StaffNotFoundError,
)

router = APIRouter(prefix="/booking", tags=["Booking"])

# NOTE: fixed paths (/manage/..., /mine) are declared before /{booking_id} routes.

_SERVICE_ERRORS = (
    BookingNotFoundError, StaffNotFoundError, ProcedureNotFoundError, NotAllowedError,
    BookingWindowError, BookingConflictError, BookingNotActiveError,
)


def _to_http(e: Exception) -> HTTPException:
    """Map booking service errors to HTTP responses in one place."""
    match e:
        case BookingNotFoundError() | StaffNotFoundError() | ProcedureNotFoundError():
            status = HTTPStatus.NOT_FOUND
        case NotAllowedError():
            status = HTTPStatus.FORBIDDEN
        case BookingWindowError():
            status = HTTPStatus.UNPROCESSABLE_ENTITY
        case _:  # BookingConflictError, BookingNotActiveError
            status = HTTPStatus.CONFLICT
    return HTTPException(status_code=status, detail=str(e))


# ---------- Public: clients ----------

@router.post("/", status_code=HTTPStatus.CREATED, response_model=BookingView)
async def create_booking(data: BookingRequest, session: DBSession) -> BookingView:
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
async def update_booking_by_token(token: str, data: ClientBookingUpdate, session: DBSession):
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


# ---------- Staff: own bookings ----------

@router.get("/mine", response_model=list[BookingView])
async def list_my_bookings(
    current: CurrentStaff,
    session: DBSession,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    status: BookingStatus | None = None,
):
    return await booking_service.list_bookings(
        session, staff_id=current.id, date_from=date_from, date_to=date_to, status=status
    )


# ---------- Admin: all bookings ----------

@router.get("/", response_model=list[BookingView])
async def list_all_bookings(
    _: CurrentAdmin,
    session: DBSession,
    staff_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    status: BookingStatus | None = None,
):
    return await booking_service.list_bookings(
        session, staff_id=staff_id, date_from=date_from, date_to=date_to, status=status
    )


@router.delete("/{booking_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_booking(booking_id: int, _: CurrentAdmin, session: DBSession) -> None:
    try:
        await booking_service.delete_booking(booking_id, session)
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


# ---------- Assigned staff or admin ----------
# Ownership is checked in the service against the booking's *current* staff_id
# (loaded from the DB), not the staff_id in the request body. Otherwise any staff
# member could take over a booking by sending their own id.

@router.put("/{booking_id}", response_model=BookingView)
async def update_booking(
    booking_id: int, data: BookingRequest, current: CurrentStaff, session: DBSession
) -> BookingView:
    try:
        return await booking_service.update_booking(
            booking_id, data, current, current.role == Role.ADMIN, session
        )
    except _SERVICE_ERRORS as e:
        raise _to_http(e)


@router.post("/{booking_id}/cancel", response_model=BookingView)
async def cancel_booking(booking_id: int, current: CurrentStaff, session: DBSession):
    try:
        return await booking_service.cancel_booking(
            booking_id, current, current.role == Role.ADMIN, session
        )
    except _SERVICE_ERRORS as e:
        raise _to_http(e)
