from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, get_tenant_context, require_school_roles
from app.core.rbac import SchoolRole
from app.modules.grading.knec_export import export_knec_sba_compliance
from app.modules.grading.schemas import (
    BulkMarksUpsertRequest,
    ExamCycleCreate,
    ExamCycleOut,
    ExamCycleUpdate,
    GradingSchemeOut,
    GradingSchemeUpdate,
    MarksheetOut,
    MeritListOut,
    StudentReportCardOut,
    SubjectAnalysisOut,
    TermReportRemarksUpsert,
)
from app.modules.grading.service import (
    bulk_upsert_marks,
    create_exam_cycle,
    delete_exam_cycle,
    get_class_marksheet,
    get_merit_list,
    get_student_report_card,
    get_subject_analysis,
    list_exam_cycles,
    list_grading_schemes,
    update_exam_cycle,
    update_grading_scheme,
    upsert_term_report_remarks,
)

router = APIRouter(prefix="/grading", tags=["Grading, Analytics & Report Cards (Tenant-Scoped)"])

TeachingOrAdmin = Annotated[
    TenantContext,
    Depends(
        require_school_roles(
            SchoolRole.SCHOOL_ADMIN,
            SchoolRole.PRINCIPAL,
            SchoolRole.SENIOR_TEACHER,
            SchoolRole.TEACHER,
        )
    ),
]
AdminOrPrincipal = Annotated[
    TenantContext,
    Depends(
        require_school_roles(
            SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.SENIOR_TEACHER
        )
    ),
]


@router.get("/schemes", response_model=list[GradingSchemeOut])
async def get_schemes(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GradingSchemeOut]:
    """List grading schemes (auto-bootstraps CBC 8-Point or KNEC 12-Point if none exist)."""
    return await list_grading_schemes(db, ctx)


@router.put("/schemes/{scheme_id}", response_model=GradingSchemeOut)
async def edit_scheme(
    scheme_id: UUID,
    payload: GradingSchemeUpdate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GradingSchemeOut:
    """Customize school grading scale boundaries, points, and default remarks."""
    return await update_grading_scheme(db, ctx, scheme_id, payload)


@router.get("/exams", response_model=list[ExamCycleOut])
async def get_exams(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    term_id: Annotated[UUID | None, Query()] = None,
) -> list[ExamCycleOut]:
    """List termly exam cycles (Opener, CATs, Mid-Term, End-Term) and their weights."""
    return await list_exam_cycles(db, ctx, term_id=term_id)


@router.post("/exams", response_model=ExamCycleOut, status_code=status.HTTP_201_CREATED)
async def add_exam(
    payload: ExamCycleCreate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ExamCycleOut:
    return await create_exam_cycle(db, ctx, payload)


@router.patch("/exams/{exam_cycle_id}", response_model=ExamCycleOut)
async def edit_exam(
    exam_cycle_id: UUID,
    payload: ExamCycleUpdate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ExamCycleOut:
    return await update_exam_cycle(db, ctx, exam_cycle_id, payload)


@router.delete("/exams/{exam_cycle_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_exam(
    exam_cycle_id: UUID,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_exam_cycle(db, ctx, exam_cycle_id)


@router.get("/marksheet", response_model=MarksheetOut)
async def fetch_marksheet(
    exam_cycle_id: Annotated[UUID, Query()],
    stream_id: Annotated[UUID, Query()],
    subject_id: Annotated[UUID, Query()],
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MarksheetOut:
    """Load class marksheet (auto-excludes opted-out students) with live mean calculations."""
    return await get_class_marksheet(
        db, ctx, exam_cycle_id=exam_cycle_id, stream_id=stream_id, subject_id=subject_id
    )


@router.put("/marksheet/bulk", response_model=MarksheetOut)
async def save_marksheet_bulk(
    payload: BulkMarksUpsertRequest,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MarksheetOut:
    """Bulk save class marks, auto-grade, compute means, and sync to Student Profiles."""
    return await bulk_upsert_marks(db, ctx, payload)


@router.get("/merit-list", response_model=MeritListOut)
async def fetch_merit_list(
    term_id: Annotated[UUID, Query()],
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    exam_cycle_id: Annotated[UUID | None, Query()] = None,
    compare_exam_id: Annotated[UUID | None, Query()] = None,
    grade_level_id: Annotated[UUID | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
    gender: Annotated[str | None, Query()] = None,
    boarding_status: Annotated[str | None, Query()] = None,
) -> MeritListOut:
    """Zeraki-style Merit List with Stream & Overall Rank, Weighted Mean, and Deviation."""
    return await get_merit_list(
        db,
        ctx,
        term_id=term_id,
        exam_cycle_id=exam_cycle_id,
        compare_exam_id=compare_exam_id,
        grade_level_id=grade_level_id,
        stream_id=stream_id,
        gender=gender,
        boarding_status=boarding_status,
    )


@router.get("/subject-analysis", response_model=SubjectAnalysisOut)
async def fetch_subject_analysis(
    term_id: Annotated[UUID, Query()],
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    exam_cycle_id: Annotated[UUID | None, Query()] = None,
    compare_exam_id: Annotated[UUID | None, Query()] = None,
    grade_level_id: Annotated[UUID | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
) -> SubjectAnalysisOut:
    """Per-subject mean %, mean points, mean grade, teacher number, and grade distribution."""
    return await get_subject_analysis(
        db,
        ctx,
        term_id=term_id,
        exam_cycle_id=exam_cycle_id,
        compare_exam_id=compare_exam_id,
        grade_level_id=grade_level_id,
        stream_id=stream_id,
    )


@router.get("/report-card/{student_id}", response_model=StudentReportCardOut)
async def fetch_report_card(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    term_id: Annotated[UUID | None, Query()] = None,
) -> StudentReportCardOut:
    """Official printable Kenyan termly report card (accessible to Staff and linked Parents)."""
    return await get_student_report_card(db, ctx, student_id, term_id=term_id)


@router.put("/report-card/{student_id}/remarks", response_model=StudentReportCardOut)
async def save_report_card_remarks(
    student_id: UUID,
    payload: TermReportRemarksUpsert,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentReportCardOut:
    """Save Class Teacher / Principal remarks and CBC Core Competency ratings."""
    return await upsert_term_report_remarks(db, ctx, student_id, payload)


@router.get("/exports/knec-sba")
async def download_knec_sba_export(
    term_id: Annotated[UUID, Query()],
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
    fmt: Annotated[str, Query(alias="format", pattern="^(csv|xlsx)$")] = "csv",
    grade_level_id: Annotated[UUID | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
    subject_id: Annotated[UUID | None, Query()] = None,
) -> Response:
    """Export structured Kenyan KNEC CBA / SBA compliance records (CSV or Excel .xlsx)."""
    filename, media_type, content = await export_knec_sba_compliance(
        db,
        ctx,
        term_id=term_id,
        fmt=fmt,
        grade_level_id=grade_level_id,
        stream_id=stream_id,
        subject_id=subject_id,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
