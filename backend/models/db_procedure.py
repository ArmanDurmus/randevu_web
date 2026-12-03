from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_as_dataclass, mapped_column, relationship
from backend.models.base import table_registry
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from backend.models.db_staff import Staff

@table_registry.mapped_as_dataclass
class Procedure():
    __tablename__ = "procedures"

    id: Mapped[int] =  mapped_column(primary_key=True, autoincrement=True, init=False)
    operation: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    staff: Mapped[list["Staff"]] = relationship(
        secondary="staff_procedures", back_populates="procedures", default_factory=list, repr=False)