from pydantic import BaseModel, ConfigDict, Field

from backend.models.db_staff import Role


class StaffView(BaseModel):
    """Public view, safe to show to customers (e.g. when picking a staff member to book)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    title: str


class StaffProfile(StaffView):
    """Full profile, only shown to the staff member themselves or an admin."""
    username: str
    role: Role


class StaffCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8)
    first_name: str
    last_name: str
    title: str
    role: Role = Role.STAFF


class StaffUpdate(BaseModel):
    """Profile fields a staff member may change about themselves. All optional (partial update)."""
    first_name: str | None = None
    last_name: str | None = None
    title: str | None = None


class RoleUpdate(BaseModel):
    role: Role


class ChangePasswordRequest(BaseModel):
    # No staff_id: the staff member is taken from the access token.
    old_password: str
    new_password: str = Field(min_length=8)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
