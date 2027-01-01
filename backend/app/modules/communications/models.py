from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")


class ComplaintCategory(StrEnum):
    WORKPLACE_CONDUCT = "workplace_conduct"
    HARASSMENT = "harassment"
    SAFETY = "safety"
    FINANCE_INTEGRITY = "finance_integrity"
    ACADEMIC_MALPRACTICE = "academic_malpractice"
    OTHER = "other"


class ComplaintStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ComplaintRecipient(StrEnum):
    """Determines who receives and may read a confidential staff complaint."""

    PRINCIPAL = "principal"
    BOM_CHAIR = "bom_chair"


class SupportCategory(StrEnum):
    FEES_BILLING = "fees_billing"
    TRANSPORT = "transport"
    ACADEMICS = "academics"
    PORTAL_ACCESS = "portal_access"
    BOARDING_CATERING = "boarding_catering"
    GENERAL = "general"


class SupportPriority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class SupportStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class BroadcastAudience(StrEnum):
    ALL_PARENTS = "all_parents"
    STREAM_PARENTS = "stream_parents"
    ALL_STAFF = "all_staff"
    TEACHING_STAFF = "teaching_staff"
    NON_TEACHING_STAFF = "non_teaching_staff"


class StaffComplaint(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Confidential staff escalation directly to the School Headmaster / Principal.
    API authorization strictly restricts reading to the Headmaster (Principal)
    and the submitting staff member (for their own complaint only).
    """

    __tablename__ = "staff_complaints"

    submitted_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    submitted_by_membership_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="SET NULL"),
        nullable=True,
    )
    reference_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    recipient_role: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ComplaintRecipient.PRINCIPAL.value, index=True
    )
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ComplaintCategory.WORKPLACE_CONDUCT.value
    )
    subject: Mapped[str] = mapped_column(String(180), nullable=False)
    incident_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    people_involved_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    witnesses_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ComplaintStatus.SUBMITTED.value, index=True
    )
    headmaster_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    evidence_files: Mapped[list["ComplaintEvidence"]] = relationship(
        back_populates="complaint",
        cascade="all, delete-orphan",
        order_by="ComplaintEvidence.created_at.asc()",
    )


class ComplaintEvidence(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Metadata for securely uploaded confidential complaint evidence files."""

    __tablename__ = "complaint_evidence"

    complaint_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("staff_complaints.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(200), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(120), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    complaint: Mapped[StaffComplaint] = relationship(back_populates="evidence_files")


class SupportTicket(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Customer support ticket opened by Parents or Staff and resolved by School Leadership."""

    __tablename__ = "support_tickets"

    ticket_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    submitter_role: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SupportCategory.GENERAL.value
    )
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SupportPriority.NORMAL.value
    )
    subject: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=SupportStatus.OPEN.value, index=True
    )
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list["SupportTicketMessage"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="SupportTicketMessage.created_at.asc()",
    )


class SupportTicketMessage(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Threaded reply inside a Customer Support Ticket."""

    __tablename__ = "support_ticket_messages"

    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("support_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_role: Mapped[str] = mapped_column(String(32), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    ticket: Mapped[SupportTicket] = relationship(back_populates="messages")


class WhatsAppBroadcast(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Audit record of a school-wide or audience-scoped WhatsApp notice broadcast."""

    __tablename__ = "whatsapp_broadcasts"

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    audience: Mapped[str] = mapped_column(
        String(28), nullable=False, default=BroadcastAudience.ALL_PARENTS.value
    )
    stream_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("streams.id", ondelete="SET NULL"),
        nullable=True,
    )
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    recipient_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sent_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
