from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")


class MpesaMode(StrEnum):
    SANDBOX_MOCK = "sandbox_mock"
    DARAJA_SANDBOX = "daraja_sandbox"
    DARAJA_LIVE = "daraja_live"


class MpesaChannelType(StrEnum):
    PAYBILL = "paybill"
    TILL = "till"


class PaymentChannel(StrEnum):
    MPESA_PAYBILL = "mpesa_paybill"
    MPESA_TILL = "mpesa_till"
    BANK_TRANSFER = "bank_transfer"
    VISA_CARD = "visa_card"
    CASH = "cash"
    CHEQUE = "cheque"


class InvoiceStatus(StrEnum):
    UNPAID = "unpaid"
    PARTIAL = "partial"
    PAID = "paid"
    OVERDUE = "overdue"
    EXTENDED = "extended"


class InstallmentStatus(StrEnum):
    PENDING = "pending"
    PARTIAL = "partial"
    PAID = "paid"
    OVERDUE = "overdue"
    EXTENDED = "extended"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    UNMATCHED = "unmatched"
    FAILED = "failed"
    REVERSED = "reversed"


class LedgerEntryType(StrEnum):
    DEBIT_INVOICE = "debit_invoice"
    CREDIT_PAYMENT = "credit_payment"
    CREDIT_DISCOUNT = "credit_discount"
    DEBIT_ADJUSTMENT = "debit_adjustment"
    CREDIT_REVERSAL = "credit_reversal"


class FeeAdjustmentType(StrEnum):
    WAIVER = "waiver"
    REVERSAL = "reversal"


class FeeAdjustmentStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class SchoolPaymentConfig(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Per-school encrypted M-Pesa (Paybill/Till), Bank Transfer & Visa Card configuration."""

    __tablename__ = "school_payment_configs"
    __table_args__ = (UniqueConstraint("school_id", name="uq_school_payment_configs_school"),)

    # M-Pesa Daraja (Paybill or Buy Goods Till)
    mpesa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    mpesa_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default=MpesaMode.SANDBOX_MOCK.value
    )
    mpesa_channel_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MpesaChannelType.PAYBILL.value
    )
    mpesa_shortcode: Mapped[str | None] = mapped_column(String(24), nullable=True)
    mpesa_till_number: Mapped[str | None] = mapped_column(String(24), nullable=True)
    mpesa_account_prefix: Mapped[str | None] = mapped_column(String(24), nullable=True)
    mpesa_consumer_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mpesa_consumer_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mpesa_passkey_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mpesa_callback_url: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Bank Transfer details
    bank_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_branch: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_account_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    bank_account_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bank_paybill_or_swift: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # Visa / Card Gateway
    visa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    visa_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="sandbox_mock")
    visa_merchant_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    visa_api_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeeStructure(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Itemized vote-head fee schedule per Term, Grade Level (optional) & Boarding/Day status."""

    __tablename__ = "fee_structures"

    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    term_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    grade_level_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("grade_levels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    boarding_status: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class StudentFeeInvoice(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Unified termly invoice consolidating Tuition, Boarding/Day charges & Transport fees."""

    __tablename__ = "student_fee_invoices"
    __table_args__ = (
        UniqueConstraint("school_id", "student_id", "term_id", name="uq_student_fee_invoice_term"),
        UniqueConstraint("school_id", "invoice_number", name="uq_student_fee_invoice_number"),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    term_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False)
    tuition_and_core_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    boarding_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    transport_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    other_charges_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_billed: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    extended_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    extension_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    extension_approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=InvoiceStatus.UNPAID.value, index=True
    )
    line_items_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    installments: Mapped[list["FeeInstallmentPlan"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="FeeInstallmentPlan.installment_number.asc()",
    )


class FeeInstallmentPlan(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Scheduled installment milestone on a student's termly invoice, with Bursar grace dates."""

    __tablename__ = "fee_installment_plans"

    invoice_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_fee_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    amount_due: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    extended_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=InstallmentStatus.PENDING.value
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    invoice: Mapped[StudentFeeInvoice] = relationship(back_populates="installments")


class FeePayment(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Multi-channel fee receipt (M-Pesa Paybill/Till, Bank Transfer, Visa Card, Cash)."""

    __tablename__ = "fee_payments"
    __table_args__ = (
        UniqueConstraint("school_id", "receipt_number", name="uq_fee_payments_receipt"),
        UniqueConstraint("school_id", "external_reference", name="uq_fee_payments_external_ref"),
    )

    student_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    invoice_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_fee_invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    receipt_number: Mapped[str] = mapped_column(String(40), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KES")
    external_reference: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    checkout_request_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    payer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payer_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    account_reference: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PaymentStatus.COMPLETED.value, index=True
    )
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reconciled_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_payload_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeeLedgerEntry(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Immutable per-student financial audit ledger tracking every debit and credit."""

    __tablename__ = "fee_ledger_entries"

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invoice_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_fee_invoices.id", ondelete="SET NULL"),
        nullable=True,
    )
    payment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fee_payments.id", ondelete="SET NULL"),
        nullable=True,
    )
    entry_type: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    debit_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    credit_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    running_balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class FeeAdjustmentRequest(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Dual-control approval workflow for Bursar fee waivers & payment reversals.
    Bursar initiates a request; ONLY the Principal/Headmaster can approve or reject it
    before any invoice balance or payment status changes.
    """

    __tablename__ = "fee_adjustment_requests"

    request_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invoice_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_fee_invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fee_payments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FeeAdjustmentStatus.PENDING.value, index=True
    )
    requested_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
