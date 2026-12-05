from sqlalchemy import select
from backend.models.db_staff_procedure import StaffProcedure
from backend.models.db_staff import Staff
from backend.database import DBSession
from backend import messages as msg

class NoEligibleStaff(Exception):
    pass

async def get_eligible_staff(procedure_id: int, session: DBSession) -> list[Staff]:

    available_staff = await session.scalars(
        select(Staff)
        .join(
            StaffProcedure,
            StaffProcedure.staff_id == Staff.id
        )
        .where(StaffProcedure.procedure_id == procedure_id, Staff.is_active.is_(True))
        .order_by(Staff.first_name)
    )
    
    staff_list = available_staff.all()
    if not staff_list:
        raise NoEligibleStaff(msg.NO_ELIGIBLE_STAFF)

    return staff_list
    