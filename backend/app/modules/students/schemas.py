from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.students.models import (
    AttendanceFlagSeverity,
    AttendanceFlagStatus,
    AttendanceFlagType,
    AttendanceStatus,
    BoardingStatus,
    ChecklistItemStatus,
    ConsentPurpose,
    DisciplineApprovalStatus,
    DisciplineCategory,
    DisciplineResolutionStatus,
    DisciplineSeverity,
    EnrollmentStatus,
    Gender,
    GraduationStatus,
    GuardianRelationship,
    LifecycleEventType,
    StudentStatus,
)


class PortalAccountInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class StudentCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    middle_name: str | None = Field(default=None, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    admission_number: str | None = Field(default=None, max_length=40)
    kemis_upi: str | None = Field(default=None, max_length=40)
    nemis_upi: str | None = Field(default=None, max_length=40)
    birth_certificate_number: str | None = Field(default=None, max_length=40)
    knec_assessment_number: str | None = Field(default=None, max_length=40)
    date_of_birth: date | None = None
    gender: Gender = Gender.OTHER
    admission_date: date | None = None
    boarding_status: BoardingStatus = BoardingStatus.DAY
    nationality: str = Field(default="Kenyan", max_length=60)
    county_of_birth: str | None = Field(default=None, max_length=80)
    sub_county_of_birth: str | None = Field(default=None, max_length=80)
    orphan_status: str | None = Field(default=None, max_length=24)
    religion: str | None = Field(default=None, max_length=40)
    home_address: str | None = None
    previous_school: str | None = Field(default=None, max_length=160)
    photo_url: str | None = None
    notes: str | None = None
    # Optional immediate placement into a stream for an academic year
    stream_id: UUID | None = None
    academic_year_id: UUID | None = None
    # Deprecated: student logins are disabled; kept optional only to return a clear validation error
    portal_account: PortalAccountInput | None = None


class StudentUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    middle_name: str | None = Field(default=None, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    kemis_upi: str | None = Field(default=None, max_length=40)
    nemis_upi: str | None = Field(default=None, max_length=40)
    birth_certificate_number: str | None = Field(default=None, max_length=40)
    knec_assessment_number: str | None = Field(default=None, max_length=40)
    date_of_birth: date | None = None
    gender: Gender | None = None
    status: StudentStatus | None = None
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    graduation_status: GraduationStatus | None = None
    boarding_status: BoardingStatus | None = None
    nationality: str | None = Field(default=None, max_length=60)
    county_of_birth: str | None = Field(default=None, max_length=80)
    sub_county_of_birth: str | None = Field(default=None, max_length=80)
    orphan_status: str | None = Field(default=None, max_length=24)
    religion: str | None = Field(default=None, max_length=40)
    home_address: str | None = None
    previous_school: str | None = Field(default=None, max_length=160)
    photo_url: str | None = None
    notes: str | None = None


class StudentPhotoUpdate(BaseModel):
    photo_data_url: str = Field(min_length=10, max_length=700_000)


class StudentListItem(BaseModel):
    id: UUID
    admission_number: str
    kemis_upi: str | None = None
    nemis_upi: str | None
    first_name: str
    middle_name: str | None
    last_name: str
    full_name: str
    gender: Gender
    status: StudentStatus
    boarding_status: BoardingStatus
    admission_date: date
    photo_url: str | None = None
    has_portal_account: bool
    current_stream_id: UUID | None = None
    current_stream_label: str | None = None
    guardian_summary: str | None = None


class EnrollmentCreate(BaseModel):
    academic_year_id: UUID
    stream_id: UUID
    status: EnrollmentStatus = EnrollmentStatus.ACTIVE
    enrolled_on: date | None = None


class EnrollmentOut(BaseModel):
    id: UUID
    academic_year_id: UUID
    academic_year_name: str
    stream_id: UUID
    stream_label: str
    status: EnrollmentStatus
    enrolled_on: date


class LinkGuardianRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(default="Guardian123!", min_length=8, max_length=128)
    relationship_type: GuardianRelationship = GuardianRelationship.GUARDIAN
    is_primary: bool = False
    can_pickup: bool = True
    receives_notifications: bool = True


class GuardianLinkOut(BaseModel):
    id: UUID
    guardian_membership_id: UUID
    user_id: UUID
    full_name: str
    email: str
    phone: str | None
    relationship_type: GuardianRelationship
    is_primary: bool
    can_pickup: bool
    receives_notifications: bool


class MedicalProfileUpsert(BaseModel):
    blood_group: str | None = Field(default=None, max_length=8)
    allergies: str | None = None
    chronic_conditions: str | None = None
    medications: str | None = None
    special_needs: str | None = None
    doctor_name: str | None = Field(default=None, max_length=120)
    doctor_phone: str | None = Field(default=None, max_length=32)
    insurance_provider: str | None = Field(default=None, max_length=120)
    insurance_number: str | None = Field(default=None, max_length=60)
    emergency_contact_name: str | None = Field(default=None, max_length=120)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    emergency_contact_relationship: str | None = Field(default=None, max_length=40)


class MedicalProfileOut(MedicalProfileUpsert):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    student_id: UUID


class ClinicVisitCreate(BaseModel):
    visit_date: date | None = None
    symptoms: str = Field(min_length=2)
    action_taken: str = Field(min_length=2)
    referred_to_hospital: bool = False
    parent_notified: bool = False


class ClinicVisitOut(BaseModel):
    id: UUID
    student_id: UUID
    visit_date: date
    symptoms: str
    action_taken: str
    referred_to_hospital: bool
    parent_notified: bool
    recorded_by_name: str | None
    created_at: datetime


class DisciplineRecordCreate(BaseModel):
    incident_date: date | None = None
    category: DisciplineCategory = DisciplineCategory.MINOR
    severity: DisciplineSeverity = DisciplineSeverity.LOW
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=2)
    action_taken: str | None = None
    visible_to_guardian: bool = True
    parent_notified: bool = False
    effective_start_date: date | None = None
    effective_end_date: date | None = None


class DisciplineReviewRequest(BaseModel):
    decision: DisciplineApprovalStatus = Field(description="Must be 'approved' or 'rejected'")
    review_notes: str | None = None
    visible_to_guardian: bool | None = None
    resolution_status: DisciplineResolutionStatus | None = None
    effective_start_date: date | None = None
    effective_end_date: date | None = None


class DisciplineResolveRequest(BaseModel):
    resolution_status: DisciplineResolutionStatus = DisciplineResolutionStatus.RESOLVED
    resolution_notes: str | None = None


class PromoteStreamRequest(BaseModel):
    from_academic_year_id: UUID
    from_stream_id: UUID
    to_academic_year_id: UUID
    to_stream_id: UUID


class PromoteStreamResult(BaseModel):
    promoted_count: int
    skipped_count: int


class DisciplineRecordOut(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    student_admission_number: str
    incident_date: date
    category: DisciplineCategory
    severity: DisciplineSeverity
    title: str
    description: str
    action_taken: str | None
    approval_status: DisciplineApprovalStatus
    reported_by_name: str | None
    approved_by_name: str | None
    approved_at: datetime | None
    review_notes: str | None
    visible_to_guardian: bool
    parent_notified: bool
    resolution_status: DisciplineResolutionStatus
    effective_start_date: date | None = None
    effective_end_date: date | None = None
    auto_updated_student_status: bool = False
    created_at: datetime


class AttendanceItemInput(BaseModel):
    student_id: UUID
    status: AttendanceStatus
    remarks: str | None = Field(default=None, max_length=255)


class BulkAttendanceRequest(BaseModel):
    stream_id: UUID
    attendance_date: date
    academic_year_id: UUID | None = None
    term_id: UUID | None = None
    records: list[AttendanceItemInput] = Field(min_length=1)


class AttendanceRecordOut(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    stream_id: UUID
    attendance_date: date
    status: AttendanceStatus
    remarks: str | None


class AttendanceSummaryOut(BaseModel):
    total_days: int
    present: int
    absent: int
    late: int
    excused: int


class AttendanceFlagOut(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    stream_id: UUID
    stream_label: str
    attendance_date: date
    flag_type: AttendanceFlagType
    severity: AttendanceFlagSeverity
    consecutive_days: int
    status: AttendanceFlagStatus
    parent_notified: bool
    whatsapp_status: str | None = None
    resolved_by_name: str | None = None
    resolved_at: datetime | None = None
    resolution_notes: str | None = None
    created_at: datetime


class AttendanceFlagReviewRequest(BaseModel):
    status: AttendanceFlagStatus
    resolution_notes: str | None = Field(default=None, max_length=500)


class ClassTeacherOut(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str
    phone: str | None = None
    stream_label: str


class StudentSubjectToggleRequest(BaseModel):
    is_taking: bool
    reason: str | None = Field(default=None, max_length=255)
    academic_year_id: UUID | None = None


class StudentSubjectStatusOut(BaseModel):
    subject_id: UUID
    subject_name: str
    subject_code: str
    is_core: bool
    pathway_code: str | None = None
    teacher_name: str | None = None
    is_taking: bool = True
    exemption_reason: str | None = None
    latest_score: float | None = None
    latest_max_score: float | None = None
    latest_grade: str | None = None
    latest_assessment: str | None = None


class StudentPathwayUpsert(BaseModel):
    pathway_code: Literal["stem", "social_sciences", "arts_sports"]
    elective_subject_ids: list[UUID] = Field(default_factory=list, max_length=6)
    academic_year_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=255)


class StudentPathwayOut(BaseModel):
    academic_year_id: UUID
    pathway_code: str
    pathway_label: str
    core_subject_ids: list[UUID] = Field(default_factory=list)
    elective_subject_ids: list[UUID] = Field(default_factory=list)
    total_selected_subjects: int = 0
    notes: str | None = None
    updated_at: datetime | None = None


class GuardianConsentUpsert(BaseModel):
    granted: bool
    guardian_name: str | None = Field(default=None, max_length=140)
    notes: str | None = Field(default=None, max_length=300)


class GuardianConsentOut(BaseModel):
    purpose: ConsentPurpose
    label: str
    description: str
    granted: bool
    guardian_name: str | None = None
    consented_at: datetime | None = None
    withdrawn_at: datetime | None = None
    notes: str | None = None


class MedicalAccessLogOut(BaseModel):
    id: UUID
    student_id: UUID
    actor_name: str
    actor_role: str
    actor_department: str | None = None
    action: str
    resource: str
    notes: str | None = None
    created_at: datetime


class StudentScoreUpsert(BaseModel):
    subject_id: UUID
    assessment_name: str = Field(min_length=2, max_length=80)
    score: float = Field(ge=0, le=1000)
    max_score: float = Field(default=100, gt=0, le=1000)
    grade_label: str | None = Field(default=None, max_length=16)
    remarks: str | None = Field(default=None, max_length=255)
    term_id: UUID | None = None


class StudentScoreOut(BaseModel):
    id: UUID
    subject_id: UUID
    subject_name: str
    subject_code: str
    term_id: UUID
    term_name: str
    assessment_name: str
    score: float
    max_score: float
    percentage: float
    grade_label: str
    remarks: str | None = None
    recorded_by_name: str | None = None
    created_at: datetime


class StudentMessageCreate(BaseModel):
    subject: str | None = Field(default=None, max_length=120)
    body: str = Field(min_length=1, max_length=2000)


class StudentMessageOut(BaseModel):
    id: UUID
    student_id: UUID
    sender_user_id: UUID
    sender_name: str
    sender_role: str
    recipient_name: str | None = None
    subject: str | None = None
    body: str
    created_at: datetime


class StudentActivityItemOut(BaseModel):
    id: str
    kind: str
    title: str
    detail: str
    badge: str | None = None
    occurred_at: datetime


class StudentDossierOut(BaseModel):
    id: UUID
    admission_number: str
    kemis_upi: str | None = None
    nemis_upi: str | None
    birth_certificate_number: str | None = None
    knec_assessment_number: str | None = None
    first_name: str
    middle_name: str | None
    last_name: str
    full_name: str
    date_of_birth: date | None
    gender: Gender
    admission_date: date
    status: StudentStatus
    graduation_year: int | None = None
    graduation_status: str | None = None
    boarding_status: BoardingStatus
    nationality: str = "Kenyan"
    county_of_birth: str | None = None
    sub_county_of_birth: str | None = None
    orphan_status: str | None = None
    religion: str | None = None
    home_address: str | None
    previous_school: str | None
    photo_url: str | None = None
    notes: str | None
    has_portal_account: bool
    portal_email: str | None
    subject_selection_mode: Literal["all_with_exemptions", "pathway_electives"] = (
        "all_with_exemptions"
    )
    senior_pathway: StudentPathwayOut | None = None
    class_teacher: ClassTeacherOut | None = None
    enrollments: list[EnrollmentOut]
    guardians: list[GuardianLinkOut]
    subjects: list[StudentSubjectStatusOut] = []
    scores: list[StudentScoreOut] = []
    messages: list[StudentMessageOut] = []
    activity_feed: list[StudentActivityItemOut] = []
    medical_profile: MedicalProfileOut | None
    clinic_visits: list[ClinicVisitOut]
    discipline_records: list[DisciplineRecordOut]
    attendance_summary: AttendanceSummaryOut
    recent_attendance: list[AttendanceRecordOut]


class LifecycleEventCreate(BaseModel):
    event_type: LifecycleEventType
    event_date: date | None = None
    academic_year_id: UUID | None = None
    to_stream_id: UUID | None = None
    external_school_name: str | None = Field(default=None, max_length=160)
    clearance_reference: str | None = Field(default=None, max_length=64)
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    reason: str | None = Field(default=None, max_length=1000)


class LifecycleEventOut(BaseModel):
    id: UUID
    student_id: UUID
    event_type: LifecycleEventType
    event_date: date
    from_stream_label: str | None = None
    to_stream_label: str | None = None
    external_school_name: str | None = None
    clearance_reference: str | None = None
    reason: str | None = None
    recorded_by_name: str | None = None
    created_at: datetime


class BoardingHouseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    gender_restriction: str = Field(default="mixed", pattern="^(male|female|mixed)$")
    capacity: int = Field(default=40, ge=1, le=500)
    patron_or_matron: str | None = Field(default=None, max_length=120)


class BoardingHouseOut(BaseModel):
    id: UUID
    name: str
    gender_restriction: str
    capacity: int
    occupied_beds: int = 0
    patron_or_matron: str | None = None
    is_active: bool


class BoardingAssignmentUpsert(BaseModel):
    house_id: UUID
    academic_year_id: UUID | None = None
    bed_number: str | None = Field(default=None, max_length=32)


class BoardingAssignmentOut(BaseModel):
    id: UUID
    student_id: UUID
    house_id: UUID
    house_name: str
    patron_or_matron: str | None = None
    academic_year_id: UUID
    academic_year_name: str
    bed_number: str | None = None
    assigned_on: date


class ChecklistItemCreate(BaseModel):
    boarding_type: str | None = Field(default=None, max_length=16)
    category: str = Field(default="uniform", max_length=32)
    item_name: str = Field(min_length=2, max_length=140)
    required_quantity: int = Field(default=1, ge=1, le=100)
    status: ChecklistItemStatus = ChecklistItemStatus.PENDING
    notes: str | None = Field(default=None, max_length=255)


class ChecklistItemUpdate(BaseModel):
    status: ChecklistItemStatus | None = None
    notes: str | None = Field(default=None, max_length=255)


class ChecklistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    boarding_type: str
    category: str
    item_name: str
    required_quantity: int
    status: ChecklistItemStatus
    notes: str | None = None


class ImmunizationCreate(BaseModel):
    vaccine_name: str = Field(min_length=2, max_length=120)
    dose_label: str | None = Field(default=None, max_length=40)
    administered_date: date
    next_due_date: date | None = None
    provider_or_clinic: str | None = Field(default=None, max_length=140)
    notes: str | None = Field(default=None, max_length=500)


class ImmunizationOut(BaseModel):
    id: UUID
    student_id: UUID
    vaccine_name: str
    dose_label: str | None = None
    administered_date: date
    next_due_date: date | None = None
    provider_or_clinic: str | None = None
    notes: str | None = None
    recorded_by_name: str | None = None
    created_at: datetime


class BoardingExeatCreate(BaseModel):
    student_id: UUID
    reason: str = Field(min_length=3, max_length=255)
    destination: str | None = Field(default=None, max_length=200)
    departure_at: datetime
    expected_return_at: datetime
    escort_name: str | None = Field(default=None, max_length=140)
    escort_phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=500)


class BoardingExeatUpdate(BaseModel):
    status: str = Field(pattern="^(pending|approved|checked_out|returned|overdue)$")
    actual_return_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class BoardingExeatOut(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    house_name: str | None = None
    reason: str
    destination: str | None = None
    departure_at: datetime
    expected_return_at: datetime
    actual_return_at: datetime | None = None
    escort_name: str | None = None
    escort_phone: str | None = None
    status: str
    approved_by_name: str | None = None
    notes: str | None = None
    created_at: datetime
