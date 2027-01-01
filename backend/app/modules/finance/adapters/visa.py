"""
Modular Visa / Card Payment Adapter with zero-config local `sandbox_mock` mode
and live gateway hook configured via school_payment_configs / .env.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import uuid4

import httpx

from app.core.config import get_settings
from app.core.encryption import decrypt_secret
from app.modules.finance.models import SchoolPaymentConfig


@dataclass(slots=True)
class VisaChargeResult:
    mode: str
    approved: bool
    authorization_code: str
    transaction_reference: str
    card_brand: str
    card_last4: str
    raw_response: dict[str, Any]


class VisaCardAdapter:
    """Authorizes Visa/Mastercard tuition payments via configured gateway or local sandbox."""

    async def charge_card(
        self,
        *,
        config: SchoolPaymentConfig | None,
        amount: Decimal,
        card_last4: str,
        cardholder_name: str,
        currency: str = "KES",
        card_token: str | None = None,
    ) -> VisaChargeResult:
        cleaned_last4 = "".join(ch for ch in card_last4 if ch.isdigit())[-4:]
        if len(cleaned_last4) != 4:
            raise ValueError("Provide the last 4 digits of the Visa card")
        if amount <= 0:
            raise ValueError("Charge amount must be greater than zero")

        settings = get_settings()
        mode = config.visa_mode if config else settings.visa_gateway_mode
        has_live = bool(
            mode == "live_gateway"
            and settings.visa_gateway_url.strip()
            and config
            and config.visa_api_key_enc
        )

        if settings.is_production and not has_live:
            raise RuntimeError(
                "Visa live gateway credentials are missing or set to sandbox_mock in production. "
                "Sandbox fallback is strictly disabled in production."
            )

        if not has_live:
            ref = f"VISA-{uuid4().hex[:10].upper()}"
            auth_code = f"AUTH{uuid4().hex[:6].upper()}"
            return VisaChargeResult(
                mode="sandbox_mock",
                approved=True,
                authorization_code=auth_code,
                transaction_reference=ref,
                card_brand="VISA",
                card_last4=cleaned_last4,
                raw_response={
                    "provider": "visa_sandbox_mock",
                    "merchant_id": config.visa_merchant_id if config else "SMARTSKULI-SANDBOX",
                    "cardholder": cardholder_name,
                    "card_last4": cleaned_last4,
                    "amount": float(amount),
                    "currency": currency,
                    "authorization_code": auth_code,
                    "reference": ref,
                },
            )

        assert config is not None
        api_key = decrypt_secret(config.visa_api_key_enc or "")
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                settings.visa_gateway_url.strip(),
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "merchant_id": config.visa_merchant_id,
                    "amount": float(amount),
                    "currency": currency,
                    "card_token": card_token,
                    "cardholder_name": cardholder_name,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        return VisaChargeResult(
            mode="live_gateway",
            approved=bool(data.get("approved", True)),
            authorization_code=str(data.get("authorization_code", "")),
            transaction_reference=str(data.get("reference", f"VISA-{uuid4().hex[:8].upper()}")),
            card_brand=str(data.get("card_brand", "VISA")),
            card_last4=cleaned_last4,
            raw_response=data,
        )
