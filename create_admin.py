
import asyncio
import getpass

from sqlalchemy import select

from backend.database import engine
from backend.models.db_staff import Staff, Role
from backend.services.security_service import hash_password
from backend.models.db_staff_procedure import StaffProcedure
from backend.models.db_procedure import Procedure


async def create_admin():
    username = input("Admin username: ").strip()
    first_name = input("First name: ").strip()
    last_name = input("Last name: ").strip()
    title = input("Title: ").strip()

    password = getpass.getpass("Password: ")
    confirm_password = getpass.getpass("Confirm password: ")

    if not all([username, first_name, last_name, title, password]):
        print("Error: All fields are required.")
        return

    if password != confirm_password:
        print("Error: Passwords do not match.")
        return

    async with engine.begin() as conn:
        # Check whether the username already exists.
        result = await conn.execute(
            select(Staff.id).where(Staff.username == username)
        )

        if result.scalar_one_or_none() is not None:
            print("Error: Username already exists.")
            return

        async with AsyncSession(bind=conn, expire_on_commit=False) as session:
            admin = Staff(
                username=username,
                first_name=first_name,
                last_name=last_name,
                title=title,
                hashed_password=hash_password(password),
                role=Role.ADMIN,
                is_active=True,
            )

            session.add(admin)
            await session.commit()

    print(f"Admin '{username}' created successfully.")


if __name__ == "__main__":
    from sqlalchemy.ext.asyncio import AsyncSession

    asyncio.run(create_admin())
