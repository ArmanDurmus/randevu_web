# Import every model here so Base.metadata knows about all tables. Alembic
# (alembic/env.py) imports this package; a model missing from this list would be
# seen as "deleted" and autogenerate would write a DROP TABLE for it.
from backend.models.base import Base
from backend.models.db_booking import ACTIVE_STATUSES, Booking, BookingStatus
from backend.models.db_procedure import Procedure
from backend.models.db_staff import Role, Staff
from backend.models.db_staff_procedure import StaffProcedure

__all__ = [
    "Base",
    "ACTIVE_STATUSES",
    "Booking",
    "BookingStatus",
    "Procedure",
    "Role",
    "Staff",
    "StaffProcedure",
]
