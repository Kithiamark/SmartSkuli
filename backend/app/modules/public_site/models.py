from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")


class SiteTemplateKey(StrEnum):
    MODERN_ORANGE = "modern_orange"
    CLASSIC_ACADEMY = "classic_academy"
    CBC_VIBRANT = "cbc_vibrant"


class InquiryStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    ENROLLED = "enrolled"
    ARCHIVED = "archived"


class SchoolPublicSite(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Per-school selectable marketing front-page template, content & custom public routes."""

    __tablename__ = "school_public_sites"
    __table_args__ = (UniqueConstraint("school_id", name="uq_school_public_sites_school"),)

    template_key: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SiteTemplateKey.MODERN_ORANGE.value
    )
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    tagline: Mapped[str | None] = mapped_column(String(200), nullable=True)
    hero_headline: Mapped[str | None] = mapped_column(String(200), nullable=True)
    hero_subheadline: Mapped[str | None] = mapped_column(Text, nullable=True)
    about_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    mission_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    vision_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    admissions_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    physical_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accent_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#EA580C")
    custom_routes_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )


class AdmissionsInquiry(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Prospective parent admission inquiry submitted from the school's public front page."""

    __tablename__ = "admissions_inquiries"

    parent_name: Mapped[str] = mapped_column(String(140), nullable=False)
    parent_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    learner_name: Mapped[str] = mapped_column(String(140), nullable=False)
    target_grade: Mapped[str | None] = mapped_column(String(60), nullable=True)
    boarding_preference: Mapped[str] = mapped_column(String(16), nullable=False, default="day")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=InquiryStatus.NEW.value, index=True
    )


class SystemAuditLog(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Tenant-scoped system audit trail for compliance exports and admin configuration changes."""

    __tablename__ = "system_audit_logs"

    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
