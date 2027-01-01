from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ADMIN_OR_HEADMASTER_ROLES,
    SENIOR_ACADEMIC_ROLES,
    TEACHING_STAFF_ROLES,
    TenantContext,
    get_tenant_context,
    require_departments,
    require_school_roles,
)
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.academics.calendar import evaluate_school_day
from app.modules.academics.models import Term
from app.modules.students.compliance_service import (
    list_medical_access_logs,
    list_student_consents,
    upsert_student_consent,
    upsert_student_pathway,
)
from app.modules.students.lifecycle_service import (
    assign_student_boarding,
    create_boarding_exeat,
    create_boarding_house,
    create_student_checklist_item,
    create_student_immunization,
    export_kemis_learners,
    get_student_boarding_assignment,
    list_boarding_exeats,
    list_boarding_houses,
    list_lifecycle_events,
    list_student_checklists,
    list_student_immunizations,
    record_lifecycle_event,
    seed_default_student_checklist,
    update_boarding_exeat,
    update_student_checklist_item,
)
from app.modules.students.models import (
    AttendanceFlagSeverity,
    AttendanceFlagStatus,
    ConsentPurpose,
    StudentStatus,
)
from app.modules.students.schemas import (
    AttendanceFlagOut,
    AttendanceFlagReviewRequest,
    AttendanceRecordOut,
    BoardingAssignmentOut,
    BoardingAssignmentUpsert,
    BoardingExeatCreate,
    BoardingExeatOut,
    BoardingExeatUpdate,
    BoardingHouseCreate,
    BoardingHouseOut,
    BulkAttendanceRequest,
    ChecklistItemCreate,
    ChecklistItemOut,
    ChecklistItemUpdate,
    ClinicVisitCreate,
    ClinicVisitOut,
    DisciplineRecordCreate,
    DisciplineRecordOut,
    DisciplineResolveRequest,
    DisciplineReviewRequest,
    EnrollmentCreate,
    EnrollmentOut,
    GuardianConsentOut,
    GuardianConsentUpsert,
    GuardianLinkOut,
    ImmunizationCreate,
    ImmunizationOut,
    LifecycleEventCreate,
    LifecycleEventOut,
    LinkGuardianRequest,
    MedicalAccessLogOut,
    MedicalProfileOut,
    MedicalProfileUpsert,
    PortalAccountInput,
    PromoteStreamRequest,
    PromoteStreamResult,
    StudentCreate,
    StudentDossierOut,
    StudentListItem,
    StudentMessageCreate,
    StudentMessageOut,
    StudentPathwayOut,
    StudentPathwayUpsert,
    StudentPhotoUpdate,
    StudentScoreOut,
    StudentScoreUpsert,
    StudentSubjectToggleRequest,
    StudentUpdate,
)
from app.modules.students.service import (
    _get_student_or_404,
    _resolve_academic_year,
    assert_can_view_student,
    create_discipline_record,
    create_student,
    create_student_message,
    enable_student_portal_account,
    get_student_dossier,
    get_student_dossier_by_admission,
    link_guardian,
    list_attendance_escalations,
    list_pending_discipline_records,
    list_stream_attendance,
    list_student_messages,
    list_students,
    mark_bulk_attendance,
    promote_stream_students,
    record_clinic_visit,
    resolve_discipline_record,
    review_attendance_flag,
    review_discipline_record,
    toggle_student_subject,
    unlink_guardian,
    update_student,
    update_student_photo,
    upsert_enrollment,
    upsert_medical_profile,
    upsert_student_score,
)

router = APIRouter(prefix="/students", tags=["Students & Discipline (Tenant-Scoped)"])

AdminOrPrincipal = Annotated[
    TenantContext,
    Depends(require_school_roles(SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)),
]
SeniorAcademicOrAdmin = Annotated[
    TenantContext,
    Depends(
        require_school_roles(
            SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.SENIOR_TEACHER
        )
    ),
]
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
ClinicOrTeaching = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.CLINIC, allow_roles=TEACHING_STAFF_ROLES)),
]
AdmissionsOrAdmin = Annotated[
    TenantContext,
    Depends(
        require_departments(StaffDepartment.ADMINISTRATION, allow_roles=ADMIN_OR_HEADMASTER_ROLES)
    ),
]
BoardingOrAdmin = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.BOARDING, allow_roles=SENIOR_ACADEMIC_ROLES)),
]
RollCallStaff = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.BOARDING, allow_roles=TEACHING_STAFF_ROLES)),
]


@router.get("", response_model=list[StudentListItem])
async def get_students(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    q: Annotated[str | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
    student_status: Annotated[StudentStatus | None, Query(alias="status")] = None,
) -> list[StudentListItem]:
    """List students (automatically scoped to linked children for guardians, self for students)."""
    return await list_students(db, ctx, q=q, stream_id=stream_id, student_status=student_status)


@router.post("", response_model=StudentDossierOut, status_code=status.HTTP_201_CREATED)
async def admit_student(
    payload: StudentCreate,
    ctx: AdmissionsOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    return await create_student(db, ctx, payload)


@router.get("/discipline/pending", response_model=list[DisciplineRecordOut])
async def get_pending_discipline(
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DisciplineRecordOut]:
    """Approval queue of teacher-reported major discipline incidents awaiting admin sign-off."""
    return await list_pending_discipline_records(db, ctx.school.id)


@router.patch("/discipline/{record_id}/review", response_model=DisciplineRecordOut)
async def review_discipline(
    record_id: UUID,
    payload: DisciplineReviewRequest,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DisciplineRecordOut:
    """Approve or reject a discipline incident (Principal / School Admin only)."""
    return await review_discipline_record(db, ctx, record_id, payload)


@router.patch("/discipline/{record_id}/resolve", response_model=DisciplineRecordOut)
async def resolve_discipline(
    record_id: UUID,
    payload: DisciplineResolveRequest,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DisciplineRecordOut:
    """Mark an incident resolved or appealed with follow-up notes."""
    return await resolve_discipline_record(db, ctx, record_id, payload)


@router.post("/promote-stream", response_model=PromoteStreamResult)
async def promote_stream(
    payload: PromoteStreamRequest,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PromoteStreamResult:
    """Bulk-promote active students from one academic year/stream to another."""
    return await promote_stream_students(db, ctx.school.id, payload)


@router.get("/attendance", response_model=list[AttendanceRecordOut])
async def get_stream_attendance(
    ctx: RollCallStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    stream_id: Annotated[UUID, Query()],
    attendance_date: Annotated[date, Query()],
) -> list[AttendanceRecordOut]:
    return await list_stream_attendance(db, ctx.school.id, stream_id, attendance_date)


@router.put("/attendance/bulk", response_model=list[AttendanceRecordOut])
async def save_bulk_attendance(
    payload: BulkAttendanceRequest,
    ctx: RollCallStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AttendanceRecordOut]:
    """Idempotently mark or update daily attendance for multiple students in a stream."""
    return await mark_bulk_attendance(db, ctx, payload)


@router.get("/attendance/escalations", response_model=list[AttendanceFlagOut])
async def get_attendance_escalations(
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    flag_status: Annotated[AttendanceFlagStatus | None, Query(alias="status")] = None,
    severity: Annotated[AttendanceFlagSeverity | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AttendanceFlagOut]:
    """List automated unexcused & consecutive absence flags for leadership dashboards."""
    return await list_attendance_escalations(
        db, ctx.school.id, flag_status=flag_status, severity=severity, limit=limit
    )


@router.patch("/attendance/escalations/{flag_id}", response_model=AttendanceFlagOut)
async def update_attendance_escalation(
    flag_id: UUID,
    payload: AttendanceFlagReviewRequest,
    ctx: SeniorAcademicOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AttendanceFlagOut:
    """Acknowledge or resolve an attendance escalation flag (Senior Teacher / Headmaster)."""
    return await review_attendance_flag(db, ctx, flag_id, payload)


@router.get("/attendance/calendar-check")
async def check_attendance_calendar_day(
    attendance_date: Annotated[date, Query()],
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, object]:
    """Check whether a date is a valid school day within configured terms."""
    from sqlalchemy import select

    terms = list(
        (await db.execute(select(Term).where(Term.school_id == ctx.school.id))).scalars().all()
    )
    cal = evaluate_school_day(attendance_date, terms)
    return {
        "attendance_date": attendance_date.isoformat(),
        "is_school_day": cal.is_school_day,
        "status_label": cal.status_label,
        "term_name": cal.in_term.name if cal.in_term else None,
    }


KemisExportStaff = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.ADMINISTRATION, allow_roles=SENIOR_ACADEMIC_ROLES)),
]
PathwayStaff = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.ADMINISTRATION, allow_roles=TEACHING_STAFF_ROLES)),
]


@router.get("/exports/kemis")
@router.get("/exports/nemis", include_in_schema=False)
async def download_kemis_export(
    ctx: KemisExportStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    fmt: Annotated[str, Query(alias="format", pattern="^(csv|xlsx)$")] = "csv",
    grade_level_id: Annotated[UUID | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
    student_status: Annotated[StudentStatus | None, Query(alias="status")] = None,
) -> Response:
    """Export school learners in Kenya Ministry of Education KEMIS format (CSV or .xlsx)."""
    filename, media_type, content = await export_kemis_learners(
        db,
        ctx,
        fmt=fmt,
        grade_level_id=grade_level_id,
        stream_id=stream_id,
        student_status=student_status,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/boarding/houses", response_model=list[BoardingHouseOut])
async def get_boarding_houses(
    ctx: RollCallStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[BoardingHouseOut]:
    return await list_boarding_houses(db, ctx.school.id)


@router.post(
    "/boarding/houses",
    response_model=BoardingHouseOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_boarding_house(
    payload: BoardingHouseCreate,
    ctx: BoardingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BoardingHouseOut:
    return await create_boarding_house(db, ctx.school.id, payload)


@router.get("/boarding/exeats", response_model=list[BoardingExeatOut])
async def get_boarding_exeats(
    ctx: BoardingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    exeat_status: Annotated[str | None, Query(alias="status")] = None,
    student_id: Annotated[UUID | None, Query()] = None,
) -> list[BoardingExeatOut]:
    """List boarder leave-out / exeat passes (Matron / Boarding Master & Leadership)."""
    return await list_boarding_exeats(
        db, ctx.school.id, exeat_status=exeat_status, student_id=student_id
    )


@router.post(
    "/boarding/exeats",
    response_model=BoardingExeatOut,
    status_code=status.HTTP_201_CREATED,
)
async def issue_boarding_exeat(
    payload: BoardingExeatCreate,
    ctx: BoardingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BoardingExeatOut:
    """Issue a boarder leave-out / exeat pass."""
    return await create_boarding_exeat(db, ctx, payload)


@router.patch("/boarding/exeats/{exeat_id}", response_model=BoardingExeatOut)
async def edit_boarding_exeat(
    exeat_id: UUID,
    payload: BoardingExeatUpdate,
    ctx: BoardingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BoardingExeatOut:
    """Check out, mark returned, or flag overdue a boarder leave-out pass."""
    return await update_boarding_exeat(db, ctx, exeat_id, payload)


@router.get("/by-admission/{admission_number:path}", response_model=StudentDossierOut)
async def get_student_by_admission(
    admission_number: str,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    """Look up a student's complete profile & passport photo directly by admission number."""
    return await get_student_dossier_by_admission(db, ctx, admission_number)


@router.get("/{student_id}", response_model=StudentDossierOut)
async def get_student(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    """Retrieve a student's complete longitudinal dossier."""
    return await get_student_dossier(db, ctx, student_id)


@router.patch("/{student_id}", response_model=StudentDossierOut)
async def edit_student(
    student_id: UUID,
    payload: StudentUpdate,
    ctx: AdmissionsOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    return await update_student(db, ctx, student_id, payload)


@router.put("/{student_id}/photo", response_model=StudentDossierOut)
async def upload_student_photo(
    student_id: UUID,
    payload: StudentPhotoUpdate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    """Upload or update a student's passport photo (teachers & admins)."""
    return await update_student_photo(db, ctx, student_id, payload.photo_data_url)


@router.put("/{student_id}/subjects/{subject_id}", response_model=StudentDossierOut)
async def set_student_subject_status(
    student_id: UUID,
    subject_id: UUID,
    payload: StudentSubjectToggleRequest,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    """
    Default-to-all subject model: teachers uncheck subjects a student is NOT doing
    (`is_taking=false`) or re-enable them (`is_taking=true`).
    """
    return await toggle_student_subject(db, ctx, student_id, subject_id, payload)


@router.post(
    "/{student_id}/scores",
    response_model=StudentScoreOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_student_score(
    student_id: UUID,
    payload: StudentScoreUpsert,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentScoreOut:
    """Post or update a subject grade/score (appears on Student Profile & notifies guardians)."""
    return await upsert_student_score(db, ctx, student_id, payload)


@router.get("/{student_id}/messages", response_model=list[StudentMessageOut])
async def get_student_messages(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[StudentMessageOut]:
    """List Parent <-> Class Teacher messages on a student's profile."""
    return await list_student_messages(db, ctx, student_id)


@router.post(
    "/{student_id}/messages",
    response_model=StudentMessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def send_student_message(
    student_id: UUID,
    payload: StudentMessageCreate,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentMessageOut:
    """Send a message between a linked parent and the student's class teacher."""
    return await create_student_message(db, ctx, student_id, payload)


@router.post(
    "/{student_id}/enrollments",
    response_model=EnrollmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def assign_enrollment(
    student_id: UUID,
    payload: EnrollmentCreate,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EnrollmentOut:
    return await upsert_enrollment(db, ctx, student_id, payload)


@router.post(
    "/{student_id}/portal-account",
    response_model=StudentDossierOut,
    status_code=status.HTTP_201_CREATED,
)
async def enable_portal_account(
    student_id: UUID,
    payload: PortalAccountInput,
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentDossierOut:
    return await enable_student_portal_account(db, ctx, student_id, payload)


@router.post(
    "/{student_id}/guardians",
    response_model=GuardianLinkOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_guardian_link(
    student_id: UUID,
    payload: LinkGuardianRequest,
    ctx: AdmissionsOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GuardianLinkOut:
    return await link_guardian(db, ctx, student_id, payload)


@router.delete(
    "/{student_id}/guardians/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_guardian_link(
    student_id: UUID,
    link_id: UUID,
    ctx: AdmissionsOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await unlink_guardian(db, ctx.school.id, student_id, link_id)


@router.put("/{student_id}/medical", response_model=MedicalProfileOut)
async def save_medical_profile(
    student_id: UUID,
    payload: MedicalProfileUpsert,
    ctx: ClinicOrTeaching,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MedicalProfileOut:
    return await upsert_medical_profile(db, ctx, student_id, payload)


@router.post(
    "/{student_id}/clinic-visits",
    response_model=ClinicVisitOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_clinic_visit(
    student_id: UUID,
    payload: ClinicVisitCreate,
    ctx: ClinicOrTeaching,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClinicVisitOut:
    return await record_clinic_visit(db, ctx, student_id, payload)


@router.get("/{student_id}/immunizations", response_model=list[ImmunizationOut])
async def get_student_immunizations(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ImmunizationOut]:
    """List student immunizations (clinic privacy: clinic staff, leadership, teachers, parents)."""
    return await list_student_immunizations(db, ctx, student_id)


@router.post(
    "/{student_id}/immunizations",
    response_model=ImmunizationOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_student_immunization(
    student_id: UUID,
    payload: ImmunizationCreate,
    ctx: ClinicOrTeaching,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ImmunizationOut:
    return await create_student_immunization(db, ctx, student_id, payload)


@router.get("/{student_id}/lifecycle", response_model=list[LifecycleEventOut])
async def get_student_lifecycle(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[LifecycleEventOut]:
    return await list_lifecycle_events(db, ctx, student_id)


@router.post(
    "/{student_id}/lifecycle",
    response_model=LifecycleEventOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_student_lifecycle_event(
    student_id: UUID,
    payload: LifecycleEventCreate,
    ctx: AdmissionsOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LifecycleEventOut:
    """Record transfer in/out, class repeat, graduation, or reinstatement."""
    return await record_lifecycle_event(db, ctx, student_id, payload)


@router.get("/{student_id}/boarding", response_model=BoardingAssignmentOut | None)
async def get_student_boarding(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BoardingAssignmentOut | None:
    return await get_student_boarding_assignment(db, ctx, student_id)


@router.put("/{student_id}/boarding/assign", response_model=BoardingAssignmentOut)
async def set_student_boarding(
    student_id: UUID,
    payload: BoardingAssignmentUpsert,
    ctx: BoardingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BoardingAssignmentOut:
    return await assign_student_boarding(db, ctx, student_id, payload)


@router.get("/{student_id}/checklists", response_model=list[ChecklistItemOut])
async def get_student_checklists(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ChecklistItemOut]:
    return await list_student_checklists(db, ctx, student_id)


@router.post(
    "/{student_id}/checklists",
    response_model=ChecklistItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_student_checklist_item(
    student_id: UUID,
    payload: ChecklistItemCreate,
    ctx: RollCallStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ChecklistItemOut:
    return await create_student_checklist_item(db, ctx, student_id, payload)


@router.post("/{student_id}/checklists/preset", response_model=list[ChecklistItemOut])
async def apply_default_student_checklist(
    student_id: UUID,
    ctx: RollCallStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ChecklistItemOut]:
    """Load standard Kenyan Boarding or Day checklist items idempotently for this learner."""
    return await seed_default_student_checklist(db, ctx, student_id)


@router.patch("/{student_id}/checklists/{item_id}", response_model=ChecklistItemOut)
async def edit_student_checklist_item(
    student_id: UUID,
    item_id: UUID,
    payload: ChecklistItemUpdate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ChecklistItemOut:
    return await update_student_checklist_item(db, ctx, student_id, item_id, payload)


@router.post(
    "/{student_id}/discipline",
    response_model=DisciplineRecordOut,
    status_code=status.HTTP_201_CREATED,
)
async def log_discipline_record(
    student_id: UUID,
    payload: DisciplineRecordCreate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DisciplineRecordOut:
    return await create_discipline_record(db, ctx, student_id, payload)


# --- Kenya Phase 4: Grades 10–12 Senior Pathways, ODPC Consents & Medical Access Logs ---


@router.put("/{student_id}/pathway", response_model=StudentPathwayOut)
async def set_student_senior_pathway(
    student_id: UUID,
    payload: StudentPathwayUpsert,
    ctx: PathwayStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentPathwayOut:
    """Assign a Grades 10–12 learner's CBC Senior School pathway & chosen elective subjects."""
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    year = await _resolve_academic_year(db, ctx.school.id, payload.academic_year_id)
    return await upsert_student_pathway(db, ctx, student, year.id, payload)


@router.get("/{student_id}/consents", response_model=list[GuardianConsentOut])
async def get_student_consents(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GuardianConsentOut]:
    """List ODPC children's data guardian consents for a learner."""
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)
    return await list_student_consents(db, ctx, student.id)


@router.put("/{student_id}/consents/{purpose}", response_model=GuardianConsentOut)
async def update_student_consent(
    student_id: UUID,
    purpose: ConsentPurpose,
    payload: GuardianConsentUpsert,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GuardianConsentOut:
    """Grant or withdraw guardian consent (Guardian, Secretary, School Admin, or Principal)."""
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)
    return await upsert_student_consent(db, ctx, student.id, purpose, payload)


@router.get("/{student_id}/medical/access-logs", response_model=list[MedicalAccessLogOut])
async def get_student_medical_access_logs(
    student_id: UUID,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[MedicalAccessLogOut]:
    """Immutable ODPC audit trail showing who accessed or updated a learner's medical file."""
    student = await _get_student_or_404(db, ctx.school.id, student_id)
    await assert_can_view_student(db, ctx, student)
    return await list_medical_access_logs(db, ctx, student.id, limit=limit)
