from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, get_tenant_context, require_school_roles
from app.core.rbac import SchoolRole
from app.modules.academics.presets import bootstrap_curriculum_preset
from app.modules.academics.schemas import (
    AcademicYearCreate,
    AcademicYearOut,
    BootstrapPresetRequest,
    BootstrapPresetResult,
    BulkAssignCoreRequest,
    BulkAssignCoreResult,
    GradeLevelCreate,
    GradeLevelOut,
    SeniorPathwaysCatalogOut,
    StreamCreate,
    StreamOut,
    StreamSubjectCreate,
    StreamSubjectOut,
    StreamSubjectUpdate,
    StreamUpdate,
    SubjectCreate,
    SubjectOut,
    SubjectUpdate,
    SyllabusTopicCreate,
    SyllabusTopicOut,
    SyllabusTopicUpdate,
    TeachingStaffOut,
    TermCreate,
    TermOut,
)
from app.modules.academics.service import (
    bulk_assign_core_subjects,
    create_academic_year,
    create_grade_level,
    create_stream,
    create_stream_subject,
    create_subject,
    create_syllabus_topic,
    create_term,
    delete_stream_subject,
    delete_syllabus_topic,
    get_senior_pathways_catalog,
    list_academic_years,
    list_grade_levels,
    list_stream_subjects,
    list_subjects,
    list_syllabus_topics,
    list_teaching_staff,
    set_current_academic_year,
    set_current_term,
    update_stream,
    update_stream_subject,
    update_subject,
    update_syllabus_topic,
)

router = APIRouter(prefix="/academics", tags=["Academics (Tenant-Scoped)"])

AdminOrPrincipal = Annotated[
    TenantContext,
    Depends(
        require_school_roles(
            SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.SENIOR_TEACHER
        )
    ),
]


@router.get("/pathways", response_model=SeniorPathwaysCatalogOut)
async def get_pathways_catalog(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SeniorPathwaysCatalogOut:
    """Return Kenya CBC Senior School (Grades 10–12) pathways and legacy 8-4-4 curriculum status."""
    return await get_senior_pathways_catalog(db, ctx.school.id, ctx.school.curriculum_preset)


@router.post("/bootstrap-preset", response_model=BootstrapPresetResult)
async def bootstrap_preset(
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: BootstrapPresetRequest | None = None,
) -> BootstrapPresetResult:
    """Idempotently populate default academic year, terms, grades, streams, and subjects."""
    req = payload or BootstrapPresetRequest()
    return await bootstrap_curriculum_preset(
        db,
        ctx.school,
        year_number=req.year_number,
        default_stream_name=req.default_stream_name,
    )


# --- Academic Years & Terms ---


@router.get("/years", response_model=list[AcademicYearOut])
async def get_academic_years(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AcademicYearOut]:
    years = await list_academic_years(db, ctx.school.id)
    return [AcademicYearOut.model_validate(y) for y in years]


@router.post("/years", response_model=AcademicYearOut, status_code=status.HTTP_201_CREATED)
async def add_academic_year(
    payload: AcademicYearCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AcademicYearOut:
    year = await create_academic_year(db, ctx.school.id, payload)
    return AcademicYearOut.model_validate(year)


@router.patch("/years/{year_id}/set-current", response_model=AcademicYearOut)
async def mark_current_academic_year(
    year_id: UUID,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AcademicYearOut:
    year = await set_current_academic_year(db, ctx.school.id, year_id)
    return AcademicYearOut.model_validate(year)


@router.post(
    "/years/{year_id}/terms",
    response_model=TermOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_term(
    year_id: UUID,
    payload: TermCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TermOut:
    term = await create_term(db, ctx.school.id, year_id, payload)
    return TermOut.model_validate(term)


@router.patch("/terms/{term_id}/set-current", response_model=TermOut)
async def mark_current_term(
    term_id: UUID,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TermOut:
    term = await set_current_term(db, ctx.school.id, term_id)
    return TermOut.model_validate(term)


# --- Grade Levels & Streams ---


@router.get("/grade-levels", response_model=list[GradeLevelOut])
async def get_grade_levels(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GradeLevelOut]:
    return await list_grade_levels(db, ctx.school.id)


@router.post("/grade-levels", response_model=GradeLevelOut, status_code=status.HTTP_201_CREATED)
async def add_grade_level(
    payload: GradeLevelCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GradeLevelOut:
    return await create_grade_level(db, ctx.school.id, payload)


@router.post("/streams", response_model=StreamOut, status_code=status.HTTP_201_CREATED)
async def add_stream(
    payload: StreamCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamOut:
    return await create_stream(db, ctx.school.id, payload)


@router.patch("/streams/{stream_id}", response_model=StreamOut)
async def edit_stream(
    stream_id: UUID,
    payload: StreamUpdate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamOut:
    return await update_stream(db, ctx.school.id, stream_id, payload)


# --- Subjects ---


@router.get("/subjects", response_model=list[SubjectOut])
async def get_subjects(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SubjectOut]:
    subjects = await list_subjects(db, ctx.school.id)
    return [SubjectOut.model_validate(s) for s in subjects]


@router.post("/subjects", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
async def add_subject(
    payload: SubjectCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubjectOut:
    subject = await create_subject(db, ctx.school.id, payload)
    return SubjectOut.model_validate(subject)


@router.patch("/subjects/{subject_id}", response_model=SubjectOut)
async def edit_subject(
    subject_id: UUID,
    payload: SubjectUpdate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubjectOut:
    subject = await update_subject(db, ctx.school.id, subject_id, payload)
    return SubjectOut.model_validate(subject)


# --- Teaching Staff & Stream-Subject Assignments ---


@router.get("/teachers", response_model=list[TeachingStaffOut])
async def get_teaching_staff(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[TeachingStaffOut]:
    return await list_teaching_staff(db, ctx.school.id)


@router.get("/stream-subjects", response_model=list[StreamSubjectOut])
async def get_stream_subjects(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    academic_year_id: Annotated[UUID | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
) -> list[StreamSubjectOut]:
    return await list_stream_subjects(
        db,
        ctx.school.id,
        academic_year_id=academic_year_id,
        stream_id=stream_id,
    )


@router.post(
    "/stream-subjects",
    response_model=StreamSubjectOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_stream_subject(
    payload: StreamSubjectCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamSubjectOut:
    return await create_stream_subject(db, ctx.school.id, payload)


@router.patch("/stream-subjects/{assignment_id}", response_model=StreamSubjectOut)
async def edit_stream_subject(
    assignment_id: UUID,
    payload: StreamSubjectUpdate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamSubjectOut:
    return await update_stream_subject(db, ctx.school.id, assignment_id, payload)


@router.delete("/stream-subjects/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_stream_subject(
    assignment_id: UUID,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_stream_subject(db, ctx.school.id, assignment_id)


@router.post("/stream-subjects/bulk-assign-core", response_model=BulkAssignCoreResult)
async def bulk_assign_core(
    payload: BulkAssignCoreRequest,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BulkAssignCoreResult:
    """Assign all active core subjects to a single stream or all active streams in one click."""
    return await bulk_assign_core_subjects(db, ctx.school.id, payload)


# --- Syllabus Topics / CBC Strands ---


@router.get("/topics", response_model=list[SyllabusTopicOut])
async def get_syllabus_topics(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    grade_level_id: Annotated[UUID | None, Query()] = None,
    subject_id: Annotated[UUID | None, Query()] = None,
    term_number: Annotated[int | None, Query(ge=1, le=6)] = None,
) -> list[SyllabusTopicOut]:
    return await list_syllabus_topics(
        db,
        ctx.school.id,
        grade_level_id=grade_level_id,
        subject_id=subject_id,
        term_number=term_number,
    )


@router.post("/topics", response_model=SyllabusTopicOut, status_code=status.HTTP_201_CREATED)
async def add_syllabus_topic(
    payload: SyllabusTopicCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SyllabusTopicOut:
    return await create_syllabus_topic(db, ctx.school.id, payload)


@router.patch("/topics/{topic_id}", response_model=SyllabusTopicOut)
async def edit_syllabus_topic(
    topic_id: UUID,
    payload: SyllabusTopicUpdate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SyllabusTopicOut:
    return await update_syllabus_topic(db, ctx.school.id, topic_id, payload)


@router.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_syllabus_topic(
    topic_id: UUID,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_syllabus_topic(db, ctx.school.id, topic_id)
