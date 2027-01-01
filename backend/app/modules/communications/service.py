import secrets
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole
from app.modules.auth.models import SchoolMembership, User
from app.modules.communications.models import (
    BroadcastAudience,
    ComplaintCategory,
    ComplaintEvidence,
    ComplaintRecipient,
    ComplaintStatus,
    StaffComplaint,
    SupportCategory,
    SupportPriority,
    SupportStatus,
    SupportTicket,
    SupportTicketMessage,
    WhatsAppBroadcast,
)
from app.modules.communications.schemas import (
    ComplaintCreate,
    ComplaintEvidenceOut,
    ComplaintReviewRequest,
    StaffComplaintOut,
    SupportTicketCreate,
    SupportTicketMessageCreate,
    SupportTicketMessageOut,
    SupportTicketOut,
    SupportTicketStatusUpdate,
    WhatsAppBroadcastCreate,
    WhatsAppBroadcastOut,
)
from app.modules.notifications.models import (
    DeliveryStatus,
    NotificationCategory,
    NotificationChannel,
)
from app.modules.notifications.providers import NotificationMessage, notification_dispatcher
from app.modules.students.models import EnrollmentStatus, StudentEnrollment, StudentGuardian

# Stored outside web root under backend/uploads/complaints/<school_id>/
_BACKEND_DIR = Path(__file__).resolve().parents[3]
COMPLAINTS_UPLOAD_ROOT = _BACKEND_DIR / "uploads" / "complaints"
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_EVIDENCE_EXTS = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}

SUPPORT_MANAGERS = {
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.SENIOR_TEACHER,
    SchoolRole.BURSAR,
}


def _is_headmaster(ctx: TenantContext) -> bool:
    """Strictly true ONLY for the School Headmaster / Principal (never admin/platform override)."""
    return (
        ctx.role == SchoolRole.PRINCIPAL
        and not ctx.is_platform_override
        and not ctx.user.is_platform_admin
    )


def _is_bom_chair(ctx: TenantContext) -> bool:
    """Strictly true ONLY for the Board of Management Chair (never admin/platform override)."""
    return (
        ctx.role == SchoolRole.BOM_CHAIR
        and not ctx.is_platform_override
        and not ctx.user.is_platform_admin
    )


def _is_designated_reviewer(ctx: TenantContext, complaint: StaffComplaint) -> bool:
    """Matches complaint recipient_role to the exact authorized governance reviewer."""
    if complaint.recipient_role == ComplaintRecipient.BOM_CHAIR.value:
        return _is_bom_chair(ctx)
    return _is_headmaster(ctx)


def _assert_can_access_complaint(ctx: TenantContext, complaint: StaffComplaint) -> None:
    if _is_designated_reviewer(ctx, complaint) or complaint.submitted_by_user_id == ctx.user.id:
        return
    recipient_label = (
        "Board of Management Chair"
        if complaint.recipient_role == ComplaintRecipient.BOM_CHAIR.value
        else "Headmaster"
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            f"Confidential complaint restricted exclusively to the {recipient_label} and submitter"
        ),
    )


def _validate_evidence_magic(ext: str, head_bytes: bytes) -> bool:
    if not head_bytes:
        return False
    if ext == ".pdf":
        return head_bytes.startswith(b"%PDF-")
    if ext == ".png":
        return head_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return head_bytes.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return head_bytes.startswith(b"RIFF") and head_bytes[8:12] == b"WEBP"
    if ext == ".docx":
        return head_bytes.startswith(b"PK\x03\x04")
    if ext == ".txt":
        if b"\x00" in head_bytes:
            return False
        try:
            head_bytes.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


async def _load_user_names(db: AsyncSession, ids: set[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all()
    return {uid: name for uid, name in rows}


def _complaint_to_out(
    c: StaffComplaint,
    user_names: dict[UUID, str],
    role_map: dict[UUID, str],
) -> StaffComplaintOut:
    return StaffComplaintOut(
        id=c.id,
        reference_code=c.reference_code,
        recipient_role=ComplaintRecipient(c.recipient_role),
        submitted_by_user_id=c.submitted_by_user_id,
        submitted_by_name=user_names.get(c.submitted_by_user_id, "Staff Member"),
        submitted_by_role=(
            role_map.get(c.submitted_by_membership_id) if c.submitted_by_membership_id else None
        ),
        category=ComplaintCategory(c.category),
        subject=c.subject,
        incident_date=c.incident_date,
        details=c.details,
        people_involved=list(c.people_involved_json or []),
        witnesses=list(c.witnesses_json or []),
        status=ComplaintStatus(c.status),
        headmaster_notes=c.headmaster_notes,
        reviewed_by_name=(user_names.get(c.reviewed_by_user_id) if c.reviewed_by_user_id else None),
        reviewed_at=c.reviewed_at,
        evidence_files=[
            ComplaintEvidenceOut(
                id=ev.id,
                complaint_id=ev.complaint_id,
                original_filename=ev.original_filename,
                content_type=ev.content_type,
                file_size_bytes=ev.file_size_bytes,
                created_at=ev.created_at,
            )
            for ev in c.evidence_files
        ],
        created_at=c.created_at,
    )


# --- Confidential Staff Complaints (Headmaster-Only) ---


async def list_staff_complaints(db: AsyncSession, ctx: TenantContext) -> list[StaffComplaintOut]:
    from sqlalchemy import or_

    stmt = (
        select(StaffComplaint)
        .options(selectinload(StaffComplaint.evidence_files))
        .where(StaffComplaint.school_id == ctx.school.id)
    )
    if _is_headmaster(ctx):
        # Headmaster sees ONLY Principal-routed complaints (+ own submissions),
        # never complaints directed to the Board of Management Chair.
        stmt = stmt.where(
            or_(
                StaffComplaint.recipient_role == ComplaintRecipient.PRINCIPAL.value,
                StaffComplaint.submitted_by_user_id == ctx.user.id,
            )
        )
    elif _is_bom_chair(ctx):
        # BoM Chair sees ONLY BoM-routed complaints (+ own submissions).
        stmt = stmt.where(
            or_(
                StaffComplaint.recipient_role == ComplaintRecipient.BOM_CHAIR.value,
                StaffComplaint.submitted_by_user_id == ctx.user.id,
            )
        )
    else:
        stmt = stmt.where(StaffComplaint.submitted_by_user_id == ctx.user.id)

    rows = list((await db.execute(stmt.order_by(StaffComplaint.created_at.desc()))).scalars().all())
    user_ids = {c.submitted_by_user_id for c in rows} | {
        c.reviewed_by_user_id for c in rows if c.reviewed_by_user_id
    }
    mem_ids = {c.submitted_by_membership_id for c in rows if c.submitted_by_membership_id}
    user_names = await _load_user_names(db, user_ids)
    role_map = (
        {
            mid: role
            for mid, role in (
                await db.execute(
                    select(SchoolMembership.id, SchoolMembership.role).where(
                        SchoolMembership.id.in_(mem_ids)
                    )
                )
            ).all()
        }
        if mem_ids
        else {}
    )
    return [_complaint_to_out(c, user_names, role_map) for c in rows]


async def get_staff_complaint(
    db: AsyncSession, ctx: TenantContext, complaint_id: UUID
) -> StaffComplaintOut:
    c = (
        await db.execute(
            select(StaffComplaint)
            .options(selectinload(StaffComplaint.evidence_files))
            .where(StaffComplaint.school_id == ctx.school.id, StaffComplaint.id == complaint_id)
        )
    ).scalar_one_or_none()
    if c is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    _assert_can_access_complaint(ctx, c)
    ids = {c.submitted_by_user_id} | ({c.reviewed_by_user_id} if c.reviewed_by_user_id else set())
    names = await _load_user_names(db, ids)
    role_map: dict[UUID, str] = {}
    if c.submitted_by_membership_id:
        r = (
            await db.execute(
                select(SchoolMembership.role).where(
                    SchoolMembership.id == c.submitted_by_membership_id
                )
            )
        ).scalar_one_or_none()
        if r:
            role_map[c.submitted_by_membership_id] = r
    return _complaint_to_out(c, names, role_map)


async def create_staff_complaint(
    db: AsyncSession, ctx: TenantContext, payload: ComplaintCreate
) -> StaffComplaintOut:
    ref = f"CMP-{datetime.now(UTC).year}-{secrets.token_hex(3).upper()}"
    people = [p.strip() for p in payload.people_involved if p and p.strip()]
    witnesses = [w.strip() for w in payload.witnesses if w and w.strip()]

    complaint = StaffComplaint(
        school_id=ctx.school.id,
        submitted_by_user_id=ctx.user.id,
        submitted_by_membership_id=ctx.membership.id if ctx.membership else None,
        reference_code=ref,
        recipient_role=payload.recipient_role.value,
        category=payload.category.value,
        subject=payload.subject.strip(),
        incident_date=payload.incident_date,
        details=payload.details.strip(),
        people_involved_json=people,
        witnesses_json=witnesses,
        status=ComplaintStatus.SUBMITTED.value,
    )
    db.add(complaint)
    await db.flush()

    # Notify ONLY the designated recipient role (Headmaster OR BoM Chair — never both)
    target_role = (
        SchoolRole.BOM_CHAIR.value
        if payload.recipient_role == ComplaintRecipient.BOM_CHAIR
        else SchoolRole.PRINCIPAL.value
    )
    recipients = list(
        (
            await db.execute(
                select(User)
                .select_from(User)
                .join(SchoolMembership, SchoolMembership.user_id == User.id)
                .where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.role == target_role,
                    SchoolMembership.is_active.is_(True),
                    User.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for recipient in recipients:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=ctx.school.id,
                recipient_user_id=recipient.id,
                category=NotificationCategory.GENERAL,
                title=f"Confidential Staff Complaint ({ref})",
                body=(
                    f"New confidential escalation submitted by {ctx.user.full_name}: "
                    f'"{complaint.subject}". Open Confidential Complaints Inbox to review.'
                ),
                metadata={
                    "complaint_id": str(complaint.id),
                    "reference_code": ref,
                    "recipient_role": payload.recipient_role.value,
                },
                recipient_email=recipient.email,
                recipient_phone=recipient.phone,
            ),
            channels=(NotificationChannel.IN_APP,),
        )

    return await get_staff_complaint(db, ctx, complaint.id)


async def upload_complaint_evidence(
    db: AsyncSession,
    ctx: TenantContext,
    complaint_id: UUID,
    file: UploadFile,
) -> ComplaintEvidenceOut:
    complaint = (
        await db.execute(
            select(StaffComplaint).where(
                StaffComplaint.school_id == ctx.school.id, StaffComplaint.id == complaint_id
            )
        )
    ).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    _assert_can_access_complaint(ctx, complaint)

    raw_name = Path(file.filename or "evidence").name
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_EVIDENCE_EXTS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported evidence file type '{ext}'. Allowed: PDF, PNG, JPG, WEBP, DOCX, TXT"
            ),
        )

    # Stream in chunks with strict 10MB anti-DoS cap
    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_EVIDENCE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Evidence file exceeds 10MB maximum limit",
            )
        chunks.append(chunk)
    content = b"".join(chunks)

    if not _validate_evidence_magic(ext, content[:64]):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match its declared extension",
        )

    school_dir = (COMPLAINTS_UPLOAD_ROOT / str(ctx.school.id)).resolve()
    school_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{secrets.token_hex(16)}{ext}"
    dest = (school_dir / stored_name).resolve()
    if not dest.is_relative_to(school_dir):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload path")
    dest.write_bytes(content)

    ev = ComplaintEvidence(
        school_id=ctx.school.id,
        complaint_id=complaint.id,
        original_filename=raw_name[:200],
        stored_filename=stored_name,
        content_type=ALLOWED_EVIDENCE_EXTS[ext],
        file_size_bytes=total_bytes,
        uploaded_by_user_id=ctx.user.id,
    )
    db.add(ev)
    await db.flush()
    return ComplaintEvidenceOut(
        id=ev.id,
        complaint_id=ev.complaint_id,
        original_filename=ev.original_filename,
        content_type=ev.content_type,
        file_size_bytes=ev.file_size_bytes,
        created_at=ev.created_at,
    )


async def resolve_evidence_file_for_download(
    db: AsyncSession,
    ctx: TenantContext,
    complaint_id: UUID,
    evidence_id: UUID,
) -> tuple[Path, str, str]:
    complaint = (
        await db.execute(
            select(StaffComplaint).where(
                StaffComplaint.school_id == ctx.school.id, StaffComplaint.id == complaint_id
            )
        )
    ).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    _assert_can_access_complaint(ctx, complaint)

    ev = (
        await db.execute(
            select(ComplaintEvidence).where(
                ComplaintEvidence.school_id == ctx.school.id,
                ComplaintEvidence.complaint_id == complaint.id,
                ComplaintEvidence.id == evidence_id,
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")

    school_dir = (COMPLAINTS_UPLOAD_ROOT / str(ctx.school.id)).resolve()
    file_path = (school_dir / ev.stored_filename).resolve()
    if not file_path.is_relative_to(school_dir) or not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence file missing")
    return file_path, ev.original_filename, ev.content_type


async def review_staff_complaint(
    db: AsyncSession,
    ctx: TenantContext,
    complaint_id: UUID,
    payload: ComplaintReviewRequest,
) -> StaffComplaintOut:
    """Designated reviewer only (Headmaster for principal complaints; BoM Chair for BoM)."""
    complaint = (
        await db.execute(
            select(StaffComplaint).where(
                StaffComplaint.school_id == ctx.school.id, StaffComplaint.id == complaint_id
            )
        )
    ).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")
    if not _is_designated_reviewer(ctx, complaint):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not the designated governance reviewer for this complaint",
        )

    complaint.status = payload.status.value
    if payload.headmaster_notes is not None:
        complaint.headmaster_notes = payload.headmaster_notes.strip() or None
    complaint.reviewed_by_user_id = ctx.user.id
    complaint.reviewed_at = datetime.now(UTC)
    await db.flush()

    reviewer_title = (
        "Board of Management Chair"
        if complaint.recipient_role == ComplaintRecipient.BOM_CHAIR.value
        else "Headmaster"
    )
    await notification_dispatcher.send(
        db,
        NotificationMessage(
            school_id=ctx.school.id,
            recipient_user_id=complaint.submitted_by_user_id,
            category=NotificationCategory.GENERAL,
            title=f"Complaint {complaint.reference_code} Updated ({payload.status.value})",
            body=(
                f"The {reviewer_title} updated your confidential submission "
                f"({complaint.reference_code}) to '{payload.status.value.replace('_', ' ')}'."
            ),
            metadata={"complaint_id": str(complaint.id), "status": payload.status.value},
        ),
        channels=(NotificationChannel.IN_APP,),
    )
    return await get_staff_complaint(db, ctx, complaint.id)


# --- Customer Support Tickets (Parents & Staff) ---


def _can_manage_support(ctx: TenantContext) -> bool:
    return ctx.is_platform_override or ctx.role in SUPPORT_MANAGERS


async def list_support_tickets(
    db: AsyncSession, ctx: TenantContext, *, ticket_status: SupportStatus | None = None
) -> list[SupportTicketOut]:
    stmt = (
        select(SupportTicket)
        .options(selectinload(SupportTicket.messages))
        .where(SupportTicket.school_id == ctx.school.id)
    )
    if not _can_manage_support(ctx):
        stmt = stmt.where(SupportTicket.submitted_by_user_id == ctx.user.id)
    if ticket_status is not None:
        stmt = stmt.where(SupportTicket.status == ticket_status.value)

    rows = list((await db.execute(stmt.order_by(SupportTicket.created_at.desc()))).scalars().all())
    user_ids = {t.submitted_by_user_id for t in rows}
    for t in rows:
        for m in t.messages:
            user_ids.add(m.sender_user_id)
    names = await _load_user_names(db, user_ids)

    return [
        SupportTicketOut(
            id=t.id,
            ticket_number=t.ticket_number,
            submitted_by_user_id=t.submitted_by_user_id,
            submitted_by_name=names.get(t.submitted_by_user_id, "User"),
            submitter_role=t.submitter_role,
            category=SupportCategory(t.category),
            priority=SupportPriority(t.priority),
            subject=t.subject,
            description=t.description,
            status=SupportStatus(t.status),
            resolved_at=t.resolved_at,
            messages=[
                SupportTicketMessageOut(
                    id=m.id,
                    sender_user_id=m.sender_user_id,
                    sender_name=names.get(m.sender_user_id, "User"),
                    sender_role=m.sender_role,
                    body=m.body,
                    created_at=m.created_at,
                )
                for m in t.messages
            ],
            created_at=t.created_at,
        )
        for t in rows
    ]


async def create_support_ticket(
    db: AsyncSession, ctx: TenantContext, payload: SupportTicketCreate
) -> SupportTicketOut:
    t_num = f"SUP-{datetime.now(UTC).year}-{secrets.token_hex(3).upper()}"
    ticket = SupportTicket(
        school_id=ctx.school.id,
        ticket_number=t_num,
        submitted_by_user_id=ctx.user.id,
        submitter_role=ctx.role.value,
        category=payload.category.value,
        priority=payload.priority.value,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        status=SupportStatus.OPEN.value,
    )
    db.add(ticket)
    await db.flush()
    items = await list_support_tickets(db, ctx)
    return next(i for i in items if i.id == ticket.id)


async def add_support_ticket_message(
    db: AsyncSession,
    ctx: TenantContext,
    ticket_id: UUID,
    payload: SupportTicketMessageCreate,
) -> SupportTicketOut:
    ticket = (
        await db.execute(
            select(SupportTicket).where(
                SupportTicket.school_id == ctx.school.id, SupportTicket.id == ticket_id
            )
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found"
        )
    if not _can_manage_support(ctx) and ticket.submitted_by_user_id != ctx.user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cannot reply to another user's ticket"
        )

    db.add(
        SupportTicketMessage(
            school_id=ctx.school.id,
            ticket_id=ticket.id,
            sender_user_id=ctx.user.id,
            sender_role=ctx.role.value,
            body=payload.body.strip(),
        )
    )
    if _can_manage_support(ctx) and ticket.status == SupportStatus.OPEN.value:
        ticket.status = SupportStatus.IN_PROGRESS.value
    await db.flush()

    if ticket.submitted_by_user_id != ctx.user.id:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=ctx.school.id,
                recipient_user_id=ticket.submitted_by_user_id,
                category=NotificationCategory.GENERAL,
                title=f"Support Reply ({ticket.ticket_number})",
                body=f"{ctx.user.full_name} replied to your support ticket: {ticket.subject}",
                metadata={"ticket_id": str(ticket.id)},
            ),
            channels=(NotificationChannel.IN_APP,),
        )

    items = await list_support_tickets(db, ctx)
    return next(i for i in items if i.id == ticket.id)


async def update_support_ticket_status(
    db: AsyncSession,
    ctx: TenantContext,
    ticket_id: UUID,
    payload: SupportTicketStatusUpdate,
) -> SupportTicketOut:
    ticket = (
        await db.execute(
            select(SupportTicket).where(
                SupportTicket.school_id == ctx.school.id, SupportTicket.id == ticket_id
            )
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found"
        )
    ticket.status = payload.status.value
    if payload.status in {SupportStatus.RESOLVED, SupportStatus.CLOSED}:
        ticket.resolved_at = datetime.now(UTC)
    await db.flush()
    items = await list_support_tickets(db, ctx)
    return next(i for i in items if i.id == ticket.id)


# --- WhatsApp Notices Broadcaster ---


async def list_whatsapp_broadcasts(db: AsyncSession, school_id: UUID) -> list[WhatsAppBroadcastOut]:
    rows = (
        await db.execute(
            select(WhatsAppBroadcast, User.full_name)
            .select_from(WhatsAppBroadcast)
            .outerjoin(User, User.id == WhatsAppBroadcast.sent_by_user_id)
            .where(WhatsAppBroadcast.school_id == school_id)
            .order_by(WhatsAppBroadcast.created_at.desc())
        )
    ).all()
    return [
        WhatsAppBroadcastOut(
            id=b.id,
            title=b.title,
            category=b.category,
            audience=BroadcastAudience(b.audience),
            stream_id=b.stream_id,
            message_body=b.message_body,
            recipient_count=b.recipient_count,
            delivered_count=b.delivered_count,
            sent_by_name=sender_name,
            created_at=b.created_at,
        )
        for b, sender_name in rows
    ]


async def send_whatsapp_broadcast(
    db: AsyncSession, ctx: TenantContext, payload: WhatsAppBroadcastCreate
) -> WhatsAppBroadcastOut:
    recipients: list[User] = []
    if payload.audience == BroadcastAudience.STREAM_PARENTS and payload.stream_id is not None:
        stmt = (
            select(User)
            .distinct()
            .select_from(User)
            .join(SchoolMembership, SchoolMembership.user_id == User.id)
            .join(
                StudentGuardian,
                StudentGuardian.guardian_membership_id == SchoolMembership.id,
            )
            .join(StudentEnrollment, StudentEnrollment.student_id == StudentGuardian.student_id)
            .where(
                SchoolMembership.school_id == ctx.school.id,
                SchoolMembership.is_active.is_(True),
                StudentEnrollment.stream_id == payload.stream_id,
                StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                User.is_active.is_(True),
            )
        )
        recipients = list((await db.execute(stmt)).scalars().all())
    else:
        role_filter: list[str]
        if payload.audience == BroadcastAudience.ALL_PARENTS:
            role_filter = [SchoolRole.GUARDIAN.value]
        elif payload.audience == BroadcastAudience.TEACHING_STAFF:
            role_filter = [
                SchoolRole.TEACHER.value,
                SchoolRole.SENIOR_TEACHER.value,
                SchoolRole.PRINCIPAL.value,
            ]
        elif payload.audience == BroadcastAudience.NON_TEACHING_STAFF:
            role_filter = [
                SchoolRole.NON_TEACHING_STAFF.value,
                SchoolRole.BURSAR.value,
                SchoolRole.LIBRARIAN.value,
            ]
        else:
            role_filter = [
                SchoolRole.SCHOOL_ADMIN.value,
                SchoolRole.PRINCIPAL.value,
                SchoolRole.SENIOR_TEACHER.value,
                SchoolRole.BURSAR.value,
                SchoolRole.LIBRARIAN.value,
                SchoolRole.TEACHER.value,
                SchoolRole.NON_TEACHING_STAFF.value,
            ]
        stmt = (
            select(User)
            .distinct()
            .select_from(User)
            .join(SchoolMembership, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.school_id == ctx.school.id,
                SchoolMembership.role.in_(role_filter),
                SchoolMembership.is_active.is_(True),
                User.is_active.is_(True),
            )
        )
        recipients = list((await db.execute(stmt)).scalars().all())

    cat_enum = (
        NotificationCategory(payload.category)
        if payload.category in {c.value for c in NotificationCategory}
        else NotificationCategory.GENERAL
    )
    delivered = 0
    for user in recipients:
        res = await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=ctx.school.id,
                recipient_user_id=user.id,
                category=cat_enum,
                title=payload.title.strip(),
                body=payload.message_body.strip(),
                metadata={"broadcast_audience": payload.audience.value},
                recipient_email=user.email,
                recipient_phone=user.phone,
            ),
            channels=(NotificationChannel.IN_APP, NotificationChannel.WHATSAPP),
        )
        if res.get(NotificationChannel.WHATSAPP) == DeliveryStatus.DELIVERED:
            delivered += 1

    bc = WhatsAppBroadcast(
        school_id=ctx.school.id,
        title=payload.title.strip(),
        category=cat_enum.value,
        audience=payload.audience.value,
        stream_id=payload.stream_id,
        message_body=payload.message_body.strip(),
        recipient_count=len(recipients),
        delivered_count=delivered,
        sent_by_user_id=ctx.user.id,
    )
    db.add(bc)
    await db.flush()
    return WhatsAppBroadcastOut(
        id=bc.id,
        title=bc.title,
        category=bc.category,
        audience=BroadcastAudience(bc.audience),
        stream_id=bc.stream_id,
        message_body=bc.message_body,
        recipient_count=bc.recipient_count,
        delivered_count=bc.delivered_count,
        sent_by_name=ctx.user.full_name,
        created_at=bc.created_at,
    )
