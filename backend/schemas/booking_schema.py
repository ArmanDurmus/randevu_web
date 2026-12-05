import re
from datetime import date, datetime
from pydantic import BaseModel, Field, field_validator

from backend import messages as msg
from backend.models.db_booking import BookingStatus


def normalize_tr_mobile(value: str) -> str:
    """Accepts "0532 123 45 67", "+90 532 123 45 67", "5321234567", ... and returns "5321234567"."""
    digits = re.sub(r"\D", "", value)
    if len(digits) == 12 and digits.startswith("90"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"5\d{9}", digits):
        raise ValueError(msg.INVALID_PHONE)
    return digits


class BookingRequest(BaseModel):
    phone_number: str
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    procedure_id: int
    staff_id: int
    start_time: datetime

    @field_validator("phone_number")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_tr_mobile(v)

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class ClientBookingUpdate(BaseModel):
    """What a client can change through the SMS link: reschedule only.
    Name and phone number can't be changed, so a forwarded link can't
    redirect the booking's SMS messages to another number."""
    procedure_id: int
    staff_id: int
    start_time: datetime


class AvailabilityView(BaseModel):
    date: date
    slots: list[str]  # "HH:MM" start times, clinic local time


class RejectRequest(BaseModel):
    reason: str | None = None  # included in the SMS to the client if given


class PublicBookingView(BaseModel):
    """What the client sees (booking form result, manage-link page).
    No personal data, in case the link is forwarded or leaked."""
    procedure_id: int
    procedure_name: str
    staff_id: int
    staff_name: str
    start_time: datetime
    end_time: datetime
    status: BookingStatus


class AdminBookingView(PublicBookingView):
    """Admin only: includes contact details so the admin can call the client."""
    id: int
    phone_number: str
    first_name: str
    last_name: str
    created_at: datetime
    calendar_synced: bool
