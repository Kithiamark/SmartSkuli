"""
Kenya Phase 4 Compliance & Senior School Pathways Service:
1. Grades 10–12 CBC Senior School Pathway & per-learner elective subject selection.
2. ODPC Children's Data — Guardian Consent management (grant & withdraw per purpose).
3. ODPC Children's Data — Immutable Medical Access Audit Logs (every read/write logged).
"""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.academics.models import Subject
from app.modules.academics.presets import CBC_SENIOR_CORE_CODES, SENIOR_PATHWAYS_CATALOG
from app.modules.students.models import (
    ConsentPurpose,
    MedicalAccessLog,
    Student,
    StudentGuardianConsent,
    StudentPathwaySelection,
    StudentSubjectSelection,
)
from app.modules.students.schemas import (
    GuardianConsentOut,
    GuardianConsentUpsert,
    MedicalAccessLogOut,
    StudentPathwayOut,
    StudentPathwayUpsert,
)

PATHWAY_LABELS: dict[str, str] = {str(p["code"]): str(p["name"]) for p in SENIOR_PATHWAYS_CATALOG}

CONSENT_CATALOG: list[tuple[ConsentPurpose, str, str]] = [
    (
        ConsentPurpose.DATA_PROCESSING,
        "Learner Data Processing (ODPC Core)",
        (
            "Processing learner academic, attendance, and KEMIS registration records "
            "for education delivery."
        ),
    ),
    (
        ConsentPurpose.MEDICAL_CARE,
        "Emergency Medical Care & Clinic Records",
        (
            "Recording allergies, immunisations, and sickbay treatment, and sharing "
            "emergency alerts with clinic/boarding staff."
        ),
    ),
    (
        ConsentPurpose.WHATSAPP_NOTIFICATIONS,
        "WhatsApp & SMS Guardian Alerts",
        (
            "Receiving attendance alerts, fee reminders, and urgent school notices "
            "via WhatsApp or SMS."
        ),
    ),
    (
        ConsentPurpose.PHOTOGRAPHY_MEDIA,
        "School Photography & Publications",
        (
            "Capturing learner photos for school events, co-curricular achievements, "
            "and approved school publications."
        ),
    ),
    (
        ConsentPurpose.THIRD_PARTY_ASSESSMENTS,
        "KNEC & Statutory Assessment Sharing",
        (
            "Submitting learner SBA/CBA scores and registration data to KNEC and "
            "the Ministry of Education (KEMIS)."
        ),
    ),
]


async def log_medical_access(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    student_id: UUID,
    action: str,
    resource: str,
    notes: str | None = None,
) -> None:
    """Append an immutable ODPC medical access audit entry."""
    db.add(
        MedicalAccessLog(
            school_id=ctx.school.id,
            student_id=student_id,
            actor_user_id=ctx.user.id,
            actor_name=ctx.user.full_name,
            actor_role=ctx.role.value,
            actor_department=ctx.department,
            action=action,
            resource=resource,
            notes=notes,
        )
    )
    await db.flush()


async def list_medical_access_logs(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    *,
    limit: int = 50,
) -> list[MedicalAccessLogOut]:
    """
    ODPC transparency log: readable by Principal, School Admin, School Nurse (clinic),
    and the learner's linked Guardian (checked by caller via assert_can_view_student).
    """
    allowed = (
        ctx.is_platform_override
        or bool(
            ctx.all_roles & {SchoolRole.PRINCIPAL, SchoolRole.SCHOOL_ADMIN, SchoolRole.GUARDIAN}
        )
        or (
            ctx.has_role(SchoolRole.NON_TEACHING_STAFF)
            and ctx.department == StaffDepartment.CLINIC.value
        )
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Medical access audit logs are restricted to Principal, School Admin, "
                "School Nurse, and the learner's linked guardian"
            ),
        )
    rows = list(
        (
            await db.execute(
                select(MedicalAccessLog)
                .where(
                    MedicalAccessLog.school_id == ctx.school.id,
                    MedicalAccessLog.student_id == student_id,
                )
                .order_by(MedicalAccessLog.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [
        MedicalAccessLogOut(
            id=r.id,
            student_id=r.student_id,
            actor_name=r.actor_name,
            actor_role=r.actor_role,
            actor_department=r.actor_department,
            action=r.action,
            resource=r.resource,
            notes=r.notes,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def get_student_pathway_state(
    db: AsyncSession,
    school_id: UUID,
    student_id: UUID,
    academic_year_id: UUID,
) -> tuple[StudentPathwayOut | None, set[UUID]]:
    """Return the learner's Senior School pathway summary and explicit selected subject IDs."""
    pw = (
        await db.execute(
            select(StudentPathwaySelection).where(
                StudentPathwaySelection.school_id == school_id,
                StudentPathwaySelection.student_id == student_id,
                StudentPathwaySelection.academic_year_id == academic_year_id,
            )
        )
    ).scalar_one_or_none()
    sel_rows = list(
        (
            await db.execute(
                select(StudentSubjectSelection).where(
                    StudentSubjectSelection.school_id == school_id,
                    StudentSubjectSelection.student_id == student_id,
                    StudentSubjectSelection.academic_year_id == academic_year_id,
                )
            )
        )
        .scalars()
        .all()
    )
    selected_ids = {s.subject_id for s in sel_rows}
    if pw is None:
        return None, selected_ids

    core_ids = [s.subject_id for s in sel_rows if s.is_core]
    elective_ids = [s.subject_id for s in sel_rows if not s.is_core]
    return (
        StudentPathwayOut(
            academic_year_id=pw.academic_year_id,
            pathway_code=pw.pathway_code,
            pathway_label=PATHWAY_LABELS.get(pw.pathway_code, pw.pathway_code),
            core_subject_ids=core_ids,
            elective_subject_ids=elective_ids,
            total_selected_subjects=len(selected_ids),
            notes=pw.notes,
            updated_at=pw.updated_at,
        ),
        selected_ids,
    )


async def upsert_student_pathway(
    db: AsyncSession,
    ctx: TenantContext,
    student: Student,
    academic_year_id: UUID,
    payload: StudentPathwayUpsert,
) -> StudentPathwayOut:
    """
    Assign a Grades 10–12 Senior School learner to a KICD pathway (STEM, Social Sciences,
    or Arts & Sports Science) and save their mandatory core + chosen elective subjects.
    """
    school_subjects = list(
        (
            await db.execute(
                select(Subject).where(
                    Subject.school_id == ctx.school.id,
                    Subject.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    by_id = {s.id: s for s in school_subjects}
    core_codes = set(CBC_SENIOR_CORE_CODES)
    core_subjects = [s for s in school_subjects if s.pathway_code == "core" or s.code in core_codes]
    core_id_set = {s.id for s in core_subjects}

    # Validate electives belong to this school and aren't duplicated
    clean_elective_ids: list[UUID] = []
    for subj_id in payload.elective_subject_ids:
        if subj_id not in by_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more selected elective subjects do not exist in this school",
            )
        if subj_id in core_id_set or subj_id in clean_elective_ids:
            continue
        clean_elective_ids.append(subj_id)

    pw = (
        await db.execute(
            select(StudentPathwaySelection).where(
                StudentPathwaySelection.school_id == ctx.school.id,
                StudentPathwaySelection.student_id == student.id,
                StudentPathwaySelection.academic_year_id == academic_year_id,
            )
        )
    ).scalar_one_or_none()
    if pw is None:
        pw = StudentPathwaySelection(
            school_id=ctx.school.id,
            student_id=student.id,
            academic_year_id=academic_year_id,
            pathway_code=payload.pathway_code,
            notes=payload.notes.strip() if payload.notes else None,
            selected_by_user_id=ctx.user.id,
        )
        db.add(pw)
    else:
        pw.pathway_code = payload.pathway_code
        pw.notes = payload.notes.strip() if payload.notes else None
        pw.selected_by_user_id = ctx.user.id

    await db.execute(
        delete(StudentSubjectSelection).where(
            StudentSubjectSelection.school_id == ctx.school.id,
            StudentSubjectSelection.student_id == student.id,
            StudentSubjectSelection.academic_year_id == academic_year_id,
        )
    )
    for cs in core_subjects:
        db.add(
            StudentSubjectSelection(
                school_id=ctx.school.id,
                student_id=student.id,
                academic_year_id=academic_year_id,
                subject_id=cs.id,
                is_core=True,
                selected_by_user_id=ctx.user.id,
            )
        )
    for eid in clean_elective_ids:
        db.add(
            StudentSubjectSelection(
                school_id=ctx.school.id,
                student_id=student.id,
                academic_year_id=academic_year_id,
                subject_id=eid,
                is_core=False,
                selected_by_user_id=ctx.user.id,
            )
        )
    await db.flush()

    out, _ = await get_student_pathway_state(db, ctx.school.id, student.id, academic_year_id)
    assert out is not None
    return out


async def list_student_consents(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
) -> list[GuardianConsentOut]:
    """Return all 5 ODPC guardian consent categories with current granted/withdrawn status."""
    rows = list(
        (
            await db.execute(
                select(StudentGuardianConsent).where(
                    StudentGuardianConsent.school_id == ctx.school.id,
                    StudentGuardianConsent.student_id == student_id,
                )
            )
        )
        .scalars()
        .all()
    )
    by_purpose = {r.purpose: r for r in rows}
    result: list[GuardianConsentOut] = []
    for purpose, label, desc in CONSENT_CATALOG:
        rec = by_purpose.get(purpose.value)
        result.append(
            GuardianConsentOut(
                purpose=purpose,
                label=label,
                description=desc,
                granted=bool(rec.granted) if rec is not None else False,
                guardian_name=rec.guardian_name if rec is not None else None,
                consented_at=rec.consented_at if rec is not None else None,
                withdrawn_at=rec.withdrawn_at if rec is not None else None,
                notes=rec.notes if rec is not None else None,
            )
        )
    return result


async def upsert_student_consent(
    db: AsyncSession,
    ctx: TenantContext,
    student_id: UUID,
    purpose: ConsentPurpose,
    payload: GuardianConsentUpsert,
) -> GuardianConsentOut:
    """
    Grant or withdraw a guardian consent under Kenya ODPC Children's Data rules.
    Allowed for the learner's linked Guardian (checked by caller), Secretary,
    School Admin, and Principal.
    """
    allowed = (
        ctx.is_platform_override
        or bool(
            ctx.all_roles & {SchoolRole.GUARDIAN, SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL}
        )
        or (
            ctx.has_role(SchoolRole.NON_TEACHING_STAFF)
            and ctx.department == StaffDepartment.ADMINISTRATION.value
        )
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Only linked Guardians, Secretary, School Admin, or Principal can update consents"
            ),
        )

    now = datetime.now(UTC)
    rec = (
        await db.execute(
            select(StudentGuardianConsent).where(
                StudentGuardianConsent.school_id == ctx.school.id,
                StudentGuardianConsent.student_id == student_id,
                StudentGuardianConsent.purpose == purpose.value,
            )
        )
    ).scalar_one_or_none()

    guardian_name = (
        payload.guardian_name.strip()
        if payload.guardian_name and payload.guardian_name.strip()
        else ctx.user.full_name
    )
    guardian_user_id = ctx.user.id if ctx.has_role(SchoolRole.GUARDIAN) else None

    if rec is None:
        rec = StudentGuardianConsent(
            school_id=ctx.school.id,
            student_id=student_id,
            purpose=purpose.value,
            granted=payload.granted,
            guardian_name=guardian_name,
            guardian_user_id=guardian_user_id,
            recorded_by_user_id=ctx.user.id,
            consented_at=now if payload.granted else None,
            withdrawn_at=None if payload.granted else now,
            notes=payload.notes.strip() if payload.notes else None,
        )
        db.add(rec)
    else:
        rec.granted = payload.granted
        rec.guardian_name = guardian_name
        if guardian_user_id is not None:
            rec.guardian_user_id = guardian_user_id
        rec.recorded_by_user_id = ctx.user.id
        if payload.granted:
            rec.consented_at = now
            rec.withdrawn_at = None
        else:
            rec.withdrawn_at = now
        if payload.notes is not None:
            rec.notes = payload.notes.strip() or None

    await db.flush()
    items = await list_student_consents(db, ctx, student_id)
    for item in items:
        if item.purpose == purpose:
            return item
    raise HTTPException(status_code=500, detail="Consent save failed")
