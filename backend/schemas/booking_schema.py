from datetime import datetime
from pydantic import BaseModel

from backend.models.db_booking import BookingStatus


class BookingRequest(BaseModel):
    phone_number: str
    first_name: str
    last_name: str
    procedure_id: int
    staff_id: int
    start_time: datetime


class ClientBookingUpdate(BaseModel):
    """What a client can change through the SMS link: reschedule only.
    Name and phone number changes go through staff, so a forwarded link can't
    redirect the booking's SMS messages to another number."""
    procedure_id: int
    staff_id: int
    start_time: datetime


class BookingView(BaseModel):
    """Full booking, for the client right after booking and for staff/admin."""
    id: int
    phone_number: str
    first_name: str
    last_name: str
    procedure_id: int
    staff_id: int
    staff_name: str
    start_time: datetime
    end_time: datetime
    status: BookingStatus


class PublicBookingView(BaseModel):
    """What the manage-link page shows. No personal data, in case the link is forwarded or leaked."""
    procedure_id: int
    procedure_name: str
    staff_id: int
    staff_name: str
    start_time: datetime
    end_time: datetime
    status: BookingStatus
