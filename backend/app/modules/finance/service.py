from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.dependencies import TenantContext
from app.core.encryption import encrypt_secret
from app.core.rbac import SchoolRole
from app.modules.academics.models import GradeLevel, Stream, Term
from app.modules.auth.models import SchoolMembership, User
from app.modules.finance.adapters.bank import BankTransferReconciler
from app.modules.finance.adapters.mpesa import DarajaMpesaAdapter
from app.modules.finance.adapters.visa import VisaCardAdapter
from app.modules.finance.models import (
    FeeAdjustmentRequest,
    FeeAdjustmentStatus,
    FeeAdjustmentType,
    FeeInstallmentPlan,
    FeeLedgerEntry,
    FeePayment,
    FeeStructure,
    InstallmentStatus,
    InvoiceStatus,
    LedgerEntryType,
    MpesaChannelType,
    MpesaMode,
    PaymentChannel,
    PaymentStatus,
    SchoolPaymentConfig,
    StudentFeeInvoice,
)
from app.modules.finance.schemas import (
    CreateInstallmentPlanRequest,
    ExtendDueDateRequest,
    FeeAdjustmentRequestCreate,
    FeeAdjustmentRequestOut,
    FeeAdjustmentReviewRequest,
    FeeInstallmentOut,
    FeeLedgerEntryOut,
    FeePaymentOut,
    FeeStructureCreate,
    FeeStructureOut,
    FeeVoteHeadItem,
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
from app.modules.notifications.models import NotificationCategory, NotificationChannel
from app.modules.notifications.providers import NotificationMessage, notification_dispatcher
from app.modules.public_site.models import SystemAuditLog
from app.modules.students.models import (
    EnrollmentStatus,
    Student,
    StudentEnrollment,
    StudentGuardian,
    StudentStatus,
)
from app.modules.students.service import assert_can_view_student
from app.modules.transport.models import (
    StudentTransportAssignment,
    TransportRoute,
    TransportStop,
)

mpesa_adapter = DarajaMpesaAdapter()
visa_adapter = VisaCardAdapter()
bank_reconciler = BankTransferReconciler()


def _to_decimal(val: float | Decimal) -> Decimal:
    return Decimal(str(round(float(val), 2)))


async def _notify_guardians_finance(
    db: AsyncSession,
    *,
    school_id: UUID,
    student_id: UUID,
    title: str,
    body: str,
    metadata: dict[str, Any],
) -> None:
    guardians = list(
        (
            await db.execute(
                select(User)
                .select_from(User)
                .join(SchoolMembership, SchoolMembership.user_id == User.id)
                .join(
                    StudentGuardian,
                    StudentGuardian.guardian_membership_id == SchoolMembership.id,
                )
                .where(
                    StudentGuardian.school_id == school_id,
                    StudentGuardian.student_id == student_id,
                    StudentGuardian.receives_notifications.is_(True),
                    SchoolMembership.is_active.is_(True),
                    User.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for g in guardians:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=school_id,
                recipient_user_id=g.id,
                category=NotificationCategory.FEE_RECEIPT,
                title=title,
                body=body,
                metadata=metadata,
                recipient_email=g.email,
                recipient_phone=g.phone,
            ),
            channels=(NotificationChannel.IN_APP, NotificationChannel.WHATSAPP),
        )


def _config_to_out(cfg: SchoolPaymentConfig | None) -> PaymentConfigOut:
    if cfg is None:
        return PaymentConfigOut(
            mpesa_enabled=True,
            mpesa_mode=MpesaMode.SANDBOX_MOCK,
            mpesa_channel_type=MpesaChannelType.PAYBILL,
            mpesa_shortcode="174379",
            bank_enabled=True,
            visa_enabled=True,
            visa_mode="sandbox_mock",
        )
    return PaymentConfigOut(
        mpesa_enabled=cfg.mpesa_enabled,
        mpesa_mode=MpesaMode(cfg.mpesa_mode),
        mpesa_channel_type=MpesaChannelType(cfg.mpesa_channel_type),
        mpesa_shortcode=cfg.mpesa_shortcode,
        mpesa_till_number=cfg.mpesa_till_number,
        mpesa_account_prefix=cfg.mpesa_account_prefix,
        mpesa_callback_url=cfg.mpesa_callback_url,
        has_mpesa_credentials=bool(
            cfg.mpesa_consumer_key_enc and cfg.mpesa_consumer_secret_enc and cfg.mpesa_passkey_enc
        ),
        bank_enabled=cfg.bank_enabled,
        bank_name=cfg.bank_name,
        bank_branch=cfg.bank_branch,
        bank_account_name=cfg.bank_account_name,
        bank_account_number=cfg.bank_account_number,
        bank_paybill_or_swift=cfg.bank_paybill_or_swift,
        visa_enabled=cfg.visa_enabled,
        visa_mode=cfg.visa_mode,
        visa_merchant_id=cfg.visa_merchant_id,
        has_visa_credentials=bool(cfg.visa_api_key_enc),
    )


async def get_payment_config(db: AsyncSession, school_id: UUID) -> PaymentConfigOut:
    cfg = (
        await db.execute(
            select(SchoolPaymentConfig).where(SchoolPaymentConfig.school_id == school_id)
        )
    ).scalar_one_or_none()
    return _config_to_out(cfg)


async def upsert_payment_config(
    db: AsyncSession, school_id: UUID, payload: PaymentConfigUpsert
) -> PaymentConfigOut:
    if get_settings().is_production:
        if payload.mpesa_enabled and payload.mpesa_mode == MpesaMode.SANDBOX_MOCK:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="M-Pesa 'sandbox_mock' mode is forbidden in production",
            )
        if payload.visa_enabled and payload.visa_mode == "sandbox_mock":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Visa 'sandbox_mock' mode is forbidden in production",
            )
    cfg = (
        await db.execute(
            select(SchoolPaymentConfig).where(SchoolPaymentConfig.school_id == school_id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = SchoolPaymentConfig(school_id=school_id)
        db.add(cfg)

    cfg.mpesa_enabled = payload.mpesa_enabled
    cfg.mpesa_mode = payload.mpesa_mode.value
    cfg.mpesa_channel_type = payload.mpesa_channel_type.value
    cfg.mpesa_shortcode = payload.mpesa_shortcode.strip() if payload.mpesa_shortcode else None
    cfg.mpesa_till_number = payload.mpesa_till_number.strip() if payload.mpesa_till_number else None
    cfg.mpesa_account_prefix = (
        payload.mpesa_account_prefix.strip() if payload.mpesa_account_prefix else None
    )
    cfg.mpesa_callback_url = (
        payload.mpesa_callback_url.strip() if payload.mpesa_callback_url else None
    )
    if payload.mpesa_consumer_key and payload.mpesa_consumer_key.strip():
        cfg.mpesa_consumer_key_enc = encrypt_secret(payload.mpesa_consumer_key.strip())
    if payload.mpesa_consumer_secret and payload.mpesa_consumer_secret.strip():
        cfg.mpesa_consumer_secret_enc = encrypt_secret(payload.mpesa_consumer_secret.strip())
    if payload.mpesa_passkey and payload.mpesa_passkey.strip():
        cfg.mpesa_passkey_enc = encrypt_secret(payload.mpesa_passkey.strip())

    cfg.bank_enabled = payload.bank_enabled
    cfg.bank_name = payload.bank_name.strip() if payload.bank_name else None
    cfg.bank_branch = payload.bank_branch.strip() if payload.bank_branch else None
    cfg.bank_account_name = payload.bank_account_name.strip() if payload.bank_account_name else None
    cfg.bank_account_number = (
        payload.bank_account_number.strip() if payload.bank_account_number else None
    )
    cfg.bank_paybill_or_swift = (
        payload.bank_paybill_or_swift.strip() if payload.bank_paybill_or_swift else None
    )

    cfg.visa_enabled = payload.visa_enabled
    cfg.visa_mode = payload.visa_mode
    cfg.visa_merchant_id = payload.visa_merchant_id.strip() if payload.visa_merchant_id else None
    if payload.visa_api_key and payload.visa_api_key.strip():
        cfg.visa_api_key_enc = encrypt_secret(payload.visa_api_key.strip())

    await db.flush()
    return _config_to_out(cfg)


# --- Fee Structures ---


async def list_fee_structures(
    db: AsyncSession, school_id: UUID, *, term_id: UUID | None = None
) -> list[FeeStructureOut]:
    stmt = (
        select(FeeStructure, Term.name, GradeLevel.name)
        .select_from(FeeStructure)
        .join(Term, Term.id == FeeStructure.term_id)
        .outerjoin(GradeLevel, GradeLevel.id == FeeStructure.grade_level_id)
        .where(FeeStructure.school_id == school_id)
    )
    if term_id is not None:
        stmt = stmt.where(FeeStructure.term_id == term_id)

    rows = (await db.execute(stmt.order_by(FeeStructure.created_at.desc()))).all()
    return [
        FeeStructureOut(
            id=fs.id,
            academic_year_id=fs.academic_year_id,
            term_id=fs.term_id,
            term_name=term_name,
            grade_level_id=fs.grade_level_id,
            grade_name=grade_name,
            name=fs.name,
            boarding_status=fs.boarding_status,
            items=[FeeVoteHeadItem(**item) for item in (fs.items_json or [])],
            total_amount=float(fs.total_amount),
            due_date=fs.due_date,
            is_active=fs.is_active,
        )
        for fs, term_name, grade_name in rows
    ]


async def create_fee_structure(
    db: AsyncSession, school_id: UUID, payload: FeeStructureCreate
) -> FeeStructureOut:
    term = (
        await db.execute(
            select(Term).where(Term.school_id == school_id, Term.id == payload.term_id)
        )
    ).scalar_one_or_none()
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")

    if payload.grade_level_id is not None:
        grade = (
            await db.execute(
                select(GradeLevel).where(
                    GradeLevel.school_id == school_id, GradeLevel.id == payload.grade_level_id
                )
            )
        ).scalar_one_or_none()
        if grade is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Grade level not found"
            )

    items_list = [item.model_dump() for item in payload.items]
    total = sum((_to_decimal(item.amount) for item in payload.items), Decimal("0.00"))
    fs = FeeStructure(
        school_id=school_id,
        academic_year_id=term.academic_year_id,
        term_id=term.id,
        grade_level_id=payload.grade_level_id,
        name=payload.name.strip(),
        boarding_status=payload.boarding_status,
        items_json=items_list,
        total_amount=total,
        due_date=payload.due_date,
    )
    db.add(fs)
    await db.flush()
    all_fs = await list_fee_structures(db, school_id, term_id=term.id)
    return next(item for item in all_fs if item.id == fs.id)


async def delete_fee_structure(db: AsyncSession, school_id: UUID, structure_id: UUID) -> None:
    fs = (
        await db.execute(
            select(FeeStructure).where(
                FeeStructure.school_id == school_id, FeeStructure.id == structure_id
            )
        )
    ).scalar_one_or_none()
    if fs is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fee structure not found")
    await db.delete(fs)
    await db.flush()


# --- Unified Billing & Invoices ---


async def _next_student_running_balance(
    db: AsyncSession, school_id: UUID, student_id: UUID
) -> Decimal:
    last = (
        (
            await db.execute(
                select(FeeLedgerEntry.running_balance)
                .where(
                    FeeLedgerEntry.school_id == school_id,
                    FeeLedgerEntry.student_id == student_id,
                )
                .order_by(FeeLedgerEntry.occurred_at.desc(), FeeLedgerEntry.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    return last if last is not None else Decimal("0.00")


def _recompute_invoice_status(inv: StudentFeeInvoice) -> None:
    inv.balance = max(Decimal("0.00"), inv.total_billed - inv.total_paid)
    today = date.today()
    effective_due = inv.extended_due_date or inv.due_date

    if inv.balance <= Decimal("0.00") and inv.total_billed > Decimal("0.00"):
        inv.status = InvoiceStatus.PAID.value
    elif inv.extended_due_date and inv.extended_due_date >= today:
        inv.status = InvoiceStatus.EXTENDED.value
    elif effective_due and effective_due < today and inv.balance > Decimal("0.00"):
        inv.status = InvoiceStatus.OVERDUE.value
    elif inv.total_paid > Decimal("0.00"):
        inv.status = InvoiceStatus.PARTIAL.value
    else:
        inv.status = InvoiceStatus.UNPAID.value


def _allocate_paid_across_installments(inv: StudentFeeInvoice) -> None:
    remaining = inv.total_paid
    today = date.today()
    for inst in sorted(inv.installments, key=lambda x: x.installment_number):
        alloc = min(inst.amount_due, max(Decimal("0.00"), remaining))
        inst.amount_paid = alloc
        remaining -= alloc
        eff_due = inst.extended_due_date or inst.due_date
        if inst.amount_paid >= inst.amount_due:
            inst.status = InstallmentStatus.PAID.value
        elif inst.extended_due_date and inst.extended_due_date >= today:
            inst.status = InstallmentStatus.EXTENDED.value
        elif eff_due < today:
            inst.status = InstallmentStatus.OVERDUE.value
        elif inst.amount_paid > Decimal("0.00"):
            inst.status = InstallmentStatus.PARTIAL.value
        else:
            inst.status = InstallmentStatus.PENDING.value


async def generate_term_invoices(
    db: AsyncSession,
    ctx: TenantContext,
    payload: GenerateTermInvoicesRequest,
) -> GenerateTermInvoicesResult:
    term = (
        await db.execute(
            select(Term).where(Term.school_id == ctx.school.id, Term.id == payload.term_id)
        )
    ).scalar_one_or_none()
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")

    structures = list(
        (
            await db.execute(
                select(FeeStructure).where(
                    FeeStructure.school_id == ctx.school.id,
                    FeeStructure.term_id == term.id,
                    FeeStructure.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if not structures:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Create at least one Fee Structure for this term before generating invoices",
        )

    st_stmt = select(Student).where(
        Student.school_id == ctx.school.id, Student.status == StudentStatus.ACTIVE.value
    )
    if payload.student_id is not None:
        st_stmt = st_stmt.where(Student.id == payload.student_id)
    students = list((await db.execute(st_stmt.order_by(Student.admission_number.asc()))).scalars())

    # Active enrollments -> grade_level_id
    enr_rows = (
        await db.execute(
            select(StudentEnrollment.student_id, Stream.grade_level_id)
            .select_from(StudentEnrollment)
            .join(Stream, Stream.id == StudentEnrollment.stream_id)
            .where(
                StudentEnrollment.school_id == ctx.school.id,
                StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        )
    ).all()
    student_grade_map = {st_id: g_id for st_id, g_id in enr_rows}

    if payload.grade_level_id is not None:
        students = [s for s in students if student_grade_map.get(s.id) == payload.grade_level_id]

    existing_student_ids = set(
        (
            await db.execute(
                select(StudentFeeInvoice.student_id).where(
                    StudentFeeInvoice.school_id == ctx.school.id,
                    StudentFeeInvoice.term_id == term.id,
                )
            )
        )
        .scalars()
        .all()
    )

    # Active transport assignments for this academic year
    transport_map: dict[
        UUID, tuple[StudentTransportAssignment, TransportRoute, TransportStop | None]
    ] = {}
    if payload.include_transport:
        tr_rows = (
            await db.execute(
                select(StudentTransportAssignment, TransportRoute, TransportStop)
                .select_from(StudentTransportAssignment)
                .join(TransportRoute, TransportRoute.id == StudentTransportAssignment.route_id)
                .outerjoin(TransportStop, TransportStop.id == StudentTransportAssignment.stop_id)
                .where(
                    StudentTransportAssignment.school_id == ctx.school.id,
                    StudentTransportAssignment.academic_year_id == term.academic_year_id,
                    StudentTransportAssignment.is_active.is_(True),
                )
            )
        ).all()
        for assign, route, stop in tr_rows:
            transport_map[assign.student_id] = (assign, route, stop)

    existing_count = int(
        (
            await db.execute(
                select(func.count(StudentFeeInvoice.id)).where(
                    StudentFeeInvoice.school_id == ctx.school.id
                )
            )
        ).scalar_one()
        or 0
    )

    created = 0
    skipped = 0
    transport_included = 0
    total_billed_sum = Decimal("0.00")
    now = datetime.now(UTC)

    for st in students:
        if st.id in existing_student_ids:
            skipped += 1
            continue

        st_grade_id = student_grade_map.get(st.id)
        # Pick most specific FeeStructure: grade+boarding > grade+all > school+boarding > school+all
        candidates = [
            fs
            for fs in structures
            if (fs.grade_level_id is None or fs.grade_level_id == st_grade_id)
            and (fs.boarding_status == "all" or fs.boarding_status == st.boarding_status)
        ]
        if not candidates:
            continue
        candidates.sort(
            key=lambda fs: (
                1 if fs.grade_level_id is not None else 0,
                1 if fs.boarding_status == st.boarding_status else 0,
            ),
            reverse=True,
        )
        chosen = candidates[0]

        tuition_amt = Decimal("0.00")
        boarding_amt = Decimal("0.00")
        other_amt = Decimal("0.00")
        line_items: list[dict[str, Any]] = []

        for item in chosen.items_json or []:
            amt = _to_decimal(item.get("amount", 0))
            cat = str(item.get("category", "tuition")).lower()
            line_items.append(
                {
                    "vote_head": item.get("vote_head", "Fee Item"),
                    "category": cat,
                    "amount": float(amt),
                }
            )
            if cat == "boarding":
                boarding_amt += amt
            elif cat in {"tuition", "exam"}:
                tuition_amt += amt
            else:
                other_amt += amt

        transport_amt = Decimal("0.00")
        tr_entry = transport_map.get(st.id)
        if tr_entry is not None:
            assign, route, stop = tr_entry
            if assign.agreed_termly_fee > 0:
                transport_amt = assign.agreed_termly_fee
                stop_suffix = f" — {stop.name}" if stop else ""
                line_items.append(
                    {
                        "vote_head": f"Transport ({route.name}{stop_suffix})",
                        "category": "transport",
                        "amount": float(transport_amt),
                    }
                )
                transport_included += 1

        total_billed = tuition_amt + boarding_amt + transport_amt + other_amt
        existing_count += 1
        inv_num = f"INV-{now.year}-{existing_count:04d}-{uuid4().hex[:3].upper()}"
        due_dt = payload.due_date or chosen.due_date or term.end_date

        inv = StudentFeeInvoice(
            school_id=ctx.school.id,
            student_id=st.id,
            academic_year_id=term.academic_year_id,
            term_id=term.id,
            invoice_number=inv_num,
            tuition_and_core_amount=tuition_amt,
            boarding_amount=boarding_amt,
            transport_amount=transport_amt,
            other_charges_amount=other_amt,
            discount_amount=Decimal("0.00"),
            total_billed=total_billed,
            total_paid=Decimal("0.00"),
            balance=total_billed,
            due_date=due_dt,
            line_items_json=line_items,
            status=InvoiceStatus.UNPAID.value,
        )
        _recompute_invoice_status(inv)
        db.add(inv)
        await db.flush()

        prev_bal = await _next_student_running_balance(db, ctx.school.id, st.id)
        db.add(
            FeeLedgerEntry(
                school_id=ctx.school.id,
                student_id=st.id,
                invoice_id=inv.id,
                entry_type=LedgerEntryType.DEBIT_INVOICE.value,
                description=f"{term.name} Fee Invoice ({inv.invoice_number})",
                debit_amount=total_billed,
                credit_amount=Decimal("0.00"),
                running_balance=prev_bal + total_billed,
                occurred_at=now,
                created_by_user_id=ctx.user.id,
            )
        )
        created += 1
        total_billed_sum += total_billed

    await db.flush()
    return GenerateTermInvoicesResult(
        invoices_created=created,
        skipped_existing=skipped,
        total_billed_amount=float(total_billed_sum),
        transport_included_count=transport_included,
    )


async def list_invoices(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    term_id: UUID | None = None,
    student_id: UUID | None = None,
    invoice_status: InvoiceStatus | None = None,
    arrears_only: bool = False,
) -> list[StudentFeeInvoiceOut]:
    stmt = (
        select(StudentFeeInvoice, Student, Term.name)
        .options(selectinload(StudentFeeInvoice.installments))
        .select_from(StudentFeeInvoice)
        .join(Student, Student.id == StudentFeeInvoice.student_id)
        .join(Term, Term.id == StudentFeeInvoice.term_id)
        .where(StudentFeeInvoice.school_id == ctx.school.id)
    )

    if ctx.role == SchoolRole.GUARDIAN and not ctx.is_platform_override:
        if ctx.membership is None:
            return []
        linked = list(
            (
                await db.execute(
                    select(StudentGuardian.student_id).where(
                        StudentGuardian.school_id == ctx.school.id,
                        StudentGuardian.guardian_membership_id == ctx.membership.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if not linked:
            return []
        stmt = stmt.where(StudentFeeInvoice.student_id.in_(linked))

    if term_id is not None:
        stmt = stmt.where(StudentFeeInvoice.term_id == term_id)
    if student_id is not None:
        stmt = stmt.where(StudentFeeInvoice.student_id == student_id)
    if invoice_status is not None:
        stmt = stmt.where(StudentFeeInvoice.status == invoice_status.value)
    if arrears_only:
        stmt = stmt.where(StudentFeeInvoice.balance > Decimal("0.00"))

    rows = (
        await db.execute(
            stmt.order_by(StudentFeeInvoice.balance.desc(), Student.admission_number.asc())
        )
    ).all()

    student_ids = {st.id for _, st, _ in rows}
    stream_map: dict[UUID, str] = {}
    if student_ids:
        s_rows = (
            await db.execute(
                select(StudentEnrollment.student_id, GradeLevel.name, Stream.name)
                .select_from(StudentEnrollment)
                .join(Stream, Stream.id == StudentEnrollment.stream_id)
                .join(GradeLevel, GradeLevel.id == Stream.grade_level_id)
                .where(
                    StudentEnrollment.school_id == ctx.school.id,
                    StudentEnrollment.student_id.in_(student_ids),
                    StudentEnrollment.status == EnrollmentStatus.ACTIVE.value,
                )
            )
        ).all()
        for sid, g_name, s_name in s_rows:
            stream_map[sid] = f"{g_name} {s_name}"

    return [
        StudentFeeInvoiceOut(
            id=inv.id,
            student_id=st.id,
            student_name=st.full_name,
            admission_number=st.admission_number,
            boarding_status=st.boarding_status,
            stream_label=stream_map.get(st.id),
            academic_year_id=inv.academic_year_id,
            term_id=inv.term_id,
            term_name=term_name,
            invoice_number=inv.invoice_number,
            tuition_and_core_amount=float(inv.tuition_and_core_amount),
            boarding_amount=float(inv.boarding_amount),
            transport_amount=float(inv.transport_amount),
            other_charges_amount=float(inv.other_charges_amount),
            discount_amount=float(inv.discount_amount),
            total_billed=float(inv.total_billed),
            total_paid=float(inv.total_paid),
            balance=float(inv.balance),
            due_date=inv.due_date,
            extended_due_date=inv.extended_due_date,
            extension_reason=inv.extension_reason,
            status=InvoiceStatus(inv.status),
            line_items=inv.line_items_json or [],
            installments=[
                FeeInstallmentOut(
                    id=inst.id,
                    invoice_id=inst.invoice_id,
                    installment_number=inst.installment_number,
                    label=inst.label,
                    amount_due=float(inst.amount_due),
                    amount_paid=float(inst.amount_paid),
                    due_date=inst.due_date,
                    extended_due_date=inst.extended_due_date,
                    status=InstallmentStatus(inst.status),
                    notes=inst.notes,
                )
                for inst in inv.installments
            ],
            created_at=inv.created_at,
        )
        for inv, st, term_name in rows
    ]


# --- Installments & Extended Payment Periods ---


async def create_installment_plan(
    db: AsyncSession,
    ctx: TenantContext,
    invoice_id: UUID,
    payload: CreateInstallmentPlanRequest,
) -> StudentFeeInvoiceOut:
    inv = (
        await db.execute(
            select(StudentFeeInvoice)
            .options(selectinload(StudentFeeInvoice.installments))
            .where(
                StudentFeeInvoice.school_id == ctx.school.id,
                StudentFeeInvoice.id == invoice_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    # Replace existing installment plan cleanly
    for old in list(inv.installments):
        await db.delete(old)
    await db.flush()
    inv.installments.clear()

    for idx, item in enumerate(payload.installments, start=1):
        inst = FeeInstallmentPlan(
            school_id=ctx.school.id,
            invoice_id=inv.id,
            student_id=inv.student_id,
            installment_number=idx,
            label=item.label.strip(),
            amount_due=_to_decimal(item.amount_due),
            amount_paid=Decimal("0.00"),
            due_date=item.due_date,
            status=InstallmentStatus.PENDING.value,
            approved_by_user_id=ctx.user.id,
            notes=item.notes.strip() if item.notes else None,
        )
        db.add(inst)
        inv.installments.append(inst)

    _allocate_paid_across_installments(inv)
    await db.flush()
    items = await list_invoices(db, ctx, student_id=inv.student_id)
    return next(i for i in items if i.id == inv.id)


async def extend_invoice_due_date(
    db: AsyncSession,
    ctx: TenantContext,
    invoice_id: UUID,
    payload: ExtendDueDateRequest,
) -> StudentFeeInvoiceOut:
    inv = (
        await db.execute(
            select(StudentFeeInvoice)
            .options(selectinload(StudentFeeInvoice.installments))
            .where(
                StudentFeeInvoice.school_id == ctx.school.id,
                StudentFeeInvoice.id == invoice_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    inv.extended_due_date = payload.extended_due_date
    inv.extension_reason = payload.reason.strip()
    inv.extension_approved_by_user_id = ctx.user.id
    _recompute_invoice_status(inv)
    await db.flush()

    if payload.notify_guardian:
        student = (
            await db.execute(select(Student).where(Student.id == inv.student_id))
        ).scalar_one_or_none()
        if student is not None:
            await _notify_guardians_finance(
                db,
                school_id=ctx.school.id,
                student_id=student.id,
                title=f"Fee Payment Extension Approved — {student.full_name}",
                body=(
                    f"The Bursar has approved an extended fee deadline of "
                    f"{payload.extended_due_date.isoformat()} for invoice {inv.invoice_number} "
                    f"(Balance: KES {float(inv.balance):,.2f}). Reason: {inv.extension_reason}"
                ),
                metadata={
                    "invoice_id": str(inv.id),
                    "extended_due_date": str(payload.extended_due_date),
                },
            )

    items = await list_invoices(db, ctx, student_id=inv.student_id)
    return next(i for i in items if i.id == inv.id)


# --- Multi-Channel Payments & Reconciliation ---


async def _apply_completed_payment(
    db: AsyncSession,
    *,
    school_id: UUID,
    payment: FeePayment,
    actor_user_id: UUID | None,
) -> None:
    """Credit the student's invoice, update installments, append ledger, and notify guardians."""
    if payment.student_id is None:
        return

    inv: StudentFeeInvoice | None = None
    if payment.invoice_id is not None:
        inv = (
            await db.execute(
                select(StudentFeeInvoice)
                .options(selectinload(StudentFeeInvoice.installments))
                .where(
                    StudentFeeInvoice.school_id == school_id,
                    StudentFeeInvoice.id == payment.invoice_id,
                )
            )
        ).scalar_one_or_none()
    if inv is None:
        inv = (
            (
                await db.execute(
                    select(StudentFeeInvoice)
                    .options(selectinload(StudentFeeInvoice.installments))
                    .where(
                        StudentFeeInvoice.school_id == school_id,
                        StudentFeeInvoice.student_id == payment.student_id,
                    )
                    .order_by(StudentFeeInvoice.balance.desc(), StudentFeeInvoice.created_at.desc())
                )
            )
            .scalars()
            .first()
        )
        if inv is not None:
            payment.invoice_id = inv.id

    if inv is not None:
        inv.total_paid += payment.amount
        _recompute_invoice_status(inv)
        _allocate_paid_across_installments(inv)

    prev_bal = await _next_student_running_balance(db, school_id, payment.student_id)
    ref_part = f" [{payment.external_reference}]" if payment.external_reference else ""
    db.add(
        FeeLedgerEntry(
            school_id=school_id,
            student_id=payment.student_id,
            invoice_id=payment.invoice_id,
            payment_id=payment.id,
            entry_type=LedgerEntryType.CREDIT_PAYMENT.value,
            description=(
                f"Fee Payment via {payment.channel.replace('_', ' ').title()}"
                f"{ref_part} ({payment.receipt_number})"
            ),
            debit_amount=Decimal("0.00"),
            credit_amount=payment.amount,
            running_balance=prev_bal - payment.amount,
            occurred_at=payment.paid_at,
            created_by_user_id=actor_user_id,
        )
    )
    await db.flush()

    student = (
        await db.execute(select(Student).where(Student.id == payment.student_id))
    ).scalar_one_or_none()
    if student is not None:
        new_bal = (
            float(inv.balance) if inv is not None else max(0.0, float(prev_bal - payment.amount))
        )
        await _notify_guardians_finance(
            db,
            school_id=school_id,
            student_id=student.id,
            title=f"Fee Receipt {payment.receipt_number} — KES {float(payment.amount):,.2f}",
            body=(
                f"Received KES {float(payment.amount):,.2f} for {student.full_name} "
                f"({student.admission_number}) via {payment.channel.replace('_', ' ').title()}"
                f"{ref_part}. Remaining Balance: KES {new_bal:,.2f}."
            ),
            metadata={"payment_id": str(payment.id), "receipt_number": payment.receipt_number},
        )


async def _generate_receipt_number(db: AsyncSession, school_id: UUID) -> str:
    cnt = int(
        (
            await db.execute(
                select(func.count(FeePayment.id)).where(FeePayment.school_id == school_id)
            )
        ).scalar_one()
        or 0
    )
    return f"RCPT-{datetime.now(UTC).year}-{cnt + 1:04d}-{uuid4().hex[:3].upper()}"


async def _check_duplicate_reference(
    db: AsyncSession, school_id: UUID, external_reference: str | None
) -> FeePayment | None:
    if not external_reference:
        return None
    return (
        await db.execute(
            select(FeePayment).where(
                FeePayment.school_id == school_id,
                FeePayment.external_reference == external_reference,
            )
        )
    ).scalar_one_or_none()


async def _payment_to_out(db: AsyncSession, payment: FeePayment) -> FeePaymentOut:
    st_name = None
    adm = None
    inv_num = None
    if payment.student_id:
        st = (
            await db.execute(select(Student).where(Student.id == payment.student_id))
        ).scalar_one_or_none()
        if st:
            st_name = st.full_name
            adm = st.admission_number
    if payment.invoice_id:
        inv = (
            await db.execute(
                select(StudentFeeInvoice).where(StudentFeeInvoice.id == payment.invoice_id)
            )
        ).scalar_one_or_none()
        if inv:
            inv_num = inv.invoice_number
    return FeePaymentOut(
        id=payment.id,
        student_id=payment.student_id,
        student_name=st_name,
        admission_number=adm,
        invoice_id=payment.invoice_id,
        invoice_number=inv_num,
        receipt_number=payment.receipt_number,
        channel=PaymentChannel(payment.channel),
        amount=float(payment.amount),
        currency=payment.currency,
        external_reference=payment.external_reference,
        checkout_request_id=payment.checkout_request_id,
        payer_name=payment.payer_name,
        payer_phone=payment.payer_phone,
        account_reference=payment.account_reference,
        status=PaymentStatus(payment.status),
        paid_at=payment.paid_at,
        notes=payment.notes,
    )


async def record_manual_payment(
    db: AsyncSession, ctx: TenantContext, payload: ManualPaymentCreate
) -> FeePaymentOut:
    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id, Student.id == payload.student_id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    ext_ref = payload.external_reference.strip().upper() if payload.external_reference else None
    raw_meta: dict[str, Any] = {}
    if payload.channel == PaymentChannel.BANK_TRANSFER and ext_ref:
        try:
            verified = bank_reconciler.verify_reference(
                slip_reference=ext_ref, bank_name=payload.bank_name
            )
            ext_ref = verified.normalized_reference
            raw_meta = {"bank_name": verified.bank_name, "value_date": str(verified.value_date)}
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None

    if ext_ref and await _check_duplicate_reference(db, ctx.school.id, ext_ref):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Payment with reference '{ext_ref}' has already been recorded",
        )

    receipt_no = await _generate_receipt_number(db, ctx.school.id)
    now = payload.paid_at or datetime.now(UTC)
    payment = FeePayment(
        school_id=ctx.school.id,
        student_id=student.id,
        invoice_id=payload.invoice_id,
        receipt_number=receipt_no,
        channel=payload.channel.value,
        amount=_to_decimal(payload.amount),
        external_reference=ext_ref,
        payer_name=payload.payer_name.strip() if payload.payer_name else None,
        payer_phone=payload.payer_phone.strip() if payload.payer_phone else None,
        account_reference=student.admission_number,
        status=PaymentStatus.COMPLETED.value,
        paid_at=now,
        reconciled_by_user_id=ctx.user.id,
        reconciled_at=now,
        raw_payload_json=raw_meta,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(payment)
    await db.flush()
    await _apply_completed_payment(
        db, school_id=ctx.school.id, payment=payment, actor_user_id=ctx.user.id
    )
    return await _payment_to_out(db, payment)


async def initiate_mpesa_stk_payment(
    db: AsyncSession, ctx: TenantContext, payload: MpesaStkInitiateRequest
) -> FeePaymentOut:
    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id, Student.id == payload.student_id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    await assert_can_view_student(db, ctx, student)

    cfg = (
        await db.execute(
            select(SchoolPaymentConfig).where(SchoolPaymentConfig.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    amt = _to_decimal(payload.amount)

    try:
        stk = await mpesa_adapter.initiate_stk_push(
            config=cfg,
            phone=payload.phone,
            amount=amt,
            account_reference=student.admission_number,
            transaction_desc=f"School Fees {student.admission_number}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from None

    channel = (
        PaymentChannel.MPESA_TILL.value
        if stk.channel_type == MpesaChannelType.TILL.value
        else PaymentChannel.MPESA_PAYBILL.value
    )
    is_mock_complete = stk.mode == "sandbox_mock" and payload.auto_complete_mock
    receipt_no = await _generate_receipt_number(db, ctx.school.id)
    now = datetime.now(UTC)

    payment = FeePayment(
        school_id=ctx.school.id,
        student_id=student.id,
        invoice_id=payload.invoice_id,
        receipt_number=receipt_no,
        channel=channel,
        amount=amt,
        external_reference=stk.mock_receipt_number if is_mock_complete else None,
        checkout_request_id=stk.checkout_request_id,
        payer_name=payload.payer_name.strip() if payload.payer_name else ctx.user.full_name,
        payer_phone=payload.phone.strip(),
        account_reference=student.admission_number,
        status=PaymentStatus.COMPLETED.value if is_mock_complete else PaymentStatus.PENDING.value,
        paid_at=now,
        reconciled_by_user_id=ctx.user.id if is_mock_complete else None,
        reconciled_at=now if is_mock_complete else None,
        raw_payload_json=stk.raw_response or {},
        notes=stk.customer_message,
    )
    db.add(payment)
    await db.flush()
    if is_mock_complete:
        await _apply_completed_payment(
            db, school_id=ctx.school.id, payment=payment, actor_user_id=ctx.user.id
        )
    return await _payment_to_out(db, payment)


async def process_visa_payment(
    db: AsyncSession, ctx: TenantContext, payload: VisaPaymentRequest
) -> FeePaymentOut:
    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id, Student.id == payload.student_id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    await assert_can_view_student(db, ctx, student)

    cfg = (
        await db.execute(
            select(SchoolPaymentConfig).where(SchoolPaymentConfig.school_id == ctx.school.id)
        )
    ).scalar_one_or_none()
    amt = _to_decimal(payload.amount)

    try:
        res = await visa_adapter.charge_card(
            config=cfg,
            amount=amt,
            card_last4=payload.card_last4,
            cardholder_name=payload.cardholder_name.strip(),
            card_token=payload.card_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from None

    receipt_no = await _generate_receipt_number(db, ctx.school.id)
    now = datetime.now(UTC)
    payment = FeePayment(
        school_id=ctx.school.id,
        student_id=student.id,
        invoice_id=payload.invoice_id,
        receipt_number=receipt_no,
        channel=PaymentChannel.VISA_CARD.value,
        amount=amt,
        external_reference=res.transaction_reference,
        payer_name=payload.cardholder_name.strip(),
        account_reference=student.admission_number,
        status=PaymentStatus.COMPLETED.value if res.approved else PaymentStatus.FAILED.value,
        paid_at=now,
        reconciled_by_user_id=ctx.user.id if res.approved else None,
        reconciled_at=now if res.approved else None,
        raw_payload_json=res.raw_response,
        notes=f"Visa ****{res.card_last4} · Auth {res.authorization_code} ({res.mode})",
    )
    db.add(payment)
    await db.flush()
    if res.approved:
        await _apply_completed_payment(
            db, school_id=ctx.school.id, payment=payment, actor_user_id=ctx.user.id
        )
    return await _payment_to_out(db, payment)


async def handle_mpesa_c2b_confirmation(
    db: AsyncSession, ctx: TenantContext, payload: dict[str, Any]
) -> dict[str, Any]:
    """
    Idempotent Safaricom Daraja C2B Confirmation handler (Paybill or Buy Goods Till).
    Matches `BillRefNumber` against student admission number; unrecognised references
    are stored as `unmatched` for 1-click Bursar reconciliation.
    """
    parsed = mpesa_adapter.parse_c2b_confirmation(payload)
    if not parsed.is_success or not parsed.receipt_number or parsed.amount is None:
        return {"ResultCode": 1, "ResultDesc": "Invalid C2B payload"}

    existing = await _check_duplicate_reference(db, ctx.school.id, parsed.receipt_number)
    if existing is not None:
        return {
            "ResultCode": 0,
            "ResultDesc": "Accepted (Idempotent duplicate ignored)",
            "payment_id": str(existing.id),
            "status": existing.status,
        }

    # Attempt automatic admission-number lookup via BillRefNumber
    matched_student: Student | None = None
    if parsed.account_reference:
        cleaned_ref = parsed.account_reference.strip()
        matched_student = (
            await db.execute(
                select(Student).where(
                    Student.school_id == ctx.school.id,
                    func.lower(Student.admission_number) == cleaned_ref.lower(),
                )
            )
        ).scalar_one_or_none()

    tx_type = str(payload.get("TransactionType") or "").lower()
    channel = (
        PaymentChannel.MPESA_TILL.value
        if "buy goods" in tx_type or "till" in tx_type
        else PaymentChannel.MPESA_PAYBILL.value
    )
    receipt_no = await _generate_receipt_number(db, ctx.school.id)
    now = datetime.now(UTC)

    payment = FeePayment(
        school_id=ctx.school.id,
        student_id=matched_student.id if matched_student else None,
        receipt_number=receipt_no,
        channel=channel,
        amount=parsed.amount,
        external_reference=parsed.receipt_number,
        payer_name=parsed.payer_name,
        payer_phone=parsed.phone_number,
        account_reference=parsed.account_reference,
        status=(
            PaymentStatus.COMPLETED.value if matched_student else PaymentStatus.UNMATCHED.value
        ),
        paid_at=now,
        reconciled_at=now if matched_student else None,
        raw_payload_json=payload,
        notes=(
            "Auto-matched via M-Pesa C2B BillRefNumber"
            if matched_student
            else f"Unmatched M-Pesa C2B payment (Ref: {parsed.account_reference or 'blank'})"
        ),
    )
    db.add(payment)
    await db.flush()
    if matched_student is not None:
        await _apply_completed_payment(
            db, school_id=ctx.school.id, payment=payment, actor_user_id=None
        )

    return {
        "ResultCode": 0,
        "ResultDesc": "Accepted",
        "payment_id": str(payment.id),
        "status": payment.status,
    }


async def reconcile_unmatched_payment(
    db: AsyncSession,
    ctx: TenantContext,
    payment_id: UUID,
    payload: ReconcilePaymentRequest,
) -> FeePaymentOut:
    payment = (
        await db.execute(
            select(FeePayment).where(
                FeePayment.school_id == ctx.school.id, FeePayment.id == payment_id
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    if payment.status != PaymentStatus.UNMATCHED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only unmatched payments can be reconciled",
        )

    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id, Student.id == payload.student_id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    payment.student_id = student.id
    payment.invoice_id = payload.invoice_id
    payment.account_reference = student.admission_number
    payment.status = PaymentStatus.COMPLETED.value
    payment.reconciled_by_user_id = ctx.user.id
    payment.reconciled_at = datetime.now(UTC)
    if payload.notes:
        payment.notes = payload.notes.strip()

    await db.flush()
    await _apply_completed_payment(
        db, school_id=ctx.school.id, payment=payment, actor_user_id=ctx.user.id
    )
    return await _payment_to_out(db, payment)


async def list_payments(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    payment_status: PaymentStatus | None = None,
    channel: PaymentChannel | None = None,
    student_id: UUID | None = None,
) -> list[FeePaymentOut]:
    stmt = (
        select(FeePayment, Student, StudentFeeInvoice.invoice_number)
        .select_from(FeePayment)
        .outerjoin(Student, Student.id == FeePayment.student_id)
        .outerjoin(StudentFeeInvoice, StudentFeeInvoice.id == FeePayment.invoice_id)
        .where(FeePayment.school_id == ctx.school.id)
    )
    if ctx.role == SchoolRole.GUARDIAN and not ctx.is_platform_override:
        if ctx.membership is None:
            return []
        linked = list(
            (
                await db.execute(
                    select(StudentGuardian.student_id).where(
                        StudentGuardian.school_id == ctx.school.id,
                        StudentGuardian.guardian_membership_id == ctx.membership.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if not linked:
            return []
        stmt = stmt.where(FeePayment.student_id.in_(linked))

    if payment_status is not None:
        stmt = stmt.where(FeePayment.status == payment_status.value)
    if channel is not None:
        stmt = stmt.where(FeePayment.channel == channel.value)
    if student_id is not None:
        stmt = stmt.where(FeePayment.student_id == student_id)

    rows = (await db.execute(stmt.order_by(FeePayment.paid_at.desc()))).all()
    return [
        FeePaymentOut(
            id=p.id,
            student_id=p.student_id,
            student_name=st.full_name if st else None,
            admission_number=st.admission_number if st else None,
            invoice_id=p.invoice_id,
            invoice_number=inv_num,
            receipt_number=p.receipt_number,
            channel=PaymentChannel(p.channel),
            amount=float(p.amount),
            currency=p.currency,
            external_reference=p.external_reference,
            checkout_request_id=p.checkout_request_id,
            payer_name=p.payer_name,
            payer_phone=p.payer_phone,
            account_reference=p.account_reference,
            status=PaymentStatus(p.status),
            paid_at=p.paid_at,
            notes=p.notes,
        )
        for p, st, inv_num in rows
    ]


async def get_student_financial_statement(
    db: AsyncSession, ctx: TenantContext, student_id: UUID
) -> StudentFinancialStatementOut:
    student = (
        await db.execute(
            select(Student).where(Student.school_id == ctx.school.id, Student.id == student_id)
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    await assert_can_view_student(db, ctx, student)

    invoices = await list_invoices(db, ctx, student_id=student.id)
    payments = await list_payments(db, ctx, student_id=student.id)
    ledger_rows = list(
        (
            await db.execute(
                select(FeeLedgerEntry)
                .where(
                    FeeLedgerEntry.school_id == ctx.school.id,
                    FeeLedgerEntry.student_id == student.id,
                )
                .order_by(FeeLedgerEntry.occurred_at.asc(), FeeLedgerEntry.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    cfg = await get_payment_config(db, ctx.school.id)

    total_billed = sum(i.total_billed for i in invoices)
    total_paid = sum(i.total_paid for i in invoices)
    total_balance = max(0.0, round(total_billed - total_paid, 2))

    return StudentFinancialStatementOut(
        student_id=student.id,
        student_name=student.full_name,
        admission_number=student.admission_number,
        boarding_status=student.boarding_status,
        total_billed=round(total_billed, 2),
        total_paid=round(total_paid, 2),
        total_balance=total_balance,
        invoices=invoices,
        payments=payments,
        ledger=[
            FeeLedgerEntryOut(
                id=e.id,
                entry_type=e.entry_type,
                description=e.description,
                debit_amount=float(e.debit_amount),
                credit_amount=float(e.credit_amount),
                running_balance=float(e.running_balance),
                occurred_at=e.occurred_at,
            )
            for e in ledger_rows
        ],
        payment_instructions=cfg,
    )


async def get_finance_summary(
    db: AsyncSession, school_id: UUID, *, term_id: UUID | None = None
) -> FinanceSummaryOut:
    inv_stmt = select(StudentFeeInvoice).where(StudentFeeInvoice.school_id == school_id)
    if term_id is not None:
        inv_stmt = inv_stmt.where(StudentFeeInvoice.term_id == term_id)
    invoices = list((await db.execute(inv_stmt)).scalars().all())

    total_billed = sum((i.total_billed for i in invoices), Decimal("0.00"))
    total_paid = sum((i.total_paid for i in invoices), Decimal("0.00"))
    total_arrears = sum((i.balance for i in invoices), Decimal("0.00"))
    rate = float((total_paid / total_billed) * 100) if total_billed > 0 else 0.0

    overdue_count = sum(1 for i in invoices if i.status == InvoiceStatus.OVERDUE.value)
    extended_count = sum(1 for i in invoices if i.status == InvoiceStatus.EXTENDED.value)

    payments = list(
        (await db.execute(select(FeePayment).where(FeePayment.school_id == school_id))).scalars()
    )
    unmatched = sum(1 for p in payments if p.status == PaymentStatus.UNMATCHED.value)
    by_channel: dict[str, float] = defaultdict(float)
    for p in payments:
        if p.status == PaymentStatus.COMPLETED.value:
            by_channel[p.channel] = round(by_channel[p.channel] + float(p.amount), 2)

    return FinanceSummaryOut(
        total_billed=float(total_billed),
        total_collected=float(total_paid),
        total_arrears=float(total_arrears),
        collection_rate_percent=round(rate, 1),
        invoices_count=len(invoices),
        overdue_count=overdue_count,
        extended_count=extended_count,
        unmatched_payments_count=unmatched,
        by_channel=dict(by_channel),
    )


# --- Dual-Control Fee Waivers & Payment Reversals (Bursar -> Principal Approval) ---


async def list_fee_adjustment_requests(
    db: AsyncSession,
    school_id: UUID,
    *,
    adj_status: FeeAdjustmentStatus | None = None,
) -> list[FeeAdjustmentRequestOut]:
    stmt = (
        select(
            FeeAdjustmentRequest,
            Student.first_name,
            Student.last_name,
            Student.admission_number,
            StudentFeeInvoice.invoice_number,
            FeePayment.receipt_number,
        )
        .select_from(FeeAdjustmentRequest)
        .join(Student, Student.id == FeeAdjustmentRequest.student_id)
        .outerjoin(StudentFeeInvoice, StudentFeeInvoice.id == FeeAdjustmentRequest.invoice_id)
        .outerjoin(FeePayment, FeePayment.id == FeeAdjustmentRequest.payment_id)
        .where(FeeAdjustmentRequest.school_id == school_id)
    )
    if adj_status is not None:
        stmt = stmt.where(FeeAdjustmentRequest.status == adj_status.value)

    rows = (await db.execute(stmt.order_by(FeeAdjustmentRequest.created_at.desc()))).all()
    user_ids = {r[0].requested_by_user_id for r in rows} | {
        r[0].reviewed_by_user_id for r in rows if r[0].reviewed_by_user_id
    }
    names: dict[UUID, str] = {}
    if user_ids:
        names = {
            uid: name
            for uid, name in (
                await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))
            ).all()
        }

    return [
        FeeAdjustmentRequestOut(
            id=req.id,
            request_type=FeeAdjustmentType(req.request_type),
            student_id=req.student_id,
            student_name=f"{fname} {lname}".strip(),
            admission_number=adm_no,
            invoice_id=req.invoice_id,
            invoice_number=inv_no,
            payment_id=req.payment_id,
            receipt_number=rcpt_no,
            amount=float(req.amount),
            reason=req.reason,
            status=FeeAdjustmentStatus(req.status),
            requested_by_name=names.get(req.requested_by_user_id),
            reviewed_by_name=(
                names.get(req.reviewed_by_user_id) if req.reviewed_by_user_id else None
            ),
            reviewed_at=req.reviewed_at,
            review_notes=req.review_notes,
            created_at=req.created_at,
        )
        for req, fname, lname, adm_no, inv_no, rcpt_no in rows
    ]


async def create_fee_adjustment_request(
    db: AsyncSession,
    ctx: TenantContext,
    payload: FeeAdjustmentRequestCreate,
) -> FeeAdjustmentRequestOut:
    """
    Bursar submits a fee waiver or payment reversal request.
    No balance or payment status changes until the Principal approves it.
    """
    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id, Student.id == payload.student_id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    amount = _to_decimal(payload.amount)
    invoice_id = payload.invoice_id
    payment_id = payload.payment_id

    if payload.request_type == FeeAdjustmentType.WAIVER:
        if invoice_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Waiver requests must reference an invoice_id",
            )
        inv = (
            await db.execute(
                select(StudentFeeInvoice).where(
                    StudentFeeInvoice.school_id == ctx.school.id,
                    StudentFeeInvoice.id == invoice_id,
                    StudentFeeInvoice.student_id == student.id,
                )
            )
        ).scalar_one_or_none()
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
        if amount > inv.balance:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Waiver amount ({float(amount)}) exceeds invoice balance "
                    f"({float(inv.balance)})"
                ),
            )
    else:
        if payment_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment reversal requests must reference a payment_id",
            )
        pay = (
            await db.execute(
                select(FeePayment).where(
                    FeePayment.school_id == ctx.school.id,
                    FeePayment.id == payment_id,
                    FeePayment.student_id == student.id,
                )
            )
        ).scalar_one_or_none()
        if pay is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        if pay.status != PaymentStatus.COMPLETED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only completed payments can be submitted for reversal",
            )
        amount = pay.amount
        invoice_id = pay.invoice_id

    req = FeeAdjustmentRequest(
        school_id=ctx.school.id,
        request_type=payload.request_type.value,
        student_id=student.id,
        invoice_id=invoice_id,
        payment_id=payment_id,
        amount=amount,
        reason=payload.reason.strip(),
        status=FeeAdjustmentStatus.PENDING.value,
        requested_by_user_id=ctx.user.id,
    )
    db.add(req)
    await db.flush()

    # Notify Principal(s) for dual-control sign-off
    principals = list(
        (
            await db.execute(
                select(User)
                .select_from(User)
                .join(SchoolMembership, SchoolMembership.user_id == User.id)
                .where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.role == SchoolRole.PRINCIPAL.value,
                    SchoolMembership.is_active.is_(True),
                    User.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for principal in principals:
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=ctx.school.id,
                recipient_user_id=principal.id,
                category=NotificationCategory.GENERAL,
                title=f"Finance Approval Required: Fee {payload.request_type.value.title()}",
                body=(
                    f"{ctx.user.full_name} requested a KES {float(amount):,.2f} "
                    f"{payload.request_type.value} for {student.full_name} "
                    f"({student.admission_number}). Reason: {payload.reason.strip()}"
                ),
                metadata={"adjustment_request_id": str(req.id)},
            ),
            channels=(NotificationChannel.IN_APP,),
        )

    items = await list_fee_adjustment_requests(db, ctx.school.id)
    return next(i for i in items if i.id == req.id)


async def review_fee_adjustment_request(
    db: AsyncSession,
    ctx: TenantContext,
    request_id: UUID,
    payload: FeeAdjustmentReviewRequest,
) -> FeeAdjustmentRequestOut:
    """Principal-only approval or rejection of a Bursar fee waiver or payment reversal."""
    req = (
        await db.execute(
            select(FeeAdjustmentRequest).where(
                FeeAdjustmentRequest.school_id == ctx.school.id,
                FeeAdjustmentRequest.id == request_id,
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Fee adjustment request not found"
        )
    if req.status != FeeAdjustmentStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Adjustment request has already been {req.status}",
        )

    now = datetime.now(UTC)
    req.status = payload.decision
    req.reviewed_by_user_id = ctx.user.id
    req.reviewed_at = now
    req.review_notes = payload.review_notes.strip() if payload.review_notes else None

    if payload.decision == FeeAdjustmentStatus.APPROVED.value:
        prev_bal = await _next_student_running_balance(db, ctx.school.id, req.student_id)
        if req.request_type == FeeAdjustmentType.WAIVER.value:
            inv = (
                await db.execute(
                    select(StudentFeeInvoice)
                    .options(selectinload(StudentFeeInvoice.installments))
                    .where(
                        StudentFeeInvoice.school_id == ctx.school.id,
                        StudentFeeInvoice.id == req.invoice_id,
                    )
                )
            ).scalar_one_or_none()
            if inv is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Linked invoice not found"
                )
            inv.discount_amount += req.amount
            inv.total_billed = max(Decimal("0.00"), inv.total_billed - req.amount)
            _recompute_invoice_status(inv)
            _allocate_paid_across_installments(inv)
            new_bal = prev_bal - req.amount
            db.add(
                FeeLedgerEntry(
                    school_id=ctx.school.id,
                    student_id=req.student_id,
                    invoice_id=inv.id,
                    entry_type=LedgerEntryType.CREDIT_DISCOUNT.value,
                    description=(
                        f"Principal-approved fee waiver ({inv.invoice_number}): {req.reason[:120]}"
                    ),
                    debit_amount=Decimal("0.00"),
                    credit_amount=req.amount,
                    running_balance=new_bal,
                    occurred_at=now,
                    created_by_user_id=ctx.user.id,
                )
            )
        else:
            pay = (
                await db.execute(
                    select(FeePayment).where(
                        FeePayment.school_id == ctx.school.id,
                        FeePayment.id == req.payment_id,
                    )
                )
            ).scalar_one_or_none()
            if pay is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Linked payment not found"
                )
            if pay.status == PaymentStatus.REVERSED.value:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Payment is already reversed",
                )
            pay.status = PaymentStatus.REVERSED.value
            if pay.invoice_id is not None:
                inv = (
                    await db.execute(
                        select(StudentFeeInvoice)
                        .options(selectinload(StudentFeeInvoice.installments))
                        .where(
                            StudentFeeInvoice.school_id == ctx.school.id,
                            StudentFeeInvoice.id == pay.invoice_id,
                        )
                    )
                ).scalar_one_or_none()
                if inv is not None:
                    inv.total_paid = max(Decimal("0.00"), inv.total_paid - pay.amount)
                    _recompute_invoice_status(inv)
                    _allocate_paid_across_installments(inv)
            new_bal = prev_bal + pay.amount
            db.add(
                FeeLedgerEntry(
                    school_id=ctx.school.id,
                    student_id=req.student_id,
                    invoice_id=pay.invoice_id,
                    payment_id=pay.id,
                    entry_type=LedgerEntryType.DEBIT_ADJUSTMENT.value,
                    description=(
                        f"Principal-approved payment reversal ({pay.receipt_number}): "
                        f"{req.reason[:120]}"
                    ),
                    debit_amount=pay.amount,
                    credit_amount=Decimal("0.00"),
                    running_balance=new_bal,
                    occurred_at=now,
                    created_by_user_id=ctx.user.id,
                )
            )

    db.add(
        SystemAuditLog(
            school_id=ctx.school.id,
            actor_user_id=ctx.user.id,
            actor_name=ctx.user.full_name,
            action=f"fee_{req.request_type}_{payload.decision}",
            resource_type="fee_adjustment_request",
            resource_id=str(req.id),
            details_json={
                "student_id": str(req.student_id),
                "amount": float(req.amount),
                "reason": req.reason,
                "review_notes": req.review_notes,
            },
        )
    )
    await db.flush()
    items = await list_fee_adjustment_requests(db, ctx.school.id)
    return next(i for i in items if i.id == req.id)
