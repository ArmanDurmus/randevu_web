"""Create the first admin account.

Run from the project root:
    python -m backend.scripts.create_admin
"""
import asyncio
import getpass

from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import engine, init_db
from backend.models.db_staff import Role
from backend.schemas.staff_schema import StaffCreate
from backend.services import staff_service


async def main() -> None:
    username = input("Username: ").strip()
    first_name = input("First name: ").strip()
    last_name = input("Last name: ").strip()
    title = input("Title: ").strip()
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match")

    data = StaffCreate(
        username=username, password=password, first_name=first_name,
        last_name=last_name, title=title, role=Role.ADMIN,
    )

    await init_db()
    async with AsyncSession(engine) as session:
        staff = await staff_service.create(data, session)
    await engine.dispose()
    print(f"Admin '{staff.username}' created with id {staff.id}")


if __name__ == "__main__":
    asyncio.run(main())
