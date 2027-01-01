from datetime import date, datetime, time
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class TeacherAttendanceStatus(StrEnum):
    PRESENT = "present"
    LATE = "late"
    ABSENT = "absent"
    ON_LEAVE = "on_leave"


class LessonCheckinStatus(StrEnum):
    TAUGHT = "taught"
    MISSED = "missed"
    SUBSTITUTED = "substituted"
    CANCELLED = "cancelled"


class TimetableSlot(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    A recurring weekly lesson slot for a StreamSubject inside a specific Term.
    `day_of_week`: 1 = Monday .. 7 = Sunday (ISO weekday).
    """

    __tablename__ = "timetable_slots"

    term_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stream_subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("stream_subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    room: Mapped[str | None] = mapped_column(String(60), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)


class LessonReminderLog(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Deduplication ledger ensuring an automated lesson reminder fires at most once
    per (school, timetable_slot, lesson_date).
    """

    __tablename__ = "lesson_reminder_logs"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "timetable_slot_id",
            "lesson_date",
            name="uq_lesson_reminder_slot_date",
        ),
    )

    timetable_slot_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("timetable_slots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lesson_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    recipient_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TeacherDailyAttendance(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Daily staff check-in/check-out register for teaching staff."""

    __tablename__ = "teacher_daily_attendance"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "teacher_membership_id",
            "attendance_date",
            name="uq_teacher_daily_attendance_date",
        ),
    )

    teacher_membership_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TeacherAttendanceStatus.PRESENT.value
    )
    check_in_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    check_out_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    remarks: Mapped[str | None] = mapped_column(String(255), nullable=True)
    marked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class TeacherLessonCheckin(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Per-lesson attendance confirmation so Principals can spot taught vs missed lessons."""

    __tablename__ = "teacher_lesson_checkins"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "timetable_slot_id",
            "lesson_date",
            name="uq_teacher_lesson_checkin_slot_date",
        ),
    )

    timetable_slot_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("timetable_slots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lesson_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=LessonCheckinStatus.TAUGHT.value
    )
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    substitute_teacher_membership_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
