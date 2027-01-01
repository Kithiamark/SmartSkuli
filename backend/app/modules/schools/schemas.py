from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.rbac import CurriculumPreset, SchoolRole, StaffDepartment, StaffDuty


class SchoolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    curriculum_preset: CurriculumPreset
    timezone: str
    settings: dict[str, Any]
    is_active: bool
    created_at: datetime


class CurrentSchoolContextOut(BaseModel):
    school: SchoolOut
    role: SchoolRole
    is_platform_override: bool


class SchoolMemberOut(BaseModel):
    membership_id: UUID
    user_id: UUID
    email: EmailStr
    phone: str | None = None
    full_name: str
    role: SchoolRole
    extra_roles: list[SchoolRole] = Field(default_factory=list)
    duties: list[str] = Field(default_factory=list)
    staff_number: str | None = None
    department: str | None = None
    is_active: bool


class AddSchoolMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    role: SchoolRole
    extra_roles: list[SchoolRole] = Field(default_factory=list)
    duties: list[StaffDuty] = Field(default_factory=list)
    staff_number: str | None = Field(default=None, max_length=32)
    department: StaffDepartment | None = None


class UpdateSchoolMemberRequest(BaseModel):
    role: SchoolRole | None = None
    extra_roles: list[SchoolRole] | None = None
    duties: list[StaffDuty] | None = None
    department: StaffDepartment | None = None
    staff_number: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


class RoleHomeItem(BaseModel):
    label: str
    value: str
    sublabel: str | None = None
    to: str | None = None
    attention: bool = False


class RoleHomeRow(BaseModel):
    title: str
    subtitle: str | None = None
    meta: str | None = None
    to: str | None = None


class RoleHomeOut(BaseModel):
    profile_key: str
    profile_label: str
    calendar_status_label: str
    is_school_day: bool
    priorities: list[RoleHomeItem] = Field(default_factory=list)
    primary_list_title: str | None = None
    primary_list_to: str | None = None
    primary_list: list[RoleHomeRow] = Field(default_factory=list)
    secondary_list_title: str | None = None
    secondary_list_to: str | None = None
    secondary_list: list[RoleHomeRow] = Field(default_factory=list)


class SchoolSettingsUpdate(BaseModel):
    lesson_reminder_lead_minutes: int | None = Field(default=None, ge=1, le=120)
    notify_students_on_lessons: bool | None = None


class DataRetentionPolicyOut(BaseModel):
    academic_records_years: int = 10
    medical_records_years: int = 7
    discipline_records_years: int = 5
    finance_records_years: int = 7
    admissions_inquiries_years: int = 2
    inactive_guardian_years: int = 3
    dpo_name: str | None = None
    dpo_email: str | None = None
    odpc_registration_number: str | None = None
    child_data_safeguards_note: str | None = None
    last_reviewed_at: datetime | None = None


class DataRetentionPolicyUpdate(BaseModel):
    academic_records_years: int = Field(default=10, ge=1, le=50)
    medical_records_years: int = Field(default=7, ge=1, le=50)
    discipline_records_years: int = Field(default=5, ge=1, le=30)
    finance_records_years: int = Field(default=7, ge=1, le=30)
    admissions_inquiries_years: int = Field(default=2, ge=1, le=15)
    inactive_guardian_years: int = Field(default=3, ge=1, le=20)
    dpo_name: str | None = Field(default=None, max_length=140)
    dpo_email: EmailStr | None = None
    odpc_registration_number: str | None = Field(default=None, max_length=80)
    child_data_safeguards_note: str | None = Field(default=None, max_length=2000)


class GradeDistributionItem(BaseModel):
    grade_id: UUID
    grade_name: str
    grade_code: str
    stream_count: int
    student_count: int


class AttendancePulse(BaseModel):
    present: int
    absent: int
    late: int
    excused: int
    total_marked: int
    rate_percent: int


class TeacherAttendancePulse(BaseModel):
    present: int
    late: int
    absent: int
    on_leave: int
    total_teachers: int


class TodayLessonPreview(BaseModel):
    slot_id: UUID
    start_time: str
    end_time: str
    subject_name: str
    subject_code: str
    stream_label: str
    teacher_name: str | None
    room: str | None


class RecentStudentPreview(BaseModel):
    id: UUID
    admission_number: str
    full_name: str
    boarding_status: str
    stream_label: str | None


class SchoolOverviewOut(BaseModel):
    school: SchoolOut
    role: SchoolRole
    active_year_name: str | None
    active_term_name: str | None
    is_school_day: bool = True
    calendar_status_label: str = "School day"
    missing_roll_call_streams_count: int = 0
    pending_leave_requests_count: int = 0
    pending_fee_adjustments_count: int = 0
    total_students: int
    day_students: int
    boarding_students: int
    total_teachers: int
    total_members: int
    total_streams: int
    total_subjects: int
    pending_discipline_count: int
    open_attendance_flags_count: int = 0
    unread_notifications_count: int
    grade_distribution: list[GradeDistributionItem]
    student_attendance_today: AttendancePulse
    teacher_attendance_today: TeacherAttendancePulse
    today_lessons: list[TodayLessonPreview]
    recent_students: list[RecentStudentPreview]
