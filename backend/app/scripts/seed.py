"""
Idempotent local development seeder for SmartSkuli with realistic Kenyan demo data.

Run with:
    cd backend && ~/.local/bin/uv run python -m app.scripts.seed

Demo accounts created:
- Platform SuperAdmin:  admin@smartskuli.com / ChangeMe123!
- School Admin / Multi: demo@smartskuli.com / DemoPass123! (Admin Greenhills, Teacher St. Joseph's)
- Class Teacher:        teacher@smartskuli.com / Teacher123! (or phone +254722100200)
- Parent (Phone/Email): parent@smartskuli.com / Parent123! (or phone +254712345678 / 0712345678)
"""

import asyncio
import base64
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_factory, set_postgres_rls_context
from app.core.rbac import CurriculumPreset, SchoolRole, StaffDepartment, StaffDuty
from app.core.security import hash_password
from app.modules.academics.calendar import last_n_in_term_school_days
from app.modules.academics.models import (
    AcademicYear,
    GradeLevel,
    Stream,
    StreamSubject,
    Subject,
    Term,
)
from app.modules.academics.presets import bootstrap_curriculum_preset
from app.modules.auth.models import SchoolMembership, User
from app.modules.grading.models import (
    ExamCycle,
    ExamCycleType,
    ExamMark,
    TermReportRemark,
)
from app.modules.grading.presets import evaluate_percentage
from app.modules.grading.service import ensure_default_grading_scheme
from app.modules.learning.models import (
    CatAssessment,
    CatAssessmentType,
    CatQuestion,
    CatSubmission,
    ContentVisibility,
    LearningResource,
    QuestionType,
    ResourceType,
    SubmissionStatus,
)
from app.modules.notifications.models import (
    DeliveryStatus,
    NotificationCategory,
    WhatsAppMessageLog,
)
from app.modules.schools.models import School
from app.modules.students.models import (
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
from app.modules.timetables.generator import generate_random_timetable
from app.modules.timetables.models import TimetableSlot
from app.modules.timetables.schemas import TimetableGenerateRequest


def _passport_svg_data_url(
    initials: str,
    *,
    bg: str,
    shirt: str,
    skin: str,
    hair: str,
    female: bool,
) -> str:
    """Generate a crisp, offline-friendly editorial passport portrait SVG data URL."""
    hair_shape = (
        f'<path d="M58 64 C58 34, 142 34, 142 64 L146 106 C136 96, 128 92, 124 88 '
        f'L76 88 C72 92, 64 96, 54 106 Z" fill="{hair}"/>'
        if female
        else f'<path d="M62 66 C62 36, 138 36, 138 66 C130 52, 70 52, 62 66 Z" fill="{hair}"/>'
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 220" width="200" height="220">'
        f'<rect width="200" height="220" fill="{bg}"/>'
        # Subtle passport studio light gradient
        '<circle cx="100" cy="78" r="78" fill="#FFFFFF" fill-opacity="0.35"/>'
        # Shoulders / uniform blazer
        f'<path d="M26 220 C32 164, 62 146, 100 146 C138 146, 168 164, 174 220 Z" fill="{shirt}"/>'
        # Crisp white collar + school tie
        '<path d="M80 146 L100 174 L120 146 Z" fill="#FFFFFF"/>'
        '<path d="M96 158 L104 158 L107 196 L100 206 L93 196 Z" fill="#EA580C"/>'
        # Neck & Head
        f'<rect x="88" y="120" width="24" height="32" rx="10" fill="{skin}"/>'
        f"{hair_shape}"
        f'<ellipse cx="100" cy="86" rx="34" ry="40" fill="{skin}"/>'
        # Subtle facial features
        '<circle cx="88" cy="84" r="3" fill="#1F1916"/>'
        '<circle cx="112" cy="84" r="3" fill="#1F1916"/>'
        '<path d="M90 103 Q100 111 110 103" stroke="#3D261D" stroke-width="2.5" '
        'fill="none" stroke-linecap="round"/>'
        # Small corner initials watermark
        '<rect x="148" y="12" width="40" height="22" rx="6" fill="#FFFFFF" fill-opacity="0.88"/>'
        f'<text x="168" y="27" text-anchor="middle" font-family="sans-serif" font-size="11" '
        f'font-weight="700" fill="#9A3412">{initials}</text>'
        "</svg>"
    )
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


async def _get_or_create_user(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    phone: str | None = None,
    is_platform_admin: bool = False,
) -> User:
    normalized = email.strip().lower()
    user = (await db.execute(select(User).where(User.email == normalized))).scalar_one_or_none()
    if user is None:
        user = User(
            email=normalized,
            phone=phone,
            full_name=full_name,
            password_hash=hash_password(password),
            is_platform_admin=is_platform_admin,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        print(f"[seed] Created User: {normalized} (phone={phone or '-'})")
    elif phone and not user.phone:
        user.phone = phone
    return user


async def _ensure_membership(
    db: AsyncSession,
    *,
    school: School,
    user: User,
    role: SchoolRole,
    staff_number: str | None = None,
) -> SchoolMembership:
    mem = (
        await db.execute(
            select(SchoolMembership).where(
                SchoolMembership.school_id == school.id,
                SchoolMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        mem = SchoolMembership(
            school_id=school.id,
            user_id=user.id,
            role=role.value,
            staff_number=staff_number,
            is_active=True,
        )
        db.add(mem)
        await db.flush()
    elif staff_number and not mem.staff_number:
        mem.staff_number = staff_number
    return mem


async def _seed_school_demo_records(
    db: AsyncSession,
    school: School,
    *,
    teachers: dict[str, SchoolMembership],
    parents: dict[str, tuple[User, SchoolMembership]],
    students_spec: list[dict],
) -> None:
    year = (
        (
            await db.execute(
                select(AcademicYear)
                .where(AcademicYear.school_id == school.id)
                .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    term = (
        (
            await db.execute(
                select(Term)
                .where(Term.school_id == school.id)
                .order_by(Term.is_current.desc(), Term.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    if year is None or term is None:
        return

    grades = {
        g.code: g
        for g in (await db.execute(select(GradeLevel).where(GradeLevel.school_id == school.id)))
        .scalars()
        .all()
    }
    streams_by_grade_code: dict[str, Stream] = {}
    for g_code, g in grades.items():
        st = (
            (
                await db.execute(
                    select(Stream).where(
                        Stream.school_id == school.id,
                        Stream.grade_level_id == g.id,
                    )
                )
            )
            .scalars()
            .first()
        )
        if st is not None:
            streams_by_grade_code[g_code] = st

    subjects = {
        s.code: s
        for s in (await db.execute(select(Subject).where(Subject.school_id == school.id)))
        .scalars()
        .all()
    }

    # Assign class teachers to key streams & allocate stream subjects + timetable slots
    teacher_list = list(teachers.values())
    for idx, (_g_code, st) in enumerate(streams_by_grade_code.items()):
        if st.class_teacher_membership_id is None and teacher_list:
            st.class_teacher_membership_id = teacher_list[idx % len(teacher_list)].id

    await db.flush()

    # Allocate all subjects to streams that will hold students, and create sample timetable slots
    target_grade_codes = {spec["grade_code"] for spec in students_spec}
    stream_subject_map: dict[tuple[str, str], StreamSubject] = {}
    for g_code in target_grade_codes:
        st = streams_by_grade_code.get(g_code)
        if st is None:
            continue
        for s_idx, (subj_code, subj) in enumerate(subjects.items()):
            ss = (
                await db.execute(
                    select(StreamSubject).where(
                        StreamSubject.school_id == school.id,
                        StreamSubject.academic_year_id == year.id,
                        StreamSubject.stream_id == st.id,
                        StreamSubject.subject_id == subj.id,
                    )
                )
            ).scalar_one_or_none()
            if ss is None:
                ss = StreamSubject(
                    school_id=school.id,
                    academic_year_id=year.id,
                    stream_id=st.id,
                    subject_id=subj.id,
                    teacher_membership_id=teacher_list[s_idx % len(teacher_list)].id
                    if teacher_list
                    else None,
                )
                db.add(ss)
                await db.flush()
            stream_subject_map[(g_code, subj_code)] = ss

    # Seed a realistic MOE/KICD non-repetitive weekly timetable using the real generator!
    today = date.today()
    first_grade = next(iter(target_grade_codes))
    first_stream = streams_by_grade_code.get(first_grade)
    if first_stream is not None:
        existing_term_slots = list(
            (
                await db.execute(
                    select(TimetableSlot).where(
                        TimetableSlot.school_id == school.id,
                        TimetableSlot.term_id == term.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        # Replace legacy naive repetitive slots (notes is None) or seed if empty
        has_legacy_repetitive = any(s.notes is None for s in existing_term_slots)
        if not existing_term_slots or has_legacy_repetitive:
            if has_legacy_repetitive:
                await db.execute(
                    delete(TimetableSlot).where(
                        TimetableSlot.school_id == school.id,
                        TimetableSlot.term_id == term.id,
                    )
                )
                await db.flush()
            morning_ids = [subjects[c].id for c in ("MATH", "ENG", "SCI", "PHYS") if c in subjects]
            practical_ids = [
                subjects[c].id for c in ("SCI", "CHEM", "AGRI", "PRETECH") if c in subjects
            ]
            await generate_random_timetable(
                db,
                school.id,
                TimetableGenerateRequest(
                    term_id=term.id,
                    stream_ids=[first_stream.id],
                    include_saturday=False,
                    include_assembly=True,
                    day_start=time(8, 20),
                    lesson_duration_minutes=40,
                    periods_per_day=8,
                    short_break_after_period=2,
                    short_break_minutes=10,
                    second_break_after_period=4,
                    second_break_minutes=30,
                    lunch_after_period=6,
                    lunch_minutes=60,
                    default_lessons_per_subject=4,
                    max_lessons_per_subject_per_day=1,
                    avoid_back_to_back_same_subject=True,
                    avoid_similar_subjects_adjacent=True,
                    avoid_repetitive_days=True,
                    morning_priority_subject_ids=morning_ids,
                    practical_double_subject_ids=practical_ids[:1],
                    max_teacher_consecutive_lessons=3,
                    max_teacher_lessons_per_day=6,
                    replace_existing=True,
                ),
            )
    await db.flush()

    peter_mem = teachers["peter"]
    peter_user_id = peter_mem.user_id

    # Seed Students + Photos + Enrollments + Guardians + Exemptions + Grades + Records + Messages
    for spec in students_spec:
        adm = spec["adm_no"]
        student = (
            await db.execute(
                select(Student).where(
                    Student.school_id == school.id,
                    Student.admission_number == adm,
                )
            )
        ).scalar_one_or_none()

        if student is None:
            student = Student(
                school_id=school.id,
                user_id=None,
                admission_number=adm,
                nemis_upi=spec["upi"],
                first_name=spec["first"],
                last_name=spec["last"],
                date_of_birth=spec["dob"],
                gender=spec["gender"].value,
                admission_date=date(year.start_date.year, 1, 12),
                status=StudentStatus.ACTIVE.value,
                boarding_status=spec["boarding"].value,
                home_address=spec["address"],
                previous_school=spec.get("prev_school"),
                photo_url=None,
            )
            db.add(student)
            await db.flush()
        elif student.photo_url and student.photo_url.startswith("data:image/svg+xml"):
            # Clear old synthetic cartoon SVG avatars so UI shows clean initials or real photos
            student.photo_url = None

        # Enrollment
        stream = streams_by_grade_code.get(spec["grade_code"])
        if stream is not None:
            enr = (
                await db.execute(
                    select(StudentEnrollment).where(
                        StudentEnrollment.school_id == school.id,
                        StudentEnrollment.student_id == student.id,
                        StudentEnrollment.academic_year_id == year.id,
                    )
                )
            ).scalar_one_or_none()
            if enr is None:
                db.add(
                    StudentEnrollment(
                        school_id=school.id,
                        student_id=student.id,
                        academic_year_id=year.id,
                        stream_id=stream.id,
                        status=EnrollmentStatus.ACTIVE.value,
                        enrolled_on=date(year.start_date.year, 1, 12),
                    )
                )

        # Guardian Link
        parent_key = spec.get("parent")
        if parent_key and parent_key in parents:
            p_user, p_mem = parents[parent_key]
            g_link = (
                await db.execute(
                    select(StudentGuardian).where(
                        StudentGuardian.school_id == school.id,
                        StudentGuardian.student_id == student.id,
                        StudentGuardian.guardian_membership_id == p_mem.id,
                    )
                )
            ).scalar_one_or_none()
            if g_link is None:
                db.add(
                    StudentGuardian(
                        school_id=school.id,
                        student_id=student.id,
                        guardian_membership_id=p_mem.id,
                        relationship_type=spec.get("rel", GuardianRelationship.MOTHER).value,
                        is_primary=True,
                        can_pickup=True,
                        receives_notifications=True,
                    )
                )

        # Subject Opt-Outs (default is ALL subjects; only exempted ones are stored)
        for exempt_code, reason in spec.get("exemptions", []):
            subj = subjects.get(exempt_code)
            if subj is None:
                continue
            ex = (
                await db.execute(
                    select(StudentSubjectExemption).where(
                        StudentSubjectExemption.school_id == school.id,
                        StudentSubjectExemption.student_id == student.id,
                        StudentSubjectExemption.academic_year_id == year.id,
                        StudentSubjectExemption.subject_id == subj.id,
                    )
                )
            ).scalar_one_or_none()
            if ex is None:
                db.add(
                    StudentSubjectExemption(
                        school_id=school.id,
                        student_id=student.id,
                        academic_year_id=year.id,
                        subject_id=subj.id,
                        reason=reason,
                        recorded_by_user_id=peter_user_id,
                    )
                )

        # Posted Subject Grades (CAT 1 + Mid-Term)
        for subj_code, assessment_name, score_val, grade_lbl, remarks in spec.get("scores", []):
            subj = subjects.get(subj_code)
            if subj is None:
                continue
            sc = (
                await db.execute(
                    select(StudentSubjectScore).where(
                        StudentSubjectScore.school_id == school.id,
                        StudentSubjectScore.student_id == student.id,
                        StudentSubjectScore.term_id == term.id,
                        StudentSubjectScore.subject_id == subj.id,
                        StudentSubjectScore.assessment_name == assessment_name,
                    )
                )
            ).scalar_one_or_none()
            if sc is None:
                db.add(
                    StudentSubjectScore(
                        school_id=school.id,
                        student_id=student.id,
                        academic_year_id=year.id,
                        term_id=term.id,
                        subject_id=subj.id,
                        assessment_name=assessment_name,
                        score=Decimal(str(score_val)),
                        max_score=Decimal("100"),
                        grade_label=grade_lbl,
                        remarks=remarks,
                        recorded_by_user_id=peter_user_id,
                    )
                )

        # Medical Profile & Clinic Visit
        if spec.get("medical"):
            med_info = spec["medical"]
            med = (
                await db.execute(
                    select(StudentMedicalProfile).where(
                        StudentMedicalProfile.school_id == school.id,
                        StudentMedicalProfile.student_id == student.id,
                    )
                )
            ).scalar_one_or_none()
            if med is None:
                db.add(
                    StudentMedicalProfile(
                        school_id=school.id,
                        student_id=student.id,
                        blood_group=med_info.get("blood_group"),
                        allergies=med_info.get("allergies"),
                        chronic_conditions=med_info.get("chronic"),
                        emergency_contact_name=med_info.get("ec_name"),
                        emergency_contact_phone=med_info.get("ec_phone"),
                    )
                )
        if spec.get("clinic"):
            existing_visit = (
                await db.execute(
                    select(StudentClinicVisit.id).where(
                        StudentClinicVisit.school_id == school.id,
                        StudentClinicVisit.student_id == student.id,
                    )
                )
            ).first()
            if existing_visit is None:
                c_info = spec["clinic"]
                db.add(
                    StudentClinicVisit(
                        school_id=school.id,
                        student_id=student.id,
                        recorded_by_user_id=peter_user_id,
                        visit_date=today - timedelta(days=3),
                        symptoms=c_info["symptoms"],
                        action_taken=c_info["action"],
                        referred_to_hospital=False,
                        parent_notified=True,
                    )
                )

        # Discipline Record
        if spec.get("discipline"):
            existing_disc = (
                await db.execute(
                    select(DisciplineRecord.id).where(
                        DisciplineRecord.school_id == school.id,
                        DisciplineRecord.student_id == student.id,
                    )
                )
            ).first()
            if existing_disc is None:
                d_info = spec["discipline"]
                db.add(
                    DisciplineRecord(
                        school_id=school.id,
                        student_id=student.id,
                        reported_by_user_id=peter_user_id,
                        incident_date=today - timedelta(days=2),
                        category=d_info["category"].value,
                        severity=d_info["severity"].value,
                        title=d_info["title"],
                        description=d_info["description"],
                        action_taken=d_info.get("action"),
                        approval_status=d_info["approval"].value,
                        visible_to_guardian=d_info["approval"] == DisciplineApprovalStatus.APPROVED,
                        parent_notified=d_info["approval"] == DisciplineApprovalStatus.APPROVED,
                        resolution_status=DisciplineResolutionStatus.OPEN.value,
                    )
                )

        # Last 5 valid in-term school weekdays (respects term dates, weekends & Kenyan holidays)
        if stream is not None:
            in_term_days = last_n_in_term_school_days(term, anchor=today, count=5)
            # Clean any stale holiday-dated demo attendance rows outside term boundaries
            stale_att = list(
                (
                    await db.execute(
                        select(StudentAttendance).where(
                            StudentAttendance.school_id == school.id,
                            StudentAttendance.student_id == student.id,
                            StudentAttendance.attendance_date > term.end_date,
                        )
                    )
                ).scalars()
            )
            for row in stale_att:
                await db.delete(row)

            for offset, att_d in enumerate(in_term_days):
                exists_att = (
                    await db.execute(
                        select(StudentAttendance.id).where(
                            StudentAttendance.school_id == school.id,
                            StudentAttendance.student_id == student.id,
                            StudentAttendance.attendance_date == att_d,
                        )
                    )
                ).first()
                if exists_att is None:
                    st_val = (
                        AttendanceStatus.LATE.value
                        if offset == 2 and adm.endswith("0002")
                        else AttendanceStatus.ABSENT.value
                        if offset == 1 and adm.endswith("0004")
                        else AttendanceStatus.PRESENT.value
                    )
                    db.add(
                        StudentAttendance(
                            school_id=school.id,
                            student_id=student.id,
                            stream_id=stream.id,
                            academic_year_id=year.id,
                            term_id=term.id,
                            attendance_date=att_d,
                            status=st_val,
                            remarks="Morning bus delay" if st_val == "late" else None,
                            marked_by_user_id=peter_user_id,
                        )
                    )

        # Sample Parent <-> Class Teacher message thread
        if spec.get("message") and parent_key and parent_key in parents:
            p_user, _p_mem = parents[parent_key]
            existing_msg = (
                await db.execute(
                    select(StudentTeacherMessage.id).where(
                        StudentTeacherMessage.school_id == school.id,
                        StudentTeacherMessage.student_id == student.id,
                    )
                )
            ).first()
            if existing_msg is None:
                db.add(
                    StudentTeacherMessage(
                        school_id=school.id,
                        student_id=student.id,
                        sender_user_id=p_user.id,
                        sender_role=SchoolRole.GUARDIAN.value,
                        recipient_user_id=peter_user_id,
                        subject=spec["message"]["subject"],
                        body=spec["message"]["parent_body"],
                    )
                )
                db.add(
                    StudentTeacherMessage(
                        school_id=school.id,
                        student_id=student.id,
                        sender_user_id=peter_user_id,
                        sender_role=SchoolRole.TEACHER.value,
                        recipient_user_id=p_user.id,
                        subject=f"Re: {spec['message']['subject']}",
                        body=spec["message"]["teacher_reply"],
                    )
                )

    await db.flush()


async def seed() -> None:
    settings = get_settings()
    if settings.is_production:
        raise RuntimeError(
            "Refusing to run SmartSkuli demo seeder in production (ENVIRONMENT=production)"
        )
    async with async_session_factory() as db:
        await set_postgres_rls_context(db, bypass_for_platform_admin=True)

        # 1. Platform SuperAdmin
        await _get_or_create_user(
            db,
            email=settings.seed_admin_email,
            full_name=settings.seed_admin_name,
            password=settings.seed_admin_password,
            is_platform_admin=True,
        )

        # 2. Demo Schools + Curriculum Presets
        demo_schools_spec = [
            ("Greenhills Academy", "greenhills-academy", CurriculumPreset.CBC),
            ("St. Joseph's High School", "st-josephs-high", CurriculumPreset.KCSE_844),
        ]
        schools_by_slug: dict[str, School] = {}
        for name, slug, preset in demo_schools_spec:
            school = (
                await db.execute(select(School).where(School.slug == slug))
            ).scalar_one_or_none()
            if school is None:
                school = School(
                    name=name,
                    slug=slug,
                    curriculum_preset=preset.value,
                    timezone="Africa/Nairobi",
                    settings={},
                    is_active=True,
                )
                db.add(school)
                await db.flush()
                print(f"[seed] Created Demo School: {name} ({preset.value})")
            schools_by_slug[slug] = school
            await bootstrap_curriculum_preset(db, school)

        greenhills = schools_by_slug["greenhills-academy"]
        st_josephs = schools_by_slug["st-josephs-high"]

        # 3. Staff & Teacher Accounts
        demo_user = await _get_or_create_user(
            db,
            email="demo@smartskuli.com",
            full_name="Amina Ochieng",
            password="DemoPass123!",
            phone="+254711000100",
        )
        await _ensure_membership(
            db,
            school=greenhills,
            user=demo_user,
            role=SchoolRole.SCHOOL_ADMIN,
            staff_number="T-001",
        )
        await _ensure_membership(
            db,
            school=st_josephs,
            user=demo_user,
            role=SchoolRole.TEACHER,
            staff_number="T-001",
        )

        peter_u = await _get_or_create_user(
            db,
            email="teacher@smartskuli.com",
            full_name="Peter Njoroge",
            password="Teacher123!",
            phone="+254722100200",
        )
        mary_u = await _get_or_create_user(
            db,
            email="mary.teacher@smartskuli.com",
            full_name="Mary Wambui",
            password="Teacher123!",
            phone="+254722100201",
        )
        samuel_u = await _get_or_create_user(
            db,
            email="samuel.teacher@smartskuli.com",
            full_name="Samuel Kipchoge",
            password="Teacher123!",
            phone="+254722100202",
        )

        # Headmaster/Principal, Senior Teacher, Bursar & Non-Teaching Staff demo accounts
        headmaster_u = await _get_or_create_user(
            db,
            email="principal@smartskuli.com",
            full_name="Dr. Joseph Kamau",
            password="Principal123!",
            phone="+254722100300",
        )
        senior_u = await _get_or_create_user(
            db,
            email="senior@smartskuli.com",
            full_name="Beatrice Akinyi",
            password="Senior123!",
            phone="+254722100301",
        )
        bursar_u = await _get_or_create_user(
            db,
            email="bursar@smartskuli.com",
            full_name="Charles Mutemi",
            password="Bursar123!",
            phone="+254722100302",
        )
        catering_u = await _get_or_create_user(
            db,
            email="catering@smartskuli.com",
            full_name="Esther Wanjiku",
            password="Staff123!",
            phone="+254722100303",
        )

        await _ensure_membership(
            db,
            school=greenhills,
            user=headmaster_u,
            role=SchoolRole.PRINCIPAL,
            staff_number="T-005",
        )
        senior_mem = await _ensure_membership(
            db,
            school=greenhills,
            user=senior_u,
            role=SchoolRole.SENIOR_TEACHER,
            staff_number="T-006",
        )
        if not senior_mem.duties_json:
            senior_mem.duties_json = [StaffDuty.DIRECTOR_OF_STUDIES.value]

        await _ensure_membership(
            db, school=greenhills, user=bursar_u, role=SchoolRole.BURSAR, staff_number="NT-001"
        )
        cat_mem = await _ensure_membership(
            db,
            school=greenhills,
            user=catering_u,
            role=SchoolRole.NON_TEACHING_STAFF,
            staff_number="NT-002",
        )
        if not cat_mem.department:
            cat_mem.department = StaffDepartment.CATERING.value

        # Additional operational & governance profiles (complete 15-profile school roster)
        bom_u = await _get_or_create_user(
            db,
            email="bom@smartskuli.com",
            full_name="Hon. Francis Kariuki",
            password="BomChair123!",
            phone="+254722100304",
        )
        await _ensure_membership(
            db, school=greenhills, user=bom_u, role=SchoolRole.BOM_CHAIR, staff_number="BOM-001"
        )

        extra_ops_profiles = [
            (
                "secretary@smartskuli.com",
                "Mercy Nduta",
                "+254722100305",
                StaffDepartment.ADMINISTRATION,
                "NT-003",
            ),
            (
                "matron@smartskuli.com",
                "Lucy Chepkoech",
                "+254722100306",
                StaffDepartment.BOARDING,
                "NT-004",
            ),
            (
                "nurse@smartskuli.com",
                "Faith Mutua",
                "+254722100307",
                StaffDepartment.CLINIC,
                "NT-005",
            ),
            (
                "storekeeper@smartskuli.com",
                "James Omondi",
                "+254722100308",
                StaffDepartment.INVENTORY,
                "NT-006",
            ),
            (
                "transport@smartskuli.com",
                "Josephat Kiplagat",
                "+254722100309",
                StaffDepartment.TRANSPORT,
                "NT-007",
            ),
            (
                "support@smartskuli.com",
                "Daniel Mworia",
                "+254722100310",
                StaffDepartment.GENERAL,
                "NT-008",
            ),
        ]
        for email, full_name, phone, dept_enum, staff_no in extra_ops_profiles:
            op_u = await _get_or_create_user(
                db,
                email=email,
                full_name=full_name,
                password="Staff123!",
                phone=phone,
            )
            op_mem = await _ensure_membership(
                db,
                school=greenhills,
                user=op_u,
                role=SchoolRole.NON_TEACHING_STAFF,
                staff_number=staff_no,
            )
            op_mem.department = dept_enum.value

        gh_teachers = {
            "peter": await _ensure_membership(
                db, school=greenhills, user=peter_u, role=SchoolRole.TEACHER, staff_number="T-002"
            ),
            "mary": await _ensure_membership(
                db, school=greenhills, user=mary_u, role=SchoolRole.TEACHER, staff_number="T-003"
            ),
            "samuel": await _ensure_membership(
                db, school=greenhills, user=samuel_u, role=SchoolRole.TEACHER, staff_number="T-004"
            ),
        }
        if not gh_teachers["peter"].duties_json:
            gh_teachers["peter"].duties_json = [
                StaffDuty.CLASS_TEACHER.value,
                StaffDuty.DUTY_TEACHER.value,
            ]
        if not gh_teachers["samuel"].duties_json:
            gh_teachers["samuel"].duties_json = [StaffDuty.GAMES_TEACHER.value]
        sjh_teachers = {
            "peter": await _ensure_membership(
                db, school=st_josephs, user=peter_u, role=SchoolRole.TEACHER, staff_number="T-002"
            ),
            "mary": await _ensure_membership(
                db, school=st_josephs, user=mary_u, role=SchoolRole.TEACHER, staff_number="T-003"
            ),
            "samuel": await _ensure_membership(
                db, school=st_josephs, user=samuel_u, role=SchoolRole.TEACHER, staff_number="T-004"
            ),
        }

        # 4. Parent / Guardian Accounts (sign in with phone OR email)
        grace_p = await _get_or_create_user(
            db,
            email="parent@smartskuli.com",
            full_name="Grace Mwangi",
            password="Parent123!",
            phone="+254712345678",
        )
        david_p = await _get_or_create_user(
            db,
            email="david.parent@smartskuli.com",
            full_name="David Otieno",
            password="Parent123!",
            phone="+254723456789",
        )
        fatuma_p = await _get_or_create_user(
            db,
            email="fatuma.parent@smartskuli.com",
            full_name="Fatuma Hassan",
            password="Parent123!",
            phone="+254734567890",
        )

        gh_parents = {
            "grace": (
                grace_p,
                await _ensure_membership(
                    db, school=greenhills, user=grace_p, role=SchoolRole.GUARDIAN
                ),
            ),
            "david": (
                david_p,
                await _ensure_membership(
                    db, school=greenhills, user=david_p, role=SchoolRole.GUARDIAN
                ),
            ),
            "fatuma": (
                fatuma_p,
                await _ensure_membership(
                    db, school=greenhills, user=fatuma_p, role=SchoolRole.GUARDIAN
                ),
            ),
        }
        sjh_parents = {
            "david": (
                david_p,
                await _ensure_membership(
                    db, school=st_josephs, user=david_p, role=SchoolRole.GUARDIAN
                ),
            ),
            "grace": (
                grace_p,
                await _ensure_membership(
                    db, school=st_josephs, user=grace_p, role=SchoolRole.GUARDIAN
                ),
            ),
        }

        # 5. Greenhills Academy (CBC) Demo Students
        await _seed_school_demo_records(
            db,
            greenhills,
            teachers=gh_teachers,
            parents=gh_parents,
            students_spec=[
                {
                    "adm_no": "GA-2026-0001",
                    "upi": "KE-UPI-774101",
                    "first": "Brian",
                    "last": "Mwangi",
                    "dob": date(2013, 4, 15),
                    "gender": Gender.MALE,
                    "boarding": BoardingStatus.DAY,
                    "grade_code": "G7",
                    "address": "Kileleshwa, Nairobi",
                    "parent": "grace",
                    "rel": GuardianRelationship.MOTHER,
                    "bg": "#FFEDD5",
                    "shirt": "#1E3A5F",
                    "skin": "#8D5524",
                    "hair": "#1C1410",
                    "exemptions": [("PRETECH", "Taking Music club instead")],
                    "scores": [
                        ("MATH", "CAT 1", 86, "EE", "Strong mastery of integers & fractions"),
                        ("ENG", "CAT 1", 78, "ME", "Clear essay structure"),
                        ("SCI", "CAT 1", 84, "EE", "Active participation in lab practicals"),
                        ("KISW", "CAT 1", 72, "ME", "Good comprehension"),
                    ],
                    "medical": {
                        "blood_group": "O+",
                        "allergies": "Dust mites",
                        "chronic": "Mild seasonal asthma (inhaler kept in sickbay)",
                        "ec_name": "Grace Mwangi",
                        "ec_phone": "+254712345678",
                    },
                    "clinic": {
                        "symptoms": "Mild headache after PE session",
                        "action": "Rested 30 mins in sickbay, hydrated, resumed class",
                    },
                    "discipline": {
                        "category": DisciplineCategory.COMMENDATION,
                        "severity": DisciplineSeverity.POSITIVE,
                        "title": "Top Science Fair Prototype",
                        "description": "Led Grade 7 East water filtration project to 1st place.",
                        "action": "Awarded house merit points",
                        "approval": DisciplineApprovalStatus.APPROVED,
                    },
                    "message": {
                        "subject": "Mathematics homework & inhaler check",
                        "parent_body": (
                            "Good morning Mwalimu Peter, please confirm Brian received his "
                            "extra fractions worksheet and that his backup inhaler is in sickbay."
                        ),
                        "teacher_reply": (
                            "Habari Mrs. Mwangi! Yes, Brian collected the worksheet and scored "
                            "86% on CAT 1. Nurse confirmed his inhaler is stocked and valid."
                        ),
                    },
                },
                {
                    "adm_no": "GA-2026-0002",
                    "upi": "KE-UPI-774102",
                    "first": "Faith",
                    "last": "Mwangi",
                    "dob": date(2015, 9, 22),
                    "gender": Gender.FEMALE,
                    "boarding": BoardingStatus.DAY,
                    "grade_code": "G5",
                    "address": "Kileleshwa, Nairobi",
                    "parent": "grace",
                    "rel": GuardianRelationship.MOTHER,
                    "bg": "#FEF3C7",
                    "shirt": "#7C2D12",
                    "skin": "#9C6234",
                    "hair": "#1A120E",
                    "scores": [
                        ("MATH", "CAT 1", 79, "ME", "Consistent neat work"),
                        ("ENG", "CAT 1", 88, "EE", "Excellent creative writing"),
                    ],
                    "medical": {
                        "blood_group": "O+",
                        "allergies": "None known",
                        "ec_name": "Grace Mwangi",
                        "ec_phone": "+254712345678",
                    },
                },
                {
                    "adm_no": "GA-2026-0003",
                    "upi": "KE-UPI-774103",
                    "first": "Linet",
                    "last": "Otieno",
                    "dob": date(2013, 7, 3),
                    "gender": Gender.FEMALE,
                    "boarding": BoardingStatus.BOARDING,
                    "grade_code": "G7",
                    "address": "Milimani, Kisumu",
                    "parent": "david",
                    "rel": GuardianRelationship.FATHER,
                    "bg": "#FCE7F3",
                    "shirt": "#1E3A5F",
                    "skin": "#734222",
                    "hair": "#15100D",
                    "scores": [
                        ("MATH", "CAT 1", 91, "EE", "Top performer in Grade 7 East"),
                        ("SCI", "CAT 1", 89, "EE", "Outstanding lab notebook"),
                        ("ENG", "CAT 1", 82, "EE", "Articulate debater"),
                    ],
                    "discipline": {
                        "category": DisciplineCategory.MAJOR,
                        "severity": DisciplineSeverity.MEDIUM,
                        "title": "Late return after evening prep",
                        "description": "Returned to dormitory 25 minutes past lights-out bell.",
                        "action": "Referred to Principal for review",
                        "approval": DisciplineApprovalStatus.PENDING_APPROVAL,
                    },
                },
                {
                    "adm_no": "GA-2026-0004",
                    "upi": "KE-UPI-774104",
                    "first": "Aisha",
                    "last": "Hassan",
                    "dob": date(2012, 11, 18),
                    "gender": Gender.FEMALE,
                    "boarding": BoardingStatus.DAY,
                    "grade_code": "G8",
                    "address": "South C, Nairobi",
                    "parent": "fatuma",
                    "rel": GuardianRelationship.MOTHER,
                    "bg": "#E0F2FE",
                    "shirt": "#334155",
                    "skin": "#A67346",
                    "hair": "#1E1612",
                    "exemptions": [("AGRI", "Focusing on Creative Arts & Coding")],
                    "scores": [
                        ("MATH", "CAT 1", 74, "ME", "Improving steadily in algebra"),
                        ("ENG", "CAT 1", 85, "EE", "Strong literature analysis"),
                    ],
                    "medical": {
                        "blood_group": "A+",
                        "allergies": "Peanuts (strict avoidance in dining hall)",
                        "ec_name": "Fatuma Hassan",
                        "ec_phone": "+254734567890",
                    },
                },
                {
                    "adm_no": "GA-2026-0005",
                    "upi": "KE-UPI-774105",
                    "first": "Caleb",
                    "last": "Mutua",
                    "dob": date(2013, 2, 9),
                    "gender": Gender.MALE,
                    "boarding": BoardingStatus.BOARDING,
                    "grade_code": "G7",
                    "address": "Machakos Town",
                    "parent": "david",
                    "rel": GuardianRelationship.GUARDIAN,
                    "bg": "#ECFCCB",
                    "shirt": "#1E3A5F",
                    "skin": "#7C4B27",
                    "hair": "#1B1410",
                    "scores": [
                        ("MATH", "CAT 1", 68, "ME", "Solid effort"),
                        ("SST", "CAT 1", 81, "EE", "Great map work"),
                    ],
                },
                {
                    "adm_no": "GA-2026-0006",
                    "upi": "KE-UPI-774106",
                    "first": "Mercy",
                    "last": "Chebet",
                    "dob": date(2014, 6, 27),
                    "gender": Gender.FEMALE,
                    "boarding": BoardingStatus.DAY,
                    "grade_code": "G6",
                    "address": "Karen, Nairobi",
                    "parent": "fatuma",
                    "rel": GuardianRelationship.GUARDIAN,
                    "bg": "#F3E8FF",
                    "shirt": "#7C2D12",
                    "skin": "#83502A",
                    "hair": "#18120F",
                    "scores": [
                        ("ENG", "CAT 1", 90, "EE", "Reads ahead of class"),
                        ("KISW", "CAT 1", 86, "EE", "Fluent Insha"),
                    ],
                },
            ],
        )

        # 6. St. Joseph's High School (8-4-4) Demo Students
        await _seed_school_demo_records(
            db,
            st_josephs,
            teachers=sjh_teachers,
            parents=sjh_parents,
            students_spec=[
                {
                    "adm_no": "SJH-2026-0001",
                    "upi": "KE-UPI-889201",
                    "first": "Kevin",
                    "last": "Otieno",
                    "dob": date(2009, 3, 11),
                    "gender": Gender.MALE,
                    "boarding": BoardingStatus.BOARDING,
                    "grade_code": "F3",
                    "address": "Milimani, Kisumu",
                    "parent": "david",
                    "rel": GuardianRelationship.FATHER,
                    "bg": "#FFEDD5",
                    "shirt": "#1E293B",
                    "skin": "#6E3F1E",
                    "hair": "#14100D",
                    "exemptions": [
                        ("AGRI", "Dropped in Form 3 subject selection"),
                        ("HIST", "Taking Geography + Business Studies"),
                    ],
                    "scores": [
                        ("MATH", "CAT 1", 84, "A", "Excellent calculus prep & trigonometry"),
                        ("PHYS", "CAT 1", 79, "A-", "Strong practical circuit skills"),
                        ("CHEM", "CAT 1", 73, "B+", "Good titration accuracy"),
                        ("ENG", "CAT 1", 76, "A-", "Sharp comprehension"),
                    ],
                    "medical": {
                        "blood_group": "B+",
                        "allergies": "Penicillin",
                        "ec_name": "David Otieno",
                        "ec_phone": "+254723456789",
                    },
                    "message": {
                        "subject": "Form 3 Subject Selection Confirmation",
                        "parent_body": (
                            "Hello Mr. Njoroge, thanks for checking out Agriculture and History "
                            "for Kevin so he focuses on Sciences and Business Studies."
                        ),
                        "teacher_reply": (
                            "You are welcome Mr. Otieno! His 8 KCSE subjects are now locked in "
                            "and his CAT 1 Physics & Math scores are looking strong."
                        ),
                    },
                },
                {
                    "adm_no": "SJH-2026-0002",
                    "upi": "KE-UPI-889202",
                    "first": "Sharon",
                    "last": "Wanjiru",
                    "dob": date(2008, 8, 19),
                    "gender": Gender.FEMALE,
                    "boarding": BoardingStatus.BOARDING,
                    "grade_code": "F4",
                    "address": "Thika Road, Kiambu",
                    "parent": "grace",
                    "rel": GuardianRelationship.GUARDIAN,
                    "bg": "#FEF3C7",
                    "shirt": "#1E293B",
                    "skin": "#945E32",
                    "hair": "#19120E",
                    "exemptions": [("PHYS", "Taking Biology + Chemistry track")],
                    "scores": [
                        ("BIO", "CAT 1", 88, "A", "Top KCSE candidate in Biology"),
                        ("CHEM", "CAT 1", 81, "A", "Very thorough revision"),
                        ("MATH", "CAT 1", 75, "A-", "Consistent mock progress"),
                    ],
                    "discipline": {
                        "category": DisciplineCategory.COMMENDATION,
                        "severity": DisciplineSeverity.POSITIVE,
                        "title": "Academic Prefect Leadership",
                        "description": "Organized peer-revision groups for Form 4 evening prep.",
                        "action": "Commended at morning assembly",
                        "approval": DisciplineApprovalStatus.APPROVED,
                    },
                },
                {
                    "adm_no": "SJH-2026-0003",
                    "upi": "KE-UPI-889203",
                    "first": "Dennis",
                    "last": "Kiprop",
                    "dob": date(2010, 1, 28),
                    "gender": Gender.MALE,
                    "boarding": BoardingStatus.BOARDING,
                    "grade_code": "F2",
                    "address": "Eldoret, Uasin Gishu",
                    "parent": "david",
                    "rel": GuardianRelationship.GUARDIAN,
                    "bg": "#DBEAFE",
                    "shirt": "#1E293B",
                    "skin": "#754422",
                    "hair": "#17110E",
                    "scores": [
                        ("MATH", "CAT 1", 71, "B+", "Good improvement"),
                        ("GEO", "CAT 1", 82, "A", "Strong fieldwork report"),
                    ],
                },
            ],
        )

        # 7. Seed Learning Resources (Shared Library + School Private) & CATs
        await _seed_learning_content(db, greenhills, st_josephs, peter_u)

        # 8. Seed Grading Schemes, Termly Exam Cycles, Class Marks & Term Report Remarks
        await _seed_grading_and_reports(db, greenhills, peter_u)
        await _seed_grading_and_reports(db, st_josephs, peter_u)

        # 9. Seed sample Attendance Escalation Flag & WhatsApp Alert Log (Greenhills)
        await _seed_attendance_escalations(db, greenhills, fatuma_p)

        # 10. Seed rich Phase 2–7 Kenyan operations demo data (Greenhills)
        await _seed_operations_demo(db, greenhills, bursar_u, catering_u, peter_u)

        await db.commit()
    print("[seed] Done — realistic Kenyan demo data seeded across both schools!")


async def _seed_learning_content(
    db: AsyncSession,
    greenhills: School,
    st_josephs: School,
    teacher_user: User,
) -> None:
    """Idempotently seed SmartSkuli Shared Library + school-private notes, past papers & CATs."""
    resources_spec = [
        # SmartSkuli Shared CBC Library
        {
            "school_id": None,
            "visibility": ContentVisibility.SAAS_SHARED.value,
            "curriculum_preset": CurriculumPreset.CBC.value,
            "grade_code": "G7",
            "subject_code": "MATH",
            "subject_name": "Mathematics",
            "topic_title": "Integers, Fractions & Order of Operations",
            "resource_type": ResourceType.STUDY_NOTE.value,
            "title": "Grade 7 CBC Mathematics: Mastering Integers & BODMAS",
            "summary": "Worked examples on negative numbers, number lines, and fractions.",
            "content_markdown": (
                "### Key Concepts\n"
                "1. **Integers** include positive whole numbers, zero, and negative numbers.\n"
                "2. **Rules of Signs**: `(-) × (-) = (+)`, `(+) × (-) = (-)`.\n"
                "3. **BODMAS**: Brackets → Orders → Division → Multiplication → Add → Subtract.\n\n"
                "### Worked Example\n"
                "Evaluate `-8 + 3 × (4 - 6)`:\n"
                "- Step 1: Brackets `(4 - 6) = -2`\n"
                "- Step 2: Multiply `3 × (-2) = -6`\n"
                "- Step 3: Add `-8 + (-6) = -14`"
            ),
        },
        {
            "school_id": None,
            "visibility": ContentVisibility.SAAS_SHARED.value,
            "curriculum_preset": CurriculumPreset.CBC.value,
            "grade_code": "G7",
            "subject_code": "INT-SCI",
            "subject_name": "Integrated Science",
            "topic_title": "Acids, Bases & Indicators",
            "resource_type": ResourceType.VIDEO_LESSON.value,
            "title": "Lab Practical Walkthrough: Testing Household Acids & Bases",
            "summary": "12-minute guided practical using red cabbage & litmus paper indicators.",
            "external_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "content_markdown": (
                "Watch the practical demonstration, then note the color changes:\n"
                "- **Acids** turn blue litmus paper **red** (pH < 7).\n"
                "- **Bases** turn red litmus paper **blue** (pH > 7).\n"
                "- **Neutral solutions** (pure water) show pH 7."
            ),
        },
        # School-Private Greenhills Revision Note
        {
            "school_id": greenhills.id,
            "visibility": ContentVisibility.SCHOOL_PRIVATE.value,
            "curriculum_preset": CurriculumPreset.CBC.value,
            "grade_code": "G7",
            "subject_code": "ENG",
            "subject_name": "English",
            "topic_title": "Functional Writing & Comprehension",
            "resource_type": ResourceType.PAST_PAPER.value,
            "title": "Greenhills Term 1 English Revision Paper & Marking Guide",
            "summary": "Includes friendly letter rubric, cloze test, and grammar drills.",
            "exam_year": 2025,
            "content_markdown": (
                "### Section A: Functional Writing (20 Marks)\n"
                "Write a letter to your cousin describing your favorite science project.\n"
                "**Marking Rubric**: Format (4 mks), Content (8 mks), Language & Grammar (8 mks)."
            ),
        },
        # SmartSkuli Shared KCSE 8-4-4 Library
        {
            "school_id": None,
            "visibility": ContentVisibility.SAAS_SHARED.value,
            "curriculum_preset": CurriculumPreset.KCSE_844.value,
            "grade_code": "F3",
            "subject_code": "PHYS",
            "subject_name": "Physics",
            "topic_title": "Linear Motion & Equations of Motion",
            "resource_type": ResourceType.STUDY_NOTE.value,
            "title": "KCSE Form 3 Physics: Linear Motion Revision Guide",
            "summary": "Deriving and applying v = u + at, s = ut + 1/2at², and ticker tapes.",
            "content_markdown": (
                "### The 3 Equations of Uniformly Accelerated Motion\n"
                "1. `v = u + at`\n"
                "2. `s = ut + 1/2 at²`\n"
                "3. `v² = u² + 2as`\n\n"
                "### Exam Tip\n"
                "Convert speeds from `km/h` to `m/s` by dividing by `3.6` before substituting!"
            ),
        },
        {
            "school_id": st_josephs.id,
            "visibility": ContentVisibility.SCHOOL_PRIVATE.value,
            "curriculum_preset": CurriculumPreset.KCSE_844.value,
            "grade_code": "F4",
            "subject_code": "MATH",
            "subject_name": "Mathematics",
            "topic_title": "Trigonometry & Calculus Prep",
            "resource_type": ResourceType.PAST_PAPER.value,
            "title": "KCSE Mathematics Paper 2 Mock (2025) + Marking Scheme",
            "summary": "Full 2.5-hour Form 4 mock paper covering matrices, probability & vectors.",
            "exam_year": 2025,
            "content_markdown": (
                "### Instructions\n"
                "Answer ALL questions in Section I (50 mks) and ANY FIVE in Section II (50 mks)."
            ),
        },
    ]

    for spec in resources_spec:
        exists = (
            await db.execute(
                select(LearningResource.id).where(LearningResource.title == spec["title"])
            )
        ).first()
        if exists is None:
            db.add(
                LearningResource(
                    school_id=spec["school_id"],
                    visibility=spec["visibility"],
                    curriculum_preset=spec["curriculum_preset"],
                    grade_code=spec["grade_code"],
                    subject_code=spec["subject_code"],
                    subject_name=spec["subject_name"],
                    topic_title=spec["topic_title"],
                    resource_type=spec["resource_type"],
                    title=spec["title"],
                    summary=spec["summary"],
                    content_markdown=spec.get("content_markdown"),
                    external_url=spec.get("external_url"),
                    exam_year=spec.get("exam_year"),
                    is_published=True,
                    created_by_user_id=teacher_user.id if spec["school_id"] else None,
                )
            )
    await db.flush()

    # Seed Interactive Timed CATs (CBC Shared + 8-4-4 Shared + School Private)
    cats_spec = [
        {
            "school_id": None,
            "visibility": ContentVisibility.SAAS_SHARED.value,
            "curriculum_preset": CurriculumPreset.CBC.value,
            "grade_code": "G7",
            "subject_code": "MATH",
            "subject_name": "Mathematics",
            "topic_title": "Integers & Fractions",
            "assessment_type": CatAssessmentType.TOPICAL_QUIZ.value,
            "title": "Grade 7 Quick Check: Integers & BODMAS",
            "instructions": "Work through each question carefully. Explanations appear on submit.",
            "duration_minutes": 15,
            "questions": [
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "Evaluate: -12 + 5 × (-2)",
                    "options": [
                        {"key": "A", "text": "-22"},
                        {"key": "B", "text": "14"},
                        {"key": "C", "text": "-2"},
                        {"key": "D", "text": "22"},
                    ],
                    "correct": "A",
                    "explanation": "Multiply first: 5 × (-2) = -10. Then -12 + (-10) = -22.",
                    "marks": 2,
                    "topic_tag": "Integers & BODMAS",
                },
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "Which fraction is equivalent to 3/4?",
                    "options": [
                        {"key": "A", "text": "6/10"},
                        {"key": "B", "text": "9/12"},
                        {"key": "C", "text": "12/15"},
                        {"key": "D", "text": "5/8"},
                    ],
                    "correct": "B",
                    "explanation": "Multiply numerator and denominator by 3: (3×3)/(4×3) = 9/12.",
                    "marks": 2,
                    "topic_tag": "Fractions",
                },
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "What is the value of (-6) × (-4)?",
                    "options": [
                        {"key": "A", "text": "-24"},
                        {"key": "B", "text": "-10"},
                        {"key": "C", "text": "24"},
                        {"key": "D", "text": "10"},
                    ],
                    "correct": "C",
                    "explanation": "Multiplying two negative integers always gives a positive.",
                    "marks": 2,
                    "topic_tag": "Integers & BODMAS",
                },
            ],
        },
        {
            "school_id": greenhills.id,
            "visibility": ContentVisibility.SCHOOL_PRIVATE.value,
            "curriculum_preset": CurriculumPreset.CBC.value,
            "grade_code": "G7",
            "subject_code": "INT-SCI",
            "subject_name": "Integrated Science",
            "topic_title": "Acids, Bases & Indicators",
            "assessment_type": CatAssessmentType.CAT.value,
            "title": "Term 1 Science CAT: Acids, Bases & Lab Safety",
            "instructions": "Answer all questions. Score syncs to the student's Science record.",
            "duration_minutes": 20,
            "questions": [
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "What color does blue litmus paper turn when dipped in lemon juice?",
                    "options": [
                        {"key": "A", "text": "Stays blue"},
                        {"key": "B", "text": "Turns red"},
                        {"key": "C", "text": "Turns green"},
                        {"key": "D", "text": "Turns colorless"},
                    ],
                    "correct": "B",
                    "explanation": "Lemon juice contains citric acid; acids turn blue litmus red.",
                    "marks": 2,
                    "topic_tag": "Acids & Bases",
                },
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "Which pH value represents a neutral substance like pure water?",
                    "options": [
                        {"key": "A", "text": "pH 2"},
                        {"key": "B", "text": "pH 5"},
                        {"key": "C", "text": "pH 7"},
                        {"key": "D", "text": "pH 12"},
                    ],
                    "correct": "C",
                    "explanation": "On the 0–14 pH scale, 7 is neutral, <7 acidic, >7 alkaline.",
                    "marks": 2,
                    "topic_tag": "pH Scale",
                },
            ],
        },
        {
            "school_id": None,
            "visibility": ContentVisibility.SAAS_SHARED.value,
            "curriculum_preset": CurriculumPreset.KCSE_844.value,
            "grade_code": "F3",
            "subject_code": "PHYS",
            "subject_name": "Physics",
            "topic_title": "Linear Motion",
            "assessment_type": CatAssessmentType.CAT.value,
            "title": "Form 3 Physics CAT: Linear Motion & Acceleration",
            "instructions": "Take g = 10 m/s² where required.",
            "duration_minutes": 25,
            "questions": [
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "A car accelerates from rest to 20 m/s in 5 s. Find acceleration.",
                    "options": [
                        {"key": "A", "text": "2 m/s²"},
                        {"key": "B", "text": "4 m/s²"},
                        {"key": "C", "text": "15 m/s²"},
                        {"key": "D", "text": "100 m/s²"},
                    ],
                    "correct": "B",
                    "explanation": "Using a = (v - u) / t = (20 - 0) / 5 = 4 m/s².",
                    "marks": 3,
                    "topic_tag": "Equations of Motion",
                },
                {
                    "type": QuestionType.MCQ.value,
                    "prompt": "Convert 72 km/h into m/s.",
                    "options": [
                        {"key": "A", "text": "15 m/s"},
                        {"key": "B", "text": "20 m/s"},
                        {"key": "C", "text": "25 m/s"},
                        {"key": "D", "text": "36 m/s"},
                    ],
                    "correct": "B",
                    "explanation": "Divide km/h by 3.6: 72 / 3.6 = 20 m/s.",
                    "marks": 2,
                    "topic_tag": "Unit Conversions",
                },
            ],
        },
    ]

    seeded_assessments: dict[str, CatAssessment] = {}
    for c_spec in cats_spec:
        existing_ass = (
            await db.execute(select(CatAssessment).where(CatAssessment.title == c_spec["title"]))
        ).scalar_one_or_none()
        if existing_ass is None:
            tot = sum(Decimal(str(q["marks"])) for q in c_spec["questions"])
            existing_ass = CatAssessment(
                school_id=c_spec["school_id"],
                visibility=c_spec["visibility"],
                curriculum_preset=c_spec["curriculum_preset"],
                grade_code=c_spec["grade_code"],
                subject_code=c_spec["subject_code"],
                subject_name=c_spec["subject_name"],
                topic_title=c_spec["topic_title"],
                title=c_spec["title"],
                instructions=c_spec["instructions"],
                assessment_type=c_spec["assessment_type"],
                duration_minutes=c_spec["duration_minutes"],
                total_marks=tot,
                sync_to_gradebook=True,
                is_published=True,
                created_by_user_id=teacher_user.id if c_spec["school_id"] else None,
            )
            db.add(existing_ass)
            await db.flush()
            for idx, q in enumerate(c_spec["questions"], start=1):
                db.add(
                    CatQuestion(
                        school_id=c_spec["school_id"],
                        assessment_id=existing_ass.id,
                        question_order=idx,
                        question_type=q["type"],
                        prompt=q["prompt"],
                        options_json=q["options"],
                        correct_option=q["correct"],
                        explanation=q["explanation"],
                        marks=Decimal(str(q["marks"])),
                        topic_tag=q["topic_tag"],
                    )
                )
            await db.flush()
        seeded_assessments[c_spec["title"]] = existing_ass
        # Backfill paper metadata: KCSE codes ONLY for 8-4-4 Form 3/4; clean school codes for CBC
        is_kcse_paper = c_spec.get("school_id") == st_josephs.id or str(
            c_spec.get("grade_code", "")
        ).startswith("F")
        expected_code = (
            (
                "121/1"
                if c_spec["subject_code"] == "MATH"
                else "232/1"
                if c_spec["subject_code"] == "PHYS"
                else "231/1"
            )
            if is_kcse_paper
            else f"{c_spec['grade_code']}-{c_spec['subject_code']}-CAT1"
        )
        if not existing_ass.paper_code or (
            not is_kcse_paper and "/" in (existing_ass.paper_code or "")
        ):
            existing_ass.paper_code = expected_code
        if not existing_ass.department_name:
            existing_ass.department_name = (
                "Department of Mathematics"
                if c_spec["subject_code"] == "MATH"
                else "Department of Sciences"
            )
        if not existing_ass.exam_date:
            existing_ass.exam_date = date.today() + timedelta(days=7)
        if not existing_ass.marking_scheme_markdown:
            lines = [
                f"### Confidential Marking Scheme — {c_spec['title']}",
                "",
            ]
            for idx, q in enumerate(c_spec["questions"], start=1):
                lines.append(
                    f"**Q{idx} ({q['marks']} mks):** Answer `{q['correct']}` — {q['explanation']}"
                )
            existing_ass.marking_scheme_markdown = "\n".join(lines)

    # Seed one graded CAT submission for Brian Mwangi so Mastery Analytics shows real insights
    brian = (
        await db.execute(
            select(Student).where(
                Student.school_id == greenhills.id,
                Student.admission_number == "GA-2026-0001",
            )
        )
    ).scalar_one_or_none()
    math_cat = seeded_assessments.get("Grade 7 Quick Check: Integers & BODMAS")
    if brian is not None and math_cat is not None:
        has_sub = (
            await db.execute(
                select(CatSubmission.id).where(
                    CatSubmission.school_id == greenhills.id,
                    CatSubmission.student_id == brian.id,
                    CatSubmission.assessment_id == math_cat.id,
                )
            )
        ).first()
        if has_sub is None:
            qs = list(
                (
                    await db.execute(
                        select(CatQuestion)
                        .where(CatQuestion.assessment_id == math_cat.id)
                        .order_by(CatQuestion.question_order.asc())
                    )
                )
                .scalars()
                .all()
            )
            ans_map = {}
            for i, q in enumerate(qs):
                # Integers right (100%), Fractions missed (0%) -> clear Strong vs Needs Revision
                is_right = i != 1
                ans_map[str(q.id)] = {
                    "question_type": "mcq",
                    "prompt": q.prompt,
                    "selected_option": q.correct_option if is_right else "A",
                    "correct_option": q.correct_option,
                    "is_correct": is_right,
                    "marks_awarded": float(q.marks) if is_right else 0.0,
                    "max_marks": float(q.marks),
                    "explanation": q.explanation,
                    "topic_tag": q.topic_tag,
                }
            db.add(
                CatSubmission(
                    school_id=greenhills.id,
                    assessment_id=math_cat.id,
                    student_id=brian.id,
                    submitted_by_user_id=teacher_user.id,
                    answers_json=ans_map,
                    auto_score=Decimal("4"),
                    manual_score=Decimal("0"),
                    total_score=Decimal("4"),
                    max_score=Decimal("6"),
                    percentage=Decimal("66.7"),
                    grade_label="ME",
                    status=SubmissionStatus.GRADED.value,
                    synced_to_gradebook=True,
                    submitted_at=datetime.now(UTC),
                )
            )
            await db.flush()


async def _seed_grading_and_reports(
    db: AsyncSession,
    school: School,
    teacher_user: User,
) -> None:
    """
    Idempotently seed Grading Schemes, Term 1 Exam Cycles (CAT 1 15%, Mid-Term 15%, End-Term 70%),
    realistic student marks across active non-exempt subjects, and termly report remarks.
    """
    scheme = await ensure_default_grading_scheme(db, school.id, school.curriculum_preset)

    year = (
        (
            await db.execute(
                select(AcademicYear)
                .where(AcademicYear.school_id == school.id)
                .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    if year is None:
        return

    term = (
        (
            await db.execute(
                select(Term)
                .where(Term.school_id == school.id, Term.academic_year_id == year.id)
                .order_by(Term.is_current.desc(), Term.term_number.asc())
            )
        )
        .scalars()
        .first()
    )
    if term is None:
        return

    cycles_spec = [
        (
            "CAT 1 (Opener)",
            ExamCycleType.CAT,
            Decimal("15"),
            Decimal("30"),
            term.start_date + timedelta(days=14),
        ),
        (
            "Mid-Term Exam",
            ExamCycleType.MIDTERM,
            Decimal("15"),
            Decimal("50"),
            term.start_date + timedelta(days=42),
        ),
        (
            "End-Term Exam",
            ExamCycleType.ENDTERM,
            Decimal("70"),
            Decimal("100"),
            term.start_date + timedelta(days=75),
        ),
    ]
    cycles: list[ExamCycle] = []
    for c_name, c_type, weight, max_s, e_date in cycles_spec:
        cyc = (
            await db.execute(
                select(ExamCycle).where(
                    ExamCycle.school_id == school.id,
                    ExamCycle.term_id == term.id,
                    ExamCycle.name == c_name,
                )
            )
        ).scalar_one_or_none()
        if cyc is None:
            cyc = ExamCycle(
                school_id=school.id,
                academic_year_id=year.id,
                term_id=term.id,
                name=c_name,
                exam_type=c_type.value,
                weight_percent=weight,
                max_score=max_s,
                exam_date=e_date,
                is_published=True,
                created_by_user_id=teacher_user.id,
            )
            db.add(cyc)
            await db.flush()
        cycles.append(cyc)

    # Load active enrollments, subjects & exemptions
    enrollments = (
        await db.execute(
            select(Student, StudentEnrollment.stream_id)
            .join(StudentEnrollment, StudentEnrollment.student_id == Student.id)
            .where(
                Student.school_id == school.id,
                StudentEnrollment.school_id == school.id,
                StudentEnrollment.academic_year_id == year.id,
                StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
            )
            .order_by(Student.admission_number.asc())
        )
    ).all()

    subjects = list(
        (
            await db.execute(
                select(Subject)
                .where(Subject.school_id == school.id, Subject.is_active.is_(True))
                .order_by(Subject.code.asc())
            )
        )
        .scalars()
        .all()
    )
    # Focus on first 6 core/key subjects so report cards & subject analysis look crisp and authentic
    core_subjects = [s for s in subjects if s.category == "core"][:6] or subjects[:6]

    exempt_pairs = set(
        (
            await db.execute(
                select(
                    StudentSubjectExemption.student_id, StudentSubjectExemption.subject_id
                ).where(
                    StudentSubjectExemption.school_id == school.id,
                    StudentSubjectExemption.academic_year_id == year.id,
                )
            )
        ).all()
    )

    # Deterministic, realistic base % per student so Merit List shows genuine spread & deviations
    student_baselines = [82, 76, 88, 71, 64, 85, 79, 68]
    cycle_deltas = [-3, 1, 4]  # Positive growth for most learners across the term

    for s_idx, (student, stream_id) in enumerate(enrollments):
        base_pct = student_baselines[s_idx % len(student_baselines)]
        for subj_idx, subj in enumerate(core_subjects):
            if (student.id, subj.id) in exempt_pairs:
                continue
            subj_offset = ((s_idx * 7 + subj_idx * 11) % 19) - 9  # -9 .. +9 spread per subject
            for c_idx, cyc in enumerate(cycles):
                exists = (
                    await db.execute(
                        select(ExamMark.id).where(
                            ExamMark.school_id == school.id,
                            ExamMark.exam_cycle_id == cyc.id,
                            ExamMark.student_id == student.id,
                            ExamMark.subject_id == subj.id,
                        )
                    )
                ).first()
                if exists is not None:
                    continue

                # Give 1 student a slight negative deviation on End-Term for realistic analytics
                trend = -4 if (s_idx == 3 and c_idx == 2) else cycle_deltas[c_idx]
                pct = float(max(34, min(97, base_pct + subj_offset + trend)))
                raw = round((pct / 100.0) * float(cyc.max_score), 1)
                actual_pct = round((raw / float(cyc.max_score)) * 100.0, 2)
                g_lbl, pts_val, def_rem = evaluate_percentage(actual_pct, scheme.bands_json)

                db.add(
                    ExamMark(
                        school_id=school.id,
                        exam_cycle_id=cyc.id,
                        student_id=student.id,
                        stream_id=stream_id,
                        subject_id=subj.id,
                        raw_score=Decimal(str(raw)),
                        max_score=cyc.max_score,
                        percentage=Decimal(str(actual_pct)),
                        grade_label=g_lbl,
                        points=Decimal(str(pts_val)),
                        is_absent=False,
                        remarks=def_rem[:255],
                        recorded_by_user_id=teacher_user.id,
                    )
                )

        # Seed Class Teacher & Principal remarks + CBC Core Competencies
        existing_rem = (
            await db.execute(
                select(TermReportRemark.id).where(
                    TermReportRemark.school_id == school.id,
                    TermReportRemark.term_id == term.id,
                    TermReportRemark.student_id == student.id,
                )
            )
        ).first()
        if existing_rem is None:
            comp_map = (
                {
                    "Communication & Collaboration": "EE2" if base_pct >= 80 else "ME1",
                    "Critical Thinking & Problem Solving": "EE1"
                    if base_pct >= 85
                    else "EE2"
                    if base_pct >= 75
                    else "ME1",
                    "Imagination & Creativity": "EE2",
                    "Citizenship & Leadership": "EE1" if s_idx % 2 == 0 else "ME1",
                    "Learning to Learn": "EE2" if base_pct >= 75 else "ME2",
                    "Digital Literacy": "EE2",
                }
                if school.curriculum_preset == CurriculumPreset.CBC.value
                else {}
            )
            db.add(
                TermReportRemark(
                    school_id=school.id,
                    term_id=term.id,
                    student_id=student.id,
                    class_teacher_remark=(
                        f"{student.first_name} is attentive in class, completes work on time, "
                        "and collaborates warmly with peers. Keep strengthening daily revision."
                    ),
                    principal_remark=(
                        "Commendable termly discipline and academic commitment. "
                        "Aim even higher in Term 2."
                    ),
                    competencies_json=comp_map,
                    updated_by_user_id=teacher_user.id,
                )
            )
    await db.flush()


async def _seed_attendance_escalations(
    db: AsyncSession,
    school: School,
    parent_user: User,
) -> None:
    """Seed one high-severity consecutive absence flag & matching WhatsApp delivery log."""
    aisha = (
        await db.execute(
            select(Student).where(
                Student.school_id == school.id,
                Student.admission_number == "GA-2026-0004",
            )
        )
    ).scalar_one_or_none()
    if aisha is None:
        return
    enr = (
        (
            await db.execute(
                select(StudentEnrollment).where(
                    StudentEnrollment.school_id == school.id,
                    StudentEnrollment.student_id == aisha.id,
                )
            )
        )
        .scalars()
        .first()
    )
    if enr is None:
        return

    active_term = (
        (
            await db.execute(
                select(Term)
                .where(Term.school_id == school.id)
                .order_by(Term.is_current.desc(), Term.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    valid_days = (
        last_n_in_term_school_days(active_term, anchor=date.today(), count=2)
        if active_term is not None
        else []
    )
    flag_date = valid_days[0] if valid_days else date(2026, 3, 27)

    # Remove any stale holiday-dated demo flags (e.g. Dec 24 / outside term)
    if active_term is not None:
        stale_flags = list(
            (
                await db.execute(
                    select(AttendanceFlag).where(
                        AttendanceFlag.school_id == school.id,
                        AttendanceFlag.student_id == aisha.id,
                        AttendanceFlag.attendance_date > active_term.end_date,
                    )
                )
            ).scalars()
        )
        for sf in stale_flags:
            await db.delete(sf)

    exists_flag = (
        await db.execute(
            select(AttendanceFlag.id).where(
                AttendanceFlag.school_id == school.id,
                AttendanceFlag.student_id == aisha.id,
                AttendanceFlag.attendance_date == flag_date,
            )
        )
    ).first()
    if exists_flag is None:
        db.add(
            AttendanceFlag(
                school_id=school.id,
                student_id=aisha.id,
                stream_id=enr.stream_id,
                attendance_date=flag_date,
                flag_type=AttendanceFlagType.CONSECUTIVE_ABSENCE.value,
                severity=AttendanceFlagSeverity.HIGH.value,
                consecutive_days=2,
                status=AttendanceFlagStatus.OPEN.value,
                parent_notified=True,
                whatsapp_status=DeliveryStatus.DELIVERED.value,
            )
        )
        db.add(
            WhatsAppMessageLog(
                school_id=school.id,
                recipient_user_id=parent_user.id,
                recipient_phone="254734567890",
                category=NotificationCategory.ATTENDANCE_ALERT.value,
                message_body=(
                    "*Urgent Absence Alert (2 Consecutive Days): Aisha Hassan*\n"
                    f"Dear Parent/Guardian, Aisha Hassan (GA-2026-0004) was marked ABSENT on "
                    f"{flag_date.isoformat()}. This marks 2 consecutive school days absent."
                ),
                provider_mode="sandbox_mock",
                external_message_id="wamid.sandbox.seed0001",
                delivery_status=DeliveryStatus.DELIVERED.value,
                metadata_json={"student_id": str(aisha.id), "consecutive_days": 2},
            )
        )
        await db.flush()


async def _seed_operations_demo(
    db: AsyncSession,
    school: School,
    bursar_user: User,
    cateress_user: User,
    teacher_user: User,
) -> None:
    """Idempotently seed Kenyan operations data (Boarding, Finance, Transport, Catering, Games)."""
    from app.modules.catering.models import (
        FoodBudget,
        FoodCategory,
        FoodInventoryItem,
        FoodStockRequest,
        FoodStockRequestStatus,
        MealSlot,
        MealTimetableEntry,
    )
    from app.modules.cocurricular.models import (
        CoCurricularEvent,
        CompetitionLevel,
        EventCategory,
        EventStatus,
        KitCategory,
        SportsKitItem,
    )
    from app.modules.finance.models import (
        FeePayment,
        FeeStructure,
        PaymentChannel,
        PaymentStatus,
    )
    from app.modules.public_site.models import AdmissionsInquiry, InquiryStatus
    from app.modules.students.models import BoardingExeat, BoardingHouse, ExeatStatus
    from app.modules.transport.models import (
        StudentTransportAssignment,
        TransportRoute,
        TransportStop,
    )

    active_term = (
        (
            await db.execute(
                select(Term)
                .where(Term.school_id == school.id)
                .order_by(Term.is_current.desc(), Term.start_date.asc())
            )
        )
        .scalars()
        .first()
    )

    # 1. Boarding Houses & sample Exeat
    existing_house = (
        await db.execute(
            select(BoardingHouse.id).where(BoardingHouse.school_id == school.id).limit(1)
        )
    ).first()
    if existing_house is None:
        db.add_all(
            [
                BoardingHouse(
                    school_id=school.id,
                    name="Kilimanjaro Boys Dorm",
                    gender_restriction="male",
                    capacity=48,
                    patron_or_matron="Mr. Samuel Kipchoge",
                ),
                BoardingHouse(
                    school_id=school.id,
                    name="Mt. Kenya Girls Dorm",
                    gender_restriction="female",
                    capacity=48,
                    patron_or_matron="Mama Lucy Chepkoech",
                ),
            ]
        )
        await db.flush()

    boarder = (
        (
            await db.execute(
                select(Student).where(
                    Student.school_id == school.id,
                    Student.boarding_status == BoardingStatus.BOARDING.value,
                )
            )
        )
        .scalars()
        .first()
    )
    if boarder is not None:
        has_ex = (
            await db.execute(
                select(BoardingExeat.id).where(BoardingExeat.school_id == school.id).limit(1)
            )
        ).first()
        if has_ex is None:
            now = datetime.now(UTC)
            db.add(
                BoardingExeat(
                    school_id=school.id,
                    student_id=boarder.id,
                    reason="Family weekend leave-out",
                    destination="Westlands, Nairobi",
                    departure_at=now,
                    expected_return_at=now + timedelta(days=2),
                    escort_name="David Otieno",
                    escort_phone="+254723456789",
                    status=ExeatStatus.APPROVED.value,
                    approved_by_user_id=bursar_user.id,
                )
            )

    # 2. Nairobi Transport Route & GPS Drop-Off Stops
    has_route = (
        await db.execute(
            select(TransportRoute.id).where(TransportRoute.school_id == school.id).limit(1)
        )
    ).first()
    if has_route is None:
        route = TransportRoute(
            school_id=school.id,
            code="RT-01",
            name="Kileleshwa – Kilimani Express",
            zone_label="West Nairobi",
            vehicle_reg="KDM 412T",
            driver_name="Josephat Kiplagat",
            driver_phone="+254722100309",
            termly_fee_two_way=Decimal("12500.00"),
            termly_fee_one_way=Decimal("7500.00"),
            is_active=True,
        )
        db.add(route)
        await db.flush()
        s1 = TransportStop(
            school_id=school.id,
            route_id=route.id,
            name="Kileleshwa Shell Station",
            stop_order=1,
            latitude=-1.2812,
            longitude=36.7834,
            pickup_time="06:35",
            dropoff_time="16:40",
        )
        s2 = TransportStop(
            school_id=school.id,
            route_id=route.id,
            name="Yaya Centre Gate",
            stop_order=2,
            latitude=-1.2928,
            longitude=36.7879,
            pickup_time="06:50",
            dropoff_time="16:55",
        )
        s3 = TransportStop(
            school_id=school.id,
            route_id=route.id,
            name="Lavington Mall Roundabout",
            stop_order=3,
            latitude=-1.2791,
            longitude=36.7702,
            pickup_time="07:05",
            dropoff_time="17:10",
        )
        db.add_all([s1, s2, s3])
        await db.flush()
        brian = (
            await db.execute(
                select(Student).where(
                    Student.school_id == school.id, Student.admission_number == "GA-2026-0001"
                )
            )
        ).scalar_one_or_none()
        if brian is not None and active_term is not None:
            db.add(
                StudentTransportAssignment(
                    school_id=school.id,
                    student_id=brian.id,
                    academic_year_id=active_term.academic_year_id,
                    route_id=route.id,
                    stop_id=s1.id,
                    trip_mode="two_way",
                    agreed_termly_fee=Decimal("12500.00"),
                    is_active=True,
                )
            )

    # 3. Catering Food Budget, Inventory, Stock Request & Meal Plan
    has_budget = (
        await db.execute(select(FoodBudget.id).where(FoodBudget.school_id == school.id).limit(1))
    ).first()
    if has_budget is None:
        db.add(
            FoodBudget(
                school_id=school.id,
                academic_year_id=active_term.academic_year_id if active_term else None,
                term_id=active_term.id if active_term else None,
                title="Term 1 Whole-School Food Budget",
                allocated_amount=Decimal("650000.00"),
                spent_amount=Decimal("148000.00"),
            )
        )

    has_inv = (
        await db.execute(
            select(FoodInventoryItem.id).where(FoodInventoryItem.school_id == school.id).limit(1)
        )
    ).first()
    if has_inv is None:
        unga = FoodInventoryItem(
            school_id=school.id,
            name="Maize Flour (Unga)",
            category=FoodCategory.GRAINS_CEREALS.value,
            unit="kg",
            current_stock=Decimal("180.00"),
            reorder_level=Decimal("60.00"),
            average_unit_cost=Decimal("110.00"),
        )
        beans = FoodInventoryItem(
            school_id=school.id,
            name="Rosecoco Beans",
            category=FoodCategory.LEGUMES_PROTEINS.value,
            unit="kg",
            current_stock=Decimal("35.00"),
            reorder_level=Decimal("40.00"),
            average_unit_cost=Decimal("155.00"),
        )
        oil = FoodInventoryItem(
            school_id=school.id,
            name="Cooking Oil",
            category=FoodCategory.OILS_SPICES.value,
            unit="litres",
            current_stock=Decimal("60.00"),
            reorder_level=Decimal("25.00"),
            average_unit_cost=Decimal("240.00"),
        )
        db.add_all([unga, beans, oil])
        await db.flush()
        db.add(
            FoodStockRequest(
                school_id=school.id,
                item_id=unga.id,
                quantity_requested=Decimal("45.00"),
                purpose="Opening week ugali & porridge",
                needed_date=date.today() + timedelta(days=1),
                status=FoodStockRequestStatus.PENDING.value,
                requested_by_user_id=cateress_user.id,
            )
        )

    has_meal = (
        await db.execute(
            select(MealTimetableEntry.id).where(MealTimetableEntry.school_id == school.id).limit(1)
        )
    ).first()
    if has_meal is None:
        for dow, menu in [
            (1, "Githeri with cabbage & seasonal fruit"),
            (2, "Rice with beef stew & steamed greens"),
            (3, "Ugali with sukuma wiki & beans"),
            (4, "Chapati with green grams (ndengu)"),
            (5, "Pilau with kachumbari & banana"),
        ]:
            db.add(
                MealTimetableEntry(
                    school_id=school.id,
                    day_of_week=dow,
                    meal_slot=MealSlot.LUNCH.value,
                    audience="all",
                    menu_description=menu,
                    serving_time="13:00",
                )
            )

    # 4. Games Event & Sports Kit
    has_event = (
        await db.execute(
            select(CoCurricularEvent.id).where(CoCurricularEvent.school_id == school.id).limit(1)
        )
    ).first()
    if has_event is None:
        db.add(
            CoCurricularEvent(
                school_id=school.id,
                title="Sub-County Term 1 Athletics Trials",
                category=EventCategory.SPORTS.value,
                sport_or_club="Track & Field",
                competition_level=CompetitionLevel.SUB_COUNTY.value,
                event_date=date(2026, 2, 18),
                venue="Nyayo National Stadium",
                patron_or_coach="Samuel Kipchoge",
                status=EventStatus.UPCOMING.value,
                created_by_user_id=teacher_user.id,
            )
        )
    has_kit = (
        await db.execute(
            select(SportsKitItem.id).where(SportsKitItem.school_id == school.id).limit(1)
        )
    ).first()
    if has_kit is None:
        db.add(
            SportsKitItem(
                school_id=school.id,
                item_code="KIT-FB-01",
                name="Greenhills Football Jersey Set (Home Orange)",
                category=KitCategory.JERSEY_UNIFORM.value,
                sport_name="Football",
                size_or_spec="Junior M/L",
                total_quantity=22,
                available_quantity=22,
                storage_location="Games Store Cabinet B",
            )
        )

    # 5. Finance Fee Structure & 1 Unmatched M-Pesa Payment (so Bursar home is populated)
    has_fs = (
        await db.execute(
            select(FeeStructure.id).where(FeeStructure.school_id == school.id).limit(1)
        )
    ).first()
    if has_fs is None and active_term is not None:
        db.add(
            FeeStructure(
                school_id=school.id,
                academic_year_id=active_term.academic_year_id,
                term_id=active_term.id,
                name="Term 1 Day Tuition & Activity",
                boarding_status="day",
                items_json=[
                    {
                        "vote_head": "Tuition & Learning Materials",
                        "amount": 24000,
                        "category": "tuition",
                    },
                    {"vote_head": "Activity & Exams", "amount": 4500, "category": "exam"},
                ],
                total_amount=Decimal("28500.00"),
                due_date=date(2026, 2, 15),
            )
        )
    has_pay = (
        await db.execute(select(FeePayment.id).where(FeePayment.school_id == school.id).limit(1))
    ).first()
    if has_pay is None:
        db.add(
            FeePayment(
                school_id=school.id,
                receipt_number="RCP-2026-0001",
                channel=PaymentChannel.MPESA_PAYBILL.value,
                amount=Decimal("15000.00"),
                currency="KES",
                external_reference="SMK99812A",
                payer_name="Grace Mwangi",
                payer_phone="254712345678",
                account_reference="GA-2026-001",
                status=PaymentStatus.UNMATCHED.value,
                paid_at=datetime.now(UTC),
                notes="Typo in admission number — ready for Bursar reconciliation",
            )
        )

    # 6. Public Admissions Inquiry (so Secretary & School Admin homes show waiting inquiry)
    has_inq = (
        await db.execute(
            select(AdmissionsInquiry.id).where(AdmissionsInquiry.school_id == school.id).limit(1)
        )
    ).first()
    if has_inq is None:
        db.add(
            AdmissionsInquiry(
                school_id=school.id,
                parent_name="Anne Njoroge",
                parent_phone="+254711223344",
                parent_email="anne.njoroge@example.com",
                learner_name="Wanjiru Njoroge",
                target_grade="Grade 4",
                boarding_preference="day",
                message="Requesting Term 1 2027 admission interview and fee structure.",
                status=InquiryStatus.NEW.value,
            )
        )

    # 7. ODPC Data Retention Policy + Sample Guardian Consent (Phase 4)
    from app.modules.schools.models import SchoolDataRetentionPolicy
    from app.modules.students.models import ConsentPurpose, StudentGuardianConsent

    has_ret = (
        await db.execute(
            select(SchoolDataRetentionPolicy.id)
            .where(SchoolDataRetentionPolicy.school_id == school.id)
            .limit(1)
        )
    ).first()
    if has_ret is None:
        db.add(
            SchoolDataRetentionPolicy(
                school_id=school.id,
                academic_records_years=10,
                medical_records_years=7,
                discipline_records_years=5,
                finance_records_years=7,
                admissions_inquiries_years=2,
                inactive_guardian_years=3,
                dpo_name="Amina Ochieng",
                dpo_email="dpo@smartskuli.com",
                odpc_registration_number="ODPC-KE-2026-0194",
                child_data_safeguards_note=(
                    "Learner records are processed under the Kenya Data Protection Act "
                    "(ODPC Guidance Note on Children's Data) with verified guardian consent "
                    "and immutable medical access logging."
                ),
                last_reviewed_at=datetime.now(UTC),
            )
        )

    first_student = (
        (await db.execute(select(Student).where(Student.school_id == school.id).limit(1)))
        .scalars()
        .first()
    )
    if first_student is not None:
        if not first_student.county_of_birth:
            first_student.county_of_birth = "Nairobi"
            first_student.sub_county_of_birth = "Westlands"
            first_student.religion = "Christian"
        has_consent = (
            await db.execute(
                select(StudentGuardianConsent.id)
                .where(
                    StudentGuardianConsent.school_id == school.id,
                    StudentGuardianConsent.student_id == first_student.id,
                )
                .limit(1)
            )
        ).first()
        if has_consent is None:
            now_ts = datetime.now(UTC)
            db.add_all(
                [
                    StudentGuardianConsent(
                        school_id=school.id,
                        student_id=first_student.id,
                        purpose=ConsentPurpose.DATA_PROCESSING.value,
                        granted=True,
                        guardian_name="Grace Mwangi",
                        consented_at=now_ts,
                    ),
                    StudentGuardianConsent(
                        school_id=school.id,
                        student_id=first_student.id,
                        purpose=ConsentPurpose.MEDICAL_CARE.value,
                        granted=True,
                        guardian_name="Grace Mwangi",
                        consented_at=now_ts,
                    ),
                    StudentGuardianConsent(
                        school_id=school.id,
                        student_id=first_student.id,
                        purpose=ConsentPurpose.WHATSAPP_NOTIFICATIONS.value,
                        granted=True,
                        guardian_name="Grace Mwangi",
                        consented_at=now_ts,
                    ),
                ]
            )
    await db.flush()


if __name__ == "__main__":
    asyncio.run(seed())
