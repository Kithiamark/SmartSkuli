from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.finance.models import (
    FeeAdjustmentStatus,
    FeeAdjustmentType,
    InstallmentStatus,
    InvoiceStatus,
    MpesaChannelType,
    MpesaMode,
    PaymentChannel,
    PaymentStatus,
)


class PaymentConfigUpsert(BaseModel):
    mpesa_enabled: bool = True
    mpesa_mode: MpesaMode = MpesaMode.SANDBOX_MOCK
    mpesa_channel_type: MpesaChannelType = MpesaChannelType.PAYBILL
    mpesa_shortcode: str | None = Field(default=None, max_length=24)
    mpesa_till_number: str | None = Field(default=None, max_length=24)
    mpesa_account_prefix: str | None = Field(default=None, max_length=24)
    mpesa_consumer_key: str | None = None
    mpesa_consumer_secret: str | None = None
    mpesa_passkey: str | None = None
    mpesa_callback_url: str | None = Field(default=None, max_length=300)

    bank_enabled: bool = True
    bank_name: str | None = Field(default=None, max_length=120)
    bank_branch: str | None = Field(default=None, max_length=120)
    bank_account_name: str | None = Field(default=None, max_length=160)
    bank_account_number: str | None = Field(default=None, max_length=64)
    bank_paybill_or_swift: str | None = Field(default=None, max_length=40)

    visa_enabled: bool = True
    visa_mode: str = Field(default="sandbox_mock", pattern="^(sandbox_mock|live_gateway)$")
    visa_merchant_id: str | None = Field(default=None, max_length=80)
    visa_api_key: str | None = None


class PaymentConfigOut(BaseModel):
    mpesa_enabled: bool
    mpesa_mode: MpesaMode
    mpesa_channel_type: MpesaChannelType
    mpesa_shortcode: str | None = None
    mpesa_till_number: str | None = None
    mpesa_account_prefix: str | None = None
    mpesa_callback_url: str | None = None
    has_mpesa_credentials: bool = False

    bank_enabled: bool
    bank_name: str | None = None
    bank_branch: str | None = None
    bank_account_name: str | None = None
    bank_account_number: str | None = None
    bank_paybill_or_swift: str | None = None

    visa_enabled: bool
    visa_mode: str
    visa_merchant_id: str | None = None
    has_visa_credentials: bool = False


class FeeVoteHeadItem(BaseModel):
    vote_head: str = Field(min_length=2, max_length=120)
    amount: float = Field(ge=0)
    category: str = Field(
        default="tuition", pattern="^(tuition|boarding|activity|exam|transport|other)$"
    )


class FeeStructureCreate(BaseModel):
    term_id: UUID
    grade_level_id: UUID | None = None
    name: str = Field(min_length=2, max_length=140)
    boarding_status: str = Field(default="all", pattern="^(all|day|boarding)$")
    items: list[FeeVoteHeadItem] = Field(min_length=1)
    due_date: date | None = None


class FeeStructureOut(BaseModel):
    id: UUID
    academic_year_id: UUID
    term_id: UUID
    term_name: str
    grade_level_id: UUID | None = None
    grade_name: str | None = None
    name: str
    boarding_status: str
    items: list[FeeVoteHeadItem]
    total_amount: float
    due_date: date | None = None
    is_active: bool


class GenerateTermInvoicesRequest(BaseModel):
    term_id: UUID
    grade_level_id: UUID | None = None
    student_id: UUID | None = None
    include_transport: bool = True
    due_date: date | None = None


class GenerateTermInvoicesResult(BaseModel):
    invoices_created: int
    skipped_existing: int
    total_billed_amount: float
    transport_included_count: int


class InstallmentItemInput(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    amount_due: float = Field(gt=0)
    due_date: date
    notes: str | None = Field(default=None, max_length=255)


class CreateInstallmentPlanRequest(BaseModel):
    installments: list[InstallmentItemInput] = Field(min_length=1)


class ExtendDueDateRequest(BaseModel):
    extended_due_date: date
    reason: str = Field(min_length=3, max_length=500)
    notify_guardian: bool = True


class FeeInstallmentOut(BaseModel):
    id: UUID
    invoice_id: UUID
    installment_number: int
    label: str
    amount_due: float
    amount_paid: float
    due_date: date
    extended_due_date: date | None = None
    status: InstallmentStatus
    notes: str | None = None


class StudentFeeInvoiceOut(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    boarding_status: str
    stream_label: str | None = None
    academic_year_id: UUID
    term_id: UUID
    term_name: str
    invoice_number: str
    tuition_and_core_amount: float
    boarding_amount: float
    transport_amount: float
    other_charges_amount: float
    discount_amount: float
    total_billed: float
    total_paid: float
    balance: float
    due_date: date | None = None
    extended_due_date: date | None = None
    extension_reason: str | None = None
    status: InvoiceStatus
    line_items: list[dict[str, Any]]
    installments: list[FeeInstallmentOut] = Field(default_factory=list)
    created_at: datetime


class ManualPaymentCreate(BaseModel):
    student_id: UUID
    invoice_id: UUID | None = None
    channel: PaymentChannel
    amount: float = Field(gt=0)
    external_reference: str | None = Field(default=None, max_length=80)
    bank_name: str | None = Field(default=None, max_length=120)
    payer_name: str | None = Field(default=None, max_length=120)
    payer_phone: str | None = Field(default=None, max_length=32)
    paid_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class MpesaStkInitiateRequest(BaseModel):
    student_id: UUID
    invoice_id: UUID | None = None
    phone: str = Field(min_length=9, max_length=24)
    amount: float = Field(gt=0)
    payer_name: str | None = Field(default=None, max_length=120)
    auto_complete_mock: bool = True


class VisaPaymentRequest(BaseModel):
    student_id: UUID
    invoice_id: UUID | None = None
    amount: float = Field(gt=0)
    cardholder_name: str = Field(min_length=2, max_length=120)
    card_last4: str = Field(min_length=4, max_length=19)
    card_token: str | None = None


class ReconcilePaymentRequest(BaseModel):
    student_id: UUID
    invoice_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=500)


class FeePaymentOut(BaseModel):
    id: UUID
    student_id: UUID | None = None
    student_name: str | None = None
    admission_number: str | None = None
    invoice_id: UUID | None = None
    invoice_number: str | None = None
    receipt_number: str
    channel: PaymentChannel
    amount: float
    currency: str
    external_reference: str | None = None
    checkout_request_id: str | None = None
    payer_name: str | None = None
    payer_phone: str | None = None
    account_reference: str | None = None
    status: PaymentStatus
    paid_at: datetime
    notes: str | None = None


class FeeLedgerEntryOut(BaseModel):
    id: UUID
    entry_type: str
    description: str
    debit_amount: float
    credit_amount: float
    running_balance: float
    occurred_at: datetime


class StudentFinancialStatementOut(BaseModel):
    student_id: UUID
    student_name: str
    admission_number: str
    boarding_status: str
    total_billed: float
    total_paid: float
    total_balance: float
    invoices: list[StudentFeeInvoiceOut]
    payments: list[FeePaymentOut]
    ledger: list[FeeLedgerEntryOut]
    payment_instructions: PaymentConfigOut


class FinanceSummaryOut(BaseModel):
    total_billed: float
    total_collected: float
    total_arrears: float
    collection_rate_percent: float
    invoices_count: int
    overdue_count: int
    extended_count: int
    unmatched_payments_count: int
    by_channel: dict[str, float]


class FeeAdjustmentRequestCreate(BaseModel):
    request_type: FeeAdjustmentType
    student_id: UUID
    invoice_id: UUID | None = None
    payment_id: UUID | None = None
    amount: float = Field(gt=0)
    reason: str = Field(min_length=5, max_length=1000)


class FeeAdjustmentReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    review_notes: str | None = Field(default=None, max_length=1000)


class FeeAdjustmentRequestOut(BaseModel):
    id: UUID
    request_type: FeeAdjustmentType
    student_id: UUID
    student_name: str
    admission_number: str
    invoice_id: UUID | None = None
    invoice_number: str | None = None
    payment_id: UUID | None = None
    receipt_number: str | None = None
    amount: float
    reason: str
    status: FeeAdjustmentStatus
    requested_by_name: str | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    created_at: datetime
