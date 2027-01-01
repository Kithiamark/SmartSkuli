"""
Modular WhatsApp Business Cloud API adapter with local `sandbox_mock` fallback.

Phone formatting strictly follows Meta WhatsApp Business Cloud API E.164 rules:
digits only with country code prefix (e.g. `254712345678`, never `+254...`).
"""

import logging
import re
from uuid import uuid4

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.notifications.models import (
    DeliveryStatus,
    NotificationChannel,
    WhatsAppMessageLog,
)
from app.modules.notifications.providers import NotificationMessage

logger = logging.getLogger("smartskuli.whatsapp")


def normalize_whatsapp_e164(phone: str | None) -> str | None:
    """
    Convert Kenyan or international phone strings into Meta Cloud API E.164 digits-only format.
    Examples:
        `0712 345 678` -> `254712345678`
        `+254712345678` -> `254712345678`
        `0110-123-456` -> `254110123456`
    """
    if not phone:
        return None
    digits = re.sub(r"\D+", "", phone.strip())
    if not digits:
        return None
    if digits.startswith("0") and len(digits) == 10:
        return f"254{digits[1:]}"
    if digits.startswith("7") and len(digits) == 9:
        return f"254{digits}"
    if digits.startswith("1") and len(digits) == 9:
        return f"254{digits}"
    if len(digits) < 9 or len(digits) > 15:
        return None
    return digits


class WhatsAppNotificationProvider:
    """
    Sends WhatsApp notices via Meta WhatsApp Cloud API when configured, or records
    a realistic `sandbox_mock` delivery in `whatsapp_logs` for zero-config local testing.
    """

    channel = NotificationChannel.WHATSAPP

    async def deliver(self, db: AsyncSession, message: NotificationMessage) -> DeliveryStatus:
        settings = get_settings()
        normalized_phone = normalize_whatsapp_e164(message.recipient_phone)
        body_text = f"*{message.title}*\n{message.body}"

        if not normalized_phone:
            db.add(
                WhatsAppMessageLog(
                    school_id=message.school_id,
                    recipient_user_id=message.recipient_user_id,
                    recipient_phone=(message.recipient_phone or "missing")[:32],
                    category=message.category.value,
                    message_body=body_text,
                    provider_mode=settings.whatsapp_provider_mode,
                    delivery_status=DeliveryStatus.FAILED.value,
                    error_detail="Missing or invalid E.164 recipient phone number",
                    metadata_json=message.metadata,
                )
            )
            await db.flush()
            return DeliveryStatus.FAILED

        use_live = (
            settings.whatsapp_provider_mode.lower() == "meta_cloud"
            and bool(settings.whatsapp_phone_number_id.strip())
            and bool(settings.whatsapp_access_token.strip())
        )

        if not use_live:
            mock_id = f"wamid.sandbox.{uuid4().hex[:16]}"
            logger.info(
                "[WHATSAPP:SANDBOX:%s] to=%s id=%s title=%r",
                message.category.value,
                normalized_phone,
                mock_id,
                message.title,
            )
            db.add(
                WhatsAppMessageLog(
                    school_id=message.school_id,
                    recipient_user_id=message.recipient_user_id,
                    recipient_phone=normalized_phone,
                    category=message.category.value,
                    message_body=body_text,
                    provider_mode="sandbox_mock",
                    external_message_id=mock_id,
                    delivery_status=DeliveryStatus.DELIVERED.value,
                    metadata_json=message.metadata,
                )
            )
            await db.flush()
            return DeliveryStatus.DELIVERED

        # Live Meta WhatsApp Business Cloud API dispatch
        url = (
            f"https://graph.facebook.com/{settings.whatsapp_api_version}/"
            f"{settings.whatsapp_phone_number_id.strip()}/messages"
        )
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": normalized_phone,
            "type": "text",
            "text": {"preview_url": False, "body": body_text[:4000]},
        }
        headers = {
            "Authorization": f"Bearer {settings.whatsapp_access_token.strip()}",
            "Content-Type": "application/json",
        }
        external_id: str | None = None
        err_detail: str | None = None
        status_out = DeliveryStatus.DELIVERED
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code < 300:
                data = resp.json()
                msgs = data.get("messages") or []
                external_id = msgs[0].get("id") if msgs else None
            else:
                status_out = DeliveryStatus.FAILED
                err_detail = f"HTTP {resp.status_code}: {resp.text[:300]}"
        except Exception as exc:
            status_out = DeliveryStatus.FAILED
            err_detail = str(exc)[:300]

        db.add(
            WhatsAppMessageLog(
                school_id=message.school_id,
                recipient_user_id=message.recipient_user_id,
                recipient_phone=normalized_phone,
                category=message.category.value,
                message_body=body_text,
                provider_mode="meta_cloud",
                external_message_id=external_id,
                delivery_status=status_out.value,
                error_detail=err_detail,
                metadata_json=message.metadata,
            )
        )
        await db.flush()
        return status_out
