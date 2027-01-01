from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.modules.academics.models import (
    AcademicYear,
    GradeLevel,
    Stream,
    StreamSubject,
    Subject,
    Term,
)
from app.modules.auth.models import SchoolMembership, User
from app.modules.grading.models import (
    ExamCycle,
    ExamCycleType,
    ExamMark,
    GradingScheme,
    TermReportRemark,
)
from app.modules.grading.presets import (
    CBC_DEFAULT_COMPETENCIES,
    default_bands_for_preset,
    default_principal_remark,
    evaluate_percentage,
    mean_points_to_grade,
    sorted_bands,
)
from app.modules.grading.schemas import (
    BulkMarksUpsertRequest,
    ExamCycleCreate,
    ExamCycleOut,
    ExamCycleUpdate,
    GradeBandSchema,
    GradingSchemeOut,
    GradingSchemeUpdate,
    MarksheetOut,
    MarksheetRowOut,
    MarksheetSummaryOut,
    MeritListOut,
    MeritListRowOut,
    ReportAttendanceSummary,
    ReportCardExamColumn,
    ReportCardSubjectRow,
    ReportDisciplineSummary,
    StudentReportCardOut,
    SubjectAnalysisItemOut,
    SubjectAnalysisOut,
    TermReportRemarksUpsert,
)
from app.modules.students.models import (
    AttendanceStatus,
    DisciplineApprovalStatus,
    DisciplineCategory,
    DisciplineRecord,
    EnrollmentStatus,
    Student,
    StudentAttendance,
    StudentEnrollment,
    StudentSubjectExemption,
    StudentSubjectScore,
)
from app.modules.students.service import assert_can_view_student


def _scheme_to_out(scheme: GradingScheme) -> GradingSchemeOut:
    ordered = sorted_bands(list(scheme.bands_json or []))
    return GradingSchemeOut(
        id=scheme.id,
        name=scheme.name,
        curriculum_preset=scheme.curriculum_preset,
        is_default=scheme.is_default,
        bands=[GradeBandSchema(**b) for b in ordered],
    )


async def ensure_default_grading_scheme(
    db: AsyncSession, school_id: UUID, curriculum_preset: str
) -> GradingScheme:
    scheme = (
        (
            await db.execute(
                select(GradingScheme)
                .where(GradingScheme.school_id == school_id)
                .order_by(GradingScheme.is_default.desc(), GradingScheme.created_at.asc())
            )
        )
        .scalars()
        .first()
    )
    if scheme is not None:
        return scheme

    name, bands = default_bands_for_preset(curriculum_preset)
    scheme = GradingScheme(
        school_id=school_id,
        name=name,
        curriculum_preset=curriculum_preset or "cbc",
        is_default=True,
        bands_json=bands,
    )
    db.add(scheme)
    await db.flush()
    return scheme


async def list_grading_schemes(db: AsyncSession, ctx: TenantContext) -> list[GradingSchemeOut]:
    await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    rows = list(
        (
            await db.execute(
                select(GradingScheme)
                .where(GradingScheme.school_id == ctx.school.id)
                .order_by(GradingScheme.is_default.desc(), GradingScheme.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [_scheme_to_out(s) for s in rows]


async def update_grading_scheme(
    db: AsyncSession,
    ctx: TenantContext,
    scheme_id: UUID,
    payload: GradingSchemeUpdate,
) -> GradingSchemeOut:
    scheme = (
        await db.execute(
            select(GradingScheme).where(
                GradingScheme.id == scheme_id, GradingScheme.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if scheme is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Grading scheme not found"
        )
    if payload.name:
        scheme.name = payload.name.strip()
    scheme.bands_json = sorted_bands([b.model_dump() for b in payload.bands])
    await db.flush()
    return _scheme_to_out(scheme)


# --- Exam Cycles ---


async def list_exam_cycles(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    term_id: UUID | None = None,
) -> list[ExamCycleOut]:
    stmt = (
        select(ExamCycle, Term.name)
        .join(Term, ExamCycle.term_id == Term.id)
        .where(ExamCycle.school_id == ctx.school.id)
    )
    if term_id is not None:
        stmt = stmt.where(ExamCycle.term_id == term_id)

    rows = (
        await db.execute(
            stmt.order_by(ExamCycle.exam_date.asc().nulls_last(), ExamCycle.created_at.asc())
        )
    ).all()

    counts_rows = (
        await db.execute(
            select(ExamMark.exam_cycle_id, func.count(ExamMark.id))
            .where(ExamMark.school_id == ctx.school.id)
            .group_by(ExamMark.exam_cycle_id)
        )
    ).all()
    counts = {cid: int(cnt) for cid, cnt in counts_rows}

    return [
        ExamCycleOut(
            id=cycle.id,
            academic_year_id=cycle.academic_year_id,
            term_id=cycle.term_id,
            term_name=term_name,
            name=cycle.name,
            exam_type=ExamCycleType(cycle.exam_type),
            weight_percent=float(cycle.weight_percent),
            max_score=float(cycle.max_score),
            exam_date=cycle.exam_date,
            is_published=cycle.is_published,
            marks_count=counts.get(cycle.id, 0),
            created_at=cycle.created_at,
        )
        for cycle, term_name in rows
    ]


async def create_exam_cycle(
    db: AsyncSession, ctx: TenantContext, payload: ExamCycleCreate
) -> ExamCycleOut:
    term = (
        await db.execute(
            select(Term).where(Term.id == payload.term_id, Term.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")

    dup = (
        await db.execute(
            select(ExamCycle).where(
                ExamCycle.school_id == ctx.school.id,
                ExamCycle.term_id == term.id,
                ExamCycle.name == payload.name.strip(),
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An exam cycle with this name already exists in the selected term",
        )

    cycle = ExamCycle(
        school_id=ctx.school.id,
        academic_year_id=payload.academic_year_id or term.academic_year_id,
        term_id=term.id,
        name=payload.name.strip(),
        exam_type=payload.exam_type.value,
        weight_percent=Decimal(str(round(payload.weight_percent, 2))),
        max_score=Decimal(str(round(payload.max_score, 2))),
        exam_date=payload.exam_date,
        is_published=payload.is_published,
        created_by_user_id=ctx.user.id,
    )
    db.add(cycle)
    await db.flush()
    return ExamCycleOut(
        id=cycle.id,
        academic_year_id=cycle.academic_year_id,
        term_id=cycle.term_id,
        term_name=term.name,
        name=cycle.name,
        exam_type=ExamCycleType(cycle.exam_type),
        weight_percent=float(cycle.weight_percent),
        max_score=float(cycle.max_score),
        exam_date=cycle.exam_date,
        is_published=cycle.is_published,
        marks_count=0,
        created_at=cycle.created_at,
    )


async def update_exam_cycle(
    db: AsyncSession,
    ctx: TenantContext,
    exam_cycle_id: UUID,
    payload: ExamCycleUpdate,
) -> ExamCycleOut:
    row = (
        await db.execute(
            select(ExamCycle, Term.name)
            .join(Term, ExamCycle.term_id == Term.id)
            .where(ExamCycle.id == exam_cycle_id, ExamCycle.school_id == ctx.school.id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam cycle not found")
    cycle, term_name = row

    if payload.name is not None:
        cycle.name = payload.name.strip()
    if payload.exam_type is not None:
        cycle.exam_type = payload.exam_type.value
    if payload.weight_percent is not None:
        cycle.weight_percent = Decimal(str(round(payload.weight_percent, 2)))
    if payload.max_score is not None:
        cycle.max_score = Decimal(str(round(payload.max_score, 2)))
    if payload.exam_date is not None:
        cycle.exam_date = payload.exam_date
    if payload.is_published is not None:
        cycle.is_published = payload.is_published

    await db.flush()
    marks_count = int(
        (
            await db.execute(
                select(func.count(ExamMark.id)).where(
                    ExamMark.school_id == ctx.school.id, ExamMark.exam_cycle_id == cycle.id
                )
            )
        ).scalar()
        or 0
    )
    return ExamCycleOut(
        id=cycle.id,
        academic_year_id=cycle.academic_year_id,
        term_id=cycle.term_id,
        term_name=term_name,
        name=cycle.name,
        exam_type=ExamCycleType(cycle.exam_type),
        weight_percent=float(cycle.weight_percent),
        max_score=float(cycle.max_score),
        exam_date=cycle.exam_date,
        is_published=cycle.is_published,
        marks_count=marks_count,
        created_at=cycle.created_at,
    )


async def delete_exam_cycle(db: AsyncSession, ctx: TenantContext, exam_cycle_id: UUID) -> None:
    cycle = (
        await db.execute(
            select(ExamCycle).where(
                ExamCycle.id == exam_cycle_id, ExamCycle.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam cycle not found")
    await db.delete(cycle)
    await db.flush()


# --- Marksheet & Bulk Class Marks Entry ---


async def _load_stream_subject_teacher(
    db: AsyncSession,
    school_id: UUID,
    academic_year_id: UUID,
    stream_id: UUID,
    subject_id: UUID,
) -> tuple[str | None, str | None]:
    row = (
        await db.execute(
            select(User.full_name, SchoolMembership.staff_number)
            .select_from(StreamSubject)
            .join(SchoolMembership, StreamSubject.teacher_membership_id == SchoolMembership.id)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                StreamSubject.school_id == school_id,
                StreamSubject.academic_year_id == academic_year_id,
                StreamSubject.stream_id == stream_id,
                StreamSubject.subject_id == subject_id,
            )
        )
    ).first()
    if row is None:
        return None, None
    return row[0], row[1]


async def get_class_marksheet(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    exam_cycle_id: UUID,
    stream_id: UUID,
    subject_id: UUID,
) -> MarksheetOut:
    scheme = await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    scheme_out = _scheme_to_out(scheme)

    cycle_row = (
        await db.execute(
            select(ExamCycle, Term.name)
            .join(Term, ExamCycle.term_id == Term.id)
            .where(ExamCycle.id == exam_cycle_id, ExamCycle.school_id == ctx.school.id)
        )
    ).first()
    if cycle_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam cycle not found")
    cycle, term_name = cycle_row

    stream_row = (
        await db.execute(
            select(Stream, GradeLevel.name)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(Stream.id == stream_id, Stream.school_id == ctx.school.id)
        )
    ).first()
    if stream_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")
    stream, grade_name = stream_row

    subject = (
        await db.execute(
            select(Subject).where(Subject.id == subject_id, Subject.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    # Fetch enrolled students in this stream for the exam's academic year
    enrolled_students = list(
        (
            await db.execute(
                select(Student)
                .join(StudentEnrollment, StudentEnrollment.student_id == Student.id)
                .where(
                    Student.school_id == ctx.school.id,
                    StudentEnrollment.school_id == ctx.school.id,
                    StudentEnrollment.stream_id == stream.id,
                    StudentEnrollment.academic_year_id == cycle.academic_year_id,
                    StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                )
                .order_by(Student.admission_number.asc(), Student.first_name.asc())
            )
        )
        .scalars()
        .all()
    )

    # Check default-all-subjects OPT-OUT exemptions so opted-out students are excluded!
    exempt_ids = set(
        (
            await db.execute(
                select(StudentSubjectExemption.student_id).where(
                    StudentSubjectExemption.school_id == ctx.school.id,
                    StudentSubjectExemption.academic_year_id == cycle.academic_year_id,
                    StudentSubjectExemption.subject_id == subject.id,
                )
            )
        )
        .scalars()
        .all()
    )

    eligible_students = [s for s in enrolled_students if s.id not in exempt_ids]
    excluded_count = len(enrolled_students) - len(eligible_students)

    existing_marks = {
        m.student_id: m
        for m in (
            await db.execute(
                select(ExamMark).where(
                    ExamMark.school_id == ctx.school.id,
                    ExamMark.exam_cycle_id == cycle.id,
                    ExamMark.subject_id == subject.id,
                )
            )
        )
        .scalars()
        .all()
    }

    rows: list[MarksheetRowOut] = []
    pcts: list[float] = []
    pts: list[float] = []
    absent_count = 0
    dist: dict[str, int] = {b.grade: 0 for b in scheme_out.bands}

    for student in eligible_students:
        m = existing_marks.get(student.id)
        if m is not None:
            if m.is_absent:
                absent_count += 1
            elif m.percentage is not None:
                p_val = float(m.percentage)
                pcts.append(p_val)
                if m.points is not None:
                    pts.append(float(m.points))
                if m.grade_label:
                    dist[m.grade_label] = dist.get(m.grade_label, 0) + 1

            rows.append(
                MarksheetRowOut(
                    student_id=student.id,
                    admission_number=student.admission_number,
                    full_name=student.full_name,
                    photo_url=student.photo_url,
                    gender=student.gender,
                    boarding_status=student.boarding_status,
                    raw_score=float(m.raw_score) if m.raw_score is not None else None,
                    max_score=float(m.max_score),
                    percentage=float(m.percentage) if m.percentage is not None else None,
                    grade_label=m.grade_label,
                    points=float(m.points) if m.points is not None else None,
                    is_absent=m.is_absent,
                    remarks=m.remarks,
                )
            )
        else:
            rows.append(
                MarksheetRowOut(
                    student_id=student.id,
                    admission_number=student.admission_number,
                    full_name=student.full_name,
                    photo_url=student.photo_url,
                    gender=student.gender,
                    boarding_status=student.boarding_status,
                    raw_score=None,
                    max_score=float(cycle.max_score),
                    percentage=None,
                    grade_label=None,
                    points=None,
                    is_absent=False,
                    remarks=None,
                )
            )

    mean_pct = round(sum(pcts) / len(pcts), 2) if pcts else None
    mean_pts = round(sum(pts) / len(pts), 2) if pts else None
    mean_grade = mean_points_to_grade(mean_pts, scheme.bands_json) if mean_pts is not None else None

    teacher_name, teacher_staff_no = await _load_stream_subject_teacher(
        db, ctx.school.id, cycle.academic_year_id, stream.id, subject.id
    )

    marks_count = int(
        (
            await db.execute(
                select(func.count(ExamMark.id)).where(
                    ExamMark.school_id == ctx.school.id, ExamMark.exam_cycle_id == cycle.id
                )
            )
        ).scalar()
        or 0
    )

    return MarksheetOut(
        exam_cycle=ExamCycleOut(
            id=cycle.id,
            academic_year_id=cycle.academic_year_id,
            term_id=cycle.term_id,
            term_name=term_name,
            name=cycle.name,
            exam_type=ExamCycleType(cycle.exam_type),
            weight_percent=float(cycle.weight_percent),
            max_score=float(cycle.max_score),
            exam_date=cycle.exam_date,
            is_published=cycle.is_published,
            marks_count=marks_count,
            created_at=cycle.created_at,
        ),
        stream_id=stream.id,
        stream_label=f"{grade_name} {stream.name}",
        subject_id=subject.id,
        subject_code=subject.code,
        subject_name=subject.name,
        teacher_name=teacher_name,
        teacher_staff_number=teacher_staff_no,
        excluded_exempt_count=excluded_count,
        grading_scheme=scheme_out,
        rows=rows,
        summary=MarksheetSummaryOut(
            total_eligible=len(eligible_students),
            entered_count=len(pcts),
            absent_count=absent_count,
            mean_percentage=mean_pct,
            mean_points=mean_pts,
            mean_grade=mean_grade,
            highest_percentage=round(max(pcts), 2) if pcts else None,
            lowest_percentage=round(min(pcts), 2) if pcts else None,
            grade_distribution=dist,
        ),
    )


async def bulk_upsert_marks(
    db: AsyncSession,
    ctx: TenantContext,
    payload: BulkMarksUpsertRequest,
) -> MarksheetOut:
    scheme = await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    cycle = (
        await db.execute(
            select(ExamCycle).where(
                ExamCycle.id == payload.exam_cycle_id, ExamCycle.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if cycle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam cycle not found")

    stream = (
        await db.execute(
            select(Stream).where(Stream.id == payload.stream_id, Stream.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if stream is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")

    subject = (
        await db.execute(
            select(Subject).where(
                Subject.id == payload.subject_id, Subject.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    max_score_f = float(cycle.max_score)
    student_ids = {e.student_id for e in payload.entries}

    # Ignore students who are opted out of this subject
    exempt_ids = set(
        (
            await db.execute(
                select(StudentSubjectExemption.student_id).where(
                    StudentSubjectExemption.school_id == ctx.school.id,
                    StudentSubjectExemption.academic_year_id == cycle.academic_year_id,
                    StudentSubjectExemption.subject_id == subject.id,
                    StudentSubjectExemption.student_id.in_(student_ids),
                )
            )
        )
        .scalars()
        .all()
    )

    existing_marks = {
        m.student_id: m
        for m in (
            await db.execute(
                select(ExamMark).where(
                    ExamMark.school_id == ctx.school.id,
                    ExamMark.exam_cycle_id == cycle.id,
                    ExamMark.subject_id == subject.id,
                    ExamMark.student_id.in_(student_ids),
                )
            )
        )
        .scalars()
        .all()
    }

    existing_profile_scores = {
        s.student_id: s
        for s in (
            await db.execute(
                select(StudentSubjectScore).where(
                    StudentSubjectScore.school_id == ctx.school.id,
                    StudentSubjectScore.term_id == cycle.term_id,
                    StudentSubjectScore.subject_id == subject.id,
                    StudentSubjectScore.assessment_name == cycle.name[:80],
                    StudentSubjectScore.student_id.in_(student_ids),
                )
            )
        )
        .scalars()
        .all()
    }

    for entry in payload.entries:
        if entry.student_id in exempt_ids:
            continue

        if entry.is_absent:
            raw_dec = None
            pct_dec = None
            grade_lbl = "ABS"
            pts_dec = None
            remark = entry.remarks.strip() if entry.remarks else "Absent"
        elif entry.raw_score is None:
            # Blank entry without absent flag -> leave untouched if not previously stored
            continue
        else:
            if entry.raw_score > max_score_f:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Score {entry.raw_score} exceeds exam maximum ({max_score_f})",
                )
            pct = round((entry.raw_score / max_score_f) * 100.0, 2) if max_score_f > 0 else 0.0
            grade_lbl, pts_val, default_rem = evaluate_percentage(pct, scheme.bands_json)
            raw_dec = Decimal(str(round(entry.raw_score, 2)))
            pct_dec = Decimal(str(pct))
            pts_dec = Decimal(str(round(pts_val, 1)))
            remark = (
                entry.remarks.strip()
                if entry.remarks and entry.remarks.strip()
                else default_rem[:255]
            )

        mark = existing_marks.get(entry.student_id)
        if mark is None:
            db.add(
                ExamMark(
                    school_id=ctx.school.id,
                    exam_cycle_id=cycle.id,
                    student_id=entry.student_id,
                    stream_id=stream.id,
                    subject_id=subject.id,
                    raw_score=raw_dec,
                    max_score=cycle.max_score,
                    percentage=pct_dec,
                    grade_label=grade_lbl,
                    points=pts_dec,
                    is_absent=entry.is_absent,
                    remarks=remark,
                    recorded_by_user_id=ctx.user.id,
                )
            )
        else:
            mark.stream_id = stream.id
            mark.raw_score = raw_dec
            mark.max_score = cycle.max_score
            mark.percentage = pct_dec
            mark.grade_label = grade_lbl
            mark.points = pts_dec
            mark.is_absent = entry.is_absent
            mark.remarks = remark
            mark.recorded_by_user_id = ctx.user.id

        # Keep Student Profile's `student_subject_scores` synced automatically!
        if not entry.is_absent and raw_dec is not None:
            prof_score = existing_profile_scores.get(entry.student_id)
            if prof_score is None:
                db.add(
                    StudentSubjectScore(
                        school_id=ctx.school.id,
                        student_id=entry.student_id,
                        academic_year_id=cycle.academic_year_id,
                        term_id=cycle.term_id,
                        subject_id=subject.id,
                        assessment_name=cycle.name[:80],
                        score=raw_dec,
                        max_score=cycle.max_score,
                        grade_label=grade_lbl,
                        remarks=remark,
                        recorded_by_user_id=ctx.user.id,
                    )
                )
            else:
                prof_score.score = raw_dec
                prof_score.max_score = cycle.max_score
                prof_score.grade_label = grade_lbl
                prof_score.remarks = remark

    await db.flush()
    return await get_class_marksheet(
        db,
        ctx,
        exam_cycle_id=payload.exam_cycle_id,
        stream_id=payload.stream_id,
        subject_id=payload.subject_id,
    )


# --- Internal Shared Analytics Aggregation (Merit List + Report Cards) ---


def _assign_competition_ranks(items: list[tuple[UUID, float]]) -> dict[UUID, int]:
    """Standard school merit ranking (1, 2, 2, 4) ordered descending by score."""
    ordered = sorted(items, key=lambda x: x[1], reverse=True)
    ranks: dict[UUID, int] = {}
    last_val: float | None = None
    last_rank = 0
    for idx, (sid, val) in enumerate(ordered, start=1):
        rounded = round(val, 4)
        if last_val is not None and rounded == last_val:
            ranks[sid] = last_rank
        else:
            ranks[sid] = idx
            last_rank = idx
            last_val = rounded
    return ranks


async def _compute_student_aggregates(
    db: AsyncSession,
    school_id: UUID,
    bands: list[dict],
    exam_cycles: list[ExamCycle],
    *,
    stream_ids: set[UUID] | None = None,
) -> dict[UUID, dict]:
    """
    Compute weighted or single-exam performance per student across the provided `exam_cycles`.
    Returns `{student_id: {subjects_done, total_marks, mean_percentage, mean_points, mean_grade,
    subject_percentages: {subject_id: weighted_pct}}}`.
    """
    if not exam_cycles:
        return {}

    cycle_ids = [c.id for c in exam_cycles]
    weights = {c.id: float(c.weight_percent) for c in exam_cycles}

    stmt = select(ExamMark).where(
        ExamMark.school_id == school_id,
        ExamMark.exam_cycle_id.in_(cycle_ids),
        ExamMark.is_absent.is_(False),
        ExamMark.percentage.is_not(None),
    )
    if stream_ids is not None:
        stmt = stmt.where(ExamMark.stream_id.in_(stream_ids))

    marks = list((await db.execute(stmt)).scalars().all())
    # Group by student -> subject -> list[(exam_cycle_id, pct)]
    by_student: dict[UUID, dict[UUID, list[tuple[UUID, float]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for m in marks:
        by_student[m.student_id][m.subject_id].append((m.exam_cycle_id, float(m.percentage)))

    results: dict[UUID, dict] = {}
    for student_id, subj_map in by_student.items():
        subj_pcts: dict[UUID, float] = {}
        subj_pts: list[float] = []
        for subject_id, pairs in subj_map.items():
            if len(exam_cycles) == 1:
                w_pct = pairs[0][1]
            else:
                total_w = sum(weights.get(cid, 1.0) for cid, _ in pairs)
                if total_w <= 0:
                    w_pct = sum(p for _, p in pairs) / len(pairs)
                else:
                    w_pct = sum(p * weights.get(cid, 1.0) for cid, p in pairs) / total_w
            w_pct = round(w_pct, 2)
            subj_pcts[subject_id] = w_pct
            _, pts_val, _ = evaluate_percentage(w_pct, bands)
            subj_pts.append(pts_val)

        if not subj_pcts:
            continue
        total_marks = round(sum(subj_pcts.values()), 2)
        mean_pct = round(total_marks / len(subj_pcts), 2)
        mean_pts = round(sum(subj_pts) / len(subj_pts), 2)
        results[student_id] = {
            "subjects_done": len(subj_pcts),
            "total_marks": total_marks,
            "mean_percentage": mean_pct,
            "mean_points": mean_pts,
            "mean_grade": mean_points_to_grade(mean_pts, bands),
            "subject_percentages": subj_pcts,
        }
    return results


# --- Merit List & Deviation Analysis ---


async def get_merit_list(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    term_id: UUID,
    exam_cycle_id: UUID | None = None,
    compare_exam_id: UUID | None = None,
    grade_level_id: UUID | None = None,
    stream_id: UUID | None = None,
    gender: str | None = None,
    boarding_status: str | None = None,
) -> MeritListOut:
    scheme = await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    scheme_out = _scheme_to_out(scheme)

    term_row = (
        await db.execute(
            select(Term, AcademicYear.name)
            .join(AcademicYear, Term.academic_year_id == AcademicYear.id)
            .where(Term.id == term_id, Term.school_id == ctx.school.id)
        )
    ).first()
    if term_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
    term, year_name = term_row

    term_cycles = list(
        (
            await db.execute(
                select(ExamCycle)
                .where(ExamCycle.school_id == ctx.school.id, ExamCycle.term_id == term.id)
                .order_by(ExamCycle.exam_date.asc().nulls_last(), ExamCycle.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    compare_cycle: ExamCycle | None = None
    if exam_cycle_id is not None:
        selected_cycle = next((c for c in term_cycles if c.id == exam_cycle_id), None)
        if selected_cycle is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Exam cycle not found in this term"
            )
        active_cycles = [selected_cycle]
        mode = "single_exam"
        exam_title = selected_cycle.name
        weights_summary = (
            f"Single exam ({selected_cycle.name} · max {float(selected_cycle.max_score):g})"
        )
        # Auto-select previous exam in same term for deviation if user didn't pick compare_exam_id
        if compare_exam_id is not None:
            compare_cycle = next((c for c in term_cycles if c.id == compare_exam_id), None)
        else:
            idx = term_cycles.index(selected_cycle)
            if idx > 0:
                compare_cycle = term_cycles[idx - 1]
    else:
        active_cycles = term_cycles
        mode = "weighted_term"
        exam_title = f"{term.name} Weighted Aggregate"
        weights_summary = (
            " + ".join(f"{c.name} ({float(c.weight_percent):g}%)" for c in term_cycles)
            if term_cycles
            else "No exam cycles configured"
        )
        if compare_exam_id is not None:
            compare_cycle = next((c for c in term_cycles if c.id == compare_exam_id), None)
        elif len(term_cycles) >= 2:
            # Default compare weighted term against the first exam (Opener / CAT 1)
            compare_cycle = term_cycles[0]

    # Resolve cohort streams (for accurate Overall Grade Rank vs Stream Rank)
    stream_stmt = (
        select(Stream, GradeLevel.name)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .where(Stream.school_id == ctx.school.id)
    )
    if grade_level_id is not None:
        stream_stmt = stream_stmt.where(Stream.grade_level_id == grade_level_id)
    elif stream_id is not None:
        target_stream = (
            await db.execute(
                select(Stream).where(Stream.id == stream_id, Stream.school_id == ctx.school.id)
            )
        ).scalar_one_or_none()
        if target_stream is not None:
            stream_stmt = stream_stmt.where(Stream.grade_level_id == target_stream.grade_level_id)

    cohort_streams = (await db.execute(stream_stmt)).all()
    cohort_stream_ids = {s.id for s, _ in cohort_streams}
    stream_labels = {s.id: f"{g_name} {s.name}" for s, g_name in cohort_streams}

    # Load enrollments & students for the cohort
    enroll_rows = (
        await db.execute(
            select(Student, StudentEnrollment.stream_id)
            .join(StudentEnrollment, StudentEnrollment.student_id == Student.id)
            .where(
                Student.school_id == ctx.school.id,
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.academic_year_id == term.academic_year_id,
                StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                StudentEnrollment.stream_id.in_(cohort_stream_ids) if cohort_stream_ids else True,
            )
        )
    ).all()
    student_map: dict[UUID, tuple[Student, UUID]] = {st.id: (st, sid) for st, sid in enroll_rows}

    agg = await _compute_student_aggregates(
        db,
        ctx.school.id,
        scheme.bands_json,
        active_cycles,
        stream_ids=cohort_stream_ids if cohort_stream_ids else None,
    )
    prev_agg = (
        await _compute_student_aggregates(
            db,
            ctx.school.id,
            scheme.bands_json,
            [compare_cycle],
            stream_ids=cohort_stream_ids if cohort_stream_ids else None,
        )
        if compare_cycle is not None
        else {}
    )

    # Rank across full grade cohort first, then per stream
    scored_ids = [sid for sid in agg if sid in student_map]
    overall_ranks = _assign_competition_ranks(
        [(sid, agg[sid]["mean_points"] * 1000 + agg[sid]["mean_percentage"]) for sid in scored_ids]
    )

    by_stream: dict[UUID, list[tuple[UUID, float]]] = defaultdict(list)
    for sid in scored_ids:
        _, st_stream_id = student_map[sid]
        by_stream[st_stream_id].append(
            (sid, agg[sid]["mean_points"] * 1000 + agg[sid]["mean_percentage"])
        )
    stream_ranks: dict[UUID, int] = {}
    for _, items in by_stream.items():
        stream_ranks.update(_assign_competition_ranks(items))

    # Build filtered rows
    rows: list[MeritListRowOut] = []
    for sid in scored_ids:
        st, st_stream_id = student_map[sid]
        if stream_id is not None and st_stream_id != stream_id:
            continue
        if gender and gender.strip() and st.gender.lower() != gender.strip().lower():
            continue
        if (
            boarding_status
            and boarding_status.strip()
            and st.boarding_status.lower() != boarding_status.strip().lower()
        ):
            continue

        cur = agg[sid]
        prev = prev_agg.get(sid)
        prev_pts = prev["mean_points"] if prev else None
        deviation = round(cur["mean_points"] - prev_pts, 2) if prev_pts is not None else None
        rows.append(
            MeritListRowOut(
                student_id=st.id,
                admission_number=st.admission_number,
                full_name=st.full_name,
                photo_url=st.photo_url,
                gender=st.gender,
                boarding_status=st.boarding_status,
                stream_id=st_stream_id,
                stream_label=stream_labels.get(st_stream_id, "—"),
                subjects_done=cur["subjects_done"],
                total_marks=cur["total_marks"],
                mean_percentage=cur["mean_percentage"],
                mean_points=cur["mean_points"],
                mean_grade=cur["mean_grade"],
                stream_rank=stream_ranks.get(sid, 0),
                overall_rank=overall_ranks.get(sid, 0),
                previous_mean_points=prev_pts,
                deviation=deviation,
            )
        )

    rows.sort(key=lambda r: (r.overall_rank, -r.mean_percentage, r.admission_number))

    class_mean_pct = round(sum(r.mean_percentage for r in rows) / len(rows), 2) if rows else None
    class_mean_pts = round(sum(r.mean_points for r in rows) / len(rows), 2) if rows else None
    class_mean_grade = (
        mean_points_to_grade(class_mean_pts, scheme.bands_json)
        if class_mean_pts is not None
        else None
    )
    devs = [r.deviation for r in rows if r.deviation is not None]
    class_dev = round(sum(devs) / len(devs), 2) if devs else None

    return MeritListOut(
        term_id=term.id,
        term_name=term.name,
        academic_year_name=year_name,
        mode=mode,
        exam_title=exam_title,
        compare_exam_title=compare_cycle.name if compare_cycle else None,
        weights_summary=weights_summary,
        total_students=len(rows),
        class_mean_percentage=class_mean_pct,
        class_mean_points=class_mean_pts,
        class_mean_grade=class_mean_grade,
        class_deviation=class_dev,
        grading_scheme=scheme_out,
        rows=rows,
    )


# --- Subject Analysis (Zeraki-Style Per-Subject Breakdown) ---


async def get_subject_analysis(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    term_id: UUID,
    exam_cycle_id: UUID | None = None,
    compare_exam_id: UUID | None = None,
    grade_level_id: UUID | None = None,
    stream_id: UUID | None = None,
) -> SubjectAnalysisOut:
    scheme = await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    scheme_out = _scheme_to_out(scheme)

    term = (
        await db.execute(select(Term).where(Term.id == term_id, Term.school_id == ctx.school.id))
    ).scalar_one_or_none()
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")

    term_cycles = list(
        (
            await db.execute(
                select(ExamCycle)
                .where(ExamCycle.school_id == ctx.school.id, ExamCycle.term_id == term.id)
                .order_by(ExamCycle.exam_date.asc().nulls_last(), ExamCycle.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    compare_cycle: ExamCycle | None = None
    if exam_cycle_id is not None:
        selected = next((c for c in term_cycles if c.id == exam_cycle_id), None)
        if selected is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Exam cycle not found"
            )
        active_cycles = [selected]
        exam_title = selected.name
        if compare_exam_id is not None:
            compare_cycle = next((c for c in term_cycles if c.id == compare_exam_id), None)
        else:
            idx = term_cycles.index(selected)
            if idx > 0:
                compare_cycle = term_cycles[idx - 1]
    else:
        active_cycles = term_cycles
        exam_title = f"{term.name} Weighted Aggregate"
        if compare_exam_id is not None:
            compare_cycle = next((c for c in term_cycles if c.id == compare_exam_id), None)
        elif len(term_cycles) >= 2:
            compare_cycle = term_cycles[0]

    stream_filter_ids: set[UUID] | None = None
    if stream_id is not None:
        stream_filter_ids = {stream_id}
    elif grade_level_id is not None:
        stream_filter_ids = set(
            (
                await db.execute(
                    select(Stream.id).where(
                        Stream.school_id == ctx.school.id,
                        Stream.grade_level_id == grade_level_id,
                    )
                )
            )
            .scalars()
            .all()
        )

    agg = await _compute_student_aggregates(
        db, ctx.school.id, scheme.bands_json, active_cycles, stream_ids=stream_filter_ids
    )
    prev_agg = (
        await _compute_student_aggregates(
            db, ctx.school.id, scheme.bands_json, [compare_cycle], stream_ids=stream_filter_ids
        )
        if compare_cycle is not None
        else {}
    )

    # Absent counts per subject
    absent_counts: dict[UUID, int] = defaultdict(int)
    if active_cycles:
        abs_stmt = select(ExamMark.subject_id, func.count(ExamMark.id)).where(
            ExamMark.school_id == ctx.school.id,
            ExamMark.exam_cycle_id.in_([c.id for c in active_cycles]),
            ExamMark.is_absent.is_(True),
        )
        if stream_filter_ids is not None:
            abs_stmt = abs_stmt.where(ExamMark.stream_id.in_(stream_filter_ids))
        for subj_id, cnt in (await db.execute(abs_stmt.group_by(ExamMark.subject_id))).all():
            absent_counts[subj_id] = int(cnt)

    # Collect per-subject lists of student percentages
    subj_pcts: dict[UUID, list[float]] = defaultdict(list)
    for st_data in agg.values():
        for subj_id, pct in st_data["subject_percentages"].items():
            subj_pcts[subj_id].append(pct)

    prev_subj_pts: dict[UUID, list[float]] = defaultdict(list)
    for st_data in prev_agg.values():
        for subj_id, pct in st_data["subject_percentages"].items():
            _, pts_val, _ = evaluate_percentage(pct, scheme.bands_json)
            prev_subj_pts[subj_id].append(pts_val)

    subject_ids = set(subj_pcts.keys()) | set(absent_counts.keys())
    subjects_by_id = (
        {
            s.id: s
            for s in (
                await db.execute(
                    select(Subject).where(
                        Subject.school_id == ctx.school.id, Subject.id.in_(subject_ids)
                    )
                )
            )
            .scalars()
            .all()
        }
        if subject_ids
        else {}
    )

    # Teacher lookup per subject (prefer selected stream if provided)
    teacher_by_subj: dict[UUID, tuple[str | None, str | None]] = {}
    if subject_ids:
        t_stmt = (
            select(StreamSubject.subject_id, User.full_name, SchoolMembership.staff_number)
            .join(SchoolMembership, StreamSubject.teacher_membership_id == SchoolMembership.id)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                StreamSubject.school_id == ctx.school.id,
                StreamSubject.academic_year_id == term.academic_year_id,
                StreamSubject.subject_id.in_(subject_ids),
            )
        )
        if stream_filter_ids is not None:
            t_stmt = t_stmt.where(StreamSubject.stream_id.in_(stream_filter_ids))
        for subj_id, t_name, staff_no in (await db.execute(t_stmt)).all():
            teacher_by_subj.setdefault(subj_id, (t_name, staff_no))

    items: list[SubjectAnalysisItemOut] = []
    for subj_id, pcts in subj_pcts.items():
        subj = subjects_by_id.get(subj_id)
        if subj is None or not pcts:
            continue
        dist: dict[str, int] = {b.grade: 0 for b in scheme_out.bands}
        pts_list: list[float] = []
        for p in pcts:
            g_lbl, pt, _ = evaluate_percentage(p, scheme.bands_json)
            dist[g_lbl] = dist.get(g_lbl, 0) + 1
            pts_list.append(pt)

        mean_pct = round(sum(pcts) / len(pcts), 2)
        mean_pts = round(sum(pts_list) / len(pts_list), 2)
        prev_pts_list = prev_subj_pts.get(subj_id)
        prev_mean = round(sum(prev_pts_list) / len(prev_pts_list), 2) if prev_pts_list else None
        dev = round(mean_pts - prev_mean, 2) if prev_mean is not None else None
        t_name, t_staff = teacher_by_subj.get(subj_id, (None, None))

        items.append(
            SubjectAnalysisItemOut(
                subject_id=subj.id,
                subject_code=subj.code,
                subject_name=subj.name,
                teacher_name=t_name,
                teacher_staff_number=t_staff,
                entry_count=len(pcts),
                absent_count=absent_counts.get(subj_id, 0),
                mean_percentage=mean_pct,
                mean_points=mean_pts,
                mean_grade=mean_points_to_grade(mean_pts, scheme.bands_json),
                highest_percentage=round(max(pcts), 2),
                lowest_percentage=round(min(pcts), 2),
                previous_mean_points=prev_mean,
                deviation=dev,
                grade_distribution=dist,
            )
        )

    items.sort(key=lambda i: (-i.mean_points, -i.mean_percentage, i.subject_name))

    return SubjectAnalysisOut(
        term_id=term.id,
        term_name=term.name,
        exam_title=exam_title,
        compare_exam_title=compare_cycle.name if compare_cycle else None,
        grading_scheme=scheme_out,
        subjects=items,
    )


# --- Official Student Termly Report Card ---


async def get_student_report_card(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    *,
    term_id: UUID | None = None,
) -> StudentReportCardOut:
    student = (
        await db.execute(
            select(Student).where(Student.id == student_id, Student.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    # Enforce strict Parent/Guardian scoping!
    await assert_can_view_student(db, ctx, student)

    scheme = await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    scheme_out = _scheme_to_out(scheme)

    if term_id is not None:
        term_row = (
            await db.execute(
                select(Term, AcademicYear.name)
                .join(AcademicYear, Term.academic_year_id == AcademicYear.id)
                .where(Term.id == term_id, Term.school_id == ctx.school.id)
            )
        ).first()
    else:
        term_row = (
            await db.execute(
                select(Term, AcademicYear.name)
                .join(AcademicYear, Term.academic_year_id == AcademicYear.id)
                .where(Term.school_id == ctx.school.id)
                .order_by(Term.is_current.desc(), Term.start_date.desc())
            )
        ).first()
    if term_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
    term, year_name = term_row

    # Find student's stream & class teacher for this academic year
    enr_row = (
        await db.execute(
            select(StudentEnrollment, Stream, GradeLevel)
            .join(Stream, StudentEnrollment.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.student_id == student.id,
                StudentEnrollment.academic_year_id == term.academic_year_id,
            )
        )
    ).first()
    stream: Stream | None = enr_row[1] if enr_row else None
    grade_level: GradeLevel | None = enr_row[2] if enr_row else None
    stream_label = f"{grade_level.name} {stream.name}" if (stream and grade_level) else None

    class_teacher_name: str | None = None
    if stream and stream.class_teacher_membership_id:
        class_teacher_name = (
            await db.execute(
                select(User.full_name)
                .select_from(SchoolMembership)
                .join(User, SchoolMembership.user_id == User.id)
                .where(SchoolMembership.id == stream.class_teacher_membership_id)
            )
        ).scalar_one_or_none()

    term_cycles = list(
        (
            await db.execute(
                select(ExamCycle)
                .where(ExamCycle.school_id == ctx.school.id, ExamCycle.term_id == term.id)
                .order_by(ExamCycle.exam_date.asc().nulls_last(), ExamCycle.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    cycle_ids = [c.id for c in term_cycles]
    weights = {c.id: float(c.weight_percent) for c in term_cycles}

    # Fetch this student's marks across all cycles in the term
    student_marks = (
        list(
            (
                await db.execute(
                    select(ExamMark).where(
                        ExamMark.school_id == ctx.school.id,
                        ExamMark.student_id == student.id,
                        ExamMark.exam_cycle_id.in_(cycle_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        if cycle_ids
        else []
    )

    # Organize marks per subject -> cycle
    marks_by_subj: dict[UUID, dict[UUID, ExamMark]] = defaultdict(dict)
    for m in student_marks:
        marks_by_subj[m.subject_id][m.exam_cycle_id] = m

    # Also include active non-exempt subjects assigned to the student's stream so report is complete
    exempt_ids = set(
        (
            await db.execute(
                select(StudentSubjectExemption.subject_id).where(
                    StudentSubjectExemption.school_id == ctx.school.id,
                    StudentSubjectExemption.student_id == student.id,
                    StudentSubjectExemption.academic_year_id == term.academic_year_id,
                )
            )
        )
        .scalars()
        .all()
    )
    teacher_by_subj: dict[UUID, str] = {}
    stream_subj_ids: set[UUID] = set()
    if stream is not None:
        ss_rows = (
            await db.execute(
                select(StreamSubject.subject_id, User.full_name)
                .outerjoin(
                    SchoolMembership,
                    StreamSubject.teacher_membership_id == SchoolMembership.id,
                )
                .outerjoin(User, SchoolMembership.user_id == User.id)
                .where(
                    StreamSubject.school_id == ctx.school.id,
                    StreamSubject.academic_year_id == term.academic_year_id,
                    StreamSubject.stream_id == stream.id,
                )
            )
        ).all()
        for sid, tname in ss_rows:
            if sid not in exempt_ids:
                stream_subj_ids.add(sid)
            if tname:
                teacher_by_subj[sid] = tname

    all_subj_ids = (stream_subj_ids | set(marks_by_subj.keys())) - exempt_ids
    subjects = (
        list(
            (
                await db.execute(
                    select(Subject)
                    .where(Subject.school_id == ctx.school.id, Subject.id.in_(all_subj_ids))
                    .order_by(Subject.name.asc())
                )
            )
            .scalars()
            .all()
        )
        if all_subj_ids
        else []
    )

    subject_rows: list[ReportCardSubjectRow] = []
    weighted_pcts: list[float] = []
    weighted_pts: list[float] = []
    for subj in subjects:
        c_map = marks_by_subj.get(subj.id, {})
        exam_pcts_out: dict[str, float | None] = {}
        valid_pairs: list[tuple[UUID, float]] = []
        latest_remark: str | None = None
        for c in term_cycles:
            m = c_map.get(c.id)
            if m and not m.is_absent and m.percentage is not None:
                p_val = float(m.percentage)
                exam_pcts_out[str(c.id)] = p_val
                valid_pairs.append((c.id, p_val))
                if m.remarks:
                    latest_remark = m.remarks
            else:
                exam_pcts_out[str(c.id)] = None

        if valid_pairs:
            total_w = sum(weights.get(cid, 1.0) for cid, _ in valid_pairs)
            w_pct = (
                round(sum(p * weights.get(cid, 1.0) for cid, p in valid_pairs) / total_w, 2)
                if total_w > 0
                else round(sum(p for _, p in valid_pairs) / len(valid_pairs), 2)
            )
            g_lbl, pts_val, def_rem = evaluate_percentage(w_pct, scheme.bands_json)
            weighted_pcts.append(w_pct)
            weighted_pts.append(pts_val)
            subject_rows.append(
                ReportCardSubjectRow(
                    subject_id=subj.id,
                    subject_code=subj.code,
                    subject_name=subj.name,
                    teacher_name=teacher_by_subj.get(subj.id),
                    exam_percentages=exam_pcts_out,
                    weighted_percentage=w_pct,
                    grade_label=g_lbl,
                    points=pts_val,
                    remark=latest_remark or def_rem,
                )
            )
        else:
            subject_rows.append(
                ReportCardSubjectRow(
                    subject_id=subj.id,
                    subject_code=subj.code,
                    subject_name=subj.name,
                    teacher_name=teacher_by_subj.get(subj.id),
                    exam_percentages=exam_pcts_out,
                    weighted_percentage=None,
                    grade_label=None,
                    points=None,
                    remark=None,
                )
            )

    total_marks = round(sum(weighted_pcts), 2)
    mean_pct = round(total_marks / len(weighted_pcts), 2) if weighted_pcts else None
    mean_pts = round(sum(weighted_pts) / len(weighted_pts), 2) if weighted_pts else None
    mean_grade = mean_points_to_grade(mean_pts, scheme.bands_json) if mean_pts is not None else None

    # Stream & Grade positions + deviation vs first exam in term
    stream_rank: int | None = None
    stream_size = 0
    overall_rank: int | None = None
    overall_size = 0
    prev_pts: float | None = None
    deviation: float | None = None

    if grade_level is not None and term_cycles:
        merit = await get_merit_list(db, ctx, term_id=term.id, grade_level_id=grade_level.id)
        overall_size = merit.total_students
        stream_rows = [r for r in merit.rows if stream and r.stream_id == stream.id]
        stream_size = len(stream_rows)
        me = next((r for r in merit.rows if r.student_id == student.id), None)
        if me is not None:
            stream_rank = me.stream_rank
            overall_rank = me.overall_rank
            prev_pts = me.previous_mean_points
            deviation = me.deviation

    # Attendance summary for the term
    att_rows = (
        await db.execute(
            select(StudentAttendance.status, func.count(StudentAttendance.id))
            .where(
                StudentAttendance.school_id == ctx.school.id,
                StudentAttendance.student_id == student.id,
                StudentAttendance.attendance_date >= term.start_date,
                StudentAttendance.attendance_date <= term.end_date,
            )
            .group_by(StudentAttendance.status)
        )
    ).all()
    att_counts = {st_val: int(cnt) for st_val, cnt in att_rows}
    attendance_summary = ReportAttendanceSummary(
        days_recorded=sum(att_counts.values()),
        present_days=att_counts.get(AttendanceStatus.PRESENT.value, 0),
        late_days=att_counts.get(AttendanceStatus.LATE.value, 0),
        absent_days=att_counts.get(AttendanceStatus.ABSENT.value, 0),
        excused_days=att_counts.get(AttendanceStatus.EXCUSED.value, 0),
    )

    # Discipline summary (approved records only)
    disc_rows = (
        await db.execute(
            select(DisciplineRecord.category, func.count(DisciplineRecord.id))
            .where(
                DisciplineRecord.school_id == ctx.school.id,
                DisciplineRecord.student_id == student.id,
                DisciplineRecord.approval_status == DisciplineApprovalStatus.APPROVED.value,
            )
            .group_by(DisciplineRecord.category)
        )
    ).all()
    disc_counts = {cat: int(cnt) for cat, cnt in disc_rows}
    commendations = disc_counts.get(DisciplineCategory.COMMENDATION.value, 0)
    incidents = sum(
        cnt for cat, cnt in disc_counts.items() if cat != DisciplineCategory.COMMENDATION.value
    )

    # Stored teacher / principal remarks & CBC competencies
    remark_row = (
        await db.execute(
            select(TermReportRemark).where(
                TermReportRemark.school_id == ctx.school.id,
                TermReportRemark.term_id == term.id,
                TermReportRemark.student_id == student.id,
            )
        )
    ).scalar_one_or_none()

    default_comp = (
        {
            comp: (
                mean_grade
                if mean_grade and mean_grade.startswith(("EE", "ME", "AE", "BE"))
                else "ME1"
            )
            for comp in CBC_DEFAULT_COMPETENCIES
        }
        if ctx.school.curriculum_preset == "cbc"
        else {}
    )
    competencies = (
        dict(remark_row.competencies_json)
        if remark_row and remark_row.competencies_json
        else default_comp
    )

    auto_principal = (
        default_principal_remark(mean_pct, ctx.school.curriculum_preset)
        if mean_pct is not None
        else None
    )

    school_settings = ctx.school.settings or {}
    return StudentReportCardOut(
        school_name=ctx.school.name,
        school_motto_or_county=school_settings.get("motto") or school_settings.get("county"),
        curriculum_preset=ctx.school.curriculum_preset,
        academic_year_name=year_name,
        term_id=term.id,
        term_name=term.name,
        student_id=student.id,
        admission_number=student.admission_number,
        nemis_upi=student.nemis_upi,
        full_name=student.full_name,
        photo_url=student.photo_url,
        gender=student.gender,
        boarding_status=student.boarding_status,
        stream_label=stream_label,
        class_teacher_name=class_teacher_name,
        exam_columns=[
            ReportCardExamColumn(
                exam_cycle_id=c.id,
                name=c.name,
                weight_percent=float(c.weight_percent),
                max_score=float(c.max_score),
            )
            for c in term_cycles
        ],
        subjects=subject_rows,
        subjects_done=len(weighted_pcts),
        total_marks=total_marks,
        mean_percentage=mean_pct,
        mean_points=mean_pts,
        mean_grade=mean_grade,
        previous_mean_points=prev_pts,
        deviation=deviation,
        stream_rank=stream_rank,
        stream_size=stream_size,
        overall_rank=overall_rank,
        overall_size=overall_size,
        attendance=attendance_summary,
        discipline=ReportDisciplineSummary(commendations=commendations, incidents=incidents),
        class_teacher_remark=(remark_row.class_teacher_remark if remark_row else None),
        principal_remark=(
            remark_row.principal_remark
            if remark_row and remark_row.principal_remark
            else auto_principal
        ),
        competencies=competencies,
        grading_scheme=scheme_out,
        generated_at=datetime.now(UTC),
    )


async def upsert_term_report_remarks(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    payload: TermReportRemarksUpsert,
) -> StudentReportCardOut:
    student = (
        await db.execute(
            select(Student).where(Student.id == student_id, Student.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    term = (
        await db.execute(
            select(Term).where(Term.id == payload.term_id, Term.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")

    existing = (
        await db.execute(
            select(TermReportRemark).where(
                TermReportRemark.school_id == ctx.school.id,
                TermReportRemark.term_id == term.id,
                TermReportRemark.student_id == student.id,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = TermReportRemark(
            school_id=ctx.school.id,
            term_id=term.id,
            student_id=student.id,
            class_teacher_remark=(
                payload.class_teacher_remark.strip() if payload.class_teacher_remark else None
            ),
            principal_remark=(
                payload.principal_remark.strip() if payload.principal_remark else None
            ),
            competencies_json=payload.competencies or {},
            updated_by_user_id=ctx.user.id,
        )
        db.add(existing)
    else:
        if payload.class_teacher_remark is not None:
            existing.class_teacher_remark = payload.class_teacher_remark.strip() or None
        if payload.principal_remark is not None:
            existing.principal_remark = payload.principal_remark.strip() or None
        if payload.competencies is not None:
            existing.competencies_json = payload.competencies
        existing.updated_by_user_id = ctx.user.id

    await db.flush()
    return await get_student_report_card(db, ctx, student.id, term_id=term.id)
