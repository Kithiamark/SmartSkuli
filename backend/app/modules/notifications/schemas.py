from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.notifications.models import (
    DeliveryStatus,
    NotificationCategory,
    NotificationChannel,
)


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    recipient_user_id: UUID
    channel: NotificationChannel
    category: NotificationCategory
    title: str
    body: str
    metadata_json: dict[str, Any]
    is_read: bool
    read_at: datetime | None
    delivery_status: DeliveryStatus
    created_at: datetime


class NotificationFeedOut(BaseModel):
    unread_count: int
    items: list[NotificationOut]


class WhatsAppLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    recipient_user_id: UUID | None
    recipient_phone: str
    category: NotificationCategory
    message_body: str
    provider_mode: str
    external_message_id: str | None
    delivery_status: DeliveryStatus
    error_detail: str | None
    metadata_json: dict[str, Any]
    created_at: datetime
