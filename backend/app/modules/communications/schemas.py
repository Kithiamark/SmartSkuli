from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.communications.models import (
    BroadcastAudience,
    ComplaintCategory,
    ComplaintRecipient,
    ComplaintStatus,
    SupportCategory,
    SupportPriority,
    SupportStatus,
)


class ComplaintCreate(BaseModel):
    recipient_role: ComplaintRecipient = ComplaintRecipient.PRINCIPAL
    category: ComplaintCategory = ComplaintCategory.WORKPLACE_CONDUCT
    subject: str = Field(min_length=3, max_length=180)
    incident_date: date | None = None
    details: str = Field(min_length=10, max_length=5000)
    people_involved: list[str] = Field(default_factory=list)
    witnesses: list[str] = Field(default_factory=list)


class ComplaintReviewRequest(BaseModel):
    status: ComplaintStatus
    headmaster_notes: str | None = Field(default=None, max_length=2000)


class ComplaintEvidenceOut(BaseModel):
    id: UUID
    complaint_id: UUID
    original_filename: str
    content_type: str
    file_size_bytes: int
    created_at: datetime


class StaffComplaintOut(BaseModel):
    id: UUID
    reference_code: str
    recipient_role: ComplaintRecipient = ComplaintRecipient.PRINCIPAL
    submitted_by_user_id: UUID
    submitted_by_name: str
    submitted_by_role: str | None = None
    category: ComplaintCategory
    subject: str
    incident_date: date | None = None
    details: str
    people_involved: list[str] = Field(default_factory=list)
    witnesses: list[str] = Field(default_factory=list)
    status: ComplaintStatus
    headmaster_notes: str | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    evidence_files: list[ComplaintEvidenceOut] = Field(default_factory=list)
    created_at: datetime


class SupportTicketCreate(BaseModel):
    category: SupportCategory = SupportCategory.GENERAL
    priority: SupportPriority = SupportPriority.NORMAL
    subject: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=5, max_length=4000)


class SupportTicketMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=3000)


class SupportTicketStatusUpdate(BaseModel):
    status: SupportStatus


class SupportTicketMessageOut(BaseModel):
    id: UUID
    sender_user_id: UUID
    sender_name: str
    sender_role: str
    body: str
    created_at: datetime


class SupportTicketOut(BaseModel):
    id: UUID
    ticket_number: str
    submitted_by_user_id: UUID
    submitted_by_name: str
    submitter_role: str
    category: SupportCategory
    priority: SupportPriority
    subject: str
    description: str
    status: SupportStatus
    resolved_at: datetime | None = None
    messages: list[SupportTicketMessageOut] = Field(default_factory=list)
    created_at: datetime


class WhatsAppBroadcastCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    category: str = Field(default="general", max_length=32)
    audience: BroadcastAudience = BroadcastAudience.ALL_PARENTS
    stream_id: UUID | None = None
    message_body: str = Field(min_length=5, max_length=2000)


class WhatsAppBroadcastOut(BaseModel):
    id: UUID
    title: str
    category: str
    audience: BroadcastAudience
    stream_id: UUID | None = None
    message_body: str
    recipient_count: int
    delivered_count: int
    sent_by_name: str | None = None
    created_at: datetime
