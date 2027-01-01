import re
from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.rbac import CurriculumPreset, SchoolRole, StaffDepartment
from app.core.security import hash_password
from app.modules.academics.models import (
    AcademicYear,
    EducationStage,
    GradeLevel,
    Stream,
    StreamSubject,
    Subject,
    Term,
)
from app.modules.academics.presets import CBC_SENIOR_CORE_CODES
from app.modules.auth.models import SchoolMembership, User
from app.modules.notifications.models import (
    DeliveryStatus,
    NotificationCategory,
    NotificationChannel,
)
from app.modules.notifications.providers import NotificationMessage, notification_dispatcher
from app.modules.schools.models import School
from app.modules.students.models import (
    MAJOR_DISCIPLINE_CATEGORIES,
    AttendanceFlag,
    AttendanceFlagSeverity,
    AttendanceFlagStatus,
    AttendanceFlagType,
    AttendanceStatus,
    BoardingStatus,
    DisciplineApprovalStatus,
    DisciplineCategory,
    DisciplineRecord,
    DisciplineResolutionStatus,
    DisciplineSeverity,
    EnrollmentStatus,
    Gender,
    GuardianRelationship,
    Student,
    StudentAttendance,
    StudentClinicVisit,
    StudentEnrollment,
    StudentGuardian,
    StudentMedicalProfile,
    StudentStatus,
    StudentSubjectExemption,
    StudentSubjectScore,
    StudentTeacherMessage,
)
from app.modules.students.schemas import (
    AttendanceFlagOut,
    AttendanceFlagReviewRequest,
    AttendanceRecordOut,
    AttendanceSummaryOut,
    BulkAttendanceRequest,
    ClassTeacherOut,
    ClinicVisitCreate,
    ClinicVisitOut,
    DisciplineRecordCreate,
    DisciplineRecordOut,
    DisciplineResolveRequest,
    DisciplineReviewRequest,
    EnrollmentCreate,
    EnrollmentOut,
    GuardianLinkOut,
    LinkGuardianRequest,
    MedicalProfileOut,
    MedicalProfileUpsert,
    PortalAccountInput,
    PromoteStreamRequest,
    PromoteStreamResult,
    StudentActivityItemOut,
    StudentCreate,
    StudentDossierOut,
    StudentListItem,
    StudentMessageCreate,
    StudentMessageOut,
    StudentScoreOut,
    StudentScoreUpsert,
    StudentSubjectStatusOut,
    StudentSubjectToggleRequest,
    StudentUpdate,
)

STAFF_VIEW_ROLES = {
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.SENIOR_TEACHER,
    SchoolRole.TEACHER,
    SchoolRole.BURSAR,
    SchoolRole.LIBRARIAN,
}

NON_TEACHING_STUDENT_VIEW_DEPARTMENTS = {
    StaffDepartment.ADMINISTRATION.value,
    StaffDepartment.BOARDING.value,
    StaffDepartment.CLINIC.value,
    StaffDepartment.TRANSPORT.value,
}


def _validate_photo_url(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    cleaned = raw.strip()
    if len(cleaned) > 700_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passport photo is too large. Please upload an image under 500 KB.",
        )
    if not (
        cleaned.startswith("data:image/")
        or cleaned.startswith("https://")
        or cleaned.startswith("http://")
        or cleaned.startswith("/")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid photo format. Expected an image data URL or image link.",
        )
    return cleaned


def _compute_grade_label(curriculum_preset: str, pct: float) -> str:
    if curriculum_preset == CurriculumPreset.CBC.value:
        if pct >= 80:
            return "EE"
        if pct >= 65:
            return "ME"
        if pct >= 50:
            return "AE"
        return "BE"
    # KCSE 8-4-4 12-point scale
    bands = [
        (80, "A"),
        (75, "A-"),
        (70, "B+"),
        (65, "B"),
        (60, "B-"),
        (55, "C+"),
        (50, "C"),
        (45, "C-"),
        (40, "D+"),
        (35, "D"),
        (30, "D-"),
    ]
    for threshold, label in bands:
        if pct >= threshold:
            return label
    return "E"


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


async def _notify_linked_guardians(
    db: AsyncSession,
    *,
    school_id: UUID,
    student_id: UUID,
    category: NotificationCategory,
    title: str,
    body: str,
    metadata: dict,
) -> int:
    guardian_users = list(
        (
            await db.execute(
                select(User)
                .join(SchoolMembership, SchoolMembership.user_id == User.id)
                .join(
                    StudentGuardian,
                    StudentGuardian.guardian_membership_id == SchoolMembership.id,
                )
                .where(
                    StudentGuardian.school_id == school_id,
                    StudentGuardian.student_id == student_id,
                    StudentGuardian.receives_notifications.is_(True),
                    SchoolMembership.is_active.is_(True),
                    User.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for guardian in guardian_users:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=school_id,
                recipient_user_id=guardian.id,
                category=category,
                title=title,
                body=body,
                metadata=metadata,
                recipient_email=guardian.email,
                recipient_phone=guardian.phone,
            ),
            channels=(NotificationChannel.IN_APP, NotificationChannel.EMAIL),
        )
    return len(guardian_users)


def _school_prefix(school: School) -> str:
    """Build a 2–4 letter uppercase prefix from school slug (e.g. greenhills-academy -> GA)."""
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", school.slug) if p]
    if len(parts) >= 2:
        prefix = "".join(p[0] for p in parts[:4]).upper()
    elif parts:
        prefix = parts[0][:3].upper()
    else:
        prefix = "SCH"
    return prefix


async def generate_admission_number(
    db: AsyncSession,
    school: School,
    admission_date: date,
) -> str:
    prefix = f"{_school_prefix(school)}-{admission_date.year}-"
    existing_count = (
        await db.execute(
            select(func.count(Student.id)).where(
                Student.school_id == school.id,
                Student.admission_number.like(f"{prefix}%"),
            )
        )
    ).scalar_one()

    seq = existing_count + 1
    while True:
        candidate = f"{prefix}{seq:04d}"
        collision = (
            await db.execute(
                select(Student.id).where(
                    Student.school_id == school.id,
                    Student.admission_number == candidate,
                )
            )
        ).first()
        if collision is None:
            return candidate
        seq += 1


async def _get_student_or_404(db: AsyncSession, school_id: UUID, student_id: UUID) -> Student:
    student = (
        await db.execute(
            select(Student).where(Student.id == student_id, Student.school_id == school_id)
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    return student


async def assert_can_view_student(
    db: AsyncSession,
    ctx: TenantContext,
    student: Student,
) -> None:
    if (
        ctx.is_platform_override
        or bool(ctx.all_roles & STAFF_VIEW_ROLES)
        or (
            ctx.has_role(SchoolRole.NON_TEACHING_STAFF)
            and ctx.department in NON_TEACHING_STUDENT_VIEW_DEPARTMENTS
        )
    ):
        return

    if ctx.role == SchoolRole.STUDENT:
        if student.user_id == ctx.user.id:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students can only view their own profile",
        )

    if ctx.role == SchoolRole.GUARDIAN and ctx.membership is not None:
        link = (
            await db.execute(
                select(StudentGuardian.id).where(
                    StudentGuardian.school_id == ctx.school.id,
                    StudentGuardian.student_id == student.id,
                    StudentGuardian.guardian_membership_id == ctx.membership.id,
                )
            )
        ).first()
        if link is not None:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guardians can only view their own linked children",
        )

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


async def _resolve_academic_year(
    db: AsyncSession,
    school_id: UUID,
    academic_year_id: UUID | None,
) -> AcademicYear:
    if academic_year_id is not None:
        year = (
            await db.execute(
                select(AcademicYear).where(
                    AcademicYear.id == academic_year_id,
                    AcademicYear.school_id == school_id,
                )
            )
        ).scalar_one_or_none()
        if year is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found"
            )
        return year

    current = (
        (
            await db.execute(
                select(AcademicYear)
                .where(AcademicYear.school_id == school_id)
                .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    if current is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No academic year exists yet. Create one in Academics first.",
        )
    return current


async def create_student(
    db: AsyncSession,
    ctx: TenantContext,
    payload: StudentCreate,
) -> StudentDossierOut:
    adm_date = payload.admission_date or date.today()
    if payload.admission_number and payload.admission_number.strip():
        admission_number = payload.admission_number.strip().upper()
        dup = (
            await db.execute(
                select(Student.id).where(
                    Student.school_id == ctx.school.id,
                    Student.admission_number == admission_number,
                )
            )
        ).first()
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Admission number '{admission_number}' is already in use",
            )
    else:
        admission_number = await generate_admission_number(db, ctx.school, adm_date)

    raw_upi = payload.kemis_upi or payload.nemis_upi
    nemis_upi = raw_upi.strip().upper() if raw_upi else None
    if nemis_upi:
        dup_upi = (
            await db.execute(
                select(Student.id).where(
                    Student.school_id == ctx.school.id,
                    Student.nemis_upi == nemis_upi,
                )
            )
        ).first()
        if dup_upi is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"KEMIS UPI '{nemis_upi}' already exists in this school",
            )

    # School policy: students cannot sign in directly; guardians access via phone or email
    if payload.portal_account is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Student login accounts are disabled. Link a parent or guardian phone/email "
                "to give dashboard access."
            ),
        )

    photo_url = _validate_photo_url(payload.photo_url) if payload.photo_url else None

    student = Student(
        school_id=ctx.school.id,
        user_id=None,
        admission_number=admission_number,
        nemis_upi=nemis_upi,
        birth_certificate_number=(
            payload.birth_certificate_number.strip() if payload.birth_certificate_number else None
        ),
        knec_assessment_number=(
            payload.knec_assessment_number.strip() if payload.knec_assessment_number else None
        ),
        first_name=payload.first_name.strip(),
        middle_name=payload.middle_name.strip() if payload.middle_name else None,
        last_name=payload.last_name.strip(),
        date_of_birth=payload.date_of_birth,
        gender=payload.gender.value,
        admission_date=adm_date,
        status=StudentStatus.ACTIVE.value,
        boarding_status=payload.boarding_status.value,
        nationality=(payload.nationality.strip() if payload.nationality else "Kenyan"),
        county_of_birth=payload.county_of_birth.strip() if payload.county_of_birth else None,
        sub_county_of_birth=(
            payload.sub_county_of_birth.strip() if payload.sub_county_of_birth else None
        ),
        orphan_status=payload.orphan_status.strip().lower() if payload.orphan_status else None,
        religion=payload.religion.strip() if payload.religion else None,
        home_address=payload.home_address.strip() if payload.home_address else None,
        previous_school=payload.previous_school.strip() if payload.previous_school else None,
        photo_url=photo_url,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(student)
    await db.flush()

    if payload.stream_id is not None:
        year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
        stream = (
            await db.execute(
                select(Stream).where(
                    Stream.id == payload.stream_id, Stream.school_id == ctx.school.id
                )
            )
        ).scalar_one_or_none()
        if stream is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")

        db.add(
            StudentEnrollment(
                school_id=ctx.school.id,
                student_id=student.id,
                academic_year_id=year.id,
                stream_id=stream.id,
                status=EnrollmentStatus.ACTIVE.value,
                enrolled_on=adm_date,
            )
        )
        await db.flush()

    return await get_student_dossier(db, ctx, student.id)


async def list_students(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    q: str | None = None,
    stream_id: UUID | None = None,
    student_status: StudentStatus | None = None,
) -> list[StudentListItem]:
    stmt = select(Student).where(Student.school_id == ctx.school.id)

    # Strict scoping for Guardians (linked children only) and Students (self only)
    if not ctx.is_platform_override and ctx.role == SchoolRole.STUDENT:
        stmt = stmt.where(Student.user_id == ctx.user.id)
    elif not ctx.is_platform_override and ctx.role == SchoolRole.GUARDIAN:
        if ctx.membership is None:
            return []
        linked_ids = (
            (
                await db.execute(
                    select(StudentGuardian.student_id).where(
                        StudentGuardian.school_id == ctx.school.id,
                        StudentGuardian.guardian_membership_id == ctx.membership.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if not linked_ids:
            return []
        stmt = stmt.where(Student.id.in_(linked_ids))

    if student_status is not None:
        stmt = stmt.where(Student.status == student_status.value)

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        guardian_match_ids = list(
            (
                await db.execute(
                    select(StudentGuardian.student_id)
                    .join(
                        SchoolMembership,
                        StudentGuardian.guardian_membership_id == SchoolMembership.id,
                    )
                    .join(User, SchoolMembership.user_id == User.id)
                    .where(
                        StudentGuardian.school_id == ctx.school.id,
                        or_(
                            User.full_name.ilike(pattern),
                            User.phone.ilike(pattern),
                            User.email.ilike(pattern),
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        clauses = [
            Student.first_name.ilike(pattern),
            Student.last_name.ilike(pattern),
            Student.admission_number.ilike(pattern),
            Student.nemis_upi.ilike(pattern),
        ]
        if guardian_match_ids:
            clauses.append(Student.id.in_(guardian_match_ids))
        stmt = stmt.where(or_(*clauses))

    students = list(
        (await db.execute(stmt.order_by(Student.admission_number.asc()))).scalars().all()
    )
    if not students:
        return []

    student_ids = [s.id for s in students]
    # Resolve current (or latest) enrollment per student
    enr_rows = (
        await db.execute(
            select(StudentEnrollment, AcademicYear, Stream, GradeLevel)
            .join(AcademicYear, StudentEnrollment.academic_year_id == AcademicYear.id)
            .join(Stream, StudentEnrollment.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.student_id.in_(student_ids),
            )
            .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
        )
    ).all()

    latest_stream: dict[UUID, tuple[UUID, str]] = {}
    for enr, _year, stream, grade in enr_rows:
        if enr.student_id not in latest_stream:
            latest_stream[enr.student_id] = (stream.id, f"{grade.name} {stream.name}")

    # Guardian summary for fast client & offline search (parent name + phone)
    g_rows = (
        await db.execute(
            select(StudentGuardian.student_id, User.full_name, User.phone)
            .join(
                SchoolMembership,
                StudentGuardian.guardian_membership_id == SchoolMembership.id,
            )
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                StudentGuardian.school_id == ctx.school.id,
                StudentGuardian.student_id.in_(student_ids),
            )
            .order_by(StudentGuardian.is_primary.desc(), User.full_name.asc())
        )
    ).all()
    guardian_summaries: dict[UUID, list[str]] = {}
    for sid_val, g_name, g_phone in g_rows:
        piece = f"{g_name} ({g_phone})" if g_phone else g_name
        guardian_summaries.setdefault(sid_val, []).append(piece)

    items: list[StudentListItem] = []
    for s in students:
        st_info = latest_stream.get(s.id)
        if stream_id is not None and (st_info is None or st_info[0] != stream_id):
            continue
        g_parts = guardian_summaries.get(s.id, [])
        items.append(
            StudentListItem(
                id=s.id,
                admission_number=s.admission_number,
                kemis_upi=s.nemis_upi,
                nemis_upi=s.nemis_upi,
                first_name=s.first_name,
                middle_name=s.middle_name,
                last_name=s.last_name,
                full_name=s.full_name,
                gender=Gender(s.gender),
                status=StudentStatus(s.status),
                boarding_status=BoardingStatus(s.boarding_status),
                admission_date=s.admission_date,
                photo_url=s.photo_url,
                has_portal_account=s.user_id is not None,
                current_stream_id=st_info[0] if st_info else None,
                current_stream_label=st_info[1] if st_info else None,
                guardian_summary=" · ".join(g_parts) if g_parts else None,
            )
        )
    return items


async def _load_user_names(db: AsyncSession, user_ids: set[UUID]) -> dict[UUID, str]:
    if not user_ids:
        return {}
    rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
    return {uid: name for uid, name in rows}


async def get_student_dossier(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
) -> StudentDossierOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)

    portal_email: str | None = None
    if student.user_id is not None:
        portal_email = (
            await db.execute(select(User.email).where(User.id == student.user_id))
        ).scalar_one_or_none()

    # Enrollments
    enr_rows = (
        await db.execute(
            select(StudentEnrollment, AcademicYear, Stream, GradeLevel)
            .join(AcademicYear, StudentEnrollment.academic_year_id == AcademicYear.id)
            .join(Stream, StudentEnrollment.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.student_id == student.id,
            )
            .order_by(AcademicYear.start_date.desc())
        )
    ).all()
    enrollments = [
        EnrollmentOut(
            id=enr.id,
            academic_year_id=year.id,
            academic_year_name=year.name,
            stream_id=stream.id,
            stream_label=f"{grade.name} {stream.name}",
            status=EnrollmentStatus(enr.status),
            enrolled_on=enr.enrolled_on,
        )
        for enr, year, stream, grade in enr_rows
    ]

    # Guardians
    guard_rows = (
        await db.execute(
            select(StudentGuardian, SchoolMembership, User)
            .join(SchoolMembership, StudentGuardian.guardian_membership_id == SchoolMembership.id)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                StudentGuardian.school_id == ctx.school.id,
                StudentGuardian.student_id == student.id,
            )
            .order_by(StudentGuardian.is_primary.desc(), User.full_name.asc())
        )
    ).all()
    guardians = [
        GuardianLinkOut(
            id=sg.id,
            guardian_membership_id=mem.id,
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            phone=u.phone,
            relationship_type=GuardianRelationship(sg.relationship_type),
            is_primary=sg.is_primary,
            can_pickup=sg.can_pickup,
            receives_notifications=sg.receives_notifications,
        )
        for sg, mem, u in guard_rows
    ]

    # Medical Profile & Clinic Visits (ODPC least-privilege + automatic access logging)
    from app.modules.students.compliance_service import (
        get_student_pathway_state,
        log_medical_access,
    )

    can_read_medical = (
        ctx.is_platform_override
        or bool(
            ctx.all_roles
            & {
                SchoolRole.SCHOOL_ADMIN,
                SchoolRole.PRINCIPAL,
                SchoolRole.SENIOR_TEACHER,
                SchoolRole.TEACHER,
                SchoolRole.GUARDIAN,
            }
        )
        or (
            ctx.has_role(SchoolRole.NON_TEACHING_STAFF)
            and ctx.department in {StaffDepartment.CLINIC.value, StaffDepartment.BOARDING.value}
        )
    )
    medical_profile: MedicalProfileOut | None = None
    visit_rows: list[StudentClinicVisit] = []
    if can_read_medical:
        med_obj = (
            await db.execute(
                select(StudentMedicalProfile).where(
                    StudentMedicalProfile.school_id == ctx.school.id,
                    StudentMedicalProfile.student_id == student.id,
                )
            )
        ).scalar_one_or_none()
        medical_profile = MedicalProfileOut.model_validate(med_obj) if med_obj else None

        visit_rows = list(
            (
                await db.execute(
                    select(StudentClinicVisit)
                    .where(
                        StudentClinicVisit.school_id == ctx.school.id,
                        StudentClinicVisit.student_id == student.id,
                    )
                    .order_by(
                        StudentClinicVisit.visit_date.desc(),
                        StudentClinicVisit.created_at.desc(),
                    )
                )
            )
            .scalars()
            .all()
        )
        if med_obj is not None or visit_rows:
            await log_medical_access(
                db,
                ctx,
                student_id=student.id,
                action="view_medical_profile",
                resource="student_dossier",
            )

    # Discipline Records (Guardians & Students only see APPROVED + visible_to_guardian records!)
    disc_stmt = select(DisciplineRecord).where(
        DisciplineRecord.school_id == ctx.school.id,
        DisciplineRecord.student_id == student.id,
    )
    if not ctx.is_platform_override and ctx.role in {SchoolRole.GUARDIAN, SchoolRole.STUDENT}:
        disc_stmt = disc_stmt.where(
            DisciplineRecord.approval_status == DisciplineApprovalStatus.APPROVED.value,
            DisciplineRecord.visible_to_guardian.is_(True),
        )
    disc_rows = list(
        (
            await db.execute(
                disc_stmt.order_by(
                    DisciplineRecord.incident_date.desc(), DisciplineRecord.created_at.desc()
                )
            )
        )
        .scalars()
        .all()
    )

    user_ids_to_lookup: set[UUID] = set()
    for v in visit_rows:
        if v.recorded_by_user_id:
            user_ids_to_lookup.add(v.recorded_by_user_id)
    for d in disc_rows:
        if d.reported_by_user_id:
            user_ids_to_lookup.add(d.reported_by_user_id)
        if d.approved_by_user_id:
            user_ids_to_lookup.add(d.approved_by_user_id)
    user_names = await _load_user_names(db, user_ids_to_lookup)

    clinic_visits = [
        ClinicVisitOut(
            id=v.id,
            student_id=v.student_id,
            visit_date=v.visit_date,
            symptoms=v.symptoms,
            action_taken=v.action_taken,
            referred_to_hospital=v.referred_to_hospital,
            parent_notified=v.parent_notified,
            recorded_by_name=(
                user_names.get(v.recorded_by_user_id) if v.recorded_by_user_id else None
            ),
            created_at=v.created_at,
        )
        for v in visit_rows
    ]

    discipline_records = [
        DisciplineRecordOut(
            id=d.id,
            student_id=d.student_id,
            student_name=student.full_name,
            student_admission_number=student.admission_number,
            incident_date=d.incident_date,
            category=DisciplineCategory(d.category),
            severity=DisciplineSeverity(d.severity),
            title=d.title,
            description=d.description,
            action_taken=d.action_taken,
            approval_status=DisciplineApprovalStatus(d.approval_status),
            reported_by_name=(
                user_names.get(d.reported_by_user_id) if d.reported_by_user_id else None
            ),
            approved_by_name=(
                user_names.get(d.approved_by_user_id) if d.approved_by_user_id else None
            ),
            approved_at=d.approved_at,
            review_notes=d.review_notes,
            visible_to_guardian=d.visible_to_guardian,
            parent_notified=d.parent_notified,
            resolution_status=DisciplineResolutionStatus(d.resolution_status),
            effective_start_date=d.effective_start_date,
            effective_end_date=d.effective_end_date,
            auto_updated_student_status=d.auto_updated_student_status,
            created_at=d.created_at,
        )
        for d in disc_rows
    ]

    # Attendance summary + recent 30 days
    att_rows = list(
        (
            await db.execute(
                select(StudentAttendance)
                .where(
                    StudentAttendance.school_id == ctx.school.id,
                    StudentAttendance.student_id == student.id,
                )
                .order_by(StudentAttendance.attendance_date.desc())
            )
        )
        .scalars()
        .all()
    )
    counts = {s.value: 0 for s in AttendanceStatus}
    for a in att_rows:
        if a.status in counts:
            counts[a.status] += 1

    attendance_summary = AttendanceSummaryOut(
        total_days=len(att_rows),
        present=counts[AttendanceStatus.PRESENT.value],
        absent=counts[AttendanceStatus.ABSENT.value],
        late=counts[AttendanceStatus.LATE.value],
        excused=counts[AttendanceStatus.EXCUSED.value],
    )
    recent_attendance = [
        AttendanceRecordOut(
            id=a.id,
            student_id=student.id,
            student_name=student.full_name,
            admission_number=student.admission_number,
            stream_id=a.stream_id,
            attendance_date=a.attendance_date,
            status=AttendanceStatus(a.status),
            remarks=a.remarks,
        )
        for a in att_rows[:30]
    ]

    # Resolve Class Teacher from active (latest) enrollment's stream
    class_teacher: ClassTeacherOut | None = None
    active_year_id: UUID | None = enr_rows[0][1].id if enr_rows else None
    active_stream_id: UUID | None = enr_rows[0][2].id if enr_rows else None
    if enr_rows:
        top_stream = enr_rows[0][2]
        top_grade = enr_rows[0][3]
        if top_stream.class_teacher_membership_id is not None:
            ct_row = (
                await db.execute(
                    select(SchoolMembership, User)
                    .join(User, SchoolMembership.user_id == User.id)
                    .where(
                        SchoolMembership.id == top_stream.class_teacher_membership_id,
                        SchoolMembership.school_id == ctx.school.id,
                    )
                )
            ).first()
            if ct_row is not None:
                ct_mem, ct_user = ct_row
                class_teacher = ClassTeacherOut(
                    membership_id=ct_mem.id,
                    user_id=ct_user.id,
                    full_name=ct_user.full_name,
                    email=ct_user.email,
                    phone=ct_user.phone,
                    stream_label=f"{top_grade.name} {top_stream.name}",
                )

    # Resolve Active Academic Year if student isn't enrolled yet
    if active_year_id is None:
        cur_yr = (
            (
                await db.execute(
                    select(AcademicYear.id)
                    .where(AcademicYear.school_id == ctx.school.id)
                    .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
                )
            )
            .scalars()
            .first()
        )
        active_year_id = cur_yr

    # Posted Subject Scores (newest first)
    score_rows = (
        await db.execute(
            select(StudentSubjectScore, Subject, Term)
            .join(Subject, StudentSubjectScore.subject_id == Subject.id)
            .join(Term, StudentSubjectScore.term_id == Term.id)
            .where(
                StudentSubjectScore.school_id == ctx.school.id,
                StudentSubjectScore.student_id == student.id,
            )
            .order_by(StudentSubjectScore.created_at.desc())
        )
    ).all()
    score_recorder_ids = {
        sc.recorded_by_user_id for sc, _, _ in score_rows if sc.recorded_by_user_id
    }

    # Parent <-> Class Teacher Messages
    msg_rows = list(
        (
            await db.execute(
                select(StudentTeacherMessage)
                .where(
                    StudentTeacherMessage.school_id == ctx.school.id,
                    StudentTeacherMessage.student_id == student.id,
                )
                .order_by(StudentTeacherMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    msg_user_ids = {m.sender_user_id for m in msg_rows} | {
        m.recipient_user_id for m in msg_rows if m.recipient_user_id
    }
    extra_names = await _load_user_names(db, score_recorder_ids | msg_user_ids)

    scores: list[StudentScoreOut] = []
    latest_score_by_subject: dict[UUID, StudentScoreOut] = {}
    for sc, subj, term in score_rows:
        score_f = float(sc.score)
        max_f = float(sc.max_score) if float(sc.max_score) > 0 else 100.0
        pct = round((score_f / max_f) * 100.0, 1)
        g_label = sc.grade_label or _compute_grade_label(ctx.school.curriculum_preset, pct)
        item = StudentScoreOut(
            id=sc.id,
            subject_id=subj.id,
            subject_name=subj.name,
            subject_code=subj.code,
            term_id=term.id,
            term_name=term.name,
            assessment_name=sc.assessment_name,
            score=score_f,
            max_score=max_f,
            percentage=pct,
            grade_label=g_label,
            remarks=sc.remarks,
            recorded_by_name=(
                extra_names.get(sc.recorded_by_user_id) if sc.recorded_by_user_id else None
            ),
            created_at=sc.created_at,
        )
        scores.append(item)
        if subj.id not in latest_score_by_subject:
            latest_score_by_subject[subj.id] = item

    # Subject Selection Mode:
    # - Grades 10–12 (Senior School): KICD Pathway + explicit per-learner elective selection
    # - PP1–Grade 9 & Legacy 8-4-4: default-to-all subjects + teacher exemptions
    is_senior_school = bool(
        enr_rows and enr_rows[0][3].education_stage == EducationStage.SENIOR_SECONDARY.value
    )
    subject_selection_mode = "pathway_electives" if is_senior_school else "all_with_exemptions"
    senior_pathway = None
    selected_senior_ids: set[UUID] = set()
    if is_senior_school and active_year_id is not None:
        senior_pathway, selected_senior_ids = await get_student_pathway_state(
            db, ctx.school.id, student.id, active_year_id
        )

    exemptions_by_subject: dict[UUID, StudentSubjectExemption] = {}
    if not is_senior_school and active_year_id is not None:
        ex_rows = list(
            (
                await db.execute(
                    select(StudentSubjectExemption).where(
                        StudentSubjectExemption.school_id == ctx.school.id,
                        StudentSubjectExemption.student_id == student.id,
                        StudentSubjectExemption.academic_year_id == active_year_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        exemptions_by_subject = {e.subject_id: e for e in ex_rows}

    teacher_by_subject: dict[UUID, str] = {}
    if active_stream_id is not None and active_year_id is not None:
        ss_rows = (
            await db.execute(
                select(StreamSubject.subject_id, User.full_name)
                .join(
                    SchoolMembership,
                    StreamSubject.teacher_membership_id == SchoolMembership.id,
                )
                .join(User, SchoolMembership.user_id == User.id)
                .where(
                    StreamSubject.school_id == ctx.school.id,
                    StreamSubject.academic_year_id == active_year_id,
                    StreamSubject.stream_id == active_stream_id,
                )
            )
        ).all()
        teacher_by_subject = {subj_id: t_name for subj_id, t_name in ss_rows}

    all_school_subjects = list(
        (
            await db.execute(
                select(Subject)
                .where(Subject.school_id == ctx.school.id, Subject.is_active.is_(True))
                .order_by(Subject.name.asc())
            )
        )
        .scalars()
        .all()
    )
    senior_core_codes = set(CBC_SENIOR_CORE_CODES)
    all_school_subjects.sort(key=lambda item: (0 if item.category == "core" else 1, item.name))
    subjects: list[StudentSubjectStatusOut] = []
    for subj in all_school_subjects:
        latest = latest_score_by_subject.get(subj.id)
        if is_senior_school:
            # Show Senior School cores + pathway-tagged electives (hide primary-only subjects)
            is_senior_core = subj.pathway_code == "core" or subj.code in senior_core_codes
            if (
                not is_senior_core
                and subj.pathway_code is None
                and subj.id not in selected_senior_ids
            ):
                continue
            is_taking = is_senior_core or (subj.id in selected_senior_ids)
            subjects.append(
                StudentSubjectStatusOut(
                    subject_id=subj.id,
                    subject_name=subj.name,
                    subject_code=subj.code,
                    is_core=is_senior_core,
                    pathway_code=subj.pathway_code,
                    teacher_name=teacher_by_subject.get(subj.id),
                    is_taking=is_taking,
                    exemption_reason=None,
                    latest_score=latest.score if latest else None,
                    latest_max_score=latest.max_score if latest else None,
                    latest_grade=latest.grade_label if latest else None,
                    latest_assessment=latest.assessment_name if latest else None,
                )
            )
        else:
            ex = exemptions_by_subject.get(subj.id)
            subjects.append(
                StudentSubjectStatusOut(
                    subject_id=subj.id,
                    subject_name=subj.name,
                    subject_code=subj.code,
                    is_core=subj.category == "core",
                    pathway_code=subj.pathway_code,
                    teacher_name=teacher_by_subject.get(subj.id),
                    is_taking=ex is None,
                    exemption_reason=ex.reason if ex else None,
                    latest_score=latest.score if latest else None,
                    latest_max_score=latest.max_score if latest else None,
                    latest_grade=latest.grade_label if latest else None,
                    latest_assessment=latest.assessment_name if latest else None,
                )
            )

    messages = [
        StudentMessageOut(
            id=m.id,
            student_id=m.student_id,
            sender_user_id=m.sender_user_id,
            sender_name=extra_names.get(m.sender_user_id, "User"),
            sender_role=m.sender_role,
            recipient_name=(extra_names.get(m.recipient_user_id) if m.recipient_user_id else None),
            subject=m.subject,
            body=m.body,
            created_at=m.created_at,
        )
        for m in msg_rows
    ]

    # Unified Chronological Activity Timeline (grades, discipline, sickbay, attendance, messages)
    activity_feed: list[StudentActivityItemOut] = []
    for sc_item in scores[:20]:
        activity_feed.append(
            StudentActivityItemOut(
                id=f"grade-{sc_item.id}",
                kind="grade",
                title=f"{sc_item.subject_name} · {sc_item.assessment_name}",
                detail=(
                    f"Scored {sc_item.score:g}/{sc_item.max_score:g} ({sc_item.percentage:g}%)"
                    + (f" — {sc_item.remarks}" if sc_item.remarks else "")
                ),
                badge=sc_item.grade_label,
                occurred_at=_as_utc(sc_item.created_at),
            )
        )
    for d_item in discipline_records[:15]:
        activity_feed.append(
            StudentActivityItemOut(
                id=f"discipline-{d_item.id}",
                kind="discipline",
                title=d_item.title,
                detail=d_item.description,
                badge=d_item.category.value,
                occurred_at=_as_utc(d_item.created_at),
            )
        )
    for v_item in clinic_visits[:10]:
        activity_feed.append(
            StudentActivityItemOut(
                id=f"clinic-{v_item.id}",
                kind="clinic",
                title=f"Sickbay visit: {v_item.symptoms}",
                detail=v_item.action_taken,
                badge="referred" if v_item.referred_to_hospital else "sickbay",
                occurred_at=_as_utc(v_item.created_at),
            )
        )
    for a_item in recent_attendance[:10]:
        activity_feed.append(
            StudentActivityItemOut(
                id=f"attendance-{a_item.id}",
                kind="attendance",
                title=f"Roll call marked {a_item.status.value}",
                detail=(
                    a_item.remarks or f"Daily attendance on {a_item.attendance_date.isoformat()}"
                ),
                badge=a_item.status.value,
                occurred_at=datetime.combine(a_item.attendance_date, time(8, 0), tzinfo=UTC),
            )
        )
    for m_item in messages[-10:]:
        activity_feed.append(
            StudentActivityItemOut(
                id=f"message-{m_item.id}",
                kind="message",
                title=f"Message from {m_item.sender_name}",
                detail=m_item.body,
                badge=m_item.sender_role,
                occurred_at=_as_utc(m_item.created_at),
            )
        )
    activity_feed.sort(key=lambda item: item.occurred_at, reverse=True)

    return StudentDossierOut(
        id=student.id,
        admission_number=student.admission_number,
        kemis_upi=student.nemis_upi,
        nemis_upi=student.nemis_upi,
        birth_certificate_number=student.birth_certificate_number,
        knec_assessment_number=student.knec_assessment_number,
        first_name=student.first_name,
        middle_name=student.middle_name,
        last_name=student.last_name,
        full_name=student.full_name,
        date_of_birth=student.date_of_birth,
        gender=Gender(student.gender),
        admission_date=student.admission_date,
        status=StudentStatus(student.status),
        graduation_year=student.graduation_year,
        graduation_status=student.graduation_status,
        boarding_status=BoardingStatus(student.boarding_status),
        nationality=student.nationality,
        county_of_birth=student.county_of_birth,
        sub_county_of_birth=student.sub_county_of_birth,
        orphan_status=student.orphan_status,
        religion=student.religion,
        home_address=student.home_address,
        previous_school=student.previous_school,
        photo_url=student.photo_url,
        notes=student.notes,
        has_portal_account=student.user_id is not None,
        portal_email=portal_email,
        subject_selection_mode=subject_selection_mode,
        senior_pathway=senior_pathway,
        class_teacher=class_teacher,
        enrollments=enrollments,
        guardians=guardians,
        subjects=subjects,
        scores=scores,
        messages=messages,
        activity_feed=activity_feed[:30],
        medical_profile=medical_profile,
        clinic_visits=clinic_visits,
        discipline_records=discipline_records,
        attendance_summary=attendance_summary,
        recent_attendance=recent_attendance,
    )


async def update_student(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: StudentUpdate,
) -> StudentDossierOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    fields = payload.model_fields_set
    for attr in (
        "first_name",
        "middle_name",
        "last_name",
        "birth_certificate_number",
        "knec_assessment_number",
        "date_of_birth",
        "graduation_year",
        "nationality",
        "county_of_birth",
        "sub_county_of_birth",
        "orphan_status",
        "religion",
        "home_address",
        "previous_school",
        "notes",
    ):
        if attr in fields:
            val = getattr(payload, attr)
            setattr(student, attr, val.strip() if isinstance(val, str) else val)

    if "kemis_upi" in fields or "nemis_upi" in fields:
        raw_upi = payload.kemis_upi if "kemis_upi" in fields else payload.nemis_upi
        student.nemis_upi = raw_upi.strip().upper() if raw_upi else None
    if "photo_url" in fields:
        student.photo_url = _validate_photo_url(payload.photo_url)
    if "gender" in fields and payload.gender is not None:
        student.gender = payload.gender.value
    if "status" in fields and payload.status is not None:
        student.status = payload.status.value
    if "boarding_status" in fields and payload.boarding_status is not None:
        student.boarding_status = payload.boarding_status.value

    await db.flush()
    return await get_student_dossier(db, ctx, student.id)


async def get_student_dossier_by_admission(
    db: AsyncSession,
    ctx: TenantContext,
    admission_number: str,
) -> StudentDossierOut:
    cleaned = admission_number.strip().upper()
    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id,
                func.upper(Student.admission_number) == cleaned,
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No student found with admission number '{cleaned}'",
        )
    return await get_student_dossier(db, ctx, student.id)


async def update_student_photo(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    photo_data_url: str,
) -> StudentDossierOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    student.photo_url = _validate_photo_url(photo_data_url)
    await db.flush()
    return await get_student_dossier(db, ctx, student.id)


async def toggle_student_subject(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    subject_id: UUID,
    payload: StudentSubjectToggleRequest,
) -> StudentDossierOut:
    """
    Opt-out subject model: by default students take every subject.
    Setting `is_taking=False` records an exemption; `is_taking=True` removes it.
    """
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
    subject = (
        await db.execute(
            select(Subject).where(Subject.id == subject_id, Subject.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    existing = (
        await db.execute(
            select(StudentSubjectExemption).where(
                StudentSubjectExemption.school_id == ctx.school.id,
                StudentSubjectExemption.student_id == student.id,
                StudentSubjectExemption.academic_year_id == year.id,
                StudentSubjectExemption.subject_id == subject.id,
            )
        )
    ).scalar_one_or_none()

    if payload.is_taking:
        if existing is not None:
            await db.delete(existing)
    else:
        if existing is None:
            db.add(
                StudentSubjectExemption(
                    school_id=ctx.school.id,
                    student_id=student.id,
                    academic_year_id=year.id,
                    subject_id=subject.id,
                    reason=payload.reason.strip() if payload.reason else None,
                    recorded_by_user_id=ctx.user.id,
                )
            )
        else:
            existing.reason = payload.reason.strip() if payload.reason else None
            existing.recorded_by_user_id = ctx.user.id

    await db.flush()
    return await get_student_dossier(db, ctx, student.id)


async def upsert_student_score(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: StudentScoreUpsert,
) -> StudentScoreOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    subject = (
        await db.execute(
            select(Subject).where(
                Subject.id == payload.subject_id, Subject.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    if payload.term_id is not None:
        term = (
            await db.execute(
                select(Term).where(Term.id == payload.term_id, Term.school_id == ctx.school.id)
            )
        ).scalar_one_or_none()
        if term is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
    else:
        term = (
            (
                await db.execute(
                    select(Term)
                    .where(Term.school_id == ctx.school.id)
                    .order_by(Term.is_current.desc(), Term.start_date.desc())
                )
            )
            .scalars()
            .first()
        )
        if term is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No term exists yet. Create one in Academics first.",
            )

    assessment = payload.assessment_name.strip()
    pct = round((payload.score / payload.max_score) * 100.0, 1)
    grade_label = (
        payload.grade_label.strip().upper()
        if payload.grade_label and payload.grade_label.strip()
        else _compute_grade_label(ctx.school.curriculum_preset, pct)
    )

    existing = (
        await db.execute(
            select(StudentSubjectScore).where(
                StudentSubjectScore.school_id == ctx.school.id,
                StudentSubjectScore.student_id == student.id,
                StudentSubjectScore.term_id == term.id,
                StudentSubjectScore.subject_id == subject.id,
                StudentSubjectScore.assessment_name == assessment,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = StudentSubjectScore(
            school_id=ctx.school.id,
            student_id=student.id,
            academic_year_id=term.academic_year_id,
            term_id=term.id,
            subject_id=subject.id,
            assessment_name=assessment,
            score=Decimal(str(round(payload.score, 2))),
            max_score=Decimal(str(round(payload.max_score, 2))),
            grade_label=grade_label,
            remarks=payload.remarks.strip() if payload.remarks else None,
            recorded_by_user_id=ctx.user.id,
        )
        db.add(existing)
    else:
        existing.score = Decimal(str(round(payload.score, 2)))
        existing.max_score = Decimal(str(round(payload.max_score, 2)))
        existing.grade_label = grade_label
        existing.remarks = payload.remarks.strip() if payload.remarks else None
        existing.recorded_by_user_id = ctx.user.id

    await db.flush()

    await _notify_linked_guardians(
        db,
        school_id=ctx.school.id,
        student_id=student.id,
        category=NotificationCategory.GRADE_POSTED,
        title=f"Grade Posted: {student.full_name} ({subject.name})",
        body=(
            f"{student.full_name} scored {payload.score:g}/{payload.max_score:g} "
            f"({grade_label}) in {subject.name} — {assessment}."
        ),
        metadata={
            "student_id": str(student.id),
            "subject_id": str(subject.id),
            "score_id": str(existing.id),
        },
    )

    return StudentScoreOut(
        id=existing.id,
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        term_id=term.id,
        term_name=term.name,
        assessment_name=existing.assessment_name,
        score=float(existing.score),
        max_score=float(existing.max_score),
        percentage=pct,
        grade_label=grade_label,
        remarks=existing.remarks,
        recorded_by_name=ctx.user.full_name,
        created_at=existing.created_at,
    )


async def list_student_messages(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
) -> list[StudentMessageOut]:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)
    rows = list(
        (
            await db.execute(
                select(StudentTeacherMessage)
                .where(
                    StudentTeacherMessage.school_id == ctx.school.id,
                    StudentTeacherMessage.student_id == student.id,
                )
                .order_by(StudentTeacherMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    uids = {m.sender_user_id for m in rows} | {
        m.recipient_user_id for m in rows if m.recipient_user_id
    }
    names = await _load_user_names(db, uids)
    return [
        StudentMessageOut(
            id=m.id,
            student_id=m.student_id,
            sender_user_id=m.sender_user_id,
            sender_name=names.get(m.sender_user_id, "User"),
            sender_role=m.sender_role,
            recipient_name=names.get(m.recipient_user_id) if m.recipient_user_id else None,
            subject=m.subject,
            body=m.body,
            created_at=m.created_at,
        )
        for m in rows
    ]


async def create_student_message(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: StudentMessageCreate,
) -> StudentMessageOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)

    recipient_user: User | None = None
    if ctx.role == SchoolRole.GUARDIAN:
        # Target the student's current stream's class teacher (fallback: school admin)
        ct_row = (
            (
                await db.execute(
                    select(User)
                    .join(SchoolMembership, SchoolMembership.user_id == User.id)
                    .join(Stream, Stream.class_teacher_membership_id == SchoolMembership.id)
                    .join(StudentEnrollment, StudentEnrollment.stream_id == Stream.id)
                    .join(AcademicYear, StudentEnrollment.academic_year_id == AcademicYear.id)
                    .where(
                        StudentEnrollment.school_id == ctx.school.id,
                        StudentEnrollment.student_id == student.id,
                        User.is_active.is_(True),
                    )
                    .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
                )
            )
            .scalars()
            .first()
        )
        if ct_row is None:
            ct_row = (
                (
                    await db.execute(
                        select(User)
                        .join(SchoolMembership, SchoolMembership.user_id == User.id)
                        .where(
                            SchoolMembership.school_id == ctx.school.id,
                            SchoolMembership.role.in_(
                                [SchoolRole.SCHOOL_ADMIN.value, SchoolRole.PRINCIPAL.value]
                            ),
                            SchoolMembership.is_active.is_(True),
                        )
                    )
                )
                .scalars()
                .first()
            )
        recipient_user = ct_row

    msg = StudentTeacherMessage(
        school_id=ctx.school.id,
        student_id=student.id,
        sender_user_id=ctx.user.id,
        sender_role=ctx.role.value,
        recipient_user_id=recipient_user.id if recipient_user else None,
        subject=payload.subject.strip() if payload.subject else None,
        body=payload.body.strip(),
        is_read=False,
    )
    db.add(msg)
    await db.flush()

    if ctx.role == SchoolRole.GUARDIAN and recipient_user is not None:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=ctx.school.id,
                recipient_user_id=recipient_user.id,
                category=NotificationCategory.PARENT_MESSAGE,
                title=f"Parent Message ({student.full_name} · {student.admission_number})",
                body=f"{ctx.user.full_name}: {msg.body}",
                metadata={"student_id": str(student.id), "message_id": str(msg.id)},
                recipient_email=recipient_user.email,
                recipient_phone=recipient_user.phone,
            ),
            channels=(NotificationChannel.IN_APP, NotificationChannel.EMAIL),
        )
    elif ctx.role != SchoolRole.GUARDIAN:
        await _notify_linked_guardians(
            db,
            school_id=ctx.school.id,
            student_id=student.id,
            category=NotificationCategory.PARENT_MESSAGE,
            title=f"Message from {ctx.user.full_name} ({student.full_name})",
            body=msg.body,
            metadata={"student_id": str(student.id), "message_id": str(msg.id)},
        )

    return StudentMessageOut(
        id=msg.id,
        student_id=msg.student_id,
        sender_user_id=msg.sender_user_id,
        sender_name=ctx.user.full_name,
        sender_role=msg.sender_role,
        recipient_name=recipient_user.full_name if recipient_user else None,
        subject=msg.subject,
        body=msg.body,
        created_at=msg.created_at,
    )


async def upsert_enrollment(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: EnrollmentCreate,
) -> EnrollmentOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
    stream_row = (
        await db.execute(
            select(Stream, GradeLevel)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(Stream.id == payload.stream_id, Stream.school_id == ctx.school.id)
        )
    ).first()
    if stream_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")
    stream, grade = stream_row

    enr = (
        await db.execute(
            select(StudentEnrollment).where(
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.student_id == student.id,
                StudentEnrollment.academic_year_id == year.id,
            )
        )
    ).scalar_one_or_none()

    if enr is None:
        enr = StudentEnrollment(
            school_id=ctx.school.id,
            student_id=student.id,
            academic_year_id=year.id,
            stream_id=stream.id,
            status=payload.status.value,
            enrolled_on=payload.enrolled_on or date.today(),
        )
        db.add(enr)
    else:
        enr.stream_id = stream.id
        enr.status = payload.status.value
        if payload.enrolled_on:
            enr.enrolled_on = payload.enrolled_on

    await db.flush()
    return EnrollmentOut(
        id=enr.id,
        academic_year_id=year.id,
        academic_year_name=year.name,
        stream_id=stream.id,
        stream_label=f"{grade.name} {stream.name}",
        status=EnrollmentStatus(enr.status),
        enrolled_on=enr.enrolled_on,
    )


async def link_guardian(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: LinkGuardianRequest,
) -> GuardianLinkOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)

    normalized_email = payload.email.strip().lower()
    user = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if user is None:
        user = User(
            email=normalized_email,
            phone=payload.phone.strip() if payload.phone else None,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            is_platform_admin=False,
            is_active=True,
        )
        db.add(user)
        await db.flush()

    membership = (
        await db.execute(
            select(SchoolMembership).where(
                SchoolMembership.school_id == ctx.school.id,
                SchoolMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        membership = SchoolMembership(
            school_id=ctx.school.id,
            user_id=user.id,
            role=SchoolRole.GUARDIAN.value,
            is_active=True,
        )
        db.add(membership)
        await db.flush()

    existing_link = (
        await db.execute(
            select(StudentGuardian).where(
                StudentGuardian.school_id == ctx.school.id,
                StudentGuardian.student_id == student.id,
                StudentGuardian.guardian_membership_id == membership.id,
            )
        )
    ).scalar_one_or_none()
    if existing_link is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This guardian is already linked to the student",
        )

    link = StudentGuardian(
        school_id=ctx.school.id,
        student_id=student.id,
        guardian_membership_id=membership.id,
        relationship_type=payload.relationship_type.value,
        is_primary=payload.is_primary,
        can_pickup=payload.can_pickup,
        receives_notifications=payload.receives_notifications,
    )
    db.add(link)
    await db.flush()

    return GuardianLinkOut(
        id=link.id,
        guardian_membership_id=membership.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        relationship_type=GuardianRelationship(link.relationship_type),
        is_primary=link.is_primary,
        can_pickup=link.can_pickup,
        receives_notifications=link.receives_notifications,
    )


async def upsert_medical_profile(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: MedicalProfileUpsert,
) -> MedicalProfileOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    profile = (
        await db.execute(
            select(StudentMedicalProfile).where(
                StudentMedicalProfile.school_id == ctx.school.id,
                StudentMedicalProfile.student_id == student.id,
            )
        )
    ).scalar_one_or_none()

    data = payload.model_dump()
    if profile is None:
        profile = StudentMedicalProfile(
            school_id=ctx.school.id,
            student_id=student.id,
            **data,
        )
        db.add(profile)
    else:
        for k, v in data.items():
            setattr(profile, k, v)

    await db.flush()
    from app.modules.students.compliance_service import log_medical_access

    await log_medical_access(
        db,
        ctx,
        student_id=student.id,
        action="update_medical_profile",
        resource="medical_profile",
    )
    return MedicalProfileOut.model_validate(profile)


async def record_clinic_visit(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: ClinicVisitCreate,
) -> ClinicVisitOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    visit = StudentClinicVisit(
        school_id=ctx.school.id,
        student_id=student.id,
        recorded_by_user_id=ctx.user.id,
        visit_date=payload.visit_date or date.today(),
        symptoms=payload.symptoms.strip(),
        action_taken=payload.action_taken.strip(),
        referred_to_hospital=payload.referred_to_hospital,
        parent_notified=payload.parent_notified,
    )
    db.add(visit)
    await db.flush()
    from app.modules.students.compliance_service import log_medical_access

    await log_medical_access(
        db,
        ctx,
        student_id=student.id,
        action="record_clinic_visit",
        resource="clinic_visit",
        notes=visit.symptoms[:120],
    )
    return ClinicVisitOut(
        id=visit.id,
        student_id=visit.student_id,
        visit_date=visit.visit_date,
        symptoms=visit.symptoms,
        action_taken=visit.action_taken,
        referred_to_hospital=visit.referred_to_hospital,
        parent_notified=visit.parent_notified,
        recorded_by_name=ctx.user.full_name,
        created_at=visit.created_at,
    )


async def _apply_approved_suspension_or_expulsion(
    db: AsyncSession,
    school_id: UUID,
    student: Student,
    record: DisciplineRecord,
) -> None:
    """Transition student & active enrollment status on approved suspension/expulsion."""
    if record.category == DisciplineCategory.SUSPENSION.value:
        student.status = StudentStatus.SUSPENDED.value
        record.auto_updated_student_status = True
    elif record.category == DisciplineCategory.EXPULSION.value:
        student.status = StudentStatus.WITHDRAWN.value
        record.auto_updated_student_status = True
        active_enrs = list(
            (
                await db.execute(
                    select(StudentEnrollment).where(
                        StudentEnrollment.school_id == school_id,
                        StudentEnrollment.student_id == student.id,
                        StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                    )
                )
            )
            .scalars()
            .all()
        )
        for enr in active_enrs:
            enr.status = EnrollmentStatus.WITHDRAWN.value


async def create_discipline_record(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: DisciplineRecordCreate,
) -> DisciplineRecordOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)

    is_approver = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
    }
    requires_approval = (payload.category in MAJOR_DISCIPLINE_CATEGORIES) and not is_approver

    if requires_approval:
        approval_status = DisciplineApprovalStatus.PENDING_APPROVAL
        approved_by_id = None
        approved_at = None
        # Hold visibility from guardians until Principal / School Admin approves
        visible_to_guardian = False
    else:
        approval_status = DisciplineApprovalStatus.APPROVED
        approved_by_id = ctx.user.id
        approved_at = datetime.now(UTC)
        visible_to_guardian = payload.visible_to_guardian

    record = DisciplineRecord(
        school_id=ctx.school.id,
        student_id=student.id,
        reported_by_user_id=ctx.user.id,
        incident_date=payload.incident_date or date.today(),
        category=payload.category.value,
        severity=payload.severity.value,
        title=payload.title.strip(),
        description=payload.description.strip(),
        action_taken=payload.action_taken.strip() if payload.action_taken else None,
        approval_status=approval_status.value,
        approved_by_user_id=approved_by_id,
        approved_at=approved_at,
        visible_to_guardian=visible_to_guardian,
        parent_notified=payload.parent_notified and not requires_approval,
        resolution_status=DisciplineResolutionStatus.OPEN.value,
        effective_start_date=payload.effective_start_date,
        effective_end_date=payload.effective_end_date,
        auto_updated_student_status=False,
    )
    db.add(record)
    await db.flush()

    if approval_status == DisciplineApprovalStatus.APPROVED:
        await _apply_approved_suspension_or_expulsion(db, ctx.school.id, student, record)
        await db.flush()

    if approval_status == DisciplineApprovalStatus.APPROVED and visible_to_guardian:
        notified = await _notify_guardians_of_discipline(db, ctx.school.id, student, record)
        if notified > 0:
            record.parent_notified = True
            await db.flush()

    return DisciplineRecordOut(
        id=record.id,
        student_id=student.id,
        student_name=student.full_name,
        student_admission_number=student.admission_number,
        incident_date=record.incident_date,
        category=DisciplineCategory(record.category),
        severity=DisciplineSeverity(record.severity),
        title=record.title,
        description=record.description,
        action_taken=record.action_taken,
        approval_status=DisciplineApprovalStatus(record.approval_status),
        reported_by_name=ctx.user.full_name,
        approved_by_name=ctx.user.full_name if approved_by_id else None,
        approved_at=record.approved_at,
        review_notes=record.review_notes,
        visible_to_guardian=record.visible_to_guardian,
        parent_notified=record.parent_notified,
        resolution_status=DisciplineResolutionStatus(record.resolution_status),
        effective_start_date=record.effective_start_date,
        effective_end_date=record.effective_end_date,
        auto_updated_student_status=record.auto_updated_student_status,
        created_at=record.created_at,
    )


async def list_pending_discipline_records(
    db: AsyncSession,
    school_id: UUID,
) -> list[DisciplineRecordOut]:
    rows = (
        await db.execute(
            select(DisciplineRecord, Student)
            .join(Student, DisciplineRecord.student_id == Student.id)
            .where(
                DisciplineRecord.school_id == school_id,
                DisciplineRecord.approval_status == DisciplineApprovalStatus.PENDING_APPROVAL.value,
            )
            .order_by(DisciplineRecord.incident_date.desc(), DisciplineRecord.created_at.desc())
        )
    ).all()

    user_ids = {d.reported_by_user_id for d, _ in rows if d.reported_by_user_id}
    user_names = await _load_user_names(db, user_ids)

    return [
        DisciplineRecordOut(
            id=d.id,
            student_id=s.id,
            student_name=s.full_name,
            student_admission_number=s.admission_number,
            incident_date=d.incident_date,
            category=DisciplineCategory(d.category),
            severity=DisciplineSeverity(d.severity),
            title=d.title,
            description=d.description,
            action_taken=d.action_taken,
            approval_status=DisciplineApprovalStatus(d.approval_status),
            reported_by_name=(
                user_names.get(d.reported_by_user_id) if d.reported_by_user_id else None
            ),
            approved_by_name=None,
            approved_at=d.approved_at,
            review_notes=d.review_notes,
            visible_to_guardian=d.visible_to_guardian,
            parent_notified=d.parent_notified,
            resolution_status=DisciplineResolutionStatus(d.resolution_status),
            created_at=d.created_at,
        )
        for d, s in rows
    ]


async def review_discipline_record(
    db: AsyncSession,
    ctx: TenantContext,
    record_id: UUID,
    payload: DisciplineReviewRequest,
) -> DisciplineRecordOut:
    if payload.decision not in {
        DisciplineApprovalStatus.APPROVED,
        DisciplineApprovalStatus.REJECTED,
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Review decision must be 'approved' or 'rejected'",
        )

    row = (
        await db.execute(
            select(DisciplineRecord, Student)
            .join(Student, DisciplineRecord.student_id == Student.id)
            .where(
                DisciplineRecord.id == record_id,
                DisciplineRecord.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Discipline record not found"
        )
    record, student = row

    record.approval_status = payload.decision.value
    record.approved_by_user_id = ctx.user.id
    record.approved_at = datetime.now(UTC)
    if payload.review_notes is not None:
        record.review_notes = payload.review_notes.strip()

    if payload.effective_start_date is not None:
        record.effective_start_date = payload.effective_start_date
    if payload.effective_end_date is not None:
        record.effective_end_date = payload.effective_end_date

    if payload.decision == DisciplineApprovalStatus.APPROVED:
        record.visible_to_guardian = (
            payload.visible_to_guardian if payload.visible_to_guardian is not None else True
        )
        await _apply_approved_suspension_or_expulsion(db, ctx.school.id, student, record)
    else:
        record.visible_to_guardian = False

    if payload.resolution_status is not None:
        record.resolution_status = payload.resolution_status.value

    await db.flush()
    if (
        payload.decision == DisciplineApprovalStatus.APPROVED
        and record.visible_to_guardian
        and not record.parent_notified
    ):
        notified = await _notify_guardians_of_discipline(db, ctx.school.id, student, record)
        if notified > 0:
            record.parent_notified = True
            await db.flush()
    user_ids = {uid for uid in (record.reported_by_user_id, record.approved_by_user_id) if uid}
    user_names = await _load_user_names(db, user_ids)

    return DisciplineRecordOut(
        id=record.id,
        student_id=student.id,
        student_name=student.full_name,
        student_admission_number=student.admission_number,
        incident_date=record.incident_date,
        category=DisciplineCategory(record.category),
        severity=DisciplineSeverity(record.severity),
        title=record.title,
        description=record.description,
        action_taken=record.action_taken,
        approval_status=DisciplineApprovalStatus(record.approval_status),
        reported_by_name=(
            user_names.get(record.reported_by_user_id) if record.reported_by_user_id else None
        ),
        approved_by_name=(
            user_names.get(record.approved_by_user_id) if record.approved_by_user_id else None
        ),
        approved_at=record.approved_at,
        review_notes=record.review_notes,
        visible_to_guardian=record.visible_to_guardian,
        parent_notified=record.parent_notified,
        resolution_status=DisciplineResolutionStatus(record.resolution_status),
        effective_start_date=record.effective_start_date,
        effective_end_date=record.effective_end_date,
        auto_updated_student_status=record.auto_updated_student_status,
        created_at=record.created_at,
    )


async def list_stream_attendance(
    db: AsyncSession,
    school_id: UUID,
    stream_id: UUID,
    attendance_date: date,
) -> list[AttendanceRecordOut]:
    rows = (
        await db.execute(
            select(StudentAttendance, Student)
            .join(Student, StudentAttendance.student_id == Student.id)
            .where(
                StudentAttendance.school_id == school_id,
                StudentAttendance.stream_id == stream_id,
                StudentAttendance.attendance_date == attendance_date,
            )
            .order_by(Student.admission_number.asc())
        )
    ).all()
    return [
        AttendanceRecordOut(
            id=a.id,
            student_id=s.id,
            student_name=s.full_name,
            admission_number=s.admission_number,
            stream_id=a.stream_id,
            attendance_date=a.attendance_date,
            status=AttendanceStatus(a.status),
            remarks=a.remarks,
        )
        for a, s in rows
    ]


async def mark_bulk_attendance(
    db: AsyncSession,
    ctx: TenantContext,
    payload: BulkAttendanceRequest,
) -> list[AttendanceRecordOut]:
    stream = (
        await db.execute(
            select(Stream).where(Stream.id == payload.stream_id, Stream.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if stream is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")

    year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
    term_id = payload.term_id
    if term_id is None:
        active_term = (
            await db.execute(
                select(Term.id).where(
                    Term.school_id == ctx.school.id,
                    Term.academic_year_id == year.id,
                    Term.is_current.is_(True),
                )
            )
        ).scalar_one_or_none()
        term_id = active_term

    req_student_ids = {r.student_id for r in payload.records}
    students_map = {
        s.id: s
        for s in (
            await db.execute(
                select(Student).where(
                    Student.school_id == ctx.school.id,
                    Student.id.in_(req_student_ids),
                )
            )
        ).scalars()
    }
    if len(students_map) != len(req_student_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more students do not belong to this school",
        )

    existing_map = {
        a.student_id: a
        for a in (
            await db.execute(
                select(StudentAttendance).where(
                    StudentAttendance.school_id == ctx.school.id,
                    StudentAttendance.student_id.in_(req_student_ids),
                    StudentAttendance.attendance_date == payload.attendance_date,
                )
            )
        ).scalars()
    }

    absent_student_ids: list[UUID] = []
    non_absent_student_ids: list[UUID] = []

    for item in payload.records:
        existing = existing_map.get(item.student_id)
        was_absent = existing is not None and existing.status == AttendanceStatus.ABSENT.value
        if existing is None:
            db.add(
                StudentAttendance(
                    school_id=ctx.school.id,
                    student_id=item.student_id,
                    stream_id=stream.id,
                    academic_year_id=year.id,
                    term_id=term_id,
                    attendance_date=payload.attendance_date,
                    status=item.status.value,
                    remarks=item.remarks.strip() if item.remarks else None,
                    marked_by_user_id=ctx.user.id,
                )
            )
        else:
            existing.stream_id = stream.id
            existing.status = item.status.value
            existing.remarks = item.remarks.strip() if item.remarks else None
            existing.marked_by_user_id = ctx.user.id

        if item.status == AttendanceStatus.ABSENT:
            if not was_absent:
                absent_student_ids.append(item.student_id)
        else:
            non_absent_student_ids.append(item.student_id)

    await db.flush()

    # Auto-resolve open absence flags if roll call was corrected to present/late/excused
    if non_absent_student_ids:
        open_flags = list(
            (
                await db.execute(
                    select(AttendanceFlag).where(
                        AttendanceFlag.school_id == ctx.school.id,
                        AttendanceFlag.student_id.in_(non_absent_student_ids),
                        AttendanceFlag.attendance_date == payload.attendance_date,
                        AttendanceFlag.status != AttendanceFlagStatus.RESOLVED.value,
                    )
                )
            )
            .scalars()
            .all()
        )
        for fl in open_flags:
            fl.status = AttendanceFlagStatus.RESOLVED.value
            fl.resolved_by_user_id = ctx.user.id
            fl.resolved_at = datetime.now(UTC)
            fl.resolution_notes = "Auto-resolved: attendance status updated during roll call."

    # Create automated absence flags, consecutive-day escalations & Parent WhatsApp alerts
    if absent_student_ids:
        await _process_absence_flags_and_alerts(
            db,
            ctx,
            stream=stream,
            attendance_date=payload.attendance_date,
            student_ids=absent_student_ids,
        )

    await db.flush()
    return await list_stream_attendance(db, ctx.school.id, stream.id, payload.attendance_date)


async def _compute_consecutive_absence_days(
    db: AsyncSession,
    school_id: UUID,
    student_id: UUID,
    attendance_date: date,
) -> int:
    """Count consecutive `absent` days ending on `attendance_date` (up to 14 prior records)."""
    prior_rows = (
        (
            await db.execute(
                select(StudentAttendance.status)
                .where(
                    StudentAttendance.school_id == school_id,
                    StudentAttendance.student_id == student_id,
                    StudentAttendance.attendance_date < attendance_date,
                )
                .order_by(StudentAttendance.attendance_date.desc())
                .limit(14)
            )
        )
        .scalars()
        .all()
    )
    streak = 1
    for st_val in prior_rows:
        if st_val == AttendanceStatus.ABSENT.value:
            streak += 1
        else:
            break
    return streak


async def _process_absence_flags_and_alerts(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    stream: Stream,
    attendance_date: date,
    student_ids: list[UUID],
) -> None:
    grade = (
        await db.execute(select(GradeLevel).where(GradeLevel.id == stream.grade_level_id))
    ).scalar_one_or_none()
    stream_label = f"{grade.name} {stream.name}" if grade else stream.name

    students_map = {
        s.id: s
        for s in (
            await db.execute(
                select(Student).where(
                    Student.school_id == ctx.school.id,
                    Student.id.in_(student_ids),
                )
            )
        )
        .scalars()
        .all()
    }

    existing_flags = {
        f.student_id: f
        for f in (
            await db.execute(
                select(AttendanceFlag).where(
                    AttendanceFlag.school_id == ctx.school.id,
                    AttendanceFlag.student_id.in_(student_ids),
                    AttendanceFlag.attendance_date == attendance_date,
                )
            )
        )
        .scalars()
        .all()
    }

    # Leadership recipients (Senior Teacher & Headmaster/Principal) for escalation notifications
    leadership_user_ids = list(
        (
            await db.execute(
                select(SchoolMembership.user_id).where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.is_active.is_(True),
                    SchoolMembership.role.in_(
                        [SchoolRole.PRINCIPAL.value, SchoolRole.SENIOR_TEACHER.value]
                    ),
                )
            )
        )
        .scalars()
        .all()
    )

    for sid in student_ids:
        student = students_map.get(sid)
        if student is None:
            continue

        streak = await _compute_consecutive_absence_days(
            db, ctx.school.id, student.id, attendance_date
        )
        is_consecutive = streak >= 2
        flag_type = (
            AttendanceFlagType.CONSECUTIVE_ABSENCE.value
            if is_consecutive
            else AttendanceFlagType.UNEXCUSED_ABSENCE.value
        )
        severity = (
            AttendanceFlagSeverity.HIGH.value
            if is_consecutive
            else AttendanceFlagSeverity.MEDIUM.value
        )

        # Notify linked parents via In-App + WhatsApp
        guardian_users = list(
            (
                await db.execute(
                    select(User)
                    .join(SchoolMembership, SchoolMembership.user_id == User.id)
                    .join(
                        StudentGuardian,
                        StudentGuardian.guardian_membership_id == SchoolMembership.id,
                    )
                    .where(
                        StudentGuardian.school_id == ctx.school.id,
                        StudentGuardian.student_id == student.id,
                        StudentGuardian.receives_notifications.is_(True),
                        SchoolMembership.is_active.is_(True),
                        User.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )

        wa_status = "no_guardian"
        parent_notified = False
        if guardian_users:
            wa_statuses: list[str] = []
            title = (
                f"Urgent Absence Alert ({streak} Consecutive Days): {student.full_name}"
                if is_consecutive
                else f"Absence Notice: {student.full_name} ({attendance_date.isoformat()})"
            )
            body = (
                f"Dear Parent/Guardian, {student.full_name} ({student.admission_number}, "
                f"{stream_label}) was marked ABSENT on {attendance_date.isoformat()}."
                + (
                    f" This marks {streak} consecutive school days absent. "
                    "Please contact the school office urgently."
                    if is_consecutive
                    else " Please reply or contact the class teacher if this absence is excused."
                )
            )
            for g_user in guardian_users:
                res = await notification_dispatcher.send(
                    db,
                    NotificationMessage(
                        school_id=ctx.school.id,
                        recipient_user_id=g_user.id,
                        category=NotificationCategory.ATTENDANCE_ALERT,
                        title=title,
                        body=body,
                        metadata={
                            "student_id": str(student.id),
                            "attendance_date": attendance_date.isoformat(),
                            "consecutive_days": streak,
                        },
                        recipient_email=g_user.email,
                        recipient_phone=g_user.phone,
                    ),
                    channels=(NotificationChannel.IN_APP, NotificationChannel.WHATSAPP),
                )
                parent_notified = True
                wa_res = res.get(NotificationChannel.WHATSAPP, DeliveryStatus.FAILED)
                wa_statuses.append(wa_res.value)
            wa_status = (
                DeliveryStatus.DELIVERED.value
                if DeliveryStatus.DELIVERED.value in wa_statuses
                else wa_statuses[0]
            )

        flag = existing_flags.get(student.id)
        if flag is None:
            flag = AttendanceFlag(
                school_id=ctx.school.id,
                student_id=student.id,
                stream_id=stream.id,
                attendance_date=attendance_date,
                flag_type=flag_type,
                severity=severity,
                consecutive_days=streak,
                status=AttendanceFlagStatus.OPEN.value,
                parent_notified=parent_notified,
                whatsapp_status=wa_status,
            )
            db.add(flag)
        else:
            flag.stream_id = stream.id
            flag.flag_type = flag_type
            flag.severity = severity
            flag.consecutive_days = streak
            flag.status = AttendanceFlagStatus.OPEN.value
            flag.parent_notified = parent_notified or flag.parent_notified
            flag.whatsapp_status = wa_status

        # Escalate directly to Senior Teacher & Headmaster/Principal dashboards
        for leader_uid in set(leadership_user_ids):
            if leader_uid == ctx.user.id:
                continue
            await notification_dispatcher.send(
                db,
                NotificationMessage(
                    school_id=ctx.school.id,
                    recipient_user_id=leader_uid,
                    category=NotificationCategory.ATTENDANCE_ALERT,
                    title=(
                        f"Escalation ({streak}d Absent): {student.full_name}"
                        if is_consecutive
                        else f"Unexcused Absence: {student.full_name} ({stream_label})"
                    ),
                    body=(
                        f"{student.full_name} ({student.admission_number}) in {stream_label} "
                        f"was marked absent on {attendance_date.isoformat()} "
                        f"(consecutive days: {streak}; WhatsApp alert: {wa_status})."
                    ),
                    metadata={
                        "student_id": str(student.id),
                        "attendance_date": attendance_date.isoformat(),
                        "consecutive_days": streak,
                        "severity": severity,
                    },
                ),
                channels=(NotificationChannel.IN_APP,),
            )


async def list_attendance_escalations(
    db: AsyncSession,
    school_id: UUID,
    *,
    flag_status: AttendanceFlagStatus | None = None,
    severity: AttendanceFlagSeverity | None = None,
    limit: int = 50,
) -> list[AttendanceFlagOut]:
    stmt = (
        select(AttendanceFlag, Student, Stream, GradeLevel)
        .join(Student, AttendanceFlag.student_id == Student.id)
        .join(Stream, AttendanceFlag.stream_id == Stream.id)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .where(AttendanceFlag.school_id == school_id)
    )
    if flag_status is not None:
        stmt = stmt.where(AttendanceFlag.status == flag_status.value)
    if severity is not None:
        stmt = stmt.where(AttendanceFlag.severity == severity.value)

    rows = (
        await db.execute(
            stmt.order_by(
                AttendanceFlag.status.asc(),
                AttendanceFlag.consecutive_days.desc(),
                AttendanceFlag.attendance_date.desc(),
            ).limit(limit)
        )
    ).all()

    resolver_ids = {f.resolved_by_user_id for f, _, _, _ in rows if f.resolved_by_user_id}
    names = await _load_user_names(db, resolver_ids)

    return [
        AttendanceFlagOut(
            id=f.id,
            student_id=st.id,
            student_name=st.full_name,
            admission_number=st.admission_number,
            stream_id=stream.id,
            stream_label=f"{grade.name} {stream.name}",
            attendance_date=f.attendance_date,
            flag_type=AttendanceFlagType(f.flag_type),
            severity=AttendanceFlagSeverity(f.severity),
            consecutive_days=f.consecutive_days,
            status=AttendanceFlagStatus(f.status),
            parent_notified=f.parent_notified,
            whatsapp_status=f.whatsapp_status,
            resolved_by_name=names.get(f.resolved_by_user_id) if f.resolved_by_user_id else None,
            resolved_at=f.resolved_at,
            resolution_notes=f.resolution_notes,
            created_at=f.created_at,
        )
        for f, st, stream, grade in rows
    ]


async def review_attendance_flag(
    db: AsyncSession,
    ctx: TenantContext,
    flag_id: UUID,
    payload: AttendanceFlagReviewRequest,
) -> AttendanceFlagOut:
    row = (
        await db.execute(
            select(AttendanceFlag, Student, Stream, GradeLevel)
            .join(Student, AttendanceFlag.student_id == Student.id)
            .join(Stream, AttendanceFlag.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(AttendanceFlag.id == flag_id, AttendanceFlag.school_id == ctx.school.id)
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attendance flag not found"
        )
    flag, st, stream, grade = row
    flag.status = payload.status.value
    if payload.resolution_notes is not None:
        flag.resolution_notes = payload.resolution_notes.strip() or None
    if payload.status in {AttendanceFlagStatus.ACKNOWLEDGED, AttendanceFlagStatus.RESOLVED}:
        flag.resolved_by_user_id = ctx.user.id
        flag.resolved_at = datetime.now(UTC)
    await db.flush()

    return AttendanceFlagOut(
        id=flag.id,
        student_id=st.id,
        student_name=st.full_name,
        admission_number=st.admission_number,
        stream_id=stream.id,
        stream_label=f"{grade.name} {stream.name}",
        attendance_date=flag.attendance_date,
        flag_type=AttendanceFlagType(flag.flag_type),
        severity=AttendanceFlagSeverity(flag.severity),
        consecutive_days=flag.consecutive_days,
        status=AttendanceFlagStatus(flag.status),
        parent_notified=flag.parent_notified,
        whatsapp_status=flag.whatsapp_status,
        resolved_by_name=ctx.user.full_name,
        resolved_at=flag.resolved_at,
        resolution_notes=flag.resolution_notes,
        created_at=flag.created_at,
    )


async def _notify_guardians_of_discipline(
    db: AsyncSession,
    school_id: UUID,
    student: Student,
    record: DisciplineRecord,
) -> int:
    """Dispatch an In-App + Email notification to linked guardians who opted in."""
    guardian_users = list(
        (
            await db.execute(
                select(User)
                .join(SchoolMembership, SchoolMembership.user_id == User.id)
                .join(
                    StudentGuardian,
                    StudentGuardian.guardian_membership_id == SchoolMembership.id,
                )
                .where(
                    StudentGuardian.school_id == school_id,
                    StudentGuardian.student_id == student.id,
                    StudentGuardian.receives_notifications.is_(True),
                    SchoolMembership.is_active.is_(True),
                    User.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if not guardian_users:
        return 0

    label = (
        "Commendation"
        if record.category == DisciplineCategory.COMMENDATION.value
        else "Discipline Update"
    )
    title = f"{label}: {student.full_name} — {record.title}"
    date_clause = ""
    if record.effective_start_date:
        date_clause = f" Effective from {record.effective_start_date.isoformat()}"
        if record.effective_end_date:
            date_clause += f" until return on {record.effective_end_date.isoformat()}."
        else:
            date_clause += "."
    body = f"{record.description}{date_clause}" + (
        f" Action taken: {record.action_taken}" if record.action_taken else ""
    )
    channels = (
        (NotificationChannel.IN_APP, NotificationChannel.EMAIL, NotificationChannel.WHATSAPP)
        if record.category
        in {DisciplineCategory.SUSPENSION.value, DisciplineCategory.EXPULSION.value}
        else (NotificationChannel.IN_APP, NotificationChannel.EMAIL)
    )

    for g_user in guardian_users:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=school_id,
                recipient_user_id=g_user.id,
                category=NotificationCategory.DISCIPLINE,
                title=title,
                body=body,
                metadata={
                    "student_id": str(student.id),
                    "discipline_record_id": str(record.id),
                    "category": record.category,
                },
                recipient_email=g_user.email,
                recipient_phone=g_user.phone,
            ),
            channels=channels,
        )
    return len(guardian_users)


async def enable_student_portal_account(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: PortalAccountInput,
) -> StudentDossierOut:
    """Disabled by school policy: students never sign in; parents use their phone or email."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "Student direct logins are disabled. Link a parent or guardian phone number "
            "or email so they can access the student dashboard."
        ),
    )


async def unlink_guardian(
    db: AsyncSession,
    school_id: UUID,
    student_id: UUID,
    link_id: UUID,
) -> None:
    link = (
        await db.execute(
            select(StudentGuardian).where(
                StudentGuardian.id == link_id,
                StudentGuardian.student_id == student_id,
                StudentGuardian.school_id == school_id,
            )
        )
    ).scalar_one_or_none()
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian link not found")
    await db.delete(link)
    await db.flush()


async def promote_stream_students(
    db: AsyncSession,
    school_id: UUID,
    payload: PromoteStreamRequest,
) -> PromoteStreamResult:
    """
    Bulk-promotes active enrolled students from one (year, stream) to a target (year, stream).
    Marks source enrollments `promoted` and creates `active` target enrollments idempotently.
    """
    if (
        payload.from_academic_year_id == payload.to_academic_year_id
        and payload.from_stream_id == payload.to_stream_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source and target year/stream cannot be identical",
        )

    await _resolve_academic_year(db, school_id, payload.from_academic_year_id)
    await _resolve_academic_year(db, school_id, payload.to_academic_year_id)

    for sid_check in (payload.from_stream_id, payload.to_stream_id):
        st = (
            await db.execute(
                select(Stream.id).where(Stream.id == sid_check, Stream.school_id == school_id)
            )
        ).first()
        if st is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")

    source_enrollments = list(
        (
            await db.execute(
                select(StudentEnrollment)
                .join(Student, StudentEnrollment.student_id == Student.id)
                .where(
                    StudentEnrollment.school_id == school_id,
                    StudentEnrollment.academic_year_id == payload.from_academic_year_id,
                    StudentEnrollment.stream_id == payload.from_stream_id,
                    StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                    Student.status == StudentStatus.ACTIVE.value,
                )
            )
        )
        .scalars()
        .all()
    )

    existing_target_students = set(
        (
            await db.execute(
                select(StudentEnrollment.student_id).where(
                    StudentEnrollment.school_id == school_id,
                    StudentEnrollment.academic_year_id == payload.to_academic_year_id,
                )
            )
        ).scalars()
    )

    promoted = 0
    skipped = 0
    today = date.today()

    for src in source_enrollments:
        if src.student_id in existing_target_students:
            skipped += 1
            continue
        if payload.from_academic_year_id == payload.to_academic_year_id:
            # In-year stream transfer
            src.stream_id = payload.to_stream_id
        else:
            src.status = EnrollmentStatus.PROMOTED.value
            db.add(
                StudentEnrollment(
                    school_id=school_id,
                    student_id=src.student_id,
                    academic_year_id=payload.to_academic_year_id,
                    stream_id=payload.to_stream_id,
                    status=EnrollmentStatus.ACTIVE.value,
                    enrolled_on=today,
                )
            )
        promoted += 1

    await db.flush()
    return PromoteStreamResult(promoted_count=promoted, skipped_count=skipped)


async def resolve_discipline_record(
    db: AsyncSession,
    ctx: TenantContext,
    record_id: UUID,
    payload: DisciplineResolveRequest,
) -> DisciplineRecordOut:
    row = (
        await db.execute(
            select(DisciplineRecord, Student)
            .join(Student, DisciplineRecord.student_id == Student.id)
            .where(
                DisciplineRecord.id == record_id,
                DisciplineRecord.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Discipline record not found"
        )
    record, student = row

    record.resolution_status = payload.resolution_status.value
    if (
        payload.resolution_status == DisciplineResolutionStatus.RESOLVED
        and record.category == DisciplineCategory.SUSPENSION.value
        and student.status == StudentStatus.SUSPENDED.value
    ):
        student.status = StudentStatus.ACTIVE.value
    if payload.resolution_notes:
        existing_notes = record.review_notes or ""
        prefix = f"{existing_notes}\n" if existing_notes else ""
        record.review_notes = f"{prefix}{payload.resolution_notes.strip()}"
    await db.flush()

    user_ids = {uid for uid in (record.reported_by_user_id, record.approved_by_user_id) if uid}
    user_names = await _load_user_names(db, user_ids)
    return DisciplineRecordOut(
        id=record.id,
        student_id=student.id,
        student_name=student.full_name,
        student_admission_number=student.admission_number,
        incident_date=record.incident_date,
        category=DisciplineCategory(record.category),
        severity=DisciplineSeverity(record.severity),
        title=record.title,
        description=record.description,
        action_taken=record.action_taken,
        approval_status=DisciplineApprovalStatus(record.approval_status),
        reported_by_name=(
            user_names.get(record.reported_by_user_id) if record.reported_by_user_id else None
        ),
        approved_by_name=(
            user_names.get(record.approved_by_user_id) if record.approved_by_user_id else None
        ),
        approved_at=record.approved_at,
        review_notes=record.review_notes,
        visible_to_guardian=record.visible_to_guardian,
        parent_notified=record.parent_notified,
        resolution_status=DisciplineResolutionStatus(record.resolution_status),
        effective_start_date=record.effective_start_date,
        effective_end_date=record.effective_end_date,
        auto_updated_student_status=record.auto_updated_student_status,
        created_at=record.created_at,
    )
