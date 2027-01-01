from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.staff.models import (
    DutyRotaType,
    LeaveStatus,
    LeaveType,
    StaffCategory,
    TscEmploymentTerms,
)


class StaffProfileUpsert(BaseModel):
    staff_category: StaffCategory | None = None
    designation: str | None = Field(default=None, max_length=120)
    department: StaffDepartment | None = None
    tsc_number: str | None = Field(default=None, max_length=40)
    tsc_employment_terms: TscEmploymentTerms | None = None
    job_group: str | None = Field(default=None, max_length=16)
    qualification: str | None = Field(default=None, max_length=120)
    tpad_status: str | None = Field(default=None, max_length=40)
    national_id_number: str | None = Field(default=None, max_length=32)
    kra_pin: str | None = Field(default=None, max_length=32)
    date_hired: date | None = None
    insurance_provider: str | None = Field(default=None, max_length=120)
    insurance_policy_number: str | None = Field(default=None, max_length=64)
    next_of_kin_name: str | None = Field(default=None, max_length=120)
    next_of_kin_phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=1000)


class StaffProfileOut(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str
    phone: str | None = None
    role: SchoolRole
    staff_number: str | None = None
    department: str | None = None
    staff_category: StaffCategory
    designation: str | None = None
    tsc_number: str | None = None
    tsc_employment_terms: str | None = None
    job_group: str | None = None
    qualification: str | None = None
    tpad_status: str | None = None
    national_id_number: str | None = None
    kra_pin: str | None = None
    date_hired: date | None = None
    insurance_provider: str | None = None
    insurance_policy_number: str | None = None
    next_of_kin_name: str | None = None
    next_of_kin_phone: str | None = None
    notes: str | None = None
    assigned_subjects_count: int = 0
    is_active: bool = True


class LeaveRequestCreate(BaseModel):
    leave_type: LeaveType = LeaveType.ANNUAL
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=1000)


class LeaveReviewRequest(BaseModel):
    decision: LeaveStatus = Field(description="approved or rejected")
    review_notes: str | None = Field(default=None, max_length=500)


class LeaveRequestOut(BaseModel):
    id: UUID
    membership_id: UUID
    staff_name: str
    staff_number: str | None = None
    role: str
    department: str | None = None
    leave_type: LeaveType
    start_date: date
    end_date: date
    days_requested: int
    reason: str
    status: LeaveStatus
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    created_at: datetime


class DutyRotaCreate(BaseModel):
    membership_id: UUID
    rota_type: DutyRotaType = DutyRotaType.TEACHER_ON_DUTY
    week_start_date: date
    week_end_date: date
    shift_label: str = Field(min_length=2, max_length=80)
    area_or_station: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=255)


class DutyRotaOut(BaseModel):
    id: UUID
    membership_id: UUID
    staff_name: str
    staff_number: str | None = None
    role: str
    department: str | None = None
    rota_type: DutyRotaType
    week_start_date: date
    week_end_date: date
    shift_label: str
    area_or_station: str | None = None
    notes: str | None = None
    assigned_by_name: str | None = None
    created_at: datetime
