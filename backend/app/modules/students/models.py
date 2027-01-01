from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"


class StudentStatus(StrEnum):
    ACTIVE = "active"
    GRADUATED = "graduated"
    TRANSFERRED = "transferred"
    SUSPENDED = "suspended"
    WITHDRAWN = "withdrawn"


class BoardingStatus(StrEnum):
    DAY = "day"
    BOARDING = "boarding"


class EnrollmentStatus(StrEnum):
    ACTIVE = "active"
    PROMOTED = "promoted"
    TRANSFERRED = "transferred"
    WITHDRAWN = "withdrawn"


class GuardianRelationship(StrEnum):
    MOTHER = "mother"
    FATHER = "father"
    GUARDIAN = "guardian"
    SPONSOR = "sponsor"
    OTHER = "other"


class DisciplineCategory(StrEnum):
    COMMENDATION = "commendation"
    MINOR = "minor"
    MAJOR = "major"
    SUSPENSION = "suspension"
    EXPULSION = "expulsion"


class DisciplineSeverity(StrEnum):
    POSITIVE = "positive"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DisciplineApprovalStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"


class DisciplineResolutionStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"
    APPEALED = "appealed"


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    EXCUSED = "excused"


class AttendanceFlagType(StrEnum):
    UNEXCUSED_ABSENCE = "unexcused_absence"
    CONSECUTIVE_ABSENCE = "consecutive_absence"


class AttendanceFlagSeverity(StrEnum):
    MEDIUM = "medium"
    HIGH = "high"


class AttendanceFlagStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class LifecycleEventType(StrEnum):
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"
    CLASS_REPEAT = "class_repeat"
    GRADUATION = "graduation"
    REINSTATEMENT = "reinstatement"


class GraduationStatus(StrEnum):
    NOT_GRADUATED = "not_graduated"
    ELIGIBLE = "eligible"
    GRADUATED = "graduated"
    DEFERRED = "deferred"


class ChecklistItemStatus(StrEnum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    ISSUED = "issued"


MAJOR_DISCIPLINE_CATEGORIES = {
    DisciplineCategory.MAJOR,
    DisciplineCategory.SUSPENSION,
    DisciplineCategory.EXPULSION,
}


class Student(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Longitudinal student dossier.
    `user_id` is intentionally nullable so younger CBC pupils do not need a portal login,
    while older students can be granted accounts for Study Notes and online CATs.
    """

    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("school_id", "admission_number", name="uq_students_school_adm_no"),
        UniqueConstraint("school_id", "nemis_upi", name="uq_students_school_nemis_upi"),
    )

    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admission_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    nemis_upi: Mapped[str | None] = mapped_column(String(40), nullable=True)
    birth_certificate_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    knec_assessment_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    middle_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(16), nullable=False, default=Gender.OTHER.value)
    admission_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=StudentStatus.ACTIVE.value, index=True
    )
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    graduation_status: Mapped[str | None] = mapped_column(
        String(24), nullable=True, default=GraduationStatus.NOT_GRADUATED.value
    )
    boarding_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=BoardingStatus.DAY.value
    )
    nationality: Mapped[str] = mapped_column(String(60), nullable=False, default="Kenyan")
    county_of_birth: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sub_county_of_birth: Mapped[str | None] = mapped_column(String(80), nullable=True)
    orphan_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    religion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    home_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_school: Mapped[str | None] = mapped_column(String(160), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    enrollments: Mapped[list["StudentEnrollment"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
    )
    guardians: Mapped[list["StudentGuardian"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
    )
    medical_profile: Mapped["StudentMedicalProfile | None"] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        uselist=False,
    )

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)


class StudentEnrollment(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Yearly placement of a student into a specific Stream, preserving multi-year history."""

    __tablename__ = "student_enrollments"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "student_id", "academic_year_id", name="uq_enrollments_student_year"
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stream_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("streams.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=EnrollmentStatus.ACTIVE.value
    )
    enrolled_on: Mapped[date] = mapped_column(Date, nullable=False)

    student: Mapped[Student] = relationship(back_populates="enrollments")


class StudentGuardian(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Links a Student to a school-scoped Guardian membership."""

    __tablename__ = "student_guardians"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "guardian_membership_id",
            name="uq_student_guardians_pair",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    guardian_membership_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relationship_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=GuardianRelationship.GUARDIAN.value
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_pickup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    receives_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    student: Mapped[Student] = relationship(back_populates="guardians")


class StudentMedicalProfile(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Baseline medical & emergency contact information for a student."""

    __tablename__ = "student_medical_profiles"
    __table_args__ = (
        UniqueConstraint("school_id", "student_id", name="uq_medical_profiles_student"),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    blood_group: Mapped[str | None] = mapped_column(String(8), nullable=True)
    allergies: Mapped[str | None] = mapped_column(Text, nullable=True)
    chronic_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    medications: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_needs: Mapped[str | None] = mapped_column(Text, nullable=True)
    doctor_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    doctor_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    insurance_provider: Mapped[str | None] = mapped_column(String(120), nullable=True)
    insurance_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    emergency_contact_relationship: Mapped[str | None] = mapped_column(String(40), nullable=True)

    student: Mapped[Student] = relationship(back_populates="medical_profile")


class StudentClinicVisit(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Chronological sickbay / clinic visit log for a student."""

    __tablename__ = "student_clinic_visits"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    visit_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    symptoms: Mapped[str] = mapped_column(Text, nullable=False)
    action_taken: Mapped[str] = mapped_column(Text, nullable=False)
    referred_to_hospital: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class DisciplineRecord(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Behavioral & discipline history.
    Minor incidents & commendations are approved immediately; major incidents / suspensions /
    expulsions logged by teachers enter `pending_approval` until a Principal or School Admin
    reviews and approves them (keeping unverified drafts hidden from guardians).
    """

    __tablename__ = "discipline_records"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reported_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    incident_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    category: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DisciplineCategory.MINOR.value
    )
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DisciplineSeverity.LOW.value
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    action_taken: Mapped[str | None] = mapped_column(Text, nullable=True)

    approval_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=DisciplineApprovalStatus.APPROVED.value,
        index=True,
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    visible_to_guardian: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    parent_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolution_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DisciplineResolutionStatus.OPEN.value
    )
    effective_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    auto_updated_student_status: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )


class StudentAttendance(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Daily student attendance roll-call record, unique per (school, student, date)."""

    __tablename__ = "student_attendance"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "student_id", "attendance_date", name="uq_student_attendance_daily"
        ),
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
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    term_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=AttendanceStatus.PRESENT.value
    )
    remarks: Mapped[str | None] = mapped_column(String(255), nullable=True)
    marked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class StudentSubjectExemption(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Opt-out subject model: every student defaults to taking ALL subjects offered for their stream
    in an academic year. A row here means a teacher checked out (exempted) that specific subject.
    """

    __tablename__ = "student_subject_exemptions"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            "subject_id",
            name="uq_student_subject_exemption",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class StudentSubjectScore(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Subject assessment score posted for a student (e.g., CAT 1, Mid-Term, End-Term).
    Immediately visible on the unified Student Profile & Activity Timeline for teachers and parents.
    """

    __tablename__ = "student_subject_scores"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "term_id",
            "subject_id",
            "assessment_name",
            name="uq_student_subject_score_term_assessment",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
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
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_name: Mapped[str] = mapped_column(String(80), nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    max_score: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("100")
    )
    grade_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    remarks: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class StudentTeacherMessage(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Direct Parent <-> Class Teacher communication thread attached to a student's profile.
    """

    __tablename__ = "student_teacher_messages"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_role: Mapped[str] = mapped_column(String(24), nullable=False)
    recipient_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AttendanceFlag(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Automated absence escalation flag created whenever a learner is marked unexcused absent
    (with HIGH severity when 2+ consecutive school days absent). Surfaced on Senior Teacher
    and Headmaster/Principal dashboards.
    """

    __tablename__ = "attendance_flags"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "attendance_date",
            name="uq_attendance_flags_student_date",
        ),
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
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    flag_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=AttendanceFlagType.UNEXCUSED_ABSENCE.value
    )
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default=AttendanceFlagSeverity.MEDIUM.value
    )
    consecutive_days: Mapped[int] = mapped_column(default=1, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=AttendanceFlagStatus.OPEN.value, index=True
    )
    parent_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    whatsapp_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    resolved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class StudentLifecycleEvent(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Audit trail of student transfers (in/out), class repeats, graduations & reinstatements."""

    __tablename__ = "student_lifecycle_events"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    from_stream_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("streams.id", ondelete="SET NULL"),
        nullable=True,
    )
    to_stream_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("streams.id", ondelete="SET NULL"),
        nullable=True,
    )
    external_school_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    clearance_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class BoardingHouse(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Dormitory / Boarding House with capacity and optional gender restriction."""

    __tablename__ = "boarding_houses"
    __table_args__ = (UniqueConstraint("school_id", "name", name="uq_boarding_houses_school_name"),)

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    gender_restriction: Mapped[str] = mapped_column(String(16), nullable=False, default="mixed")
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    patron_or_matron: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class StudentBoardingAssignment(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Assigns a boarding student to a Dormitory/House & bed number per academic year."""

    __tablename__ = "student_boarding_assignments"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            name="uq_boarding_assign_student_year",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    house_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("boarding_houses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bed_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    assigned_on: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class StudentRequirementChecklist(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Boarding & Day requirement tracking (uniforms, bedding, textbooks, toiletries)."""

    __tablename__ = "student_requirement_checklists"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    boarding_type: Mapped[str] = mapped_column(String(16), nullable=False, default="day")
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="uniform")
    item_name: Mapped[str] = mapped_column(String(140), nullable=False)
    required_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ChecklistItemStatus.PENDING.value
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class StudentImmunization(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Student immunization & vaccination history (strictly protected clinic data)."""

    __tablename__ = "student_immunizations"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vaccine_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dose_label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    administered_date: Mapped[date] = mapped_column(Date, nullable=False)
    next_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    provider_or_clinic: Mapped[str | None] = mapped_column(String(140), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class ExeatStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    CHECKED_OUT = "checked_out"
    RETURNED = "returned"
    OVERDUE = "overdue"


class BoardingExeat(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Boarder leave-out / exeat pass tracked by the Matron / Boarding Master."""

    __tablename__ = "boarding_exeats"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    destination: Mapped[str | None] = mapped_column(String(200), nullable=True)
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expected_return_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_return_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    escort_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    escort_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ExeatStatus.APPROVED.value, index=True
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ConsentPurpose(StrEnum):
    """Kenya ODPC Children's Data explicit guardian consent categories."""

    DATA_PROCESSING = "data_processing"
    MEDICAL_CARE = "medical_care"
    PHOTOGRAPHY_MEDIA = "photography_media"
    WHATSAPP_NOTIFICATIONS = "whatsapp_notifications"
    THIRD_PARTY_ASSESSMENTS = "third_party_assessments"


class StudentPathwaySelection(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Grades 10–12 CBC Senior School Pathway assignment per learner per academic year
    (STEM, Social Sciences, or Arts & Sports Science).
    """

    __tablename__ = "student_pathway_selections"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "student_id", "academic_year_id", name="uq_student_pathway_year"
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pathway_code: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    selected_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class StudentSubjectSelection(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Grades 10–12 explicit per-learner subject selection (KICD 4 core + 3 pathway electives).
    Replaces default-all+exemptions for Senior School learners.
    """

    __tablename__ = "student_subject_selections"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            "subject_id",
            name="uq_student_subject_selection_year",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_core: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    selected_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class StudentGuardianConsent(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """ODPC Guidance Note on Children's Data — revocable guardian consent per purpose."""

    __tablename__ = "student_guardian_consents"
    __table_args__ = (
        UniqueConstraint("school_id", "student_id", "purpose", name="uq_student_consent_purpose"),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guardian_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    guardian_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)


class MedicalAccessLog(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Immutable ODPC audit log recording every read/write on a learner's medical records."""

    __tablename__ = "medical_access_logs"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_name: Mapped[str] = mapped_column(String(140), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_department: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    resource: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
