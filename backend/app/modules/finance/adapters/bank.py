"""Bank Transfer / EFT / RTGS / Slip Reference Validator & Reconciler."""

from dataclasses import dataclass
from datetime import date


@dataclass(slots=True)
class BankTransferVerification:
    normalized_reference: str
    bank_name: str
    value_date: date


class BankTransferReconciler:
    """Validates and normalizes Kenyan bank transfer / deposit slip references."""

    @staticmethod
    def verify_reference(
        *,
        slip_reference: str,
        bank_name: str | None = None,
        value_date: date | None = None,
    ) -> BankTransferVerification:
        cleaned = slip_reference.strip().upper().replace(" ", "")
        if len(cleaned) < 4:
            raise ValueError("Bank transfer / deposit slip reference must be at least 4 characters")
        return BankTransferVerification(
            normalized_reference=cleaned,
            bank_name=(bank_name.strip() if bank_name and bank_name.strip() else "Bank Transfer"),
            value_date=value_date or date.today(),
        )
