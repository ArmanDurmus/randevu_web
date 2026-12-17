from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.database import DBSession
from backend.models.db_procedure import Procedure
from backend.models.db_staff import Role, Staff
from backend.schemas.staff_schema import StaffCreate, StaffUpdate
from backend.services.security_service import hash_password, verify_password
from backend import messages as msg
from sqlalchemy.orm import selectinload


class StaffNotFoundError(Exception):
    pass

class UsernameTakenError(Exception):
    pass

class CannotBeOldPassword(Exception):
    pass

class InvalidPasswordError(Exception):
    pass

class StaffHasBookingsError(Exception):
    pass

class ProcedureNotFoundError(Exception):
    pass

class ProcedureAlreadyAssignedError(Exception):
    pass


async def get_by_id(staff_id: int, session: DBSession) -> Staff:
    staff = await session.get(Staff, staff_id)
    if staff is None:
        raise StaffNotFoundError(msg.STAFF_NOT_FOUND)
    return staff


async def get_by_username(username: str, session: DBSession) -> Staff | None:
    return await session.scalar(select(Staff).where(Staff.username == username))


async def list_all(session: DBSession) -> list[Staff]:
    result = await session.scalars(select(Staff).order_by(Staff.id))
    return list(result.all())


async def create(data: StaffCreate, session: DBSession) -> Staff:
    if await get_by_username(data.username, session) is not None:
        raise UsernameTakenError(msg.USERNAME_TAKEN.format(username=data.username))

    staff = Staff(
        username=data.username,
        first_name=data.first_name,
        last_name=data.last_name,
        hashed_password=hash_password(data.password),
        title=data.title,
        role=data.role,
        google_calendar_id=data.google_calendar_id,
    )
    session.add(staff)
    await session.commit()
    await session.refresh(staff)
    return staff

async def assign_procedure(staff_id: int, procedure_ids: list[int], session: DBSession) -> Staff:
    query = (
        select(Staff)
        .options(selectinload(Staff.procedures))
        .where(Staff.id == staff_id)
    )
    staff = await session.scalar(query)

    if staff is None:
        raise StaffNotFoundError(msg.STAFF_NOT_FOUND)
    try:
        proc_query = (select(Procedure).where(Procedure.id.in_(procedure_ids)))
        procedures = (await session.scalars(proc_query).all())
        if len(procedures) != len(set(procedure_ids)):
            raise ProcedureNotFoundError(msg.PROCEDURE_NOT_FOUND)

        for procedure in procedures:
            if procedure in staff.procedures:
                raise ProcedureAlreadyAssignedError(
                    msg.PROCEDURE_ALREADY_ASSIGNED.format(
                        procedure=procedure.operation
                    )
                )

        staff.procedures.extend(procedures)
        await session.commit()
        return staff
    except Exception:
        await session.rollback()
        raise

async def update(staff_id: int, data: StaffUpdate, session: DBSession) -> Staff:
    staff = await get_by_id(staff_id, session)
    for field, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(staff, field, value)
    await session.commit()
    await session.refresh(staff)
    return staff


async def set_role(staff_id: int, role: Role, session: DBSession) -> Staff:
    staff = await get_by_id(staff_id, session)
    staff.role = role
    await session.commit()
    await session.refresh(staff)
    return staff


async def set_calendar(staff_id: int, calendar_id: str | None, session: DBSession) -> Staff:
    # Only affects bookings accepted from now on; existing events stay where they are
    # (each booking remembers its own calendar id).
    staff = await get_by_id(staff_id, session)
    staff.google_calendar_id = calendar_id
    await session.commit()
    await session.refresh(staff)
    return staff


async def delete(staff_id: int, session: DBSession) -> None:
    staff = await get_by_id(staff_id, session)
    await session.delete(staff)
    try:
        await session.commit()
    except IntegrityError:
        # bookings.staff_id still points at this staff member. Bookings are kept
        # (history, client contact details), so refuse instead of deleting them.
        await session.rollback()
        raise StaffHasBookingsError(msg.STAFF_HAS_BOOKINGS)


async def set_active(staff_id: int, is_active: bool, session: DBSession) -> Staff:
    staff = await get_by_id(staff_id, session)
    staff.is_active = is_active
    await session.commit()
    await session.refresh(staff)
    return staff


async def reset_password(staff_id: int, new_password: str, session: DBSession) -> None:
    """Admin only: set a new password without knowing the old one."""
    staff = await get_by_id(staff_id, session)
    staff.hashed_password = hash_password(new_password)
    await session.commit()


async def change_password(staff_id: int, old_password: str, new_password: str, session: DBSession) -> None:
    """
    Change the password of a staff member.

    Raises:
        CannotBeOldPassword: If the new password equals the old one.
        StaffNotFoundError: If the staff member with the given ID is not found.
        InvalidPasswordError: If the old password is wrong.
    """
    if old_password == new_password:
        raise CannotBeOldPassword(msg.SAME_AS_OLD_PASSWORD)

    staff = await get_by_id(staff_id, session)
    if not verify_password(old_password, staff.hashed_password):
        raise InvalidPasswordError(msg.WRONG_CURRENT_PASSWORD)

    staff.hashed_password = hash_password(new_password)
    await session.commit()
