from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.core.rbac import CurriculumPreset

# Uses JSONB on PostgreSQL and standard JSON on SQLite for seamless fast tests
JSONType = JSON().with_variant(JSONB(), "postgresql")


class School(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Top-level SaaS tenant representing an individual school."""

    __tablename__ = "schools"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    curriculum_preset: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=CurriculumPreset.CBC.value,
    )
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Africa/Nairobi")
    settings: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class SchoolDataRetentionPolicy(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Kenya ODPC Guidance Note for Processing Children's Data:
    Per-school retention periods, Data Protection Officer (DPO) contact, and safeguards.
    """

    __tablename__ = "school_data_retention_policies"

    academic_records_years: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    medical_records_years: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    discipline_records_years: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    finance_records_years: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    admissions_inquiries_years: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    inactive_guardian_years: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    dpo_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    dpo_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    odpc_registration_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    child_data_safeguards_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
