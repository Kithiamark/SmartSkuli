from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    WEB_PUSH = "web_push"
    SMS = "sms"
    WHATSAPP = "whatsapp"


class NotificationCategory(StrEnum):
    LESSON_REMINDER = "lesson_reminder"
    ATTENDANCE_ALERT = "attendance_alert"
    DISCIPLINE = "discipline"
    GRADE_POSTED = "grade_posted"
    PARENT_MESSAGE = "parent_message"
    FEE_RECEIPT = "fee_receipt"
    CAT_REMINDER = "cat_reminder"
    LIBRARY_OVERDUE = "library_overdue"
    GENERAL = "general"


class DeliveryStatus(StrEnum):
    DELIVERED = "delivered"
    QUEUED = "queued"
    FAILED = "failed"


class Notification(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Tenant-scoped notification record persisted for In-App delivery and audit history."""

    __tablename__ = "notifications"

    recipient_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(
        String(24), nullable=False, default=NotificationChannel.IN_APP.value
    )
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=NotificationCategory.GENERAL.value, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DeliveryStatus.DELIVERED.value
    )


class WhatsAppMessageLog(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Tenant-scoped outbound WhatsApp dispatch ledger.
    Records both live Meta WhatsApp Cloud API calls and local `sandbox_mock` deliveries.
    """

    __tablename__ = "whatsapp_logs"

    recipient_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    recipient_phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=NotificationCategory.GENERAL.value, index=True
    )
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="sandbox_mock")
    external_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DeliveryStatus.DELIVERED.value, index=True
    )
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
