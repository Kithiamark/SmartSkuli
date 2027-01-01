from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, get_tenant_context, require_school_roles
from app.core.rbac import SchoolRole
from app.modules.learning.models import ContentVisibility, ResourceType
from app.modules.learning.schemas import (
    CatAssessmentCreate,
    CatAssessmentDetailOut,
    CatAssessmentSummaryOut,
    CatAssessmentUpdate,
    CatManualGradeRequest,
    CatSubmissionCreate,
    CatSubmissionOut,
    LearningResourceCreate,
    LearningResourceOut,
    MasteryAnalyticsOut,
)
from app.modules.learning.service import (
    create_cat_assessment,
    create_learning_resource,
    delete_cat_assessment,
    delete_learning_resource,
    get_cat_assessment_detail,
    get_mastery_analytics,
    grade_manual_submission,
    list_cat_assessments,
    list_cat_submissions,
    list_learning_resources,
    submit_cat_assessment,
    update_cat_assessment,
)

router = APIRouter(prefix="/learning", tags=["Learning, Study Notes & CATs (Tenant-Scoped)"])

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


@router.get("/resources", response_model=list[LearningResourceOut])
async def get_learning_resources(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    subject_code: Annotated[str | None, Query()] = None,
    resource_type: Annotated[ResourceType | None, Query()] = None,
    visibility: Annotated[ContentVisibility | None, Query()] = None,
    grade_code: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
) -> list[LearningResourceOut]:
    """List school-private + SmartSkuli shared study notes, videos, and past papers."""
    return await list_learning_resources(
        db,
        ctx,
        subject_code=subject_code,
        resource_type=resource_type,
        visibility=visibility,
        grade_code=grade_code,
        q=q,
    )


@router.post("/resources", response_model=LearningResourceOut, status_code=status.HTTP_201_CREATED)
async def add_learning_resource(
    payload: LearningResourceCreate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LearningResourceOut:
    """Publish a study note, video lesson, past paper, or marking scheme."""
    return await create_learning_resource(db, ctx, payload)


@router.delete("/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_learning_resource(
    resource_id: UUID,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_learning_resource(db, ctx, resource_id)


@router.get("/assessments", response_model=list[CatAssessmentSummaryOut])
async def get_assessments(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    subject_code: Annotated[str | None, Query()] = None,
    visibility: Annotated[ContentVisibility | None, Query()] = None,
) -> list[CatAssessmentSummaryOut]:
    """List school-private & SmartSkuli shared CATs and topical quizzes."""
    return await list_cat_assessments(db, ctx, subject_code=subject_code, visibility=visibility)


@router.post(
    "/assessments",
    response_model=CatAssessmentDetailOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_assessment(
    payload: CatAssessmentCreate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CatAssessmentDetailOut:
    """Create a timed CAT or topical quiz with MCQ and/or short-answer questions."""
    return await create_cat_assessment(db, ctx, payload)


@router.get("/assessments/{assessment_id}", response_model=CatAssessmentDetailOut)
async def get_assessment(
    assessment_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CatAssessmentDetailOut:
    return await get_cat_assessment_detail(db, ctx, assessment_id)


@router.patch("/assessments/{assessment_id}", response_model=CatAssessmentDetailOut)
async def edit_assessment(
    assessment_id: UUID,
    payload: CatAssessmentUpdate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CatAssessmentDetailOut:
    """Update CAT/Exam KNEC metadata, Google Docs URL, uploaded paper, or marking scheme."""
    return await update_cat_assessment(db, ctx, assessment_id, payload)


@router.delete("/assessments/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_assessment(
    assessment_id: UUID,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_cat_assessment(db, ctx, assessment_id)


@router.post(
    "/assessments/{assessment_id}/submit",
    response_model=CatSubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
async def submit_assessment(
    assessment_id: UUID,
    payload: CatSubmissionCreate,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CatSubmissionOut:
    """Submit a CAT/quiz for a student (auto-grades MCQs + explanations + syncs to profile)."""
    return await submit_cat_assessment(db, ctx, assessment_id, payload)


@router.get("/submissions", response_model=list[CatSubmissionOut])
async def get_submissions(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    student_id: Annotated[UUID | None, Query()] = None,
    assessment_id: Annotated[UUID | None, Query()] = None,
    pending_only: Annotated[bool, Query()] = False,
) -> list[CatSubmissionOut]:
    """List CAT submissions (automatically scoped to linked children for parents)."""
    return await list_cat_submissions(
        db, ctx, student_id=student_id, assessment_id=assessment_id, pending_only=pending_only
    )


@router.patch("/submissions/{submission_id}/grade", response_model=CatSubmissionOut)
async def grade_submission(
    submission_id: UUID,
    payload: CatManualGradeRequest,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CatSubmissionOut:
    """Grade short-answer questions on a CAT submission & sync final score to Student Profile."""
    return await grade_manual_submission(db, ctx, submission_id, payload)


@router.get("/analytics/mastery", response_model=MasteryAnalyticsOut)
async def get_learning_mastery(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    student_id: Annotated[UUID | None, Query()] = None,
) -> MasteryAnalyticsOut:
    """Strong vs Developing vs Needs-Revision syllabus topic mastery breakdown."""
    return await get_mastery_analytics(db, ctx, student_id=student_id)
