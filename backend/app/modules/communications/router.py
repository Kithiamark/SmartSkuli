from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ALL_STAFF_ROLES,
    FINANCE_ROLES,
    SENIOR_ACADEMIC_ROLES,
    TenantContext,
    require_complaint_reviewer,
    require_school_roles,
)
from app.core.rbac import SchoolRole
from app.modules.communications.models import SupportStatus
from app.modules.communications.schemas import (
    ComplaintCreate,
    ComplaintEvidenceOut,
    ComplaintReviewRequest,
    StaffComplaintOut,
    SupportTicketCreate,
    SupportTicketMessageCreate,
    SupportTicketOut,
    SupportTicketStatusUpdate,
    WhatsAppBroadcastCreate,
    WhatsAppBroadcastOut,
)
from app.modules.communications.service import (
    add_support_ticket_message,
    create_staff_complaint,
    create_support_ticket,
    get_staff_complaint,
    list_staff_complaints,
    list_support_tickets,
    list_whatsapp_broadcasts,
    resolve_evidence_file_for_download,
    review_staff_complaint,
    send_whatsapp_broadcast,
    update_support_ticket_status,
    upload_complaint_evidence,
)

router = APIRouter(
    tags=["Confidential Complaints, Customer Support & WhatsApp Notices (Tenant-Scoped)"]
)

AllStaff = Annotated[
    TenantContext, Depends(require_school_roles(*ALL_STAFF_ROLES, SchoolRole.BOM_CHAIR))
]
StaffOrGuardian = Annotated[
    TenantContext,
    Depends(require_school_roles(*ALL_STAFF_ROLES, SchoolRole.BOM_CHAIR, SchoolRole.GUARDIAN)),
]
ComplaintReviewer = Annotated[TenantContext, Depends(require_complaint_reviewer())]
LeadershipOrBursar = Annotated[
    TenantContext,
    Depends(require_school_roles(*SENIOR_ACADEMIC_ROLES, *FINANCE_ROLES)),
]


# --- Confidential Staff Complaints (Headmaster-Only) ---


@router.get("/complaints", response_model=list[StaffComplaintOut])
async def get_complaints(
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[StaffComplaintOut]:
    """Headmaster sees all school complaints; all other staff see ONLY their own submissions."""
    return await list_staff_complaints(db, ctx)


@router.post("/complaints", response_model=StaffComplaintOut, status_code=status.HTTP_201_CREATED)
async def submit_complaint(
    payload: ComplaintCreate,
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StaffComplaintOut:
    """Submit a confidential staff complaint directly to the Headmaster / Principal."""
    return await create_staff_complaint(db, ctx, payload)


@router.get("/complaints/{complaint_id}", response_model=StaffComplaintOut)
async def fetch_complaint_detail(
    complaint_id: UUID,
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StaffComplaintOut:
    return await get_staff_complaint(db, ctx, complaint_id)


@router.post(
    "/complaints/{complaint_id}/evidence",
    response_model=ComplaintEvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
async def attach_complaint_evidence(
    complaint_id: UUID,
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File()],
) -> ComplaintEvidenceOut:
    """Upload confidential evidence (PDF/PNG/JPG/WEBP/DOCX/TXT, max 10MB) with magic-byte check."""
    return await upload_complaint_evidence(db, ctx, complaint_id, file)


@router.get("/complaints/{complaint_id}/evidence/{evidence_id}")
async def download_complaint_evidence(
    complaint_id: UUID,
    evidence_id: UUID,
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FileResponse:
    """Download evidence file (strictly restricted to Headmaster and submitting staff member)."""
    path, filename, media_type = await resolve_evidence_file_for_download(
        db, ctx, complaint_id, evidence_id
    )
    return FileResponse(path=path, filename=filename, media_type=media_type)


@router.patch("/complaints/{complaint_id}/review", response_model=StaffComplaintOut)
async def review_complaint_endpoint(
    complaint_id: UUID,
    payload: ComplaintReviewRequest,
    ctx: ComplaintReviewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StaffComplaintOut:
    """Exclusively Headmaster (Principal complaints) or BoM Chair (Headmaster complaints)."""
    return await review_staff_complaint(db, ctx, complaint_id, payload)


# --- Customer Support Tickets ---


@router.get("/support/tickets", response_model=list[SupportTicketOut])
async def get_support_tickets(
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
    ticket_status: Annotated[SupportStatus | None, Query(alias="status")] = None,
) -> list[SupportTicketOut]:
    return await list_support_tickets(db, ctx, ticket_status=ticket_status)


@router.post(
    "/support/tickets", response_model=SupportTicketOut, status_code=status.HTTP_201_CREATED
)
async def open_support_ticket(
    payload: SupportTicketCreate,
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SupportTicketOut:
    return await create_support_ticket(db, ctx, payload)


@router.post("/support/tickets/{ticket_id}/messages", response_model=SupportTicketOut)
async def reply_support_ticket(
    ticket_id: UUID,
    payload: SupportTicketMessageCreate,
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SupportTicketOut:
    return await add_support_ticket_message(db, ctx, ticket_id, payload)


@router.patch("/support/tickets/{ticket_id}/status", response_model=SupportTicketOut)
async def set_support_ticket_status(
    ticket_id: UUID,
    payload: SupportTicketStatusUpdate,
    ctx: LeadershipOrBursar,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SupportTicketOut:
    return await update_support_ticket_status(db, ctx, ticket_id, payload)


# --- WhatsApp Notices Broadcaster ---


@router.get("/communications/whatsapp/broadcasts", response_model=list[WhatsAppBroadcastOut])
async def get_whatsapp_broadcasts(
    ctx: LeadershipOrBursar,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[WhatsAppBroadcastOut]:
    return await list_whatsapp_broadcasts(db, ctx.school.id)


@router.post(
    "/communications/whatsapp/broadcasts",
    response_model=WhatsAppBroadcastOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_whatsapp_broadcast(
    payload: WhatsAppBroadcastCreate,
    ctx: LeadershipOrBursar,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WhatsAppBroadcastOut:
    """Broadcast an official WhatsApp + In-App notice to Parents, Stream Parents, or Staff."""
    return await send_whatsapp_broadcast(db, ctx, payload)
