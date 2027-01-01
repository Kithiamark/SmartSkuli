"""
Kenyan KNEC CBA / SBA (School-Based Assessment) Compliance Export (CSV & Excel .xlsx).
Matches the KNEC CBA Capture Outcomes grid columns (`cba.knec.ac.ke`).
"""

import csv
import io
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.modules.academics.models import AcademicYear, GradeLevel, Stream, Subject, Term
from app.modules.grading.models import ExamCycle, TermReportRemark
from app.modules.grading.presets import evaluate_percentage
from app.modules.grading.service import (
    _compute_student_aggregates,
    ensure_default_grading_scheme,
)
from app.modules.students.models import EnrollmentStatus, Student, StudentEnrollment

KNEC_SBA_HEADERS = [
    "S/No",
    "KNEC Assessment Number",
    "NEMIS UPI",
    "Admission Number",
    "Learner Full Name",
    "Gender",
    "Class / Stream",
    "Learning Area",
    "Learning Area Code",
    "SBA Score (%)",
    "KNEC Performance Level",
    "Rubric Descriptor",
    "Points",
    "CBC Core Competencies",
    "Teacher Remark",
]


async def export_knec_sba_compliance(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    term_id: UUID,
    fmt: str = "csv",
    grade_level_id: UUID | None = None,
    stream_id: UUID | None = None,
    subject_id: UUID | None = None,
) -> tuple[str, str, bytes]:
    scheme = await ensure_default_grading_scheme(db, ctx.school.id, ctx.school.curriculum_preset)
    band_descriptors = {
        str(b["grade"]): str(b.get("descriptor") or b["grade"]) for b in (scheme.bands_json or [])
    }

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

    cycles = list(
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

    stream_stmt = (
        select(Stream, GradeLevel.name)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .where(Stream.school_id == ctx.school.id)
    )
    if stream_id is not None:
        stream_stmt = stream_stmt.where(Stream.id == stream_id)
    elif grade_level_id is not None:
        stream_stmt = stream_stmt.where(Stream.grade_level_id == grade_level_id)

    stream_rows = (await db.execute(stream_stmt)).all()
    stream_ids = {s.id for s, _ in stream_rows}
    stream_labels = {s.id: f"{g_name} {s.name}" for s, g_name in stream_rows}

    enrollments = (
        await db.execute(
            select(Student, StudentEnrollment.stream_id)
            .join(StudentEnrollment, StudentEnrollment.student_id == Student.id)
            .where(
                Student.school_id == ctx.school.id,
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.academic_year_id == term.academic_year_id,
                StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                StudentEnrollment.stream_id.in_(stream_ids) if stream_ids else True,
            )
            .order_by(Student.admission_number.asc())
        )
    ).all()

    agg = await _compute_student_aggregates(
        db,
        ctx.school.id,
        scheme.bands_json,
        cycles,
        stream_ids=stream_ids if stream_ids else None,
    )

    subjects_stmt = select(Subject).where(Subject.school_id == ctx.school.id)
    if subject_id is not None:
        subjects_stmt = subjects_stmt.where(Subject.id == subject_id)
    subjects_map = {
        s.id: s for s in (await db.execute(subjects_stmt.order_by(Subject.name.asc()))).scalars()
    }

    student_ids = [st.id for st, _ in enrollments]
    remarks_map = (
        {
            r.student_id: r
            for r in (
                await db.execute(
                    select(TermReportRemark).where(
                        TermReportRemark.school_id == ctx.school.id,
                        TermReportRemark.term_id == term.id,
                        TermReportRemark.student_id.in_(student_ids),
                    )
                )
            )
            .scalars()
            .all()
        }
        if student_ids
        else {}
    )

    rows_out: list[list[str]] = []
    serial = 1
    for student, st_stream_id in enrollments:
        st_agg = agg.get(student.id)
        if not st_agg:
            continue
        rem_row = remarks_map.get(student.id)
        comp_str = (
            "; ".join(f"{k}: {v}" for k, v in (rem_row.competencies_json or {}).items())
            if rem_row and rem_row.competencies_json
            else ""
        )
        gender_short = (
            "M"
            if student.gender.lower() == "male"
            else "F"
            if student.gender.lower() == "female"
            else "O"
        )
        for subj_id, pct in st_agg["subject_percentages"].items():
            subj = subjects_map.get(subj_id)
            if subj is None:
                continue
            grade_lbl, pts, def_rem = evaluate_percentage(pct, scheme.bands_json)
            rows_out.append(
                [
                    str(serial),
                    student.knec_assessment_number or "",
                    student.nemis_upi or "",
                    student.admission_number,
                    student.full_name,
                    gender_short,
                    stream_labels.get(st_stream_id, ""),
                    subj.name,
                    subj.code,
                    f"{pct:.1f}",
                    grade_lbl,
                    band_descriptors.get(grade_lbl, grade_lbl),
                    f"{pts:g}",
                    comp_str,
                    def_rem,
                ]
            )
            serial += 1

    slug = ctx.school.slug
    today_str = date.today().isoformat()
    safe_term = term.name.lower().replace(" ", "-")

    if fmt.lower() == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "KNEC SBA Outcomes"
        ws.append(
            [f"{ctx.school.name} — KNEC CBA / SBA Compliance Report ({year_name} {term.name})"]
        )
        ws.append(KNEC_SBA_HEADERS)
        fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
        font = Font(bold=True, color="FFFFFF")
        for cell in ws[2]:
            cell.fill = fill
            cell.font = font
        for row in rows_out:
            ws.append(row)
            for cell in ws[ws.max_row]:
                cell.number_format = "@"
        buf = io.BytesIO()
        wb.save(buf)
        return (
            f"knec-sba-{slug}-{safe_term}-{today_str}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            buf.getvalue(),
        )

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(KNEC_SBA_HEADERS)
    writer.writerows(rows_out)
    return (
        f"knec-sba-{slug}-{safe_term}-{today_str}.csv",
        "text/csv; charset=utf-8",
        out.getvalue().encode("utf-8"),
    )
