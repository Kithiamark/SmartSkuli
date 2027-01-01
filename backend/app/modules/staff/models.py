from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class StaffCategory(StrEnum):
    TEACHING = "teaching"
    NON_TEACHING = "non_teaching"


class TscEmploymentTerms(StrEnum):
    PNP = "pnp"  # Permanent & Pensionable (TSC)
    INTERNSHIP = "internship"  # TSC Intern
    BOM = "bom"  # Board of Management
    CONTRACT = "contract"  # Fixed-Term / Private Contract


class LeaveType(StrEnum):
    ANNUAL = "annual"
    SICK = "sick"
    MATERNITY = "maternity"
    PATERNITY = "paternity"
    COMPASSIONATE = "compassionate"
    STUDY = "study"
    SPECIAL = "special"
    OTHER = "other"


class LeaveStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class DutyRotaType(StrEnum):
    TEACHER_ON_DUTY = "teacher_on_duty"
    NON_TEACHING_SHIFT = "non_teaching_shift"
    BOARDING_DUTY = "boarding_duty"
    GATE_DUTY = "gate_duty"


class StaffProfile(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Teaching (TSC number, terms, job group, qualification) and Non-Teaching (designation,
    department) HR & insurance record attached 1-to-1 to a `school_memberships` row.
    """

    __tablename__ = "staff_profiles"
    __table_args__ = (
        UniqueConstraint("school_id", "membership_id", name="uq_staff_profiles_membership"),
    )

    membership_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    staff_category: Mapped[str] = mapped_column(
        String(20), nullable=False, default=StaffCategory.TEACHING.value, index=True
    )
    designation: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Kenyan TSC Registration & Employment Fields
    tsc_number: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    tsc_employment_terms: Mapped[str | None] = mapped_column(String(24), nullable=True)
    job_group: Mapped[str | None] = mapped_column(String(16), nullable=True)
    qualification: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tpad_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Identification, Hiring & Medical/Staff Insurance
    national_id_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    kra_pin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    date_hired: Mapped[date | None] = mapped_column(Date, nullable=True)
    insurance_provider: Mapped[str | None] = mapped_column(String(120), nullable=True)
    insurance_policy_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    next_of_kin_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    next_of_kin_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class StaffLeaveRequest(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Leave application & Senior Teacher / Headmaster approval workflow for all staff."""

    __tablename__ = "staff_leave_requests"

    membership_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    leave_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=LeaveType.ANNUAL.value
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_requested: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=LeaveStatus.PENDING.value, index=True
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DutyRota(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Weekly Teacher-on-Duty (TOD) and Non-Teaching staff shift schedule."""

    __tablename__ = "duty_rotas"

    membership_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rota_type: Mapped[str] = mapped_column(
        String(28), nullable=False, default=DutyRotaType.TEACHER_ON_DUTY.value, index=True
    )
    week_start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    week_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift_label: Mapped[str] = mapped_column(String(80), nullable=False)
    area_or_station: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assigned_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
