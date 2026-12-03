from sqlalchemy import select

from backend.database import DBSession
from backend.models.db_staff import Role, Staff
from backend.schemas.staff_schema import StaffCreate, StaffUpdate
from backend.services.security_service import hash_password, verify_password


class StaffNotFoundError(Exception):
    pass

class UsernameTakenError(Exception):
    pass

class CannotBeOldPassword(Exception):
    pass

class InvalidPasswordError(Exception):
    pass


async def get_by_id(staff_id: int, session: DBSession) -> Staff:
    staff = await session.get(Staff, staff_id)
    if staff is None:
        raise StaffNotFoundError(f"Staff with ID {staff_id} not found.")
    return staff


async def get_by_username(username: str, session: DBSession) -> Staff | None:
    return await session.scalar(select(Staff).where(Staff.username == username))


async def list_all(session: DBSession) -> list[Staff]:
    result = await session.scalars(select(Staff).order_by(Staff.id))
    return list(result.all())


async def create(data: StaffCreate, session: DBSession) -> Staff:
    if await get_by_username(data.username, session) is not None:
        raise UsernameTakenError(f"Username '{data.username}' is already taken.")

    staff = Staff(
        username=data.username,
        first_name=data.first_name,
        last_name=data.last_name,
        hashed_password=hash_password(data.password),
        title=data.title,
        role=data.role,
    )
    session.add(staff)
    await session.commit()
    await session.refresh(staff)
    return staff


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


async def delete(staff_id: int, session: DBSession) -> None:
    staff = await get_by_id(staff_id, session)
    await session.delete(staff)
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
        raise CannotBeOldPassword("Bu parolayi zaten kullaniyorsunuz")

    staff = await get_by_id(staff_id, session)
    if not verify_password(old_password, staff.hashed_password):
        raise InvalidPasswordError("Mevcut parola hatali")

    staff.hashed_password = hash_password(new_password)
    await session.commit()
