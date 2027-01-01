from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, get_tenant_context, require_school_roles
from app.core.rbac import SchoolRole
from app.core.security import hash_password, is_blocked_seed_password
from app.modules.academics.calendar import evaluate_school_day
from app.modules.academics.models import (
    AcademicYear,
    GradeLevel,
    Stream,
    StreamSubject,
    Subject,
    Term,
)
from app.modules.academics.service import TEACHING_ROLES
from app.modules.auth.models import SchoolMembership, User
from app.modules.finance.models import FeeAdjustmentRequest, FeeAdjustmentStatus
from app.modules.notifications.models import Notification
from app.modules.schools.home_service import build_role_home
from app.modules.schools.models import SchoolDataRetentionPolicy
from app.modules.schools.schemas import (
    AddSchoolMemberRequest,
    AttendancePulse,
    CurrentSchoolContextOut,
    DataRetentionPolicyOut,
    DataRetentionPolicyUpdate,
    GradeDistributionItem,
    RecentStudentPreview,
    RoleHomeOut,
    SchoolMemberOut,
    SchoolOut,
    SchoolOverviewOut,
    SchoolSettingsUpdate,
    TeacherAttendancePulse,
    TodayLessonPreview,
    UpdateSchoolMemberRequest,
)
from app.modules.staff.models import LeaveStatus, StaffLeaveRequest
from app.modules.students.models import (
    AttendanceFlag,
    AttendanceFlagStatus,
    AttendanceStatus,
    BoardingStatus,
    DisciplineApprovalStatus,
    DisciplineRecord,
    Student,
    StudentAttendance,
    StudentEnrollment,
    StudentStatus,
)
from app.modules.timetables.models import (
    TeacherAttendanceStatus,
    TeacherDailyAttendance,
    TimetableSlot,
)

router = APIRouter(prefix="/schools", tags=["School (Tenant-Scoped)"])


@router.get("/current", response_model=CurrentSchoolContextOut)
async def get_current_school(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> CurrentSchoolContextOut:
    """Returns the currently selected school (from X-School-Id) and the caller's role in it."""
    return CurrentSchoolContextOut(
        school=SchoolOut.model_validate(ctx.school),
        role=ctx.role,
        is_platform_override=ctx.is_platform_override,
    )


@router.get("/home", response_model=RoleHomeOut)
async def get_role_home(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RoleHomeOut:
    """Role- and department-scoped home screen priorities and quick lists."""
    return await build_role_home(db, ctx)


@router.get("/overview", response_model=SchoolOverviewOut)
async def get_school_overview(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SchoolOverviewOut:
    """Aggregated live overview metrics, grade distribution, attendance pulse & today's schedule."""
    sid = ctx.school.id
    try:
        tz = ZoneInfo(ctx.school.timezone or "Africa/Nairobi")
    except Exception:
        tz = ZoneInfo("Africa/Nairobi")
    today_local = datetime.now(UTC).astimezone(tz).date()
    weekday = today_local.isoweekday()

    # Active Year & Term
    active_year = (
        (
            await db.execute(
                select(AcademicYear)
                .where(AcademicYear.school_id == sid)
                .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    all_terms = list(
        (
            await db.execute(
                select(Term)
                .where(Term.school_id == sid)
                .order_by(Term.is_current.desc(), Term.start_date.desc())
            )
        )
        .scalars()
        .all()
    )
    cal = evaluate_school_day(today_local, all_terms)
    active_term = cal.in_term or (all_terms[0] if all_terms else None)

    # Core counts
    active_students = list(
        (
            await db.execute(
                select(Student).where(
                    Student.school_id == sid,
                    Student.status == StudentStatus.ACTIVE.value,
                )
            )
        )
        .scalars()
        .all()
    )
    total_students = len(active_students)
    day_students = sum(1 for s in active_students if s.boarding_status == BoardingStatus.DAY.value)
    boarding_students = sum(
        1 for s in active_students if s.boarding_status == BoardingStatus.BOARDING.value
    )

    total_members = (
        await db.execute(
            select(func.count(SchoolMembership.id)).where(
                SchoolMembership.school_id == sid,
                SchoolMembership.is_active.is_(True),
            )
        )
    ).scalar_one()
    total_teachers = (
        await db.execute(
            select(func.count(SchoolMembership.id)).where(
                SchoolMembership.school_id == sid,
                SchoolMembership.is_active.is_(True),
                SchoolMembership.role.in_(TEACHING_ROLES),
            )
        )
    ).scalar_one()
    total_streams = (
        await db.execute(select(func.count(Stream.id)).where(Stream.school_id == sid))
    ).scalar_one()
    total_subjects = (
        await db.execute(select(func.count(Subject.id)).where(Subject.school_id == sid))
    ).scalar_one()

    pending_discipline_count = (
        await db.execute(
            select(func.count(DisciplineRecord.id)).where(
                DisciplineRecord.school_id == sid,
                DisciplineRecord.approval_status == DisciplineApprovalStatus.PENDING_APPROVAL.value,
            )
        )
    ).scalar_one()
    open_attendance_flags_count = (
        await db.execute(
            select(func.count(AttendanceFlag.id)).where(
                AttendanceFlag.school_id == sid,
                AttendanceFlag.status == AttendanceFlagStatus.OPEN.value,
            )
        )
    ).scalar_one()
    pending_leave_requests_count = (
        await db.execute(
            select(func.count(StaffLeaveRequest.id)).where(
                StaffLeaveRequest.school_id == sid,
                StaffLeaveRequest.status == LeaveStatus.PENDING.value,
            )
        )
    ).scalar_one()
    pending_fee_adjustments_count = (
        await db.execute(
            select(func.count(FeeAdjustmentRequest.id)).where(
                FeeAdjustmentRequest.school_id == sid,
                FeeAdjustmentRequest.status == FeeAdjustmentStatus.PENDING.value,
            )
        )
    ).scalar_one()
    unread_notifications_count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.school_id == sid,
                Notification.recipient_user_id == ctx.user.id,
                Notification.is_read.is_(False),
            )
        )
    ).scalar_one()

    # Grade distribution (streams + active enrolled students per grade)
    grades = list(
        (
            await db.execute(
                select(GradeLevel)
                .where(GradeLevel.school_id == sid)
                .order_by(GradeLevel.level_order.asc())
            )
        )
        .scalars()
        .all()
    )
    stream_rows = (
        await db.execute(select(Stream.id, Stream.grade_level_id).where(Stream.school_id == sid))
    ).all()
    stream_count_by_grade: dict = {}
    stream_to_grade: dict = {}
    for st_id, g_id in stream_rows:
        stream_count_by_grade[g_id] = stream_count_by_grade.get(g_id, 0) + 1
        stream_to_grade[st_id] = g_id

    enr_stmt = select(StudentEnrollment.student_id, StudentEnrollment.stream_id).where(
        StudentEnrollment.school_id == sid
    )
    if active_year is not None:
        enr_stmt = enr_stmt.where(StudentEnrollment.academic_year_id == active_year.id)
    enr_rows = (await db.execute(enr_stmt)).all()
    student_count_by_grade: dict = {}
    student_stream_map: dict = {}
    for stu_id, st_id in enr_rows:
        g_id = stream_to_grade.get(st_id)
        if g_id is not None:
            student_count_by_grade[g_id] = student_count_by_grade.get(g_id, 0) + 1
        student_stream_map[stu_id] = st_id

    grade_distribution = [
        GradeDistributionItem(
            grade_id=g.id,
            grade_name=g.name,
            grade_code=g.code,
            stream_count=stream_count_by_grade.get(g.id, 0),
            student_count=student_count_by_grade.get(g.id, 0),
        )
        for g in grades
    ]

    # Today's Student Attendance Pulse (respects school calendar — 0 missing on holidays/weekends)
    stu_att_rows: list[str] = []
    missing_roll_call_streams_count = 0
    if cal.is_school_day:
        stu_att_rows = list(
            (
                await db.execute(
                    select(StudentAttendance.status).where(
                        StudentAttendance.school_id == sid,
                        StudentAttendance.attendance_date == today_local,
                    )
                )
            )
            .scalars()
            .all()
        )
        enrolled_stream_ids = {st_id for _stu, st_id in enr_rows}
        marked_stream_ids = set(
            (
                await db.execute(
                    select(StudentAttendance.stream_id)
                    .distinct()
                    .where(
                        StudentAttendance.school_id == sid,
                        StudentAttendance.attendance_date == today_local,
                    )
                )
            )
            .scalars()
            .all()
        )
        missing_roll_call_streams_count = len(enrolled_stream_ids - marked_stream_ids)

    sa_counts = {s.value: 0 for s in AttendanceStatus}
    for st in stu_att_rows:
        if st in sa_counts:
            sa_counts[st] += 1
    sa_total = len(stu_att_rows)
    sa_present_like = (
        sa_counts[AttendanceStatus.PRESENT.value] + sa_counts[AttendanceStatus.LATE.value]
    )
    sa_rate = round((sa_present_like / sa_total) * 100) if sa_total > 0 else 0

    # Today's Teacher Attendance Pulse
    t_att_rows = list(
        (
            await db.execute(
                select(TeacherDailyAttendance.status).where(
                    TeacherDailyAttendance.school_id == sid,
                    TeacherDailyAttendance.attendance_date == today_local,
                )
            )
        )
        .scalars()
        .all()
    )
    ta_counts = {s.value: 0 for s in TeacherAttendanceStatus}
    for st in t_att_rows:
        if st in ta_counts:
            ta_counts[st] += 1

    # Today's Timetable Preview (only on active school days)
    today_lessons: list[TodayLessonPreview] = []
    if cal.is_school_day and cal.in_term is not None:
        member_names = {
            mid: name
            for mid, name in (
                await db.execute(
                    select(SchoolMembership.id, User.full_name)
                    .join(User, SchoolMembership.user_id == User.id)
                    .where(SchoolMembership.school_id == sid)
                )
            ).all()
        }
        slot_rows = (
            await db.execute(
                select(TimetableSlot, StreamSubject, Stream, GradeLevel, Subject)
                .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
                .join(Stream, StreamSubject.stream_id == Stream.id)
                .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
                .join(Subject, StreamSubject.subject_id == Subject.id)
                .where(
                    TimetableSlot.school_id == sid,
                    TimetableSlot.term_id == cal.in_term.id,
                    TimetableSlot.day_of_week == weekday,
                )
                .order_by(TimetableSlot.start_time.asc())
                .limit(6)
            )
        ).all()
        today_lessons = [
            TodayLessonPreview(
                slot_id=slot.id,
                start_time=slot.start_time.strftime("%H:%M"),
                end_time=slot.end_time.strftime("%H:%M"),
                subject_name=subject.name,
                subject_code=subject.code,
                stream_label=f"{grade.name} {stream.name}",
                teacher_name=(
                    member_names.get(ss.teacher_membership_id) if ss.teacher_membership_id else None
                ),
                room=slot.room,
            )
            for slot, ss, stream, grade, subject in slot_rows
        ]

    # Recently Admitted Students (only for staff roles to protect guardian/student privacy)
    recent_students: list[RecentStudentPreview] = []
    if ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
        SchoolRole.TEACHER,
        SchoolRole.BURSAR,
        SchoolRole.LIBRARIAN,
    }:
        stream_labels = {
            st.id: f"{g.name} {st.name}"
            for st, g in (
                await db.execute(
                    select(Stream, GradeLevel)
                    .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
                    .where(Stream.school_id == sid)
                )
            ).all()
        }
        recent_rows = list(
            (
                await db.execute(
                    select(Student)
                    .where(Student.school_id == sid)
                    .order_by(Student.created_at.desc())
                    .limit(5)
                )
            )
            .scalars()
            .all()
        )
        recent_students = [
            RecentStudentPreview(
                id=s.id,
                admission_number=s.admission_number,
                full_name=s.full_name,
                boarding_status=s.boarding_status,
                stream_label=stream_labels.get(student_stream_map.get(s.id)),
            )
            for s in recent_rows
        ]

    return SchoolOverviewOut(
        school=SchoolOut.model_validate(ctx.school),
        role=ctx.role,
        active_year_name=active_year.name if active_year else None,
        active_term_name=(
            cal.in_term.name if cal.in_term else (active_term.name if active_term else None)
        ),
        is_school_day=cal.is_school_day,
        calendar_status_label=cal.status_label,
        missing_roll_call_streams_count=missing_roll_call_streams_count,
        pending_leave_requests_count=pending_leave_requests_count,
        pending_fee_adjustments_count=pending_fee_adjustments_count,
        total_students=total_students,
        day_students=day_students,
        boarding_students=boarding_students,
        total_teachers=total_teachers,
        total_members=total_members,
        total_streams=total_streams,
        total_subjects=total_subjects,
        pending_discipline_count=pending_discipline_count,
        open_attendance_flags_count=open_attendance_flags_count,
        unread_notifications_count=unread_notifications_count,
        grade_distribution=grade_distribution,
        student_attendance_today=AttendancePulse(
            present=sa_counts[AttendanceStatus.PRESENT.value],
            absent=sa_counts[AttendanceStatus.ABSENT.value],
            late=sa_counts[AttendanceStatus.LATE.value],
            excused=sa_counts[AttendanceStatus.EXCUSED.value],
            total_marked=sa_total,
            rate_percent=sa_rate,
        ),
        teacher_attendance_today=TeacherAttendancePulse(
            present=ta_counts[TeacherAttendanceStatus.PRESENT.value],
            late=ta_counts[TeacherAttendanceStatus.LATE.value],
            absent=ta_counts[TeacherAttendanceStatus.ABSENT.value],
            on_leave=ta_counts[TeacherAttendanceStatus.ON_LEAVE.value],
            total_teachers=total_teachers,
        ),
        today_lessons=today_lessons,
        recent_students=recent_students,
    )


@router.patch("/settings", response_model=SchoolOut)
async def update_school_settings(
    payload: SchoolSettingsUpdate,
    ctx: Annotated[
        TenantContext,
        Depends(require_school_roles(SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SchoolOut:
    """Update per-school operational settings such as lesson reminder lead time."""
    next_settings = dict(ctx.school.settings or {})
    if payload.lesson_reminder_lead_minutes is not None:
        next_settings["lesson_reminder_lead_minutes"] = payload.lesson_reminder_lead_minutes
    if payload.notify_students_on_lessons is not None:
        next_settings["notify_students_on_lessons"] = payload.notify_students_on_lessons
    ctx.school.settings = next_settings
    await db.flush()
    return SchoolOut.model_validate(ctx.school)


@router.get("/members", response_model=list[SchoolMemberOut])
async def list_school_members(
    ctx: Annotated[
        TenantContext,
        Depends(require_school_roles(SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SchoolMemberOut]:
    """Lists all members belonging to the currently active school."""
    stmt = (
        select(SchoolMembership, User)
        .join(User, SchoolMembership.user_id == User.id)
        .where(SchoolMembership.school_id == ctx.school.id)
        .order_by(User.full_name.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        SchoolMemberOut(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=user.full_name,
            role=SchoolRole(membership.role),
            extra_roles=[
                SchoolRole(r)
                for r in (membership.extra_roles_json or [])
                if r in {sr.value for sr in SchoolRole}
            ],
            duties=list(membership.duties_json or []),
            staff_number=membership.staff_number,
            department=membership.department,
            is_active=membership.is_active and user.is_active,
        )
        for membership, user in rows
    ]


CONFIDENTIAL_GOVERNANCE_ROLES = {SchoolRole.PRINCIPAL, SchoolRole.BOM_CHAIR}


async def _assert_can_assign_governance_role(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    target_user: User | None,
    target_email: str,
    requested_role: SchoolRole,
) -> None:
    """
    Prevent privilege escalation into confidential governance roles (`principal`, `bom_chair`):
    1. No user (`school_admin` or `platform_admin`) may self-grant `principal` or `bom_chair`.
    2. Platform Admin accounts may never be assigned `principal` or `bom_chair` in any school.
    3. Once a school already has an active holder of `principal` or `bom_chair`, a `school_admin`
       or `platform_admin` cannot appoint a second one or take over the role; only an active
       `bom_chair` or `principal` may update governance appointments.
    """
    if requested_role not in CONFIDENTIAL_GOVERNANCE_ROLES:
        return

    if target_email == ctx.user.email.lower() or (
        target_user is not None and target_user.id == ctx.user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Cannot self-assign or self-promote to confidential governance role "
                f"'{requested_role.value}'"
            ),
        )

    if target_user is not None and target_user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Platform administrators cannot be assigned the '{requested_role.value}' role"
            ),
        )

    caller_is_governance = (
        ctx.role in CONFIDENTIAL_GOVERNANCE_ROLES
        and not ctx.is_platform_override
        and not ctx.user.is_platform_admin
    )
    if not caller_is_governance:
        existing_holder = (
            await db.execute(
                select(SchoolMembership.id).where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.role == requested_role.value,
                    SchoolMembership.is_active.is_(True),
                )
            )
        ).first()
        if existing_holder is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"An active '{requested_role.value}' already exists for this school. "
                    "Only the Headmaster or BoM Chair may change governance appointments."
                ),
            )


@router.post("/members", response_model=SchoolMemberOut, status_code=status.HTTP_201_CREATED)
async def add_school_member(
    payload: AddSchoolMemberRequest,
    ctx: Annotated[
        TenantContext,
        Depends(
            require_school_roles(
                SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.BOM_CHAIR
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SchoolMemberOut:
    """
    Adds a user to the currently active school.
    If the user already has a SmartSkuli account (e.g. parent/teacher at another school),
    links them to this school cleanly without creating duplicate global accounts.
    """
    if is_blocked_seed_password(payload.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Default development/seed passwords are not allowed in production",
        )

    normalized_email = payload.email.strip().lower()
    user_res = await db.execute(select(User).where(User.email == normalized_email))
    user = user_res.scalar_one_or_none()

    await _assert_can_assign_governance_role(
        db,
        ctx=ctx,
        target_user=user,
        target_email=normalized_email,
        requested_role=payload.role,
    )
    cleaned_extra = [r for r in dict.fromkeys(payload.extra_roles) if r != payload.role]
    for er in cleaned_extra:
        if er in CONFIDENTIAL_GOVERNANCE_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Confidential governance role '{er.value}' cannot be added as an extra role"
                ),
            )
    cleaned_duties = [d.value for d in dict.fromkeys(payload.duties)]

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

    existing_mem = (
        await db.execute(
            select(SchoolMembership).where(
                SchoolMembership.school_id == ctx.school.id,
                SchoolMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()

    if existing_mem is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this school",
        )

    staff_number: str | None = None
    if payload.staff_number and payload.staff_number.strip():
        staff_number = payload.staff_number.strip().upper()
        dup_staff = (
            await db.execute(
                select(SchoolMembership.id).where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.staff_number == staff_number,
                )
            )
        ).first()
        if dup_staff is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Teacher/Staff number '{staff_number}' is already in use in this school",
            )
    elif payload.role.value in TEACHING_ROLES or payload.role == SchoolRole.NON_TEACHING_STAFF:
        # Auto-assign sequential Teacher Number (T-001+) or Non-Teaching Staff Number (NT-001+)
        prefix = "NT" if payload.role == SchoolRole.NON_TEACHING_STAFF else "T"
        existing_nums = set(
            (
                await db.execute(
                    select(SchoolMembership.staff_number).where(
                        SchoolMembership.school_id == ctx.school.id,
                        SchoolMembership.staff_number.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        seq = 1
        while f"{prefix}-{seq:03d}" in existing_nums:
            seq += 1
        staff_number = f"{prefix}-{seq:03d}"

    membership = SchoolMembership(
        school_id=ctx.school.id,
        user_id=user.id,
        role=payload.role.value,
        extra_roles_json=[r.value for r in cleaned_extra],
        duties_json=cleaned_duties,
        staff_number=staff_number,
        department=payload.department.value if payload.department else None,
        is_active=True,
    )
    db.add(membership)
    await db.flush()

    return SchoolMemberOut(
        membership_id=membership.id,
        user_id=user.id,
        email=user.email,
        phone=user.phone,
        full_name=user.full_name,
        role=SchoolRole(membership.role),
        extra_roles=cleaned_extra,
        duties=cleaned_duties,
        staff_number=membership.staff_number,
        department=membership.department,
        is_active=membership.is_active and user.is_active,
    )


@router.patch("/members/{membership_id}", response_model=SchoolMemberOut)
async def update_school_member(
    membership_id: UUID,
    payload: UpdateSchoolMemberRequest,
    ctx: Annotated[
        TenantContext,
        Depends(
            require_school_roles(
                SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.BOM_CHAIR
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SchoolMemberOut:
    """Update a school member's role, department, staff number, or active status."""
    row = (
        await db.execute(
            select(SchoolMembership, User)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.school_id == ctx.school.id,
                SchoolMembership.id == membership_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School member not found")
    membership, user = row

    if payload.role is not None and payload.role.value != membership.role:
        await _assert_can_assign_governance_role(
            db,
            ctx=ctx,
            target_user=user,
            target_email=user.email.lower(),
            requested_role=payload.role,
        )
        membership.role = payload.role.value

    if payload.extra_roles is not None:
        cleaned_extra = [
            r for r in dict.fromkeys(payload.extra_roles) if r.value != membership.role
        ]
        for er in cleaned_extra:
            if er in CONFIDENTIAL_GOVERNANCE_ROLES:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"Governance role '{er.value}' cannot be added as an extra role"
                    ),
                )
        membership.extra_roles_json = [r.value for r in cleaned_extra]

    if payload.duties is not None:
        membership.duties_json = [d.value for d in dict.fromkeys(payload.duties)]

    if payload.department is not None:
        membership.department = payload.department.value
    if payload.staff_number is not None:
        cleaned = payload.staff_number.strip().upper() or None
        membership.staff_number = cleaned
    if payload.is_active is not None:
        membership.is_active = payload.is_active

    await db.flush()
    return SchoolMemberOut(
        membership_id=membership.id,
        user_id=user.id,
        email=user.email,
        phone=user.phone,
        full_name=user.full_name,
        role=SchoolRole(membership.role),
        extra_roles=[
            SchoolRole(r)
            for r in (membership.extra_roles_json or [])
            if r in {sr.value for sr in SchoolRole}
        ],
        duties=list(membership.duties_json or []),
        staff_number=membership.staff_number,
        department=membership.department,
        is_active=membership.is_active and user.is_active,
    )


@router.get("/compliance/retention", response_model=DataRetentionPolicyOut)
async def get_data_retention_policy(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataRetentionPolicyOut:
    """View school's Kenya ODPC children's data retention schedule and DPO contact."""
    rec = (
        await db.execute(
            select(SchoolDataRetentionPolicy).where(
                SchoolDataRetentionPolicy.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        return DataRetentionPolicyOut(
            child_data_safeguards_note=(
                "Child learner records are processed strictly under Kenya Data Protection Act "
                "(ODPC Guidance Note on Children's Data) with verified guardian consent and "
                "immutable medical access logging."
            )
        )
    return DataRetentionPolicyOut(
        academic_records_years=rec.academic_records_years,
        medical_records_years=rec.medical_records_years,
        discipline_records_years=rec.discipline_records_years,
        finance_records_years=rec.finance_records_years,
        admissions_inquiries_years=rec.admissions_inquiries_years,
        inactive_guardian_years=rec.inactive_guardian_years,
        dpo_name=rec.dpo_name,
        dpo_email=rec.dpo_email,
        odpc_registration_number=rec.odpc_registration_number,
        child_data_safeguards_note=rec.child_data_safeguards_note,
        last_reviewed_at=rec.last_reviewed_at,
    )


@router.put("/compliance/retention", response_model=DataRetentionPolicyOut)
async def upsert_data_retention_policy(
    payload: DataRetentionPolicyUpdate,
    ctx: Annotated[
        TenantContext,
        Depends(require_school_roles(SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataRetentionPolicyOut:
    """Update school's ODPC data retention periods & Data Protection Officer (DPO) metadata."""
    rec = (
        await db.execute(
            select(SchoolDataRetentionPolicy).where(
                SchoolDataRetentionPolicy.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if rec is None:
        rec = SchoolDataRetentionPolicy(
            school_id=ctx.school.id,
            academic_records_years=payload.academic_records_years,
            medical_records_years=payload.medical_records_years,
            discipline_records_years=payload.discipline_records_years,
            finance_records_years=payload.finance_records_years,
            admissions_inquiries_years=payload.admissions_inquiries_years,
            inactive_guardian_years=payload.inactive_guardian_years,
            dpo_name=payload.dpo_name.strip() if payload.dpo_name else None,
            dpo_email=str(payload.dpo_email).strip().lower() if payload.dpo_email else None,
            odpc_registration_number=(
                payload.odpc_registration_number.strip()
                if payload.odpc_registration_number
                else None
            ),
            child_data_safeguards_note=(
                payload.child_data_safeguards_note.strip()
                if payload.child_data_safeguards_note
                else None
            ),
            last_reviewed_at=now,
            updated_by_user_id=ctx.user.id,
        )
        db.add(rec)
    else:
        rec.academic_records_years = payload.academic_records_years
        rec.medical_records_years = payload.medical_records_years
        rec.discipline_records_years = payload.discipline_records_years
        rec.finance_records_years = payload.finance_records_years
        rec.admissions_inquiries_years = payload.admissions_inquiries_years
        rec.inactive_guardian_years = payload.inactive_guardian_years
        rec.dpo_name = payload.dpo_name.strip() if payload.dpo_name else None
        rec.dpo_email = str(payload.dpo_email).strip().lower() if payload.dpo_email else None
        rec.odpc_registration_number = (
            payload.odpc_registration_number.strip() if payload.odpc_registration_number else None
        )
        rec.child_data_safeguards_note = (
            payload.child_data_safeguards_note.strip()
            if payload.child_data_safeguards_note
            else None
        )
        rec.last_reviewed_at = now
        rec.updated_by_user_id = ctx.user.id

    await db.flush()
    return DataRetentionPolicyOut(
        academic_records_years=rec.academic_records_years,
        medical_records_years=rec.medical_records_years,
        discipline_records_years=rec.discipline_records_years,
        finance_records_years=rec.finance_records_years,
        admissions_inquiries_years=rec.admissions_inquiries_years,
        inactive_guardian_years=rec.inactive_guardian_years,
        dpo_name=rec.dpo_name,
        dpo_email=rec.dpo_email,
        odpc_registration_number=rec.odpc_registration_number,
        child_data_safeguards_note=rec.child_data_safeguards_note,
        last_reviewed_at=rec.last_reviewed_at,
    )
