from datetime import datetime, timedelta, timezone

import jwt

from backend.database import DBSession
from backend.models.db_staff import Staff
from backend.services import staff_service
from backend.services.security_service import hash_password, verify_password
from backend.settings import settings
from backend import messages as msg

# Compared against when the username doesn't exist, so a login attempt takes
# the same time whether or not the username is real (prevents username probing).
_DUMMY_HASH = hash_password("dummy-password-for-timing")


class InvalidCredentialsError(Exception):
    pass


class InvalidTokenError(Exception):
    pass


async def authenticate(username: str, password: str, session: DBSession) -> Staff:
    staff = await staff_service.get_by_username(username, session)
    if staff is None:
        verify_password(password, _DUMMY_HASH)
        raise InvalidCredentialsError(msg.INVALID_CREDENTIALS)
    if not verify_password(password, staff.hashed_password) or not staff.is_active:
        raise InvalidCredentialsError(msg.INVALID_CREDENTIALS)
    return staff


def create_access_token(staff: Staff) -> str:
    # Only the identity goes in the token. The role is read from the DB on every
    # request, so demoting or deleting a staff member takes effect immediately.
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(staff.id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int:
    """Return the staff id stored in a valid token."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
        return int(payload["sub"])
    except (jwt.PyJWTError, ValueError) as e:
        raise InvalidTokenError(msg.INVALID_TOKEN) from e
