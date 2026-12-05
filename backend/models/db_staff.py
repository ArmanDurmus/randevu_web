from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import table_registry

if TYPE_CHECKING:
    from backend.models.db_procedure import Procedure


class Role(str, Enum):
    STAFF = "staff"
    ADMIN = "admin"


@table_registry.mapped_as_dataclass
class Staff():
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True, init=False)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    first_name: Mapped[str] = mapped_column(nullable=False)
    last_name: Mapped[str] = mapped_column(nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False, repr=False)
    title: Mapped[str] = mapped_column(nullable=False)
    role: Mapped[Role] = mapped_column(default=Role.STAFF, nullable=False)
    # The Google Calendar this staff member's confirmed bookings are written to
    # (e.g. "abc123@group.calendar.google.com"). None = bookings are not synced.
    google_calendar_id: Mapped[str | None] = mapped_column(default=None)
    # Inactive staff can't log in and aren't offered to clients, but their booking
    # history is kept. Use this instead of deleting someone who has bookings.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true(), nullable=False)
    procedures: Mapped[list["Procedure"]] = relationship(
        secondary="staff_procedures", back_populates="staff", default_factory=list, repr=False)
