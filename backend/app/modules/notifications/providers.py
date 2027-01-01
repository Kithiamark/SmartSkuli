"""
Pluggable Notification Provider Interface.

Adding Africa's Talking SMS, WhatsApp Cloud API, or Web Push (VAPID) later requires only
implementing `NotificationProvider` and registering it in `NotificationRouter`—zero changes
to Timetables, Discipline, Finance, or Library callers.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notifications.models import (
    DeliveryStatus,
    Notification,
    NotificationCategory,
    NotificationChannel,
)

logger = logging.getLogger("smartskuli.notifications")


@dataclass(slots=True)
class NotificationMessage:
    school_id: UUID
    recipient_user_id: UUID
    category: NotificationCategory
    title: str
    body: str
    metadata: dict[str, Any] = field(default_factory=dict)
    recipient_email: str | None = None
    recipient_phone: str | None = None


class NotificationProvider(Protocol):
    channel: NotificationChannel

    async def deliver(self, db: AsyncSession, message: NotificationMessage) -> DeliveryStatus: ...


class InAppNotificationProvider:
    """Persists notifications to PostgreSQL so users see them in the SmartSkuli top-bar bell."""

    channel = NotificationChannel.IN_APP

    async def deliver(self, db: AsyncSession, message: NotificationMessage) -> DeliveryStatus:
        db.add(
            Notification(
                school_id=message.school_id,
                recipient_user_id=message.recipient_user_id,
                channel=self.channel.value,
                category=message.category.value,
                title=message.title[:160],
                body=message.body,
                metadata_json=message.metadata,
                is_read=False,
                delivery_status=DeliveryStatus.DELIVERED.value,
            )
        )
        await db.flush()
        return DeliveryStatus.DELIVERED


class DevEmailNotificationProvider:
    """
    Placeholder email provider that logs outbound emails cleanly in dev.
    Swap with SMTP / Resend / Postmark provider in production without changing callers.
    """

    channel = NotificationChannel.EMAIL

    async def deliver(self, db: AsyncSession, message: NotificationMessage) -> DeliveryStatus:
        if not message.recipient_email:
            return DeliveryStatus.FAILED
        logger.info(
            "[EMAIL:%s] to=%s subject=%r",
            message.category.value,
            message.recipient_email,
            message.title,
        )
        return DeliveryStatus.DELIVERED


class NotificationDispatcher:
    """Routes a single domain event to one or more configured delivery providers."""

    def __init__(self, providers: list[NotificationProvider] | None = None) -> None:
        from app.modules.notifications.whatsapp import WhatsAppNotificationProvider

        default_providers: list[NotificationProvider] = [
            InAppNotificationProvider(),
            DevEmailNotificationProvider(),
            WhatsAppNotificationProvider(),
        ]
        self._providers: dict[NotificationChannel, NotificationProvider] = {
            p.channel: p for p in (providers or default_providers)
        }

    async def send(
        self,
        db: AsyncSession,
        message: NotificationMessage,
        channels: tuple[NotificationChannel, ...] = (NotificationChannel.IN_APP,),
    ) -> dict[NotificationChannel, DeliveryStatus]:
        results: dict[NotificationChannel, DeliveryStatus] = {}
        for channel in channels:
            provider = self._providers.get(channel)
            if provider is None:
                results[channel] = DeliveryStatus.FAILED
                continue
            results[channel] = await provider.deliver(db, message)
        return results


notification_dispatcher = NotificationDispatcher()
