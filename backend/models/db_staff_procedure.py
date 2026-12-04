from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import table_registry


@table_registry.mapped_as_dataclass
class StaffProcedure():
    # Must match the `secondary="staff_procedures"` used by Staff.procedures / Procedure.staff.
    __tablename__ = "staff_procedures"

    staff_id: Mapped[int] = mapped_column(
        ForeignKey("staff.id", ondelete="CASCADE"),
        primary_key=True
    )
    procedure_id: Mapped[int] = mapped_column(
        ForeignKey("procedures.id", ondelete="CASCADE"),
        primary_key=True
    )
