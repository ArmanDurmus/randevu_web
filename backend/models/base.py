from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase, MappedAsDataclass

# Explicit constraint names, so Alembic migrations can refer to (and drop) them.
# These match PostgreSQL's own default names, i.e. the names already in the database.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "%(table_name)s_%(column_0_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}


class Base(MappedAsDataclass, DeclarativeBase):
    # Python Enum fields (BookingStatus, Role) become native PostgreSQL ENUM types
    # ("bookingstatus", "role") holding the member names, e.g. 'PENDING', 'ADMIN'.
    # Alembic does NOT detect a new member added to these enums; that needs a
    # hand-written migration:  op.execute("ALTER TYPE bookingstatus ADD VALUE 'NO_SHOW'")
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
