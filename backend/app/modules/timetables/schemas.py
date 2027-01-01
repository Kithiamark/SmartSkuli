from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.modules.timetables.models import LessonCheckinStatus, TeacherAttendanceStatus


class TimetableSlotCreate(BaseModel):
    term_id: UUID | None = None
    stream_subject_id: UUID
    day_of_week: int = Field(ge=1, le=7, description="ISO weekday: 1=Monday .. 7=Sunday")
    start_time: time
    end_time: time
    room: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_times(self) -> "TimetableSlotCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be strictly after start_time")
        return self


class TimetableSlotUpdate(BaseModel):
    stream_subject_id: UUID | None = None
    day_of_week: int | None = Field(default=None, ge=1, le=7)
    start_time: time | None = None
    end_time: time | None = None
    room: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=255)


class TimetableSlotOut(BaseModel):
    id: UUID
    term_id: UUID
    term_name: str
    stream_subject_id: UUID
    stream_id: UUID
    stream_label: str
    subject_id: UUID
    subject_name: str
    subject_code: str
    teacher_membership_id: UUID | None
    teacher_name: str | None
    teacher_staff_number: str | None = None
    day_of_week: int
    start_time: time
    end_time: time
    room: str | None
    notes: str | None


class PeriodBlockOut(BaseModel):
    period_number: int
    kind: str  # "lesson" | "break" | "lunch"
    label: str
    start_time: time
    end_time: time


class TimetableGenerateRequest(BaseModel):
    term_id: UUID | None = None
    stream_ids: list[UUID] = Field(default_factory=list)
    include_saturday: bool = False
    include_assembly: bool = True
    day_start: time = time(8, 20)
    lesson_duration_minutes: int = Field(default=40, ge=25, le=90)
    periods_per_day: int = Field(default=8, ge=4, le=10)
    short_break_after_period: int | None = Field(default=2, ge=1, le=8)
    short_break_minutes: int = Field(default=10, ge=0, le=60)
    second_break_after_period: int | None = Field(default=4, ge=2, le=8)
    second_break_minutes: int = Field(default=30, ge=0, le=60)
    lunch_after_period: int | None = Field(default=6, ge=3, le=9)
    lunch_minutes: int = Field(default=60, ge=0, le=90)
    default_lessons_per_subject: int = Field(default=4, ge=1, le=10)
    subject_weekly_counts: dict[str, int] = Field(default_factory=dict)
    max_lessons_per_subject_per_day: int = Field(default=1, ge=1, le=3)
    avoid_back_to_back_same_subject: bool = True
    avoid_similar_subjects_adjacent: bool = True
    avoid_repetitive_days: bool = True
    morning_priority_subject_ids: list[UUID] = Field(default_factory=list)
    practical_double_subject_ids: list[UUID] = Field(default_factory=list)
    max_teacher_consecutive_lessons: int = Field(default=3, ge=1, le=6)
    max_teacher_lessons_per_day: int = Field(default=6, ge=2, le=10)
    teacher_unavailable_days: dict[str, list[int]] = Field(default_factory=dict)
    replace_existing: bool = True


class TimetableGenerateResult(BaseModel):
    generation_id: str
    term_id: UUID
    slots_created: int
    unplaced_lessons: int
    streams_scheduled: int
    distinct_from_previous: bool
    repetitive_day_pairs: int = 0
    same_slot_consecutive_days: int = 0
    schedule_blocks: list[PeriodBlockOut]
    slots: list[TimetableSlotOut]


class TeacherDailyAttendanceUpsert(BaseModel):
    teacher_membership_id: UUID | None = None
    attendance_date: date
    status: TeacherAttendanceStatus = TeacherAttendanceStatus.PRESENT
    check_in_time: time | None = None
    check_out_time: time | None = None
    remarks: str | None = Field(default=None, max_length=255)


class TeacherDailyAttendanceOut(BaseModel):
    id: UUID
    teacher_membership_id: UUID
    teacher_name: str
    teacher_email: str
    teacher_staff_number: str | None = None
    attendance_date: date
    status: TeacherAttendanceStatus
    check_in_time: time | None
    check_out_time: time | None
    remarks: str | None


class LessonCheckinUpsert(BaseModel):
    timetable_slot_id: UUID
    lesson_date: date
    status: LessonCheckinStatus = LessonCheckinStatus.TAUGHT
    substitute_teacher_membership_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=255)


class DailyLessonStatusOut(BaseModel):
    timetable_slot_id: UUID
    lesson_date: date
    day_of_week: int
    start_time: time
    end_time: time
    room: str | None
    stream_label: str
    subject_name: str
    subject_code: str
    teacher_membership_id: UUID | None
    teacher_name: str | None
    teacher_staff_number: str | None = None
    checkin_id: UUID | None
    checkin_status: LessonCheckinStatus | None
    checked_in_at: datetime | None
    substitute_teacher_name: str | None
    notes: str | None


class ReminderDispatchSummary(BaseModel):
    slots_checked: int
    reminders_sent: int
    notifications_created: int
    lead_minutes: int
