from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from backend.database import DBSession
from backend.routers.dependencies import CurrentAdmin, CurrentStaff, SelfOrAdmin
from backend.schemas.staff_schema import (
    ActiveUpdate,
    CalendarUpdate,
    ChangePasswordRequest,
    PasswordReset,
    RoleUpdate,
    StaffCreate,
    StaffProfile,
    StaffUpdate,
    StaffView,
    StaffProcedureAssignment,
)
from backend.services import staff_procedure_service, staff_service
from backend.services.staff_procedure_service import NoEligibleStaff
from backend import messages as msg
from backend.services.staff_service import (
    CannotBeOldPassword,
    InvalidPasswordError,
    StaffHasBookingsError,
    StaffNotFoundError,
    UsernameTakenError,
)

router = APIRouter(prefix="/staff", tags=["Staff"])

# NOTE: Fixed paths (/list-by-procedure, /me) must be declared before /{staff_id},
# otherwise FastAPI tries to parse "me" as a staff_id and returns 422.


# ---------- Public ----------

@router.get("/list-by-procedure", response_model=list[StaffView])
async def get_related_staff(procedure_id: int, session: DBSession):
    """Public: customers need this to pick a staff member when booking."""
    try:
        return await staff_procedure_service.get_eligible_staff(procedure_id, session)
    except NoEligibleStaff as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))


# ---------- Logged-in staff: own profile ----------

@router.get("/me", response_model=StaffProfile)
async def get_my_profile(current: CurrentStaff):
    return current


@router.patch("/me", response_model=StaffProfile)
async def update_my_profile(data: StaffUpdate, current: CurrentStaff, session: DBSession):
    return await staff_service.update(current.id, data, session)


@router.put("/me/password", status_code=HTTPStatus.NO_CONTENT)
async def change_my_password(
    data: ChangePasswordRequest, current: CurrentStaff, session: DBSession
) -> None:
    try:
        await staff_service.change_password(
            current.id, data.old_password, data.new_password, session=session
        )
    except InvalidPasswordError as e:
        # 400, not 401: the token is fine, the submitted old password is wrong.
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=str(e))
    except CannotBeOldPassword as e:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=str(e))


# ---------- Admin only ----------

@router.get("/", response_model=list[StaffProfile])
async def list_staff(_: CurrentAdmin, session: DBSession):
    return await staff_service.list_all(session)


@router.post("/", status_code=HTTPStatus.CREATED, response_model=StaffProfile)
async def create_staff(data: StaffCreate, _: CurrentAdmin, session: DBSession):
    try:
        return await staff_service.create(data, session)
    except UsernameTakenError as e:
        raise HTTPException(status_code=HTTPStatus.CONFLICT, detail=str(e))


@router.put("/{staff_id}/role", response_model=StaffProfile)
async def change_role(staff_id: int, data: RoleUpdate, admin: CurrentAdmin, session: DBSession):
    if staff_id == admin.id:
        # Stops the last admin from accidentally locking everyone out.
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=msg.CANNOT_CHANGE_OWN_ROLE)
    try:
        return await staff_service.set_role(staff_id, data.role, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))

@router.put("/{staff_id}/assign-procedures", response_model=StaffProfile)
async def assign_procedures(staff_id: int, data: StaffProcedureAssignment, _: CurrentAdmin, session: DBSession):
    try:
        return await staff_service.assign_procedure(staff_id, data.procedure_ids, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=str(e))

@router.put("/{staff_id}/active", response_model=StaffProfile)
async def set_active(staff_id: int, data: ActiveUpdate, admin: CurrentAdmin, session: DBSession):
    if staff_id == admin.id:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=msg.CANNOT_DEACTIVATE_SELF)
    try:
        return await staff_service.set_active(staff_id, data.is_active, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))


@router.put("/{staff_id}/calendar", response_model=StaffProfile)
async def set_calendar(staff_id: int, data: CalendarUpdate, _: CurrentAdmin, session: DBSession):
    try:
        return await staff_service.set_calendar(staff_id, data.google_calendar_id, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))


@router.delete("/{staff_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_staff(staff_id: int, admin: CurrentAdmin, session: DBSession) -> None:
    if staff_id == admin.id:
        raise HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=msg.CANNOT_DELETE_SELF)
    try:
        await staff_service.delete(staff_id, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))
    except StaffHasBookingsError as e:
        raise HTTPException(status_code=HTTPStatus.CONFLICT, detail=str(e))


@router.put("/{staff_id}/password", status_code=HTTPStatus.NO_CONTENT)
async def reset_password(staff_id: int, data: PasswordReset, _: CurrentAdmin, session: DBSession) -> None:
    try:
        await staff_service.reset_password(staff_id, data.new_password, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))


# ---------- Owner or admin ----------

@router.get("/{staff_id}", response_model=StaffProfile)
async def get_staff(staff_id: int, _: SelfOrAdmin, session: DBSession):
    try:
        return await staff_service.get_by_id(staff_id, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))


@router.patch("/{staff_id}", response_model=StaffProfile)
async def update_staff(staff_id: int, data: StaffUpdate, _: SelfOrAdmin, session: DBSession):
    try:
        return await staff_service.update(staff_id, data, session)
    except StaffNotFoundError as e:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(e))
