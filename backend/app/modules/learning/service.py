from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole
from app.modules.academics.models import GradeLevel, Subject, SyllabusTopic, Term
from app.modules.auth.models import User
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
from app.modules.learning.schemas import (
    CatAssessmentCreate,
    CatAssessmentDetailOut,
    CatAssessmentSummaryOut,
    CatAssessmentUpdate,
    CatManualGradeRequest,
    CatQuestionOut,
    CatSubmissionCreate,
    CatSubmissionOut,
    CoveredTopicTag,
    LearningResourceCreate,
    LearningResourceOut,
    MasteryAnalyticsOut,
    QuestionOptionInput,
    TopicMasteryItem,
)
from app.modules.notifications.models import NotificationCategory
from app.modules.students.models import Student, StudentGuardian, StudentSubjectScore
from app.modules.students.service import (
    _compute_grade_label,
    _notify_linked_guardians,
    assert_can_view_student,
)


async def _load_user_names(db: AsyncSession, ids: set[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all()
    return {uid: name for uid, name in rows}


async def _resolve_academic_meta(
    db: AsyncSession,
    school_id: UUID,
    *,
    subject_id: UUID | None,
    subject_code: str | None,
    subject_name: str | None,
    grade_level_id: UUID | None,
    grade_code: str | None,
    syllabus_topic_id: UUID | None,
    topic_title: str | None,
) -> tuple[UUID | None, str, str, UUID | None, str | None, UUID | None, str | None]:
    r_subj_id = subject_id
    r_subj_code = subject_code.strip().upper() if subject_code else ""
    r_subj_name = subject_name.strip() if subject_name else ""
    if subject_id is not None:
        subj = (
            await db.execute(
                select(Subject).where(Subject.id == subject_id, Subject.school_id == school_id)
            )
        ).scalar_one_or_none()
        if subj is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
        r_subj_code = subj.code
        r_subj_name = subj.name
    elif not r_subj_code or not r_subj_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either subject_id or both subject_code and subject_name",
        )

    r_grade_id = grade_level_id
    r_grade_code = grade_code.strip().upper() if grade_code else None
    if grade_level_id is not None:
        grade = (
            await db.execute(
                select(GradeLevel).where(
                    GradeLevel.id == grade_level_id, GradeLevel.school_id == school_id
                )
            )
        ).scalar_one_or_none()
        if grade is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Grade level not found"
            )
        r_grade_code = grade.code

    r_topic_id = syllabus_topic_id
    r_topic_title = topic_title.strip() if topic_title else None
    if syllabus_topic_id is not None:
        topic = (
            await db.execute(
                select(SyllabusTopic).where(
                    SyllabusTopic.id == syllabus_topic_id, SyllabusTopic.school_id == school_id
                )
            )
        ).scalar_one_or_none()
        if topic is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Syllabus topic not found"
            )
        r_topic_title = topic.title

    return (
        r_subj_id,
        r_subj_code,
        r_subj_name,
        r_grade_id,
        r_grade_code,
        r_topic_id,
        r_topic_title,
    )


# --- Study Notes, Video Lessons, Past Papers & Marking Schemes ---


async def list_learning_resources(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    subject_code: str | None = None,
    resource_type: ResourceType | None = None,
    visibility: ContentVisibility | None = None,
    grade_code: str | None = None,
    q: str | None = None,
) -> list[LearningResourceOut]:
    school_preset = ctx.school.curriculum_preset
    stmt = select(LearningResource).where(
        or_(
            LearningResource.school_id == ctx.school.id,
            (LearningResource.visibility == ContentVisibility.SAAS_SHARED.value)
            & (LearningResource.is_published.is_(True))
            & (LearningResource.curriculum_preset.in_(["all", school_preset])),
        )
    )

    if visibility is not None:
        stmt = stmt.where(LearningResource.visibility == visibility.value)
    if subject_code and subject_code.strip():
        stmt = stmt.where(LearningResource.subject_code == subject_code.strip().upper())
    if resource_type is not None:
        stmt = stmt.where(LearningResource.resource_type == resource_type.value)
    if grade_code and grade_code.strip():
        stmt = stmt.where(LearningResource.grade_code == grade_code.strip().upper())
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LearningResource.title.ilike(pat),
                LearningResource.summary.ilike(pat),
                LearningResource.topic_title.ilike(pat),
                LearningResource.subject_name.ilike(pat),
            )
        )

    rows = list(
        (await db.execute(stmt.order_by(LearningResource.created_at.desc()))).scalars().all()
    )
    user_ids = {r.created_by_user_id for r in rows if r.created_by_user_id}
    names = await _load_user_names(db, user_ids)

    return [
        LearningResourceOut(
            id=r.id,
            school_id=r.school_id,
            visibility=ContentVisibility(r.visibility),
            curriculum_preset=r.curriculum_preset,
            grade_level_id=r.grade_level_id,
            grade_code=r.grade_code,
            subject_id=r.subject_id,
            subject_code=r.subject_code,
            subject_name=r.subject_name,
            syllabus_topic_id=r.syllabus_topic_id,
            topic_title=r.topic_title,
            resource_type=ResourceType(r.resource_type),
            title=r.title,
            summary=r.summary,
            content_markdown=r.content_markdown,
            external_url=r.external_url,
            exam_year=r.exam_year,
            is_published=r.is_published,
            created_by_name=(
                names.get(r.created_by_user_id)
                if r.created_by_user_id
                else ("SmartSkuli Curriculum Team" if r.visibility == "saas_shared" else None)
            ),
            created_at=r.created_at,
        )
        for r in rows
    ]


async def create_learning_resource(
    db: AsyncSession,
    ctx: TenantContext,
    payload: LearningResourceCreate,
) -> LearningResourceOut:
    if payload.visibility == ContentVisibility.SAAS_SHARED and not ctx.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Platform Admins can publish to the SmartSkuli Shared Library",
        )

    (
        subj_id,
        subj_code,
        subj_name,
        grade_id,
        grade_code,
        topic_id,
        topic_title,
    ) = await _resolve_academic_meta(
        db,
        ctx.school.id,
        subject_id=payload.subject_id,
        subject_code=payload.subject_code,
        subject_name=payload.subject_name,
        grade_level_id=payload.grade_level_id,
        grade_code=payload.grade_code,
        syllabus_topic_id=payload.syllabus_topic_id,
        topic_title=payload.topic_title,
    )

    is_shared = payload.visibility == ContentVisibility.SAAS_SHARED
    res = LearningResource(
        school_id=None if is_shared else ctx.school.id,
        visibility=payload.visibility.value,
        curriculum_preset=ctx.school.curriculum_preset,
        grade_level_id=None if is_shared else grade_id,
        grade_code=grade_code,
        subject_id=None if is_shared else subj_id,
        subject_code=subj_code,
        subject_name=subj_name,
        syllabus_topic_id=None if is_shared else topic_id,
        topic_title=topic_title,
        resource_type=payload.resource_type.value,
        title=payload.title.strip(),
        summary=payload.summary.strip() if payload.summary else None,
        content_markdown=payload.content_markdown,
        external_url=payload.external_url.strip() if payload.external_url else None,
        exam_year=payload.exam_year,
        is_published=payload.is_published,
        created_by_user_id=ctx.user.id,
    )
    db.add(res)
    await db.flush()

    return LearningResourceOut(
        id=res.id,
        school_id=res.school_id,
        visibility=ContentVisibility(res.visibility),
        curriculum_preset=res.curriculum_preset,
        grade_level_id=res.grade_level_id,
        grade_code=res.grade_code,
        subject_id=res.subject_id,
        subject_code=res.subject_code,
        subject_name=res.subject_name,
        syllabus_topic_id=res.syllabus_topic_id,
        topic_title=res.topic_title,
        resource_type=ResourceType(res.resource_type),
        title=res.title,
        summary=res.summary,
        content_markdown=res.content_markdown,
        external_url=res.external_url,
        exam_year=res.exam_year,
        is_published=res.is_published,
        created_by_name=ctx.user.full_name,
        created_at=res.created_at,
    )


async def delete_learning_resource(
    db: AsyncSession,
    ctx: TenantContext,
    resource_id: UUID,
) -> None:
    res = (
        await db.execute(select(LearningResource).where(LearningResource.id == resource_id))
    ).scalar_one_or_none()
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    if res.school_id != ctx.school.id and not ctx.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete resources created by your own school",
        )
    await db.delete(res)
    await db.flush()


# --- CATs & Topical Quizzes ---


MAX_ATTACHMENT_DATA_URL_LEN = 6_000_000  # ~4.4MB binary file encoded as base64 data URL


def _validate_google_doc_url(url: str | None) -> str | None:
    if url is None or not url.strip():
        return None
    cleaned = url.strip()
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Docs URL must start with https://",
        )
    return cleaned


def _validate_attachment(name: str | None, data_url: str | None) -> tuple[str | None, str | None]:
    if not data_url or not data_url.strip():
        return None, None
    cleaned = data_url.strip()
    if not cleaned.startswith("data:"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be a valid base64 data URL",
        )
    if len(cleaned) > MAX_ATTACHMENT_DATA_URL_LEN:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded exam paper exceeds 4MB limit",
        )
    return (name.strip()[:200] if name and name.strip() else "exam-paper.pdf"), cleaned


async def _resolve_covered_topics(
    db: AsyncSession,
    school_id: UUID,
    topic_ids: list[UUID],
    explicit_topics: list[CoveredTopicTag],
) -> list[dict[str, str | None]]:
    items: list[dict[str, str | None]] = []
    seen: set[str] = set()
    if topic_ids:
        rows = (
            (
                await db.execute(
                    select(SyllabusTopic).where(
                        SyllabusTopic.school_id == school_id,
                        SyllabusTopic.id.in_(topic_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        by_id = {row.id: row for row in rows}
        for tid in topic_ids:
            topic = by_id.get(tid)
            if topic is None:
                continue
            key = topic.title.strip().lower()
            if key not in seen:
                seen.add(key)
                items.append(
                    {
                        "id": str(topic.id),
                        "title": topic.title,
                        "strand_code": topic.strand_code,
                    }
                )
    for tag in explicit_topics:
        cleaned = tag.title.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            items.append(
                {
                    "id": tag.id,
                    "title": cleaned,
                    "strand_code": tag.strand_code.strip() if tag.strand_code else None,
                }
            )
    return items


async def list_cat_assessments(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    subject_code: str | None = None,
    visibility: ContentVisibility | None = None,
) -> list[CatAssessmentSummaryOut]:
    school_preset = ctx.school.curriculum_preset
    stmt = (
        select(CatAssessment)
        .options(selectinload(CatAssessment.questions))
        .where(
            or_(
                CatAssessment.school_id == ctx.school.id,
                (CatAssessment.visibility == ContentVisibility.SAAS_SHARED.value)
                & (CatAssessment.is_published.is_(True))
                & (CatAssessment.curriculum_preset.in_(["all", school_preset])),
            )
        )
    )
    if visibility is not None:
        stmt = stmt.where(CatAssessment.visibility == visibility.value)
    if subject_code and subject_code.strip():
        stmt = stmt.where(CatAssessment.subject_code == subject_code.strip().upper())

    rows = list((await db.execute(stmt.order_by(CatAssessment.created_at.desc()))).scalars().all())
    user_ids = {r.created_by_user_id for r in rows if r.created_by_user_id}
    names = await _load_user_names(db, user_ids)

    return [
        CatAssessmentSummaryOut(
            id=a.id,
            school_id=a.school_id,
            visibility=ContentVisibility(a.visibility),
            curriculum_preset=a.curriculum_preset,
            grade_code=a.grade_code,
            subject_id=a.subject_id,
            subject_code=a.subject_code,
            subject_name=a.subject_name,
            topic_title=a.topic_title,
            title=a.title,
            paper_code=a.paper_code,
            department_name=a.department_name,
            exam_date=a.exam_date,
            instructions=a.instructions,
            google_doc_url=a.google_doc_url,
            attachment_name=a.attachment_name,
            has_attachment=bool(a.attachment_data_url),
            has_marking_scheme=bool(a.marking_scheme_markdown) or bool(a.questions),
            assessment_type=CatAssessmentType(a.assessment_type),
            difficulty_level=a.difficulty_level or "medium",
            covered_topics=[CoveredTopicTag(**t) for t in (a.covered_topics_json or [])],
            duration_minutes=a.duration_minutes,
            total_marks=float(a.total_marks),
            question_count=len(a.questions),
            sync_to_gradebook=a.sync_to_gradebook,
            is_published=a.is_published,
            created_by_name=(
                names.get(a.created_by_user_id)
                if a.created_by_user_id
                else ("SmartSkuli Question Bank" if a.visibility == "saas_shared" else None)
            ),
            created_at=a.created_at,
        )
        for a in rows
    ]


async def get_cat_assessment_detail(
    db: AsyncSession,
    ctx: TenantContext,
    assessment_id: UUID,
) -> CatAssessmentDetailOut:
    assessment = (
        await db.execute(
            select(CatAssessment)
            .options(selectinload(CatAssessment.questions))
            .where(CatAssessment.id == assessment_id)
        )
    ).scalar_one_or_none()
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    if (
        assessment.visibility != ContentVisibility.SAAS_SHARED.value
        and assessment.school_id != ctx.school.id
        and not ctx.is_platform_override
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")

    include_answers = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
        SchoolRole.SENIOR_TEACHER,
        SchoolRole.TEACHER,
    }
    names = await _load_user_names(
        db, {assessment.created_by_user_id} if assessment.created_by_user_id else set()
    )

    return CatAssessmentDetailOut(
        id=assessment.id,
        school_id=assessment.school_id,
        visibility=ContentVisibility(assessment.visibility),
        curriculum_preset=assessment.curriculum_preset,
        grade_code=assessment.grade_code,
        subject_id=assessment.subject_id,
        subject_code=assessment.subject_code,
        subject_name=assessment.subject_name,
        topic_title=assessment.topic_title,
        title=assessment.title,
        paper_code=assessment.paper_code,
        department_name=assessment.department_name,
        exam_date=assessment.exam_date,
        instructions=assessment.instructions,
        google_doc_url=assessment.google_doc_url,
        attachment_name=assessment.attachment_name,
        has_attachment=bool(assessment.attachment_data_url),
        has_marking_scheme=bool(assessment.marking_scheme_markdown) or bool(assessment.questions),
        attachment_data_url=assessment.attachment_data_url,
        marking_scheme_markdown=(assessment.marking_scheme_markdown if include_answers else None),
        assessment_type=CatAssessmentType(assessment.assessment_type),
        difficulty_level=assessment.difficulty_level or "medium",
        covered_topics=[CoveredTopicTag(**t) for t in (assessment.covered_topics_json or [])],
        duration_minutes=assessment.duration_minutes,
        total_marks=float(assessment.total_marks),
        question_count=len(assessment.questions),
        sync_to_gradebook=assessment.sync_to_gradebook,
        is_published=assessment.is_published,
        created_by_name=(
            names.get(assessment.created_by_user_id)
            if assessment.created_by_user_id
            else ("SmartSkuli Question Bank" if assessment.visibility == "saas_shared" else None)
        ),
        created_at=assessment.created_at,
        questions=[
            CatQuestionOut(
                id=q.id,
                question_order=q.question_order,
                question_type=QuestionType(q.question_type),
                prompt=q.prompt,
                options=[QuestionOptionInput(**opt) for opt in (q.options_json or [])],
                correct_option=q.correct_option if include_answers else None,
                explanation=q.explanation if include_answers else None,
                marks=float(q.marks),
                difficulty_level=q.difficulty_level or "medium",
                bloom_level=q.bloom_level,
                topic_tag=q.topic_tag,
            )
            for q in assessment.questions
        ],
    )


async def create_cat_assessment(
    db: AsyncSession,
    ctx: TenantContext,
    payload: CatAssessmentCreate,
) -> CatAssessmentDetailOut:
    if payload.visibility == ContentVisibility.SAAS_SHARED and not ctx.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Platform Admins can publish to the SmartSkuli Shared Bank",
        )

    google_doc_url = _validate_google_doc_url(payload.google_doc_url)
    att_name, att_data_url = _validate_attachment(
        payload.attachment_name, payload.attachment_data_url
    )
    if not payload.questions and not google_doc_url and not att_data_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Add at least one question, upload a paper file, or link a Google Doc",
        )

    (
        subj_id,
        subj_code,
        subj_name,
        grade_id,
        grade_code,
        topic_id,
        topic_title,
    ) = await _resolve_academic_meta(
        db,
        ctx.school.id,
        subject_id=payload.subject_id,
        subject_code=payload.subject_code,
        subject_name=payload.subject_name,
        grade_level_id=payload.grade_level_id,
        grade_code=payload.grade_code,
        syllabus_topic_id=payload.syllabus_topic_id,
        topic_title=payload.topic_title,
    )

    covered_topics = await _resolve_covered_topics(
        db,
        ctx.school.id,
        payload.covered_topic_ids,
        payload.covered_topics,
    )
    if not topic_title and covered_topics:
        topic_title = covered_topics[0]["title"]

    is_shared = payload.visibility == ContentVisibility.SAAS_SHARED
    if payload.questions:
        total_marks = sum(Decimal(str(round(q.marks, 2))) for q in payload.questions)
    else:
        total_marks = Decimal(str(round(payload.total_marks or 50.0, 2)))

    assessment = CatAssessment(
        school_id=None if is_shared else ctx.school.id,
        visibility=payload.visibility.value,
        curriculum_preset=ctx.school.curriculum_preset,
        grade_level_id=None if is_shared else grade_id,
        grade_code=grade_code,
        subject_id=None if is_shared else subj_id,
        subject_code=subj_code,
        subject_name=subj_name,
        syllabus_topic_id=None if is_shared else topic_id,
        topic_title=topic_title,
        term_id=None if is_shared else payload.term_id,
        title=payload.title.strip(),
        paper_code=payload.paper_code.strip() if payload.paper_code else None,
        department_name=payload.department_name.strip() if payload.department_name else None,
        exam_date=payload.exam_date,
        instructions=payload.instructions.strip() if payload.instructions else None,
        google_doc_url=google_doc_url,
        attachment_name=att_name,
        attachment_data_url=att_data_url,
        marking_scheme_markdown=(
            payload.marking_scheme_markdown.strip() if payload.marking_scheme_markdown else None
        ),
        assessment_type=payload.assessment_type.value,
        difficulty_level=payload.difficulty_level,
        covered_topics_json=covered_topics,
        duration_minutes=payload.duration_minutes,
        total_marks=total_marks,
        sync_to_gradebook=payload.sync_to_gradebook,
        is_published=payload.is_published,
        created_by_user_id=ctx.user.id,
    )
    db.add(assessment)
    await db.flush()

    for idx, q_in in enumerate(payload.questions, start=1):
        if q_in.question_type == QuestionType.MCQ and not q_in.options:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Question {idx}: MCQ questions require at least 2 options",
            )
        db.add(
            CatQuestion(
                school_id=None if is_shared else ctx.school.id,
                assessment_id=assessment.id,
                question_order=idx,
                question_type=q_in.question_type.value,
                prompt=q_in.prompt.strip(),
                options_json=[opt.model_dump() for opt in q_in.options],
                correct_option=(
                    q_in.correct_option.strip().upper() if q_in.correct_option else None
                ),
                explanation=q_in.explanation.strip() if q_in.explanation else None,
                marks=Decimal(str(round(q_in.marks, 2))),
                difficulty_level=q_in.difficulty_level,
                bloom_level=q_in.bloom_level.strip() if q_in.bloom_level else None,
                topic_tag=(q_in.topic_tag.strip() if q_in.topic_tag else topic_title),
            )
        )
    await db.flush()
    return await get_cat_assessment_detail(db, ctx, assessment.id)


async def update_cat_assessment(
    db: AsyncSession,
    ctx: TenantContext,
    assessment_id: UUID,
    payload: CatAssessmentUpdate,
) -> CatAssessmentDetailOut:
    assessment = (
        await db.execute(select(CatAssessment).where(CatAssessment.id == assessment_id))
    ).scalar_one_or_none()
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    if assessment.school_id != ctx.school.id and not ctx.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit CATs/Exams created by your own school",
        )

    if payload.title is not None:
        assessment.title = payload.title.strip()
    if payload.paper_code is not None:
        assessment.paper_code = payload.paper_code.strip() or None
    if payload.department_name is not None:
        assessment.department_name = payload.department_name.strip() or None
    if payload.exam_date is not None:
        assessment.exam_date = payload.exam_date
    if payload.instructions is not None:
        assessment.instructions = payload.instructions.strip() or None
    if payload.google_doc_url is not None:
        assessment.google_doc_url = _validate_google_doc_url(payload.google_doc_url)
    if payload.attachment_data_url is not None:
        att_name, att_data = _validate_attachment(
            payload.attachment_name, payload.attachment_data_url
        )
        assessment.attachment_name = att_name
        assessment.attachment_data_url = att_data
    if payload.marking_scheme_markdown is not None:
        assessment.marking_scheme_markdown = payload.marking_scheme_markdown.strip() or None
    if payload.difficulty_level is not None:
        assessment.difficulty_level = payload.difficulty_level
    if payload.covered_topic_ids is not None or payload.covered_topics is not None:
        assessment.covered_topics_json = await _resolve_covered_topics(
            db,
            ctx.school.id,
            payload.covered_topic_ids or [],
            payload.covered_topics or [],
        )
    if payload.duration_minutes is not None:
        assessment.duration_minutes = payload.duration_minutes
    if payload.total_marks is not None:
        assessment.total_marks = Decimal(str(round(payload.total_marks, 2)))
    if payload.is_published is not None:
        assessment.is_published = payload.is_published

    await db.flush()
    return await get_cat_assessment_detail(db, ctx, assessment.id)


async def delete_cat_assessment(
    db: AsyncSession,
    ctx: TenantContext,
    assessment_id: UUID,
) -> None:
    assessment = (
        await db.execute(select(CatAssessment).where(CatAssessment.id == assessment_id))
    ).scalar_one_or_none()
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    if assessment.school_id != ctx.school.id and not ctx.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete CATs/Exams created by your own school",
        )
    await db.delete(assessment)
    await db.flush()


async def _sync_submission_to_student_scores(
    db: AsyncSession,
    ctx: TenantContext,
    assessment: CatAssessment,
    student: Student,
    submission: CatSubmission,
) -> bool:
    """Write or update `student_subject_scores` so CAT results show on the Student Profile."""
    if not assessment.sync_to_gradebook:
        return False

    # Resolve matching Subject in this school (handles both school-private & saas_shared!)
    subject: Subject | None = None
    if assessment.subject_id is not None:
        subject = (
            await db.execute(
                select(Subject).where(
                    Subject.id == assessment.subject_id, Subject.school_id == ctx.school.id
                )
            )
        ).scalar_one_or_none()
    if subject is None:
        subject = (
            await db.execute(
                select(Subject).where(
                    Subject.school_id == ctx.school.id,
                    Subject.code == assessment.subject_code,
                )
            )
        ).scalar_one_or_none()
    if subject is None:
        return False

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
        return False

    assessment_label = assessment.title[:80]
    existing = (
        await db.execute(
            select(StudentSubjectScore).where(
                StudentSubjectScore.school_id == ctx.school.id,
                StudentSubjectScore.student_id == student.id,
                StudentSubjectScore.term_id == term.id,
                StudentSubjectScore.subject_id == subject.id,
                StudentSubjectScore.assessment_name == assessment_label,
            )
        )
    ).scalar_one_or_none()

    remark = (
        f"Online {assessment.assessment_type.replace('_', ' ').title()}"
        + (f" ({assessment.topic_title})" if assessment.topic_title else "")
    )[:255]

    if existing is None:
        db.add(
            StudentSubjectScore(
                school_id=ctx.school.id,
                student_id=student.id,
                academic_year_id=term.academic_year_id,
                term_id=term.id,
                subject_id=subject.id,
                assessment_name=assessment_label,
                score=submission.total_score,
                max_score=submission.max_score,
                grade_label=submission.grade_label,
                remarks=remark,
                recorded_by_user_id=ctx.user.id,
            )
        )
    else:
        existing.score = submission.total_score
        existing.max_score = submission.max_score
        existing.grade_label = submission.grade_label
        existing.remarks = remark

    await db.flush()
    return True


async def submit_cat_assessment(
    db: AsyncSession,
    ctx: TenantContext,
    assessment_id: UUID,
    payload: CatSubmissionCreate,
) -> CatSubmissionOut:
    """
    Parent-supervised learner submission (or teacher submission):
    - Auto-grades every MCQ immediately and attaches per-question explanations.
    - Flags short-answer questions for teacher manual grading (`pending_manual_review`).
    - Syncs graded results straight into `student_subject_scores` & notifies guardians.
    """
    assessment = (
        await db.execute(
            select(CatAssessment)
            .options(selectinload(CatAssessment.questions))
            .where(CatAssessment.id == assessment_id)
        )
    ).scalar_one_or_none()
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    if (
        assessment.visibility != ContentVisibility.SAAS_SHARED.value
        and assessment.school_id != ctx.school.id
        and not ctx.is_platform_override
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")

    student = (
        await db.execute(
            select(Student).where(
                Student.id == payload.student_id, Student.school_id == ctx.school.id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    # Enforce strict guardian scoping (parents can only submit for their own linked children!)
    await assert_can_view_student(db, ctx, student)

    answers_by_qid = {str(a.question_id): a for a in payload.answers}
    evaluated: dict[str, dict] = {}
    auto_score = Decimal("0")
    max_score = Decimal("0")
    has_manual_questions = False

    for q in assessment.questions:
        q_marks = Decimal(str(q.marks))
        max_score += q_marks
        ans = answers_by_qid.get(str(q.id))

        if q.question_type == QuestionType.MCQ.value:
            selected = ans.selected_option.strip().upper() if ans and ans.selected_option else None
            correct = q.correct_option.strip().upper() if q.correct_option else None
            is_correct = selected is not None and correct is not None and selected == correct
            awarded = q_marks if is_correct else Decimal("0")
            auto_score += awarded
            evaluated[str(q.id)] = {
                "question_type": "mcq",
                "prompt": q.prompt,
                "selected_option": selected,
                "correct_option": correct,
                "is_correct": is_correct,
                "marks_awarded": float(awarded),
                "max_marks": float(q_marks),
                "explanation": q.explanation,
                "topic_tag": q.topic_tag or assessment.topic_title,
            }
        else:
            has_manual_questions = True
            evaluated[str(q.id)] = {
                "question_type": "short_answer",
                "prompt": q.prompt,
                "text_answer": ans.text_answer.strip() if ans and ans.text_answer else "",
                "marks_awarded": None,
                "max_marks": float(q_marks),
                "explanation": q.explanation,
                "feedback": None,
                "topic_tag": q.topic_tag or assessment.topic_title,
            }

    total_score = auto_score
    pct = round((float(total_score) / float(max_score)) * 100.0, 2) if float(max_score) > 0 else 0.0
    grade_label = _compute_grade_label(ctx.school.curriculum_preset, pct)
    sub_status = (
        SubmissionStatus.PENDING_MANUAL_REVIEW.value
        if has_manual_questions
        else SubmissionStatus.GRADED.value
    )

    submission = CatSubmission(
        school_id=ctx.school.id,
        assessment_id=assessment.id,
        student_id=student.id,
        submitted_by_user_id=ctx.user.id,
        answers_json=evaluated,
        auto_score=auto_score,
        manual_score=Decimal("0"),
        total_score=total_score,
        max_score=max_score,
        percentage=Decimal(str(pct)),
        grade_label=grade_label,
        status=sub_status,
        synced_to_gradebook=False,
        submitted_at=datetime.now(UTC),
    )
    db.add(submission)
    await db.flush()

    if sub_status == SubmissionStatus.GRADED.value:
        synced = await _sync_submission_to_student_scores(db, ctx, assessment, student, submission)
        submission.synced_to_gradebook = synced
        await db.flush()
        await _notify_linked_guardians(
            db,
            school_id=ctx.school.id,
            student_id=student.id,
            category=NotificationCategory.GRADE_POSTED,
            title=f"CAT Completed: {student.full_name} ({assessment.subject_name})",
            body=(
                f"{student.full_name} scored {float(total_score):g}/{float(max_score):g} "
                f"({pct:g}% · {grade_label}) on {assessment.title}."
            ),
            metadata={"student_id": str(student.id), "submission_id": str(submission.id)},
        )

    return CatSubmissionOut(
        id=submission.id,
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        subject_code=assessment.subject_code,
        subject_name=assessment.subject_name,
        topic_title=assessment.topic_title,
        student_id=student.id,
        student_name=student.full_name,
        student_admission_number=student.admission_number,
        submitted_by_name=ctx.user.full_name,
        answers_json=submission.answers_json,
        auto_score=float(submission.auto_score),
        manual_score=float(submission.manual_score),
        total_score=float(submission.total_score),
        max_score=float(submission.max_score),
        percentage=float(submission.percentage),
        grade_label=submission.grade_label,
        status=SubmissionStatus(submission.status),
        synced_to_gradebook=submission.synced_to_gradebook,
        submitted_at=submission.submitted_at,
    )


async def grade_manual_submission(
    db: AsyncSession,
    ctx: TenantContext,
    submission_id: UUID,
    payload: CatManualGradeRequest,
) -> CatSubmissionOut:
    row = (
        await db.execute(
            select(CatSubmission, CatAssessment, Student)
            .join(CatAssessment, CatSubmission.assessment_id == CatAssessment.id)
            .join(Student, CatSubmission.student_id == Student.id)
            .where(
                CatSubmission.id == submission_id,
                CatSubmission.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    submission, assessment, student = row

    updated_answers = {k: dict(v) for k, v in (submission.answers_json or {}).items()}
    for g in payload.grades:
        qid = str(g.question_id)
        if qid not in updated_answers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Question {qid} is not part of this submission",
            )
        max_m = float(updated_answers[qid].get("max_marks", 100))
        if g.marks_awarded > max_m:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Marks awarded ({g.marks_awarded}) exceeds question max ({max_m})",
            )
        updated_answers[qid]["marks_awarded"] = g.marks_awarded
        updated_answers[qid]["feedback"] = g.feedback.strip() if g.feedback else None

    manual_total = Decimal("0")
    still_pending = False
    for ans_data in updated_answers.values():
        if ans_data.get("question_type") == "short_answer":
            if ans_data.get("marks_awarded") is None:
                still_pending = True
            else:
                manual_total += Decimal(str(round(float(ans_data["marks_awarded"]), 2)))

    submission.answers_json = updated_answers
    submission.manual_score = manual_total
    submission.total_score = submission.auto_score + manual_total
    max_f = float(submission.max_score)
    pct = round((float(submission.total_score) / max_f) * 100.0, 2) if max_f > 0 else 0.0
    submission.percentage = Decimal(str(pct))
    submission.grade_label = _compute_grade_label(ctx.school.curriculum_preset, pct)
    submission.status = (
        SubmissionStatus.PENDING_MANUAL_REVIEW.value
        if still_pending
        else SubmissionStatus.GRADED.value
    )

    if submission.status == SubmissionStatus.GRADED.value:
        synced = await _sync_submission_to_student_scores(db, ctx, assessment, student, submission)
        submission.synced_to_gradebook = synced
        await _notify_linked_guardians(
            db,
            school_id=ctx.school.id,
            student_id=student.id,
            category=NotificationCategory.GRADE_POSTED,
            title=f"CAT Graded: {student.full_name} ({assessment.subject_name})",
            body=(
                f"{ctx.user.full_name} graded {assessment.title}: "
                f"{float(submission.total_score):g}/{max_f:g} "
                f"({pct:g}% · {submission.grade_label})."
            ),
            metadata={"student_id": str(student.id), "submission_id": str(submission.id)},
        )

    await db.flush()
    names = await _load_user_names(
        db, {submission.submitted_by_user_id} if submission.submitted_by_user_id else set()
    )
    return CatSubmissionOut(
        id=submission.id,
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        subject_code=assessment.subject_code,
        subject_name=assessment.subject_name,
        topic_title=assessment.topic_title,
        student_id=student.id,
        student_name=student.full_name,
        student_admission_number=student.admission_number,
        submitted_by_name=(
            names.get(submission.submitted_by_user_id) if submission.submitted_by_user_id else None
        ),
        answers_json=submission.answers_json,
        auto_score=float(submission.auto_score),
        manual_score=float(submission.manual_score),
        total_score=float(submission.total_score),
        max_score=float(submission.max_score),
        percentage=float(submission.percentage),
        grade_label=submission.grade_label,
        status=SubmissionStatus(submission.status),
        synced_to_gradebook=submission.synced_to_gradebook,
        submitted_at=submission.submitted_at,
    )


async def list_cat_submissions(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    student_id: UUID | None = None,
    assessment_id: UUID | None = None,
    pending_only: bool = False,
) -> list[CatSubmissionOut]:
    stmt = (
        select(CatSubmission, CatAssessment, Student)
        .join(CatAssessment, CatSubmission.assessment_id == CatAssessment.id)
        .join(Student, CatSubmission.student_id == Student.id)
        .where(CatSubmission.school_id == ctx.school.id)
    )

    if not ctx.is_platform_override and ctx.role == SchoolRole.GUARDIAN:
        if ctx.membership is None:
            return []
        linked_ids = list(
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
        stmt = stmt.where(CatSubmission.student_id.in_(linked_ids))

    if student_id is not None:
        stmt = stmt.where(CatSubmission.student_id == student_id)
    if assessment_id is not None:
        stmt = stmt.where(CatSubmission.assessment_id == assessment_id)
    if pending_only:
        stmt = stmt.where(CatSubmission.status == SubmissionStatus.PENDING_MANUAL_REVIEW.value)

    rows = (await db.execute(stmt.order_by(CatSubmission.submitted_at.desc()))).all()
    uids = {sub.submitted_by_user_id for sub, _, _ in rows if sub.submitted_by_user_id}
    names = await _load_user_names(db, uids)

    return [
        CatSubmissionOut(
            id=sub.id,
            assessment_id=ass.id,
            assessment_title=ass.title,
            subject_code=ass.subject_code,
            subject_name=ass.subject_name,
            topic_title=ass.topic_title,
            student_id=stu.id,
            student_name=stu.full_name,
            student_admission_number=stu.admission_number,
            submitted_by_name=(
                names.get(sub.submitted_by_user_id) if sub.submitted_by_user_id else None
            ),
            answers_json=sub.answers_json,
            auto_score=float(sub.auto_score),
            manual_score=float(sub.manual_score),
            total_score=float(sub.total_score),
            max_score=float(sub.max_score),
            percentage=float(sub.percentage),
            grade_label=sub.grade_label,
            status=SubmissionStatus(sub.status),
            synced_to_gradebook=sub.synced_to_gradebook,
            submitted_at=sub.submitted_at,
        )
        for sub, ass, stu in rows
    ]


async def get_mastery_analytics(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    student_id: UUID | None = None,
) -> MasteryAnalyticsOut:
    """
    Zeraki-Learning-style Topic Mastery Breakdown:
    Aggregates CAT performance by (subject, topic) into Strong (>=75%), Developing (50-74%),
    and Needs Revision (<50%).
    """
    student_name: str | None = None
    if student_id is not None:
        student = (
            await db.execute(
                select(Student).where(Student.id == student_id, Student.school_id == ctx.school.id)
            )
        ).scalar_one_or_none()
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
        await assert_can_view_student(db, ctx, student)
        student_name = student.full_name

    submissions = await list_cat_submissions(db, ctx, student_id=student_id)
    if not submissions:
        return MasteryAnalyticsOut(
            student_id=student_id,
            student_name=student_name,
            total_submissions=0,
            overall_average_percentage=0.0,
            strong_topics=[],
            developing_topics=[],
            weak_topics=[],
        )

    # Aggregate percentages by (subject_code, subject_name, topic_label)
    buckets: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for sub in submissions:
        # Prefer per-question topic tags if available; fall back to assessment topic_title
        q_buckets: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for q_data in (sub.answers_json or {}).values():
            awarded = q_data.get("marks_awarded")
            max_m = float(q_data.get("max_marks") or 0)
            if awarded is not None and max_m > 0:
                tag = q_data.get("topic_tag") or sub.topic_title or sub.assessment_title
                q_buckets[tag].append((float(awarded), max_m))

        if q_buckets:
            for tag, pairs in q_buckets.items():
                got = sum(p[0] for p in pairs)
                tot = sum(p[1] for p in pairs)
                if tot > 0:
                    buckets[(sub.subject_code, sub.subject_name, tag)].append(
                        round((got / tot) * 100.0, 1)
                    )
        else:
            topic_lbl = sub.topic_title or sub.assessment_title
            buckets[(sub.subject_code, sub.subject_name, topic_lbl)].append(sub.percentage)

    strong: list[TopicMasteryItem] = []
    developing: list[TopicMasteryItem] = []
    weak: list[TopicMasteryItem] = []

    for (s_code, s_name, t_label), pcts in buckets.items():
        avg_pct = round(sum(pcts) / len(pcts), 1)
        band = "strong" if avg_pct >= 75 else "developing" if avg_pct >= 50 else "needs_revision"
        item = TopicMasteryItem(
            subject_code=s_code,
            subject_name=s_name,
            topic_label=t_label,
            attempts_count=len(pcts),
            average_percentage=avg_pct,
            mastery_band=band,
        )
        if band == "strong":
            strong.append(item)
        elif band == "developing":
            developing.append(item)
        else:
            weak.append(item)

    strong.sort(key=lambda x: x.average_percentage, reverse=True)
    developing.sort(key=lambda x: x.average_percentage, reverse=True)
    weak.sort(key=lambda x: x.average_percentage)

    overall_avg = round(sum(s.percentage for s in submissions) / len(submissions), 1)
    return MasteryAnalyticsOut(
        student_id=student_id,
        student_name=student_name,
        total_submissions=len(submissions),
        overall_average_percentage=overall_avg,
        strong_topics=strong,
        developing_topics=developing,
        weak_topics=weak,
    )
