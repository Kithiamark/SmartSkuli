from datetime import date
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class EducationStage(StrEnum):
    PRE_PRIMARY = "pre_primary"
    LOWER_PRIMARY = "lower_primary"
    UPPER_PRIMARY = "upper_primary"
    JUNIOR_SECONDARY = "junior_secondary"
    SENIOR_SECONDARY = "senior_secondary"
    SECONDARY = "secondary"
    OTHER = "other"


class SubjectCategory(StrEnum):
    CORE = "core"
    ELECTIVE = "elective"
    CO_CURRICULAR = "co_curricular"


class SeniorPathway(StrEnum):
    """Official KICD CBC Senior School (Grades 10–12) pathways."""

    CORE = "core"
    STEM = "stem"
    SOCIAL_SCIENCES = "social_sciences"
    ARTS_SPORTS = "arts_sports"


class AcademicYear(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Represents a school calendar year (e.g. '2026'). Only one is `is_current` per school."""

    __tablename__ = "academic_years"
    __table_args__ = (UniqueConstraint("school_id", "name", name="uq_academic_years_school_name"),)

    name: Mapped[str] = mapped_column(String(40), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    terms: Mapped[list["Term"]] = relationship(
        back_populates="academic_year",
        cascade="all, delete-orphan",
        order_by="Term.term_number",
    )


class Term(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A term/semester within an AcademicYear (e.g. Term 1, Term 2, Term 3)."""

    __tablename__ = "terms"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id", "term_number", name="uq_terms_school_year_number"
        ),
    )

    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    term_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    academic_year: Mapped[AcademicYear] = relationship(back_populates="terms")


class GradeLevel(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    A cohort/year level in a school (e.g. PP1, Grade 1..9 for CBC; Form 1..4 for 8-4-4).
    `level_order` enables deterministic sorting and automatic year-end promotions.
    """

    __tablename__ = "grade_levels"
    __table_args__ = (
        UniqueConstraint("school_id", "code", name="uq_grade_levels_school_code"),
        UniqueConstraint("school_id", "name", name="uq_grade_levels_school_name"),
    )

    name: Mapped[str] = mapped_column(String(60), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    level_order: Mapped[int] = mapped_column(Integer, nullable=False)
    education_stage: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EducationStage.OTHER.value,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    streams: Mapped[list["Stream"]] = relationship(
        back_populates="grade_level",
        cascade="all, delete-orphan",
        order_by="Stream.name",
    )


class Stream(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A physical class division within a GradeLevel (e.g. 'Grade 7 East', 'Form 2 West')."""

    __tablename__ = "streams"
    __table_args__ = (
        UniqueConstraint("school_id", "grade_level_id", "name", name="uq_streams_grade_name"),
    )

    grade_level_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("grade_levels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    class_teacher_membership_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    grade_level: Mapped[GradeLevel] = relationship(back_populates="streams")


class Subject(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A subject or CBC learning area offered by a school."""

    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_subjects_school_code"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    category: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=SubjectCategory.CORE.value,
    )
    pathway_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class StreamSubject(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Assigns a Subject and an optional Teacher to a Stream for a specific AcademicYear.
    Keeping `academic_year_id` preserves historical teacher assignments and timetables.
    """

    __tablename__ = "stream_subjects"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "academic_year_id",
            "stream_id",
            "subject_id",
            name="uq_stream_subjects_year_stream_subject",
        ),
    )

    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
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
    teacher_membership_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class SyllabusTopic(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Structured syllabus topic or CBC strand/sub-strand for a (GradeLevel, Subject).
    Shared backbone for Study Notes, Video Lessons, Past Papers, Topical Quizzes/CATs,
    and CBC competency reporting.
    """

    __tablename__ = "syllabus_topics"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "grade_level_id",
            "subject_id",
            "title",
            name="uq_syllabus_topics_grade_subject_title",
        ),
    )

    grade_level_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("grade_levels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    term_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    topic_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    strand_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
