from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.rbac import CurriculumPreset, SchoolRole


class LoginRequest(BaseModel):
    """
    Accepts either `identifier` (email or phone number) or legacy `email` field so parents
    can sign in using their phone number (e.g., +254712345678 or 0712345678) or email.
    """

    identifier: str | None = Field(default=None, min_length=3, max_length=255)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def resolve_identifier(self) -> "LoginRequest":
        raw = (self.identifier or self.email or "").strip()
        if not raw:
            raise ValueError("Provide an email address or phone number")
        self.identifier = raw
        return self


class MembershipSummary(BaseModel):
    membership_id: UUID
    school_id: UUID
    school_name: str
    school_slug: str
    curriculum_preset: CurriculumPreset
    role: SchoolRole
    extra_roles: list[SchoolRole] = Field(default_factory=list)
    duties: list[str] = Field(default_factory=list)
    staff_number: str | None = None
    department: str | None = None


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    phone: str | None = None
    full_name: str
    is_platform_admin: bool
    is_active: bool


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile
    memberships: list[MembershipSummary]


class MeResponse(BaseModel):
    user: UserProfile
    memberships: list[MembershipSummary]
