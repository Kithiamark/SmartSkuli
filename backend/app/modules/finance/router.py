from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    FINANCE_ROLES,
    TenantContext,
    require_headmaster_only,
    require_school_roles,
)
from app.core.rbac import SchoolRole
from app.modules.finance.models import (
    FeeAdjustmentStatus,
    InvoiceStatus,
    PaymentChannel,
    PaymentStatus,
)
from app.modules.finance.schemas import (
    CreateInstallmentPlanRequest,
    ExtendDueDateRequest,
    FeeAdjustmentRequestCreate,
    FeeAdjustmentRequestOut,
    FeeAdjustmentReviewRequest,
    FeePaymentOut,
    FeeStructureCreate,
    FeeStructureOut,
    FinanceSummaryOut,
    GenerateTermInvoicesRequest,
    GenerateTermInvoicesResult,
    ManualPaymentCreate,
    MpesaStkInitiateRequest,
    PaymentConfigOut,
    PaymentConfigUpsert,
    ReconcilePaymentRequest,
    StudentFeeInvoiceOut,
    StudentFinancialStatementOut,
    VisaPaymentRequest,
)
from app.modules.finance.service import (
    create_fee_adjustment_request,
    create_fee_structure,
    create_installment_plan,
    delete_fee_structure,
    extend_invoice_due_date,
    generate_term_invoices,
    get_finance_summary,
    get_payment_config,
    get_student_financial_statement,
    handle_mpesa_c2b_confirmation,
    initiate_mpesa_stk_payment,
    list_fee_adjustment_requests,
    list_fee_structures,
    list_invoices,
    list_payments,
    process_visa_payment,
    reconcile_unmatched_payment,
    record_manual_payment,
    review_fee_adjustment_request,
    upsert_payment_config,
)

router = APIRouter(prefix="/finance", tags=["Bursar Finance, M-Pesa, Bank & Visa (Tenant-Scoped)"])

BursarOrAdmin = Annotated[TenantContext, Depends(require_school_roles(*FINANCE_ROLES))]
HeadmasterOnly = Annotated[TenantContext, Depends(require_headmaster_only())]
BursarOrGuardian = Annotated[
    TenantContext,
    Depends(require_school_roles(*FINANCE_ROLES, SchoolRole.GUARDIAN)),
]


@router.get("/summary", response_model=FinanceSummaryOut)
async def fetch_finance_summary(
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    term_id: Annotated[UUID | None, Query()] = None,
) -> FinanceSummaryOut:
    """Real-time Bursar dashboard: billed, collected, arrears, channels & unmatched counts."""
    return await get_finance_summary(db, ctx.school.id, term_id=term_id)


@router.get("/payment-config", response_model=PaymentConfigOut)
async def fetch_payment_config(
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PaymentConfigOut:
    """Get school M-Pesa Paybill/Till, Bank Transfer & Visa payment setup (secrets masked)."""
    return await get_payment_config(db, ctx.school.id)


@router.put("/payment-config", response_model=PaymentConfigOut)
async def save_payment_config(
    payload: PaymentConfigUpsert,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PaymentConfigOut:
    """Configure per-school M-Pesa Daraja (Paybill/Till), Bank & Visa credentials (encrypted)."""
    return await upsert_payment_config(db, ctx.school.id, payload)


@router.get("/fee-structures", response_model=list[FeeStructureOut])
async def get_fee_structures(
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
    term_id: Annotated[UUID | None, Query()] = None,
) -> list[FeeStructureOut]:
    return await list_fee_structures(db, ctx.school.id, term_id=term_id)


@router.post("/fee-structures", response_model=FeeStructureOut, status_code=status.HTTP_201_CREATED)
async def add_fee_structure(
    payload: FeeStructureCreate,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeeStructureOut:
    return await create_fee_structure(db, ctx.school.id, payload)


@router.delete("/fee-structures/{structure_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_fee_structure(
    structure_id: UUID,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_fee_structure(db, ctx.school.id, structure_id)


@router.post("/invoices/generate-term", response_model=GenerateTermInvoicesResult)
async def bulk_generate_invoices(
    payload: GenerateTermInvoicesRequest,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GenerateTermInvoicesResult:
    """Unified term billing: consolidates Tuition + Boarding/Day + active Transport route fees."""
    return await generate_term_invoices(db, ctx, payload)


@router.get("/invoices", response_model=list[StudentFeeInvoiceOut])
async def get_invoices(
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
    term_id: Annotated[UUID | None, Query()] = None,
    student_id: Annotated[UUID | None, Query()] = None,
    invoice_status: Annotated[InvoiceStatus | None, Query(alias="status")] = None,
    arrears_only: Annotated[bool, Query()] = False,
) -> list[StudentFeeInvoiceOut]:
    """List student fee invoices & real-time balances (guardians see only linked children)."""
    return await list_invoices(
        db,
        ctx,
        term_id=term_id,
        student_id=student_id,
        invoice_status=invoice_status,
        arrears_only=arrears_only,
    )


@router.post("/invoices/{invoice_id}/installments", response_model=StudentFeeInvoiceOut)
async def set_invoice_installments(
    invoice_id: UUID,
    payload: CreateInstallmentPlanRequest,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentFeeInvoiceOut:
    """Create or replace scheduled installment milestones on a student's fee invoice."""
    return await create_installment_plan(db, ctx, invoice_id, payload)


@router.patch("/invoices/{invoice_id}/extend", response_model=StudentFeeInvoiceOut)
async def approve_payment_extension(
    invoice_id: UUID,
    payload: ExtendDueDateRequest,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentFeeInvoiceOut:
    """Approve an extended payment period (custom grace deadline) with parent WhatsApp notice."""
    return await extend_invoice_due_date(db, ctx, invoice_id, payload)


@router.get("/payments", response_model=list[FeePaymentOut])
async def get_payments(
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
    payment_status: Annotated[PaymentStatus | None, Query(alias="status")] = None,
    channel: Annotated[PaymentChannel | None, Query()] = None,
    student_id: Annotated[UUID | None, Query()] = None,
) -> list[FeePaymentOut]:
    return await list_payments(
        db, ctx, payment_status=payment_status, channel=channel, student_id=student_id
    )


@router.post("/payments/manual", response_model=FeePaymentOut, status_code=status.HTTP_201_CREATED)
async def create_manual_payment(
    payload: ManualPaymentCreate,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeePaymentOut:
    """Record a Bank Transfer, M-Pesa slip, Cash, or Cheque fee payment and issue receipt."""
    return await record_manual_payment(db, ctx, payload)


@router.post(
    "/payments/mpesa-stk", response_model=FeePaymentOut, status_code=status.HTTP_201_CREATED
)
async def pay_via_mpesa_stk(
    payload: MpesaStkInitiateRequest,
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeePaymentOut:
    """Initiate M-Pesa STK Push (Paybill or Till) via Daraja adapter or local sandbox mock."""
    return await initiate_mpesa_stk_payment(db, ctx, payload)


@router.post("/payments/visa", response_model=FeePaymentOut, status_code=status.HTTP_201_CREATED)
async def pay_via_visa(
    payload: VisaPaymentRequest,
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeePaymentOut:
    """Process Visa card fee payment via Visa adapter (sandbox mock or live gateway)."""
    return await process_visa_payment(db, ctx, payload)


@router.post("/webhooks/mpesa/c2b")
async def mpesa_c2b_confirmation(
    payload: dict[str, Any],
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """
    Safaricom Daraja C2B Confirmation endpoint / simulator.
    Idempotent on `TransID`; auto-credits matched Admission Numbers or queues `unmatched`.
    """
    return await handle_mpesa_c2b_confirmation(db, ctx, payload)


@router.post("/payments/{payment_id}/reconcile", response_model=FeePaymentOut)
async def reconcile_payment(
    payment_id: UUID,
    payload: ReconcilePaymentRequest,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeePaymentOut:
    """Match an unmatched M-Pesa/Bank deposit to a learner and credit their fee ledger."""
    return await reconcile_unmatched_payment(db, ctx, payment_id, payload)


@router.get("/students/{student_id}/statement", response_model=StudentFinancialStatementOut)
async def fetch_student_statement(
    student_id: UUID,
    ctx: BursarOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentFinancialStatementOut:
    """Full student fee statement, running ledger, and payment instructions (guardian-scoped)."""
    return await get_student_financial_statement(db, ctx, student_id)


@router.get("/adjustments", response_model=list[FeeAdjustmentRequestOut])
async def get_fee_adjustments(
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    adj_status: Annotated[FeeAdjustmentStatus | None, Query(alias="status")] = None,
) -> list[FeeAdjustmentRequestOut]:
    """List Bursar fee waiver and payment reversal requests (pending, approved, rejected)."""
    return await list_fee_adjustment_requests(db, ctx.school.id, adj_status=adj_status)


@router.post(
    "/adjustments",
    response_model=FeeAdjustmentRequestOut,
    status_code=status.HTTP_201_CREATED,
)
async def request_fee_adjustment(
    payload: FeeAdjustmentRequestCreate,
    ctx: BursarOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeeAdjustmentRequestOut:
    """Submit a fee waiver or payment reversal request for Principal approval."""
    return await create_fee_adjustment_request(db, ctx, payload)


@router.patch("/adjustments/{request_id}/review", response_model=FeeAdjustmentRequestOut)
async def principal_review_fee_adjustment(
    request_id: UUID,
    payload: FeeAdjustmentReviewRequest,
    ctx: HeadmasterOnly,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FeeAdjustmentRequestOut:
    """Exclusively Principal / Headmaster: approve or reject Bursar waivers & reversals."""
    return await review_fee_adjustment_request(db, ctx, request_id, payload)
