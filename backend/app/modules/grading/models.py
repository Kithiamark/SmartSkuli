from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")


class ExamCycleType(StrEnum):
    OPENER = "opener"
    CAT = "cat"
    MIDTERM = "midterm"
    ENDTERM = "endterm"
    MOCK = "mock"


class GradingScheme(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Configurable per-school grading rubric (e.g., KNEC/KICD CBC 8-Point EE1-BE2 or
    KNEC 8-4-4 12-Point A-E scale). Stored in `bands_json` as ordered grade bands:
    [{"grade": "EE1", "min_score": 90, "max_score": 100, "points": 8, "remark": "..."}]
    """

    __tablename__ = "grading_schemes"
    __table_args__ = (UniqueConstraint("school_id", "name", name="uq_grading_schemes_school_name"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    curriculum_preset: Mapped[str] = mapped_column(String(16), nullable=False, default="cbc")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    bands_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)


class ExamCycle(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    A termly examination cycle (e.g., Term 1 CAT 1 [15%], Mid-Term [15%], End-Term Exam [70%]).
    """

    __tablename__ = "exam_cycles"
    __table_args__ = (
        UniqueConstraint("school_id", "term_id", "name", name="uq_exam_cycles_term_name"),
    )

    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    term_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    exam_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ExamCycleType.CAT.value
    )
    weight_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("100")
    )
    max_score: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("100")
    )
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class ExamMark(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Per-student, per-subject mark inside an ExamCycle.
    Unique on (school_id, exam_cycle_id, student_id, subject_id) for idempotent bulk marks entry.
    """

    __tablename__ = "exam_marks"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "exam_cycle_id",
            "student_id",
            "subject_id",
            name="uq_exam_marks_cycle_student_subject",
        ),
    )

    exam_cycle_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("exam_cycles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stream_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("streams.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    raw_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    max_score: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("100")
    )
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    grade_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    points: Mapped[Decimal | None] = mapped_column(Numeric(4, 1), nullable=True)
    is_absent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    remarks: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class TermReportRemark(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Termly Class Teacher & Principal remarks plus CBC core competency ratings
    displayed on the official printable report form.
    """

    __tablename__ = "term_report_remarks"
    __table_args__ = (
        UniqueConstraint("school_id", "term_id", "student_id", name="uq_term_report_remarks"),
    )

    term_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    class_teacher_remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    principal_remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    competencies_json: Mapped[dict[str, str]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
