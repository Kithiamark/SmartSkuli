import re
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.modules.public_site.models import InquiryStatus, SiteTemplateKey

# Reserved internal app route prefixes that custom public routes MUST NOT collide with
RESERVED_PUBLIC_SLUGS = {
    "api",
    "app",
    "admin",
    "dashboard",
    "login",
    "logout",
    "register",
    "students",
    "timetables",
    "learning",
    "grading",
    "staff",
    "finance",
    "transport",
    "catering",
    "cocurricular",
    "communications",
    "reports",
    "site-settings",
    "s",
}

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,48}[a-z0-9]?$")


class CustomPublicRoute(BaseModel):
    slug: str = Field(min_length=2, max_length=50)
    title: str = Field(min_length=2, max_length=120)
    nav_label: str = Field(min_length=2, max_length=40)
    body_markdown: str = Field(default="", max_length=5000)
    show_live_events: bool = False
    show_live_academics: bool = False
    show_inquiry_form: bool = False

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        cleaned = value.strip().lower().lstrip("/")
        if not _SLUG_RE.match(cleaned):
            raise ValueError("Route slug must be lowercase letters, digits, and hyphens only")
        if cleaned in RESERVED_PUBLIC_SLUGS:
            raise ValueError(
                f"Route slug '/{cleaned}' is reserved for internal SmartSkuli app navigation"
            )
        return cleaned


class SiteSettingsUpsert(BaseModel):
    template_key: SiteTemplateKey = SiteTemplateKey.MODERN_ORANGE
    is_published: bool = True
    tagline: str | None = Field(default=None, max_length=200)
    hero_headline: str | None = Field(default=None, max_length=200)
    hero_subheadline: str | None = Field(default=None, max_length=1000)
    about_text: str | None = Field(default=None, max_length=4000)
    mission_text: str | None = Field(default=None, max_length=1000)
    vision_text: str | None = Field(default=None, max_length=1000)
    admissions_info: str | None = Field(default=None, max_length=3000)
    contact_email: str | None = Field(default=None, max_length=160)
    contact_phone: str | None = Field(default=None, max_length=40)
    physical_address: str | None = Field(default=None, max_length=255)
    accent_color: str = Field(default="#EA580C", max_length=16)
    custom_routes: list[CustomPublicRoute] = Field(default_factory=list)


class SiteSettingsOut(BaseModel):
    school_id: UUID
    school_name: str
    school_slug: str
    curriculum_preset: str
    template_key: SiteTemplateKey
    is_published: bool
    tagline: str | None = None
    hero_headline: str | None = None
    hero_subheadline: str | None = None
    about_text: str | None = None
    mission_text: str | None = None
    vision_text: str | None = None
    admissions_info: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    physical_address: str | None = None
    accent_color: str
    custom_routes: list[CustomPublicRoute] = Field(default_factory=list)


class PublicEventPreview(BaseModel):
    title: str
    category: str
    event_date: str
    venue: str | None = None
    competition_level: str


class PublicSchoolSiteOut(SiteSettingsOut):
    grade_levels: list[str] = Field(default_factory=list)
    subjects: list[str] = Field(default_factory=list)
    upcoming_events: list[PublicEventPreview] = Field(default_factory=list)


class AdmissionsInquiryCreate(BaseModel):
    parent_name: str = Field(min_length=2, max_length=140)
    parent_phone: str = Field(min_length=7, max_length=32)
    parent_email: str | None = Field(default=None, max_length=160)
    learner_name: str = Field(min_length=2, max_length=140)
    target_grade: str | None = Field(default=None, max_length=60)
    boarding_preference: str = Field(default="day", pattern="^(day|boarding)$")
    message: str | None = Field(default=None, max_length=1500)


class AdmissionsInquiryOut(BaseModel):
    id: UUID
    parent_name: str
    parent_phone: str
    parent_email: str | None = None
    learner_name: str
    target_grade: str | None = None
    boarding_preference: str
    message: str | None = None
    status: InquiryStatus
    created_at: datetime


class InquiryStatusUpdate(BaseModel):
    status: InquiryStatus


class SystemAuditLogOut(BaseModel):
    id: UUID
    actor_name: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    details_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
