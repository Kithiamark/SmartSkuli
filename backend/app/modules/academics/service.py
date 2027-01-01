from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rbac import SchoolRole
from app.modules.academics.models import (
    AcademicYear,
    EducationStage,
    GradeLevel,
    Stream,
    StreamSubject,
    Subject,
    SubjectCategory,
    SyllabusTopic,
    Term,
)
from app.modules.academics.schemas import (
    AcademicYearCreate,
    BulkAssignCoreRequest,
    BulkAssignCoreResult,
    GradeLevelCreate,
    GradeLevelOut,
    SeniorPathwaysCatalogOut,
    SeniorPathwayTrackOut,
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
)
from app.modules.auth.models import SchoolMembership, User

TEACHING_ROLES = {
    SchoolRole.TEACHER.value,
    SchoolRole.SENIOR_TEACHER.value,
    SchoolRole.PRINCIPAL.value,
    SchoolRole.SCHOOL_ADMIN.value,
}


async def _validate_teacher_membership(
    db: AsyncSession,
    school_id: UUID,
    membership_id: UUID | None,
) -> tuple[SchoolMembership, User] | None:
    if membership_id is None:
        return None

    row = (
        await db.execute(
            select(SchoolMembership, User)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.id == membership_id,
                SchoolMembership.school_id == school_id,
                SchoolMembership.is_active.is_(True),
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected teacher does not belong to this school",
        )
    membership, user = row
    if membership.role not in TEACHING_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned member must hold a teacher, principal, or school_admin role",
        )
    return membership, user


async def list_academic_years(db: AsyncSession, school_id: UUID) -> list[AcademicYear]:
    stmt = (
        select(AcademicYear)
        .options(selectinload(AcademicYear.terms))
        .where(AcademicYear.school_id == school_id)
        .order_by(AcademicYear.start_date.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_academic_year(
    db: AsyncSession,
    school_id: UUID,
    payload: AcademicYearCreate,
) -> AcademicYear:
    name = payload.name.strip()
    existing = (
        await db.execute(
            select(AcademicYear.id).where(
                AcademicYear.school_id == school_id,
                AcademicYear.name == name,
            )
        )
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Academic year '{name}' already exists in this school",
        )

    if payload.is_current:
        await db.execute(
            update(AcademicYear).where(AcademicYear.school_id == school_id).values(is_current=False)
        )

    year = AcademicYear(
        school_id=school_id,
        name=name,
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_current=payload.is_current,
        is_active=True,
    )
    db.add(year)
    await db.flush()
    await db.refresh(year, attribute_names=["terms"])
    return year


async def set_current_academic_year(
    db: AsyncSession,
    school_id: UUID,
    year_id: UUID,
) -> AcademicYear:
    year = (
        await db.execute(
            select(AcademicYear)
            .options(selectinload(AcademicYear.terms))
            .where(AcademicYear.id == year_id, AcademicYear.school_id == school_id)
        )
    ).scalar_one_or_none()
    if year is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found")

    await db.execute(
        update(AcademicYear).where(AcademicYear.school_id == school_id).values(is_current=False)
    )
    year.is_current = True
    await db.flush()
    return year


async def create_term(
    db: AsyncSession,
    school_id: UUID,
    year_id: UUID,
    payload: TermCreate,
) -> Term:
    year = (
        await db.execute(
            select(AcademicYear).where(
                AcademicYear.id == year_id, AcademicYear.school_id == school_id
            )
        )
    ).scalar_one_or_none()
    if year is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found")

    dup = (
        await db.execute(
            select(Term.id).where(
                Term.school_id == school_id,
                Term.academic_year_id == year_id,
                Term.term_number == payload.term_number,
            )
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Term number {payload.term_number} already exists for {year.name}",
        )

    if payload.is_current:
        await db.execute(update(Term).where(Term.school_id == school_id).values(is_current=False))
        await db.execute(
            update(AcademicYear).where(AcademicYear.school_id == school_id).values(is_current=False)
        )
        year.is_current = True

    term = Term(
        school_id=school_id,
        academic_year_id=year_id,
        name=payload.name.strip(),
        term_number=payload.term_number,
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_current=payload.is_current,
    )
    db.add(term)
    await db.flush()
    return term


async def set_current_term(db: AsyncSession, school_id: UUID, term_id: UUID) -> Term:
    term = (
        await db.execute(select(Term).where(Term.id == term_id, Term.school_id == school_id))
    ).scalar_one_or_none()
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")

    await db.execute(update(Term).where(Term.school_id == school_id).values(is_current=False))
    await db.execute(
        update(AcademicYear).where(AcademicYear.school_id == school_id).values(is_current=False)
    )
    await db.execute(
        update(AcademicYear)
        .where(AcademicYear.id == term.academic_year_id, AcademicYear.school_id == school_id)
        .values(is_current=True)
    )
    term.is_current = True
    await db.flush()
    return term


async def _load_teacher_names(db: AsyncSession, school_id: UUID) -> dict[UUID, str]:
    rows = (
        await db.execute(
            select(SchoolMembership.id, User.full_name)
            .join(User, SchoolMembership.user_id == User.id)
            .where(SchoolMembership.school_id == school_id)
        )
    ).all()
    return {membership_id: full_name for membership_id, full_name in rows}


async def list_grade_levels(db: AsyncSession, school_id: UUID) -> list[GradeLevelOut]:
    teacher_names = await _load_teacher_names(db, school_id)
    stmt = (
        select(GradeLevel)
        .options(selectinload(GradeLevel.streams))
        .where(GradeLevel.school_id == school_id)
        .order_by(GradeLevel.level_order.asc(), GradeLevel.name.asc())
    )
    grades = (await db.execute(stmt)).scalars().all()
    return [
        GradeLevelOut(
            id=g.id,
            name=g.name,
            code=g.code,
            level_order=g.level_order,
            education_stage=EducationStage(g.education_stage),
            is_active=g.is_active,
            streams=[
                StreamOut(
                    id=s.id,
                    grade_level_id=s.grade_level_id,
                    name=s.name,
                    capacity=s.capacity,
                    class_teacher_membership_id=s.class_teacher_membership_id,
                    class_teacher_name=(
                        teacher_names.get(s.class_teacher_membership_id)
                        if s.class_teacher_membership_id
                        else None
                    ),
                    is_active=s.is_active,
                )
                for s in g.streams
            ],
        )
        for g in grades
    ]


async def create_grade_level(
    db: AsyncSession,
    school_id: UUID,
    payload: GradeLevelCreate,
) -> GradeLevelOut:
    name = payload.name.strip()
    code = payload.code.strip().upper()
    dup = (
        await db.execute(
            select(GradeLevel.id).where(
                GradeLevel.school_id == school_id,
                (GradeLevel.code == code) | (GradeLevel.name == name),
            )
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Grade level '{name}' ({code}) already exists in this school",
        )

    grade = GradeLevel(
        school_id=school_id,
        name=name,
        code=code,
        level_order=payload.level_order,
        education_stage=payload.education_stage.value,
        is_active=True,
    )
    db.add(grade)
    await db.flush()
    return GradeLevelOut(
        id=grade.id,
        name=grade.name,
        code=grade.code,
        level_order=grade.level_order,
        education_stage=EducationStage(grade.education_stage),
        is_active=grade.is_active,
        streams=[],
    )


async def create_stream(
    db: AsyncSession,
    school_id: UUID,
    payload: StreamCreate,
) -> StreamOut:
    grade = (
        await db.execute(
            select(GradeLevel).where(
                GradeLevel.id == payload.grade_level_id,
                GradeLevel.school_id == school_id,
            )
        )
    ).scalar_one_or_none()
    if grade is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grade level not found")

    teacher_info = await _validate_teacher_membership(
        db, school_id, payload.class_teacher_membership_id
    )
    name = payload.name.strip()
    dup = (
        await db.execute(
            select(Stream.id).where(
                Stream.school_id == school_id,
                Stream.grade_level_id == grade.id,
                Stream.name == name,
            )
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Stream '{name}' already exists under {grade.name}",
        )

    stream = Stream(
        school_id=school_id,
        grade_level_id=grade.id,
        name=name,
        capacity=payload.capacity,
        class_teacher_membership_id=payload.class_teacher_membership_id,
        is_active=True,
    )
    db.add(stream)
    await db.flush()
    return StreamOut(
        id=stream.id,
        grade_level_id=stream.grade_level_id,
        name=stream.name,
        capacity=stream.capacity,
        class_teacher_membership_id=stream.class_teacher_membership_id,
        class_teacher_name=teacher_info[1].full_name if teacher_info else None,
        is_active=stream.is_active,
    )


async def update_stream(
    db: AsyncSession,
    school_id: UUID,
    stream_id: UUID,
    payload: StreamUpdate,
) -> StreamOut:
    stream = (
        await db.execute(
            select(Stream).where(Stream.id == stream_id, Stream.school_id == school_id)
        )
    ).scalar_one_or_none()
    if stream is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")

    fields_set = payload.model_fields_set
    if "name" in fields_set and payload.name is not None:
        stream.name = payload.name.strip()
    if "capacity" in fields_set:
        stream.capacity = payload.capacity
    if "is_active" in fields_set and payload.is_active is not None:
        stream.is_active = payload.is_active
    if "class_teacher_membership_id" in fields_set:
        await _validate_teacher_membership(db, school_id, payload.class_teacher_membership_id)
        stream.class_teacher_membership_id = payload.class_teacher_membership_id

    await db.flush()
    teacher_names = await _load_teacher_names(db, school_id)
    return StreamOut(
        id=stream.id,
        grade_level_id=stream.grade_level_id,
        name=stream.name,
        capacity=stream.capacity,
        class_teacher_membership_id=stream.class_teacher_membership_id,
        class_teacher_name=(
            teacher_names.get(stream.class_teacher_membership_id)
            if stream.class_teacher_membership_id
            else None
        ),
        is_active=stream.is_active,
    )


async def list_subjects(db: AsyncSession, school_id: UUID) -> list[Subject]:
    stmt = (
        select(Subject)
        .where(Subject.school_id == school_id)
        .order_by(Subject.category.asc(), Subject.name.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_subject(
    db: AsyncSession,
    school_id: UUID,
    payload: SubjectCreate,
) -> Subject:
    code = payload.code.strip().upper()
    dup = (
        await db.execute(
            select(Subject.id).where(Subject.school_id == school_id, Subject.code == code)
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subject code '{code}' already exists in this school",
        )

    subject = Subject(
        school_id=school_id,
        name=payload.name.strip(),
        code=code,
        category=payload.category.value,
        pathway_code=payload.pathway_code.strip().lower() if payload.pathway_code else None,
        is_active=True,
    )
    db.add(subject)
    await db.flush()
    return subject


async def list_teaching_staff(db: AsyncSession, school_id: UUID) -> list[TeachingStaffOut]:
    stmt = (
        select(SchoolMembership, User)
        .join(User, SchoolMembership.user_id == User.id)
        .where(
            SchoolMembership.school_id == school_id,
            SchoolMembership.is_active.is_(True),
            SchoolMembership.role.in_(TEACHING_ROLES),
        )
        .order_by(User.full_name.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        TeachingStaffOut(
            membership_id=membership.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=SchoolRole(membership.role),
            staff_number=membership.staff_number,
        )
        for membership, user in rows
    ]


async def list_stream_subjects(
    db: AsyncSession,
    school_id: UUID,
    *,
    academic_year_id: UUID | None = None,
    stream_id: UUID | None = None,
) -> list[StreamSubjectOut]:
    teacher_names = await _load_teacher_names(db, school_id)
    stmt = (
        select(StreamSubject, AcademicYear, Stream, GradeLevel, Subject)
        .join(AcademicYear, StreamSubject.academic_year_id == AcademicYear.id)
        .join(Stream, StreamSubject.stream_id == Stream.id)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .join(Subject, StreamSubject.subject_id == Subject.id)
        .where(StreamSubject.school_id == school_id)
        .order_by(GradeLevel.level_order.asc(), Stream.name.asc(), Subject.name.asc())
    )
    if academic_year_id is not None:
        stmt = stmt.where(StreamSubject.academic_year_id == academic_year_id)
    if stream_id is not None:
        stmt = stmt.where(StreamSubject.stream_id == stream_id)

    rows = (await db.execute(stmt)).all()
    return [
        StreamSubjectOut(
            id=ss.id,
            academic_year_id=year.id,
            academic_year_name=year.name,
            stream_id=stream.id,
            stream_label=f"{grade.name} {stream.name}",
            subject_id=subject.id,
            subject_name=subject.name,
            subject_code=subject.code,
            teacher_membership_id=ss.teacher_membership_id,
            teacher_name=(
                teacher_names.get(ss.teacher_membership_id) if ss.teacher_membership_id else None
            ),
        )
        for ss, year, stream, grade, subject in rows
    ]


async def create_stream_subject(
    db: AsyncSession,
    school_id: UUID,
    payload: StreamSubjectCreate,
) -> StreamSubjectOut:
    year = (
        await db.execute(
            select(AcademicYear).where(
                AcademicYear.id == payload.academic_year_id,
                AcademicYear.school_id == school_id,
            )
        )
    ).scalar_one_or_none()
    if year is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found")

    stream_row = (
        await db.execute(
            select(Stream, GradeLevel)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .where(Stream.id == payload.stream_id, Stream.school_id == school_id)
        )
    ).first()
    if stream_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")
    stream, grade = stream_row

    subject = (
        await db.execute(
            select(Subject).where(Subject.id == payload.subject_id, Subject.school_id == school_id)
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    teacher_info = await _validate_teacher_membership(db, school_id, payload.teacher_membership_id)

    dup = (
        await db.execute(
            select(StreamSubject.id).where(
                StreamSubject.school_id == school_id,
                StreamSubject.academic_year_id == year.id,
                StreamSubject.stream_id == stream.id,
                StreamSubject.subject_id == subject.id,
            )
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"{subject.name} is already assigned to {grade.name} {stream.name} ({year.name})"
            ),
        )

    assignment = StreamSubject(
        school_id=school_id,
        academic_year_id=year.id,
        stream_id=stream.id,
        subject_id=subject.id,
        teacher_membership_id=payload.teacher_membership_id,
    )
    db.add(assignment)
    await db.flush()

    return StreamSubjectOut(
        id=assignment.id,
        academic_year_id=year.id,
        academic_year_name=year.name,
        stream_id=stream.id,
        stream_label=f"{grade.name} {stream.name}",
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        teacher_membership_id=assignment.teacher_membership_id,
        teacher_name=teacher_info[1].full_name if teacher_info else None,
    )


async def update_stream_subject(
    db: AsyncSession,
    school_id: UUID,
    assignment_id: UUID,
    payload: StreamSubjectUpdate,
) -> StreamSubjectOut:
    row = (
        await db.execute(
            select(StreamSubject, AcademicYear, Stream, GradeLevel, Subject)
            .join(AcademicYear, StreamSubject.academic_year_id == AcademicYear.id)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .join(Subject, StreamSubject.subject_id == Subject.id)
            .where(StreamSubject.id == assignment_id, StreamSubject.school_id == school_id)
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stream subject assignment not found"
        )
    assignment, year, stream, grade, subject = row

    teacher_info = await _validate_teacher_membership(db, school_id, payload.teacher_membership_id)
    assignment.teacher_membership_id = payload.teacher_membership_id
    await db.flush()

    return StreamSubjectOut(
        id=assignment.id,
        academic_year_id=year.id,
        academic_year_name=year.name,
        stream_id=stream.id,
        stream_label=f"{grade.name} {stream.name}",
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        teacher_membership_id=assignment.teacher_membership_id,
        teacher_name=teacher_info[1].full_name if teacher_info else None,
    )


async def delete_stream_subject(
    db: AsyncSession,
    school_id: UUID,
    assignment_id: UUID,
) -> None:
    assignment = (
        await db.execute(
            select(StreamSubject).where(
                StreamSubject.id == assignment_id,
                StreamSubject.school_id == school_id,
            )
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stream subject assignment not found",
        )
    await db.delete(assignment)
    await db.flush()


async def bulk_assign_core_subjects(
    db: AsyncSession,
    school_id: UUID,
    payload: BulkAssignCoreRequest,
) -> BulkAssignCoreResult:
    """Assigns all active `core` subjects to one stream (or all active streams) idempotently."""
    year = (
        await db.execute(
            select(AcademicYear).where(
                AcademicYear.id == payload.academic_year_id,
                AcademicYear.school_id == school_id,
            )
        )
    ).scalar_one_or_none()
    if year is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found")

    stream_stmt = select(Stream).where(Stream.school_id == school_id, Stream.is_active.is_(True))
    if payload.stream_id is not None:
        stream_stmt = stream_stmt.where(Stream.id == payload.stream_id)
    streams = list((await db.execute(stream_stmt)).scalars().all())
    if payload.stream_id is not None and not streams:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stream not found")

    core_subjects = list(
        (
            await db.execute(
                select(Subject).where(
                    Subject.school_id == school_id,
                    Subject.is_active.is_(True),
                    Subject.category == SubjectCategory.CORE.value,
                )
            )
        )
        .scalars()
        .all()
    )

    existing_pairs = set(
        (
            await db.execute(
                select(StreamSubject.stream_id, StreamSubject.subject_id).where(
                    StreamSubject.school_id == school_id,
                    StreamSubject.academic_year_id == year.id,
                )
            )
        ).all()
    )

    created = 0
    for st in streams:
        for sub in core_subjects:
            if (st.id, sub.id) not in existing_pairs:
                db.add(
                    StreamSubject(
                        school_id=school_id,
                        academic_year_id=year.id,
                        stream_id=st.id,
                        subject_id=sub.id,
                        teacher_membership_id=None,
                    )
                )
                existing_pairs.add((st.id, sub.id))
                created += 1

    await db.flush()
    return BulkAssignCoreResult(assignments_created=created, streams_affected=len(streams))


async def update_subject(
    db: AsyncSession,
    school_id: UUID,
    subject_id: UUID,
    payload: SubjectUpdate,
) -> Subject:
    subject = (
        await db.execute(
            select(Subject).where(Subject.id == subject_id, Subject.school_id == school_id)
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        subject.name = payload.name.strip()
    if "code" in fields and payload.code is not None:
        new_code = payload.code.strip().upper()
        if new_code != subject.code:
            dup = (
                await db.execute(
                    select(Subject.id).where(
                        Subject.school_id == school_id, Subject.code == new_code
                    )
                )
            ).first()
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Subject code '{new_code}' already exists",
                )
            subject.code = new_code
    if "category" in fields and payload.category is not None:
        subject.category = payload.category.value
    if "pathway_code" in fields:
        subject.pathway_code = (
            payload.pathway_code.strip().lower() if payload.pathway_code else None
        )
    if "is_active" in fields and payload.is_active is not None:
        subject.is_active = payload.is_active

    await db.flush()
    return subject


async def get_senior_pathways_catalog(
    db: AsyncSession,
    school_id: UUID,
    curriculum_preset: str,
) -> SeniorPathwaysCatalogOut:
    from app.modules.academics.presets import (
        CBC_SENIOR_CORE_CODES,
        CURRICULUM_METADATA,
        SENIOR_PATHWAYS_CATALOG,
    )

    subjects = await list_subjects(db, school_id)
    active_subjects = [s for s in subjects if s.is_active]
    core_codes = set(CBC_SENIOR_CORE_CODES)

    core_subjects = [
        SubjectOut.model_validate(s)
        for s in active_subjects
        if s.pathway_code == "core" or s.code in core_codes
    ]
    pathways = [
        SeniorPathwayTrackOut(
            code=str(p["code"]),
            name=str(p["name"]),
            description=str(p["description"]),
            recommended_electives=int(p["recommended_electives"]),
            subjects=[
                SubjectOut.model_validate(s)
                for s in active_subjects
                if s.pathway_code == p["code"] and s.code not in core_codes
            ],
        )
        for p in SENIOR_PATHWAYS_CATALOG
    ]
    meta = CURRICULUM_METADATA.get(curriculum_preset, CURRICULUM_METADATA["custom"])
    return SeniorPathwaysCatalogOut(
        curriculum_preset=curriculum_preset,
        curriculum_label=str(meta["label"]),
        is_legacy_844=bool(meta["is_legacy"]),
        final_cohort_year=(
            int(meta["final_cohort_year"]) if meta["final_cohort_year"] is not None else None
        ),
        curriculum_notice=str(meta["notice"]),
        core_subjects=core_subjects,
        pathways=pathways,
    )


# --- Syllabus Topics / CBC Strands ---


async def list_syllabus_topics(
    db: AsyncSession,
    school_id: UUID,
    *,
    grade_level_id: UUID | None = None,
    subject_id: UUID | None = None,
    term_number: int | None = None,
) -> list[SyllabusTopicOut]:
    stmt = (
        select(SyllabusTopic, GradeLevel, Subject)
        .join(GradeLevel, SyllabusTopic.grade_level_id == GradeLevel.id)
        .join(Subject, SyllabusTopic.subject_id == Subject.id)
        .where(SyllabusTopic.school_id == school_id)
        .order_by(
            GradeLevel.level_order.asc(),
            Subject.name.asc(),
            SyllabusTopic.term_number.asc().nullslast(),
            SyllabusTopic.topic_order.asc(),
        )
    )
    if grade_level_id is not None:
        stmt = stmt.where(SyllabusTopic.grade_level_id == grade_level_id)
    if subject_id is not None:
        stmt = stmt.where(SyllabusTopic.subject_id == subject_id)
    if term_number is not None:
        stmt = stmt.where(SyllabusTopic.term_number == term_number)

    rows = (await db.execute(stmt)).all()
    return [
        SyllabusTopicOut(
            id=topic.id,
            grade_level_id=grade.id,
            grade_label=grade.name,
            grade_code=grade.code,
            subject_id=subject.id,
            subject_name=subject.name,
            subject_code=subject.code,
            term_number=topic.term_number,
            topic_order=topic.topic_order,
            strand_code=topic.strand_code,
            title=topic.title,
            description=topic.description,
        )
        for topic, grade, subject in rows
    ]


async def create_syllabus_topic(
    db: AsyncSession,
    school_id: UUID,
    payload: SyllabusTopicCreate,
) -> SyllabusTopicOut:
    grade = (
        await db.execute(
            select(GradeLevel).where(
                GradeLevel.id == payload.grade_level_id, GradeLevel.school_id == school_id
            )
        )
    ).scalar_one_or_none()
    if grade is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grade level not found")

    subject = (
        await db.execute(
            select(Subject).where(Subject.id == payload.subject_id, Subject.school_id == school_id)
        )
    ).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")

    title = payload.title.strip()
    dup = (
        await db.execute(
            select(SyllabusTopic.id).where(
                SyllabusTopic.school_id == school_id,
                SyllabusTopic.grade_level_id == grade.id,
                SyllabusTopic.subject_id == subject.id,
                SyllabusTopic.title == title,
            )
        )
    ).first()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Topic '{title}' already exists for {grade.name} {subject.name}",
        )

    topic = SyllabusTopic(
        school_id=school_id,
        grade_level_id=grade.id,
        subject_id=subject.id,
        term_number=payload.term_number,
        topic_order=payload.topic_order,
        strand_code=payload.strand_code.strip().upper() if payload.strand_code else None,
        title=title,
        description=payload.description.strip() if payload.description else None,
    )
    db.add(topic)
    await db.flush()
    return SyllabusTopicOut(
        id=topic.id,
        grade_level_id=grade.id,
        grade_label=grade.name,
        grade_code=grade.code,
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        term_number=topic.term_number,
        topic_order=topic.topic_order,
        strand_code=topic.strand_code,
        title=topic.title,
        description=topic.description,
    )


async def update_syllabus_topic(
    db: AsyncSession,
    school_id: UUID,
    topic_id: UUID,
    payload: SyllabusTopicUpdate,
) -> SyllabusTopicOut:
    row = (
        await db.execute(
            select(SyllabusTopic, GradeLevel, Subject)
            .join(GradeLevel, SyllabusTopic.grade_level_id == GradeLevel.id)
            .join(Subject, SyllabusTopic.subject_id == Subject.id)
            .where(SyllabusTopic.id == topic_id, SyllabusTopic.school_id == school_id)
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Syllabus topic not found"
        )
    topic, grade, subject = row
    fields = payload.model_fields_set
    if "title" in fields and payload.title is not None:
        topic.title = payload.title.strip()
    if "term_number" in fields:
        topic.term_number = payload.term_number
    if "topic_order" in fields and payload.topic_order is not None:
        topic.topic_order = payload.topic_order
    if "strand_code" in fields:
        topic.strand_code = payload.strand_code.strip().upper() if payload.strand_code else None
    if "description" in fields:
        topic.description = payload.description.strip() if payload.description else None

    await db.flush()
    return SyllabusTopicOut(
        id=topic.id,
        grade_level_id=grade.id,
        grade_label=grade.name,
        grade_code=grade.code,
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        term_number=topic.term_number,
        topic_order=topic.topic_order,
        strand_code=topic.strand_code,
        title=topic.title,
        description=topic.description,
    )


async def delete_syllabus_topic(db: AsyncSession, school_id: UUID, topic_id: UUID) -> None:
    topic = (
        await db.execute(
            select(SyllabusTopic).where(
                SyllabusTopic.id == topic_id, SyllabusTopic.school_id == school_id
            )
        )
    ).scalar_one_or_none()
    if topic is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Syllabus topic not found"
        )
    await db.delete(topic)
    await db.flush()
