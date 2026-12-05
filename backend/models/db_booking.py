import secrets
from datetime import datetime
from enum import Enum

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import table_registry
from backend.models.db_procedure import Procedure
from backend.models.db_staff import Staff


class BookingStatus(str, Enum):
    PENDING = "pending"        # requested by the client, waiting for an admin
    CONFIRMED = "confirmed"    # accepted by an admin, on Google Calendar
    REJECTED = "rejected"      # declined by an admin
    CANCELLED = "cancelled"    # cancelled by the client


# Bookings in these states hold their time slot.
ACTIVE_STATUSES = (BookingStatus.PENDING, BookingStatus.CONFIRMED)


def _new_manage_token() -> str:
    # 16 random bytes = 128 bits, 22 URL-safe chars. Short enough for an SMS,
    # impossible to guess.
    return secrets.token_urlsafe(16)


@table_registry.mapped_as_dataclass
class Booking():
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True, init=False)
    procedure_id: Mapped[int] = mapped_column(
        ForeignKey("procedures.id"),
        nullable=False)
    procedure: Mapped[Procedure] = relationship(init=False)
    phone_number: Mapped[str] = mapped_column(nullable=False)
    first_name: Mapped[str] = mapped_column(nullable=False)
    last_name: Mapped[str] = mapped_column(nullable=False)
    staff_id: Mapped[int] = mapped_column(
        ForeignKey("staff.id"),
        nullable=False
    )
    staff: Mapped[Staff] = relationship(init=False)
    start_time: Mapped[datetime] = mapped_column(nullable=False)
    end_time: Mapped[datetime] = mapped_column(nullable=False)

    status: Mapped[BookingStatus] = mapped_column(
        default=BookingStatus.PENDING, nullable=False, init=False
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(default=None, init=False)
    # Secret token in the client's SMS "manage booking" link. Whoever has it can
    # view, reschedule and cancel this booking.
    manage_token: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False,
        default_factory=_new_manage_token, init=False, repr=False,
    )

    # Where the Google Calendar event for this booking lives (set once confirmed).
    # The calendar id is stored too, so the event can still be deleted if the
    # staff member's calendar is changed later.
    google_calendar_id: Mapped[str | None] = mapped_column(default=None, init=False)
    google_event_id: Mapped[str | None] = mapped_column(default=None, init=False)

    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), init=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now(), init=False
    )
