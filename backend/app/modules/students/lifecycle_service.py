"""
Phase 2 Learner Lifecycle, NEMIS Bulk Export (CSV & Excel), Boarding/Day Houses & Checklists,
and Clinic-Protected Student Immunizations.
"""

import csv
import io
from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import HTTPException, status
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.academics.models import AcademicYear, GradeLevel, Stream
from app.modules.auth.models import SchoolMembership, User
from app.modules.students.models import (
    BoardingExeat,
    BoardingHouse,
    BoardingStatus,
    ChecklistItemStatus,
    EnrollmentStatus,
    ExeatStatus,
    GraduationStatus,
    LifecycleEventType,
    Student,
    StudentBoardingAssignment,
    StudentEnrollment,
    StudentGuardian,
    StudentImmunization,
    StudentLifecycleEvent,
    StudentMedicalProfile,
    StudentRequirementChecklist,
    StudentStatus,
)
from app.modules.students.schemas import (
    BoardingAssignmentOut,
    BoardingAssignmentUpsert,
    BoardingExeatCreate,
    BoardingExeatOut,
    BoardingExeatUpdate,
    BoardingHouseCreate,
    BoardingHouseOut,
    ChecklistItemCreate,
    ChecklistItemOut,
    ChecklistItemUpdate,
    ImmunizationCreate,
    ImmunizationOut,
    LifecycleEventCreate,
    LifecycleEventOut,
)
from app.modules.students.service import (
    _get_student_or_404,
    _load_user_names,
    _resolve_academic_year,
    assert_can_view_student,
)

# Official Kenyan Ministry of Education KEMIS Bulk Learner Export Headers (replaced NEMIS)
KEMIS_HEADERS = [
    "KEMIS UPI",
    "Admission Number",
    "Birth Certificate Entry No",
    "KNEC Assessment No",
    "Surname",
    "First Name",
    "Middle Name",
    "Sex / Gender",
    "Date of Birth (DD/MM/YYYY)",
    "Nationality",
    "County of Birth",
    "Sub-County of Birth",
    "Current Grade / Level",
    "Stream",
    "Senior School Pathway",
    "Boarding Status",
    "Orphan Status",
    "Religion",
    "Special Needs (SNE)",
    "Medical Conditions / Allergies",
    "Previous School",
    "Learner Status",
    "Graduation Year",
    "Graduation Status",
    "Primary Guardian Name",
    "Guardian Relationship",
    "Guardian Phone",
    "Guardian Email",
    "Physical Address",
]
NEMIS_HEADERS = KEMIS_HEADERS

STANDARD_BOARDING_CHECKLIST: list[tuple[str, str, int]] = [
    ("uniform", "School Uniform (2 pairs)", 2),
    ("uniform", "Games Kit & Sports Shoes", 1),
    ("bedding", "Mattress (3x6 High Density)", 1),
    ("bedding", "Bed Sheets & Blankets", 2),
    ("bedding", "Mosquito Net (Treated)", 1),
    ("toiletries", "Metallic Box & Padlock", 1),
    ("toiletries", "Personal Toiletries & Towel", 1),
    ("textbooks", "CBC / Curriculum Approved Textbooks", 1),
]

STANDARD_DAY_CHECKLIST: list[tuple[str, str, int]] = [
    ("uniform", "School Uniform (2 pairs)", 2),
    ("uniform", "Games Kit & PE Shoes", 1),
    ("textbooks", "CBC / Curriculum Approved Textbooks & Exercise Books", 1),
    ("other", "Lunch Box & Water Bottle", 1),
]


def assert_can_access_medical(ctx: TenantContext) -> None:
    """
    Strict privacy guard for sensitive student medical & immunization records:
    Allowed for Principal/Headmaster, School Admin, Clinic Non-Teaching Staff,
    Senior Teacher/Teacher, and linked Guardians (guardian child scope checked separately).
    """
    if ctx.is_platform_override:
        return
    if ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
        SchoolRole.SENIOR_TEACHER,
        SchoolRole.TEACHER,
        SchoolRole.GUARDIAN,
    }:
        return
    if ctx.role == SchoolRole.NON_TEACHING_STAFF and ctx.department in {
        StaffDepartment.CLINIC.value,
        StaffDepartment.BOARDING.value,
    }:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "Restricted: only Clinic staff, Leadership, Teachers, and linked Parents "
            "can access medical records"
        ),
    )


# --- 1. Kenyan NEMIS / KEMIS Bulk Learner Export (CSV & Excel .xlsx) ---


async def export_nemis_learners(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    fmt: str = "csv",
    grade_level_id: UUID | None = None,
    stream_id: UUID | None = None,
    student_status: StudentStatus | None = None,
) -> tuple[str, str, bytes]:
    stmt = select(Student).where(Student.school_id == ctx.school.id)
    if student_status is not None:
        stmt = stmt.where(Student.status == student_status.value)
    students = list(
        (await db.execute(stmt.order_by(Student.admission_number.asc()))).scalars().all()
    )
    student_ids = [s.id for s in students]

    # Latest enrollment per student -> (grade_id, grade_name, stream_id, stream_name)
    enr_map: dict[UUID, tuple[UUID, str, UUID, str]] = {}
    if student_ids:
        enr_rows = (
            await db.execute(
                select(
                    StudentEnrollment.student_id,
                    GradeLevel.id,
                    GradeLevel.name,
                    Stream.id,
                    Stream.name,
                )
                .join(Stream, StudentEnrollment.stream_id == Stream.id)
                .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
                .join(AcademicYear, StudentEnrollment.academic_year_id == AcademicYear.id)
                .where(
                    StudentEnrollment.school_id == ctx.school.id,
                    StudentEnrollment.student_id.in_(student_ids),
                )
                .order_by(AcademicYear.start_date.desc(), StudentEnrollment.enrolled_on.desc())
            )
        ).all()
        for st_id, g_id, g_name, s_id, s_name in enr_rows:
            enr_map.setdefault(st_id, (g_id, g_name, s_id, s_name))

    # Filter by grade_level_id or stream_id if requested
    filtered: list[Student] = []
    for st in students:
        enr = enr_map.get(st.id)
        if stream_id is not None and (enr is None or enr[2] != stream_id):
            continue
        if grade_level_id is not None and (enr is None or enr[0] != grade_level_id):
            continue
        filtered.append(st)

    f_ids = [s.id for s in filtered]

    # Primary guardian lookup
    guardian_map: dict[UUID, tuple[str, str, str, str]] = {}
    if f_ids:
        g_rows = (
            await db.execute(
                select(
                    StudentGuardian.student_id,
                    User.full_name,
                    StudentGuardian.relationship_type,
                    User.phone,
                    User.email,
                )
                .join(
                    SchoolMembership,
                    StudentGuardian.guardian_membership_id == SchoolMembership.id,
                )
                .join(User, SchoolMembership.user_id == User.id)
                .where(
                    StudentGuardian.school_id == ctx.school.id,
                    StudentGuardian.student_id.in_(f_ids),
                )
                .order_by(StudentGuardian.is_primary.desc())
            )
        ).all()
        for st_id, g_name, rel, g_phone, g_email in g_rows:
            guardian_map.setdefault(st_id, (g_name, rel, g_phone or "", g_email))

    # Special needs & medical alerts + Senior School pathway lookup
    from app.modules.students.compliance_service import PATHWAY_LABELS
    from app.modules.students.models import StudentPathwaySelection

    special_needs_map: dict[UUID, str] = {}
    medical_alerts_map: dict[UUID, str] = {}
    pathway_map: dict[UUID, str] = {}
    if f_ids:
        med_rows = (
            await db.execute(
                select(
                    StudentMedicalProfile.student_id,
                    StudentMedicalProfile.special_needs,
                    StudentMedicalProfile.allergies,
                    StudentMedicalProfile.chronic_conditions,
                ).where(
                    StudentMedicalProfile.school_id == ctx.school.id,
                    StudentMedicalProfile.student_id.in_(f_ids),
                )
            )
        ).all()
        for st_id, sn, alg, chron in med_rows:
            if sn:
                special_needs_map[st_id] = sn
            med_parts = [p for p in (alg, chron) if p]
            if med_parts:
                medical_alerts_map[st_id] = "; ".join(med_parts)

        pw_rows = (
            await db.execute(
                select(
                    StudentPathwaySelection.student_id,
                    StudentPathwaySelection.pathway_code,
                )
                .where(
                    StudentPathwaySelection.school_id == ctx.school.id,
                    StudentPathwaySelection.student_id.in_(f_ids),
                )
                .order_by(StudentPathwaySelection.updated_at.desc())
            )
        ).all()
        for st_id, pw_code in pw_rows:
            pathway_map.setdefault(st_id, PATHWAY_LABELS.get(pw_code, pw_code))

    data_rows: list[list[str]] = []
    for st in filtered:
        enr = enr_map.get(st.id)
        g_name = enr[1] if enr else ""
        s_name = enr[3] if enr else ""
        g_info = guardian_map.get(st.id, ("", "", "", ""))
        dob_kemis = st.date_of_birth.strftime("%d/%m/%Y") if st.date_of_birth else ""
        data_rows.append(
            [
                st.nemis_upi or "",
                st.admission_number,
                st.birth_certificate_number or "",
                st.knec_assessment_number or "",
                st.last_name,
                st.first_name,
                st.middle_name or "",
                st.gender.capitalize(),
                dob_kemis,
                st.nationality or "Kenyan",
                st.county_of_birth or "",
                st.sub_county_of_birth or "",
                g_name,
                s_name,
                pathway_map.get(st.id, ""),
                st.boarding_status.capitalize(),
                (st.orphan_status or "No").capitalize(),
                st.religion or "",
                special_needs_map.get(st.id, "None"),
                medical_alerts_map.get(st.id, "None"),
                st.previous_school or "",
                st.status.capitalize(),
                str(st.graduation_year) if st.graduation_year else "",
                (st.graduation_status or "not_graduated").replace("_", " ").title(),
                g_info[0],
                g_info[1].capitalize() if g_info[1] else "",
                g_info[2],
                g_info[3],
                st.home_address or "",
            ]
        )

    slug = ctx.school.slug
    today_str = date.today().isoformat()

    if fmt.lower() == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "KEMIS Learners"
        ws.append(KEMIS_HEADERS)
        header_fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
        for row in data_rows:
            ws.append(row)
            # Store all cells as explicit text to preserve leading zeros in phones/birth certs
            for cell in ws[ws.max_row]:
                cell.number_format = "@"
        buf = io.BytesIO()
        wb.save(buf)
        return (
            f"kemis-learners-{slug}-{today_str}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            buf.getvalue(),
        )

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(KEMIS_HEADERS)
    writer.writerows(data_rows)
    return (
        f"kemis-learners-{slug}-{today_str}.csv",
        "text/csv; charset=utf-8",
        out.getvalue().encode("utf-8"),
    )


export_kemis_learners = export_nemis_learners


# --- 2. Student Enrollment Lifecycle (Transfers In/Out, Repeats, Graduation, Reinstatement) ---


async def list_lifecycle_events(
    db: AsyncSession, ctx: TenantContext, student_id: UUID
) -> list[LifecycleEventOut]:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)

    rows = list(
        (
            await db.execute(
                select(StudentLifecycleEvent)
                .where(
                    StudentLifecycleEvent.school_id == ctx.school.id,
                    StudentLifecycleEvent.student_id == student.id,
                )
                .order_by(
                    StudentLifecycleEvent.event_date.desc(),
                    StudentLifecycleEvent.created_at.desc(),
                )
            )
        )
        .scalars()
        .all()
    )
    stream_ids = {
        sid for e in rows for sid in (e.from_stream_id, e.to_stream_id) if sid is not None
    }
    stream_labels: dict[UUID, str] = {}
    if stream_ids:
        s_rows = (
            await db.execute(
                select(Stream.id, GradeLevel.name, Stream.name)
                .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
                .where(Stream.id.in_(stream_ids))
            )
        ).all()
        stream_labels = {sid: f"{gname} {sname}" for sid, gname, sname in s_rows}

    uids = {e.recorded_by_user_id for e in rows if e.recorded_by_user_id}
    names = await _load_user_names(db, uids)

    return [
        LifecycleEventOut(
            id=e.id,
            student_id=e.student_id,
            event_type=LifecycleEventType(e.event_type),
            event_date=e.event_date,
            from_stream_label=stream_labels.get(e.from_stream_id) if e.from_stream_id else None,
            to_stream_label=stream_labels.get(e.to_stream_id) if e.to_stream_id else None,
            external_school_name=e.external_school_name,
            clearance_reference=e.clearance_reference,
            reason=e.reason,
            recorded_by_name=names.get(e.recorded_by_user_id) if e.recorded_by_user_id else None,
            created_at=e.created_at,
        )
        for e in rows
    ]


async def record_lifecycle_event(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: LifecycleEventCreate,
) -> LifecycleEventOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    ev_date = payload.event_date or date.today()

    # Load current active enrollment (if any)
    active_enr = (
        (
            await db.execute(
                select(StudentEnrollment)
                .where(
                    StudentEnrollment.school_id == ctx.school.id,
                    StudentEnrollment.student_id == student.id,
                    StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                )
                .order_by(StudentEnrollment.enrolled_on.desc())
            )
        )
        .scalars()
        .first()
    )
    from_stream_id = active_enr.stream_id if active_enr else None
    to_stream_id = payload.to_stream_id

    if to_stream_id is not None:
        exists_stream = (
            await db.execute(
                select(Stream.id).where(
                    Stream.id == to_stream_id, Stream.school_id == ctx.school.id
                )
            )
        ).first()
        if exists_stream is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Target stream not found"
            )

    if payload.event_type == LifecycleEventType.TRANSFER_OUT:
        student.status = StudentStatus.TRANSFERRED.value
        if active_enr is not None:
            active_enr.status = EnrollmentStatus.TRANSFERRED.value

    elif payload.event_type == LifecycleEventType.TRANSFER_IN:
        student.status = StudentStatus.ACTIVE.value
        if payload.external_school_name:
            student.previous_school = payload.external_school_name.strip()
        if to_stream_id is not None:
            year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
            existing_yr = (
                await db.execute(
                    select(StudentEnrollment).where(
                        StudentEnrollment.school_id == ctx.school.id,
                        StudentEnrollment.student_id == student.id,
                        StudentEnrollment.academic_year_id == year.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_yr is None:
                db.add(
                    StudentEnrollment(
                        school_id=ctx.school.id,
                        student_id=student.id,
                        academic_year_id=year.id,
                        stream_id=to_stream_id,
                        status=EnrollmentStatus.ACTIVE.value,
                        enrolled_on=ev_date,
                    )
                )
            else:
                existing_yr.stream_id = to_stream_id
                existing_yr.status = EnrollmentStatus.ACTIVE.value

    elif payload.event_type == LifecycleEventType.CLASS_REPEAT:
        student.status = StudentStatus.ACTIVE.value
        target_stream = to_stream_id or from_stream_id
        if target_stream is not None:
            year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
            existing_yr = (
                await db.execute(
                    select(StudentEnrollment).where(
                        StudentEnrollment.school_id == ctx.school.id,
                        StudentEnrollment.student_id == student.id,
                        StudentEnrollment.academic_year_id == year.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_yr is None:
                db.add(
                    StudentEnrollment(
                        school_id=ctx.school.id,
                        student_id=student.id,
                        academic_year_id=year.id,
                        stream_id=target_stream,
                        status=EnrollmentStatus.ACTIVE.value,
                        enrolled_on=ev_date,
                    )
                )
            else:
                existing_yr.stream_id = target_stream
                existing_yr.status = EnrollmentStatus.ACTIVE.value
            to_stream_id = target_stream

    elif payload.event_type == LifecycleEventType.GRADUATION:
        student.status = StudentStatus.GRADUATED.value
        student.graduation_year = payload.graduation_year or ev_date.year
        student.graduation_status = GraduationStatus.GRADUATED.value
        if active_enr is not None:
            active_enr.status = EnrollmentStatus.PROMOTED.value

    elif payload.event_type == LifecycleEventType.REINSTATEMENT:
        student.status = StudentStatus.ACTIVE.value
        if active_enr is None and to_stream_id is not None:
            year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
            db.add(
                StudentEnrollment(
                    school_id=ctx.school.id,
                    student_id=student.id,
                    academic_year_id=year.id,
                    stream_id=to_stream_id,
                    status=EnrollmentStatus.ACTIVE.value,
                    enrolled_on=ev_date,
                )
            )

    event = StudentLifecycleEvent(
        school_id=ctx.school.id,
        student_id=student.id,
        event_type=payload.event_type.value,
        event_date=ev_date,
        from_stream_id=from_stream_id,
        to_stream_id=to_stream_id,
        external_school_name=(
            payload.external_school_name.strip() if payload.external_school_name else None
        ),
        clearance_reference=(
            payload.clearance_reference.strip() if payload.clearance_reference else None
        ),
        reason=payload.reason.strip() if payload.reason else None,
        recorded_by_user_id=ctx.user.id,
    )
    db.add(event)
    await db.flush()

    events = await list_lifecycle_events(db, ctx, student.id)
    return next(e for e in events if e.id == event.id)


# --- 3. Boarding Houses & Boarding/Day Requirement Checklists ---


async def list_boarding_houses(db: AsyncSession, school_id: UUID) -> list[BoardingHouseOut]:
    houses = list(
        (
            await db.execute(
                select(BoardingHouse)
                .where(BoardingHouse.school_id == school_id)
                .order_by(BoardingHouse.name.asc())
            )
        )
        .scalars()
        .all()
    )
    occ_rows = (
        await db.execute(
            select(StudentBoardingAssignment.house_id, func.count(StudentBoardingAssignment.id))
            .where(
                StudentBoardingAssignment.school_id == school_id,
                StudentBoardingAssignment.is_active.is_(True),
            )
            .group_by(StudentBoardingAssignment.house_id)
        )
    ).all()
    occ_map = {hid: int(cnt) for hid, cnt in occ_rows}
    return [
        BoardingHouseOut(
            id=h.id,
            name=h.name,
            gender_restriction=h.gender_restriction,
            capacity=h.capacity,
            occupied_beds=occ_map.get(h.id, 0),
            patron_or_matron=h.patron_or_matron,
            is_active=h.is_active,
        )
        for h in houses
    ]


async def create_boarding_house(
    db: AsyncSession, school_id: UUID, payload: BoardingHouseCreate
) -> BoardingHouseOut:
    dup = (
        await db.execute(
            select(BoardingHouse.id).where(
                BoardingHouse.school_id == school_id,
                BoardingHouse.name == payload.name.strip(),
            )
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A boarding house with this name already exists",
        )
    house = BoardingHouse(
        school_id=school_id,
        name=payload.name.strip(),
        gender_restriction=payload.gender_restriction.lower(),
        capacity=payload.capacity,
        patron_or_matron=payload.patron_or_matron.strip() if payload.patron_or_matron else None,
        is_active=True,
    )
    db.add(house)
    await db.flush()
    return BoardingHouseOut(
        id=house.id,
        name=house.name,
        gender_restriction=house.gender_restriction,
        capacity=house.capacity,
        occupied_beds=0,
        patron_or_matron=house.patron_or_matron,
        is_active=house.is_active,
    )


async def get_student_boarding_assignment(
    db: AsyncSession, ctx: TenantContext, student_id: UUID
) -> BoardingAssignmentOut | None:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)

    row = (
        await db.execute(
            select(StudentBoardingAssignment, BoardingHouse, AcademicYear.name)
            .join(BoardingHouse, StudentBoardingAssignment.house_id == BoardingHouse.id)
            .join(AcademicYear, StudentBoardingAssignment.academic_year_id == AcademicYear.id)
            .where(
                StudentBoardingAssignment.school_id == ctx.school.id,
                StudentBoardingAssignment.student_id == student.id,
                StudentBoardingAssignment.is_active.is_(True),
            )
            .order_by(AcademicYear.start_date.desc())
        )
    ).first()
    if row is None:
        return None
    assign, house, year_name = row
    return BoardingAssignmentOut(
        id=assign.id,
        student_id=student.id,
        house_id=house.id,
        house_name=house.name,
        patron_or_matron=house.patron_or_matron,
        academic_year_id=assign.academic_year_id,
        academic_year_name=year_name,
        bed_number=assign.bed_number,
        assigned_on=assign.assigned_on,
    )


async def assign_student_boarding(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: BoardingAssignmentUpsert,
) -> BoardingAssignmentOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    house = (
        await db.execute(
            select(BoardingHouse).where(
                BoardingHouse.id == payload.house_id,
                BoardingHouse.school_id == ctx.school.id,
            )
        )
    ).scalar_one_or_none()
    if house is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Boarding house not found"
        )

    if (
        house.gender_restriction in {"male", "female"}
        and student.gender != house.gender_restriction
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{house.name} is restricted to {house.gender_restriction} boarders",
        )

    year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)

    existing = (
        await db.execute(
            select(StudentBoardingAssignment).where(
                StudentBoardingAssignment.school_id == ctx.school.id,
                StudentBoardingAssignment.student_id == student.id,
                StudentBoardingAssignment.academic_year_id == year.id,
            )
        )
    ).scalar_one_or_none()

    # Check capacity if assigning to a new house
    if existing is None or existing.house_id != house.id:
        occupied = int(
            (
                await db.execute(
                    select(func.count(StudentBoardingAssignment.id)).where(
                        StudentBoardingAssignment.school_id == ctx.school.id,
                        StudentBoardingAssignment.house_id == house.id,
                        StudentBoardingAssignment.is_active.is_(True),
                    )
                )
            ).scalar()
            or 0
        )
        if occupied >= house.capacity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{house.name} is at full capacity ({house.capacity} beds)",
            )

    # Automatically mark student as boarding when allocated a dorm bed
    student.boarding_status = BoardingStatus.BOARDING.value

    if existing is None:
        existing = StudentBoardingAssignment(
            school_id=ctx.school.id,
            student_id=student.id,
            house_id=house.id,
            academic_year_id=year.id,
            bed_number=payload.bed_number.strip() if payload.bed_number else None,
            assigned_on=date.today(),
            is_active=True,
        )
        db.add(existing)
    else:
        existing.house_id = house.id
        existing.bed_number = payload.bed_number.strip() if payload.bed_number else None
        existing.is_active = True

    await db.flush()
    return BoardingAssignmentOut(
        id=existing.id,
        student_id=student.id,
        house_id=house.id,
        house_name=house.name,
        patron_or_matron=house.patron_or_matron,
        academic_year_id=year.id,
        academic_year_name=year.name,
        bed_number=existing.bed_number,
        assigned_on=existing.assigned_on,
    )


async def list_student_checklists(
    db: AsyncSession, ctx: TenantContext, student_id: UUID
) -> list[ChecklistItemOut]:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)

    rows = list(
        (
            await db.execute(
                select(StudentRequirementChecklist)
                .where(
                    StudentRequirementChecklist.school_id == ctx.school.id,
                    StudentRequirementChecklist.student_id == student.id,
                )
                .order_by(
                    StudentRequirementChecklist.category.asc(),
                    StudentRequirementChecklist.item_name.asc(),
                )
            )
        )
        .scalars()
        .all()
    )
    return [ChecklistItemOut.model_validate(r) for r in rows]


async def create_student_checklist_item(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: ChecklistItemCreate,
) -> ChecklistItemOut:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    item = StudentRequirementChecklist(
        school_id=ctx.school.id,
        student_id=student.id,
        boarding_type=payload.boarding_type or student.boarding_status,
        category=payload.category.strip().lower(),
        item_name=payload.item_name.strip(),
        required_quantity=payload.required_quantity,
        status=payload.status.value,
        notes=payload.notes.strip() if payload.notes else None,
        updated_by_user_id=ctx.user.id,
    )
    db.add(item)
    await db.flush()
    return ChecklistItemOut.model_validate(item)


async def seed_default_student_checklist(
    db: AsyncSession, ctx: TenantContext, student_id: UUID
) -> list[ChecklistItemOut]:
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    existing_names = set(
        (
            await db.execute(
                select(StudentRequirementChecklist.item_name).where(
                    StudentRequirementChecklist.school_id == ctx.school.id,
                    StudentRequirementChecklist.student_id == student.id,
                )
            )
        )
        .scalars()
        .all()
    )
    template = (
        STANDARD_BOARDING_CHECKLIST
        if student.boarding_status == BoardingStatus.BOARDING.value
        else STANDARD_DAY_CHECKLIST
    )
    for cat, name, qty in template:
        if name in existing_names:
            continue
        db.add(
            StudentRequirementChecklist(
                school_id=ctx.school.id,
                student_id=student.id,
                boarding_type=student.boarding_status,
                category=cat,
                item_name=name,
                required_quantity=qty,
                status=ChecklistItemStatus.PENDING.value,
                updated_by_user_id=ctx.user.id,
            )
        )
    await db.flush()
    return await list_student_checklists(db, ctx, student.id)


async def update_student_checklist_item(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    item_id: UUID,
    payload: ChecklistItemUpdate,
) -> ChecklistItemOut:
    item = (
        await db.execute(
            select(StudentRequirementChecklist).where(
                StudentRequirementChecklist.id == item_id,
                StudentRequirementChecklist.student_id == student_id,
                StudentRequirementChecklist.school_id == ctx.school.id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Checklist item not found"
        )
    if payload.status is not None:
        item.status = payload.status.value
    if payload.notes is not None:
        item.notes = payload.notes.strip() or None
    item.updated_by_user_id = ctx.user.id
    await db.flush()
    return ChecklistItemOut.model_validate(item)


# --- 4. Student Immunizations (Clinic-Protected Medical Privacy) ---


async def list_student_immunizations(
    db: AsyncSession, ctx: TenantContext, student_id: UUID
) -> list[ImmunizationOut]:
    assert_can_access_medical(ctx)
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)

    from app.modules.students.compliance_service import log_medical_access

    await log_medical_access(
        db,
        ctx,
        student_id=student.id,
        action="view_immunizations",
        resource="immunizations",
    )

    rows = list(
        (
            await db.execute(
                select(StudentImmunization)
                .where(
                    StudentImmunization.school_id == ctx.school.id,
                    StudentImmunization.student_id == student.id,
                )
                .order_by(StudentImmunization.administered_date.desc())
            )
        )
        .scalars()
        .all()
    )
    uids = {r.recorded_by_user_id for r in rows if r.recorded_by_user_id}
    names = await _load_user_names(db, uids)
    return [
        ImmunizationOut(
            id=r.id,
            student_id=r.student_id,
            vaccine_name=r.vaccine_name,
            dose_label=r.dose_label,
            administered_date=r.administered_date,
            next_due_date=r.next_due_date,
            provider_or_clinic=r.provider_or_clinic,
            notes=r.notes,
            recorded_by_name=names.get(r.recorded_by_user_id) if r.recorded_by_user_id else None,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def create_student_immunization(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: ImmunizationCreate,
) -> ImmunizationOut:
    assert_can_access_medical(ctx)
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    imm = StudentImmunization(
        school_id=ctx.school.id,
        student_id=student.id,
        vaccine_name=payload.vaccine_name.strip(),
        dose_label=payload.dose_label.strip() if payload.dose_label else None,
        administered_date=payload.administered_date,
        next_due_date=payload.next_due_date,
        provider_or_clinic=payload.provider_or_clinic.strip()
        if payload.provider_or_clinic
        else None,
        notes=payload.notes.strip() if payload.notes else None,
        recorded_by_user_id=ctx.user.id,
    )
    db.add(imm)
    await db.flush()
    from app.modules.students.compliance_service import log_medical_access

    await log_medical_access(
        db,
        ctx,
        student_id=student.id,
        action="record_immunization",
        resource="immunizations",
        notes=imm.vaccine_name[:120],
    )
    return ImmunizationOut(
        id=imm.id,
        student_id=imm.student_id,
        vaccine_name=imm.vaccine_name,
        dose_label=imm.dose_label,
        administered_date=imm.administered_date,
        next_due_date=imm.next_due_date,
        provider_or_clinic=imm.provider_or_clinic,
        notes=imm.notes,
        recorded_by_name=ctx.user.full_name,
        created_at=imm.created_at,
    )


# --- 6. Matron / Boarding Master Exeats (Boarder Leave-Outs) ---


async def list_boarding_exeats(
    db: AsyncSession,
    school_id: UUID,
    *,
    exeat_status: str | None = None,
    student_id: UUID | None = None,
) -> list[BoardingExeatOut]:
    stmt = (
        select(
            BoardingExeat,
            Student.first_name,
            Student.last_name,
            Student.admission_number,
        )
        .select_from(BoardingExeat)
        .join(Student, Student.id == BoardingExeat.student_id)
        .where(BoardingExeat.school_id == school_id)
    )
    if exeat_status:
        stmt = stmt.where(BoardingExeat.status == exeat_status)
    if student_id:
        stmt = stmt.where(BoardingExeat.student_id == student_id)

    rows = (await db.execute(stmt.order_by(BoardingExeat.departure_at.desc()))).all()
    stu_ids = {r[0].student_id for r in rows}
    house_map: dict[UUID, str] = {}
    if stu_ids:
        h_rows = (
            await db.execute(
                select(StudentBoardingAssignment.student_id, BoardingHouse.name)
                .join(BoardingHouse, BoardingHouse.id == StudentBoardingAssignment.house_id)
                .where(
                    StudentBoardingAssignment.school_id == school_id,
                    StudentBoardingAssignment.student_id.in_(stu_ids),
                    StudentBoardingAssignment.is_active.is_(True),
                )
            )
        ).all()
        house_map = {sid: hname for sid, hname in h_rows}

    approver_ids = {r[0].approved_by_user_id for r in rows if r[0].approved_by_user_id}
    names = await _load_user_names(db, approver_ids)
    return [
        BoardingExeatOut(
            id=ex.id,
            student_id=ex.student_id,
            student_name=f"{fname} {lname}".strip(),
            admission_number=adm_no,
            house_name=house_map.get(ex.student_id),
            reason=ex.reason,
            destination=ex.destination,
            departure_at=ex.departure_at,
            expected_return_at=ex.expected_return_at,
            actual_return_at=ex.actual_return_at,
            escort_name=ex.escort_name,
            escort_phone=ex.escort_phone,
            status=ex.status,
            approved_by_name=names.get(ex.approved_by_user_id) if ex.approved_by_user_id else None,
            notes=ex.notes,
            created_at=ex.created_at,
        )
        for ex, fname, lname, adm_no in rows
    ]


async def create_boarding_exeat(
    db: AsyncSession,
    ctx: TenantContext,
    payload: BoardingExeatCreate,
) -> BoardingExeatOut:
    student = await _get_student_or_404(db, ctx.school.id, payload.student_id)
    if student.boarding_status != BoardingStatus.BOARDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Exeat leave-out passes apply only to boarding learners",
        )
    if payload.expected_return_at <= payload.departure_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expected return time must be after departure time",
        )
    ex = BoardingExeat(
        school_id=ctx.school.id,
        student_id=student.id,
        reason=payload.reason.strip(),
        destination=payload.destination.strip() if payload.destination else None,
        departure_at=payload.departure_at,
        expected_return_at=payload.expected_return_at,
        escort_name=payload.escort_name.strip() if payload.escort_name else None,
        escort_phone=payload.escort_phone.strip() if payload.escort_phone else None,
        status=ExeatStatus.APPROVED.value,
        approved_by_user_id=ctx.user.id,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(ex)
    await db.flush()
    items = await list_boarding_exeats(db, ctx.school.id, student_id=student.id)
    return next(i for i in items if i.id == ex.id)


async def update_boarding_exeat(
    db: AsyncSession,
    ctx: TenantContext,
    exeat_id: UUID,
    payload: BoardingExeatUpdate,
) -> BoardingExeatOut:
    ex = (
        await db.execute(
            select(BoardingExeat).where(
                BoardingExeat.school_id == ctx.school.id, BoardingExeat.id == exeat_id
            )
        )
    ).scalar_one_or_none()
    if ex is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exeat pass not found")
    ex.status = payload.status
    if payload.status == ExeatStatus.RETURNED.value:
        ex.actual_return_at = payload.actual_return_at or datetime.now(UTC)
    elif payload.actual_return_at is not None:
        ex.actual_return_at = payload.actual_return_at
    if payload.notes is not None:
        ex.notes = payload.notes.strip() or None
    await db.flush()
    items = await list_boarding_exeats(db, ctx.school.id, student_id=ex.student_id)
    return next(i for i in items if i.id == ex.id)
