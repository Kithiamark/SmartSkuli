"""
Safaricom Daraja M-Pesa Adapter supporting BOTH Paybill (`CustomerPayBillOnline`)
and Buy Goods Till (`CustomerBuyGoodsOnline`), plus C2B Confirmation parsing and
zero-config local `sandbox_mock` execution.
"""

import base64
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import httpx

from app.core.config import get_settings
from app.core.encryption import decrypt_secret
from app.modules.finance.models import MpesaChannelType, MpesaMode, SchoolPaymentConfig

DARAJA_SANDBOX_BASE = "https://sandbox.safaricom.co.ke"
DARAJA_LIVE_BASE = "https://api.safaricom.co.ke"


def _normalize_mpesa_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D+", "", phone.strip())
    if digits.startswith("0") and len(digits) == 10:
        return f"254{digits[1:]}"
    if (digits.startswith("7") or digits.startswith("1")) and len(digits) == 9:
        return f"254{digits}"
    if digits.startswith("254") and len(digits) == 12:
        return digits
    return None


@dataclass(slots=True)
class StkPushResult:
    mode: str
    channel_type: str
    merchant_request_id: str
    checkout_request_id: str
    customer_message: str
    mock_receipt_number: str | None = None
    raw_response: dict[str, Any] | None = None


@dataclass(slots=True)
class ParsedMpesaCallback:
    is_success: bool
    result_code: int
    result_desc: str
    receipt_number: str | None
    amount: Decimal | None
    phone_number: str | None
    account_reference: str | None
    payer_name: str | None
    checkout_request_id: str | None
    raw_payload: dict[str, Any]


class DarajaMpesaAdapter:
    """Modular adapter for Safaricom M-Pesa Daraja STK Push & C2B Paybill/Till callbacks."""

    async def initiate_stk_push(
        self,
        *,
        config: SchoolPaymentConfig | None,
        phone: str,
        amount: Decimal,
        account_reference: str,
        transaction_desc: str,
    ) -> StkPushResult:
        normalized_phone = _normalize_mpesa_phone(phone)
        if not normalized_phone or not normalized_phone.startswith("254"):
            raise ValueError("M-Pesa phone number must be a valid Kenyan number (e.g. 0712345678)")

        settings = get_settings()
        mode = config.mpesa_mode if config else settings.mpesa_default_mode
        channel_type = config.mpesa_channel_type if config else MpesaChannelType.PAYBILL.value
        shortcode = (config.mpesa_shortcode if config else None) or "174379"
        party_b = (
            config.mpesa_till_number
            if (config and channel_type == MpesaChannelType.TILL.value and config.mpesa_till_number)
            else shortcode
        )
        tx_type = (
            "CustomerBuyGoodsOnline"
            if channel_type == MpesaChannelType.TILL.value
            else "CustomerPayBillOnline"
        )

        has_live_creds = bool(
            config
            and config.mpesa_consumer_key_enc
            and config.mpesa_consumer_secret_enc
            and config.mpesa_passkey_enc
        )
        if settings.is_production and (mode == MpesaMode.SANDBOX_MOCK.value or not has_live_creds):
            raise RuntimeError(
                "M-Pesa Daraja credentials are missing or set to sandbox_mock in production. "
                "Sandbox fallback is strictly disabled in production."
            )
        if mode == MpesaMode.SANDBOX_MOCK.value or not has_live_creds:
            req_suffix = uuid4().hex[:10].upper()
            checkout_id = f"ws_CO_MOCK_{req_suffix}"
            merchant_id = f"MOCK-MR-{req_suffix[:6]}"
            mock_receipt = f"SMK{req_suffix[:7]}"
            return StkPushResult(
                mode="sandbox_mock",
                channel_type=channel_type,
                merchant_request_id=merchant_id,
                checkout_request_id=checkout_id,
                customer_message=(
                    f"[Sandbox Mock] STK prompt simulated via {tx_type} "
                    f"(Shortcode {party_b}, Ref {account_reference})"
                ),
                mock_receipt_number=mock_receipt,
                raw_response={
                    "TransactionType": tx_type,
                    "BusinessShortCode": shortcode,
                    "PartyB": party_b,
                    "PhoneNumber": normalized_phone,
                    "Amount": int(round(float(amount))),
                    "AccountReference": account_reference[:12],
                    "CheckoutRequestID": checkout_id,
                },
            )

        assert config is not None
        consumer_key = decrypt_secret(config.mpesa_consumer_key_enc or "")
        consumer_secret = decrypt_secret(config.mpesa_consumer_secret_enc or "")
        passkey = decrypt_secret(config.mpesa_passkey_enc or "")
        base_url = DARAJA_LIVE_BASE if mode == MpesaMode.DARAJA_LIVE.value else DARAJA_SANDBOX_BASE
        timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        password = base64.b64encode(f"{shortcode}{passkey}{timestamp}".encode()).decode("utf-8")
        cb_base = get_settings().mpesa_callback_base_url.rstrip("/")
        callback_url = config.mpesa_callback_url or f"{cb_base}/api/v1/finance/webhooks/mpesa/stk"

        async with httpx.AsyncClient(timeout=15.0) as client:
            auth_resp = await client.get(
                f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
                auth=(consumer_key, consumer_secret),
            )
            auth_resp.raise_for_status()
            access_token = auth_resp.json()["access_token"]

            stk_payload = {
                "BusinessShortCode": shortcode,
                "Password": password,
                "Timestamp": timestamp,
                "TransactionType": tx_type,
                "Amount": int(round(float(amount))),
                "PartyA": normalized_phone,
                "PartyB": party_b,
                "PhoneNumber": normalized_phone,
                "CallBackURL": callback_url,
                "AccountReference": account_reference[:12],
                "TransactionDesc": transaction_desc[:40],
            }
            stk_resp = await client.post(
                f"{base_url}/mpesa/stkpush/v1/processrequest",
                headers={"Authorization": f"Bearer {access_token}"},
                json=stk_payload,
            )
            stk_resp.raise_for_status()
            data = stk_resp.json()

        return StkPushResult(
            mode=mode,
            channel_type=channel_type,
            merchant_request_id=data.get("MerchantRequestID", ""),
            checkout_request_id=data.get("CheckoutRequestID", ""),
            customer_message=data.get("CustomerMessage", "STK Push sent to phone"),
            raw_response=data,
        )

    @staticmethod
    def parse_stk_callback(payload: dict[str, Any]) -> ParsedMpesaCallback:
        stk = (payload.get("Body") or {}).get("stkCallback") or payload
        result_code = int(stk.get("ResultCode", -1))
        result_desc = str(stk.get("ResultDesc", ""))
        checkout_id = stk.get("CheckoutRequestID")
        items = ((stk.get("CallbackMetadata") or {}).get("Item")) or []
        meta = {item.get("Name"): item.get("Value") for item in items if isinstance(item, dict)}

        amt = Decimal(str(meta["Amount"])) if meta.get("Amount") is not None else None
        phone = str(meta["PhoneNumber"]) if meta.get("PhoneNumber") is not None else None
        receipt = str(meta["MpesaReceiptNumber"]) if meta.get("MpesaReceiptNumber") else None

        return ParsedMpesaCallback(
            is_success=result_code == 0,
            result_code=result_code,
            result_desc=result_desc,
            receipt_number=receipt,
            amount=amt,
            phone_number=phone,
            account_reference=None,
            payer_name=None,
            checkout_request_id=checkout_id,
            raw_payload=payload,
        )

    @staticmethod
    def parse_c2b_confirmation(payload: dict[str, Any]) -> ParsedMpesaCallback:
        trans_id = str(payload.get("TransID") or "").strip() or None
        raw_amount = payload.get("TransAmount")
        amount = Decimal(str(raw_amount)) if raw_amount is not None else None
        bill_ref = str(payload.get("BillRefNumber") or "").strip() or None
        msisdn = str(payload.get("MSISDN") or "").strip() or None
        name_parts = [
            str(payload.get(k) or "").strip() for k in ("FirstName", "MiddleName", "LastName")
        ]
        payer_name = " ".join(p for p in name_parts if p) or None

        return ParsedMpesaCallback(
            is_success=bool(trans_id and amount is not None and amount > 0),
            result_code=0 if trans_id else 1,
            result_desc="C2B Confirmation Received",
            receipt_number=trans_id,
            amount=amount,
            phone_number=msisdn,
            account_reference=bill_ref,
            payer_name=payer_name,
            checkout_request_id=None,
            raw_payload=payload,
        )
