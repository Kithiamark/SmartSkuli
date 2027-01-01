from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")


class ContentVisibility(StrEnum):
    SCHOOL_PRIVATE = "school_private"
    SAAS_SHARED = "saas_shared"


class ResourceType(StrEnum):
    STUDY_NOTE = "study_note"
    VIDEO_LESSON = "video_lesson"
    PAST_PAPER = "past_paper"
    MARKING_SCHEME = "marking_scheme"
    ASSIGNMENT = "assignment"


class CatAssessmentType(StrEnum):
    TOPICAL_QUIZ = "topical_quiz"
    CAT = "cat"
    ASSIGNMENT = "assignment"


class QuestionType(StrEnum):
    MCQ = "mcq"
    SHORT_ANSWER = "short_answer"


class SubmissionStatus(StrEnum):
    GRADED = "graded"
    PENDING_MANUAL_REVIEW = "pending_manual_review"


class LearningResource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Study notes, video lessons, past papers, and marking schemes.
    - `visibility = 'school_private'`: owned by one school (`school_id` set), strictly RLS isolated.
    - `visibility = 'saas_shared'`: curated platform library (`school_id = NULL`), read-only to all
      schools matching its `curriculum_preset` ('cbc' | '844' | 'all').
    """

    __tablename__ = "learning_resources"

    school_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schools.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    visibility: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ContentVisibility.SCHOOL_PRIVATE.value, index=True
    )
    curriculum_preset: Mapped[str] = mapped_column(
        String(16), nullable=False, default="all", index=True
    )
    grade_level_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("grade_levels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    grade_code: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    subject_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subject_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    subject_name: Mapped[str] = mapped_column(String(120), nullable=False)
    syllabus_topic_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("syllabus_topics.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    topic_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    resource_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ResourceType.STUDY_NOTE.value, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(400), nullable=True)
    content_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class CatAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Topical Quizzes & Timed Continuous Assessment Tests (CATs).
    Supports both school-private CATs and SmartSkuli shared practice banks.
    """

    __tablename__ = "cat_assessments"

    school_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schools.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    visibility: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ContentVisibility.SCHOOL_PRIVATE.value, index=True
    )
    curriculum_preset: Mapped[str] = mapped_column(
        String(16), nullable=False, default="all", index=True
    )
    grade_level_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("grade_levels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    grade_code: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    subject_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subject_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    subject_name: Mapped[str] = mapped_column(String(120), nullable=False)
    syllabus_topic_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("syllabus_topics.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    topic_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    term_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    paper_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    department_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_doc_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    attachment_data_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    marking_scheme_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=CatAssessmentType.TOPICAL_QUIZ.value
    )
    difficulty_level: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    covered_topics_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    total_marks: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0")
    )
    sync_to_gradebook: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    questions: Mapped[list["CatQuestion"]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="CatQuestion.question_order.asc()",
    )


class CatQuestion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual MCQ or Short-Answer question inside a CAT/Quiz, with answer explanation."""

    __tablename__ = "cat_questions"

    school_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schools.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cat_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    question_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=QuestionType.MCQ.value
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[list[dict[str, str]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    correct_option: Mapped[str | None] = mapped_column(String(8), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    marks: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("1"))
    difficulty_level: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    bloom_level: Mapped[str | None] = mapped_column(String(24), nullable=True)
    topic_tag: Mapped[str | None] = mapped_column(String(120), nullable=True)

    assessment: Mapped[CatAssessment] = relationship(back_populates="questions")


class CatSubmission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    A student's submitted attempt on a CAT / Topical Quiz.
    Always strictly tenant-scoped (`school_id NOT NULL`) with PostgreSQL RLS.
    """

    __tablename__ = "cat_submissions"

    school_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schools.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cat_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    submitted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    answers_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    auto_score: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("0"))
    manual_score: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0")
    )
    total_score: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0")
    )
    max_score: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("0"))
    percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    grade_label: Mapped[str] = mapped_column(String(16), nullable=False, default="BE")
    status: Mapped[str] = mapped_column(
        String(28), nullable=False, default=SubmissionStatus.GRADED.value, index=True
    )
    synced_to_gradebook: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
