from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.core.rbac import CurriculumPreset
from app.modules.schools.schemas import SchoolOut


class InitialAdminInput(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=32)


class OnboardSchoolRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    curriculum_preset: CurriculumPreset = CurriculumPreset.CBC
    timezone: str = Field(default="Africa/Nairobi", max_length=64)
    auto_bootstrap_academics: bool = True
    initial_admin: InitialAdminInput | None = None


class OnboardSchoolResponse(BaseModel):
    school: SchoolOut
    admin_email: EmailStr | None = None


class SupportAccessGrantCreate(BaseModel):
    school_id: UUID
    reason: str = Field(min_length=5, max_length=500)
    duration_minutes: int = Field(default=60, ge=5, le=240)


class SupportAccessGrantOut(BaseModel):
    id: UUID
    school_id: UUID
    school_name: str
    platform_admin_user_id: UUID
    platform_admin_name: str
    reason: str
    expires_at: datetime
    revoked_at: datetime | None = None
    is_active: bool
    created_at: datetime
