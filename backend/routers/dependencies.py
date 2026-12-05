from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from backend.database import DBSession
from backend.models.db_staff import Role, Staff
from backend.services.auth_service import InvalidTokenError, decode_access_token
from backend import messages as msg

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

_credentials_exception = HTTPException(
    status_code=HTTPStatus.UNAUTHORIZED,
    detail=msg.INVALID_TOKEN,
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_staff(
    token: Annotated[str, Depends(oauth2_scheme)], session: DBSession
) -> Staff:
    try:
        staff_id = decode_access_token(token)
    except InvalidTokenError:
        raise _credentials_exception
    staff = await session.get(Staff, staff_id)
    if staff is None or not staff.is_active:  # token is valid but the account was deleted/deactivated
        raise _credentials_exception
    return staff


CurrentStaff = Annotated[Staff, Depends(get_current_staff)]


async def require_admin(current: CurrentStaff) -> Staff:
    if current.role != Role.ADMIN:
        raise HTTPException(status_code=HTTPStatus.FORBIDDEN, detail=msg.ADMIN_REQUIRED)
    return current


CurrentAdmin = Annotated[Staff, Depends(require_admin)]


async def require_self_or_admin(staff_id: int, current: CurrentStaff) -> Staff:
    """For routes with a {staff_id} path param: allow the owner of that profile, or any admin."""
    if current.id != staff_id and current.role != Role.ADMIN:
        raise HTTPException(
            status_code=HTTPStatus.FORBIDDEN,
            detail=msg.OWN_PROFILE_ONLY,
        )
    return current


SelfOrAdmin = Annotated[Staff, Depends(require_self_or_admin)]
