from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.models.base import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.models.db_staff import Staff

class Procedure(Base):
    __tablename__ = "procedures"

    id: Mapped[int] =  mapped_column(primary_key=True, autoincrement=True, init=False)
    operation: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    staff: Mapped[list["Staff"]] = relationship(
        secondary="staff_procedures", back_populates="procedures", default_factory=list, repr=False)