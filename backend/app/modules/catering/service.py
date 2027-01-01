from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ADMIN_OR_HEADMASTER_ROLES, FINANCE_ROLES, TenantContext
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.academics.models import Term
from app.modules.auth.models import User
from app.modules.catering.models import (
    FoodBudget,
    FoodCategory,
    FoodInventoryItem,
    FoodStockRequest,
    FoodStockRequestStatus,
    FoodStockTransaction,
    MealSlot,
    MealTimetableEntry,
    StockTransactionType,
)
from app.modules.catering.schemas import (
    FoodBudgetCreate,
    FoodBudgetOut,
    FoodInventoryItemCreate,
    FoodInventoryItemOut,
    FoodStockRequestCreate,
    FoodStockRequestFulfill,
    FoodStockRequestOut,
    FoodStockTransactionCreate,
    FoodStockTransactionOut,
    MealTimetableOut,
    MealTimetableUpsert,
)


def _dec(val: float | Decimal) -> Decimal:
    return Decimal(str(round(float(val), 2)))


async def list_food_budgets(db: AsyncSession, school_id: UUID) -> list[FoodBudgetOut]:
    rows = (
        await db.execute(
            select(FoodBudget, Term.name)
            .select_from(FoodBudget)
            .outerjoin(Term, Term.id == FoodBudget.term_id)
            .where(FoodBudget.school_id == school_id)
            .order_by(FoodBudget.created_at.desc())
        )
    ).all()
    out: list[FoodBudgetOut] = []
    for b, term_name in rows:
        rem = b.allocated_amount - b.spent_amount
        util = float((b.spent_amount / b.allocated_amount) * 100) if b.allocated_amount > 0 else 0.0
        out.append(
            FoodBudgetOut(
                id=b.id,
                term_id=b.term_id,
                term_name=term_name,
                title=b.title,
                allocated_amount=float(b.allocated_amount),
                spent_amount=float(b.spent_amount),
                remaining_amount=float(rem),
                utilization_percent=round(util, 1),
                start_date=b.start_date,
                end_date=b.end_date,
                notes=b.notes,
                is_active=b.is_active,
            )
        )
    return out


async def create_food_budget(
    db: AsyncSession, school_id: UUID, payload: FoodBudgetCreate
) -> FoodBudgetOut:
    year_id = None
    if payload.term_id is not None:
        term = (
            await db.execute(
                select(Term).where(Term.school_id == school_id, Term.id == payload.term_id)
            )
        ).scalar_one_or_none()
        if term is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
        year_id = term.academic_year_id

    budget = FoodBudget(
        school_id=school_id,
        academic_year_id=year_id,
        term_id=payload.term_id,
        title=payload.title.strip(),
        allocated_amount=_dec(payload.allocated_amount),
        spent_amount=Decimal("0.00"),
        start_date=payload.start_date,
        end_date=payload.end_date,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(budget)
    await db.flush()
    items = await list_food_budgets(db, school_id)
    return next(i for i in items if i.id == budget.id)


async def list_inventory_items(db: AsyncSession, school_id: UUID) -> list[FoodInventoryItemOut]:
    rows = (
        (
            await db.execute(
                select(FoodInventoryItem)
                .where(FoodInventoryItem.school_id == school_id)
                .order_by(FoodInventoryItem.category.asc(), FoodInventoryItem.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        FoodInventoryItemOut(
            id=it.id,
            name=it.name,
            category=FoodCategory(it.category),
            unit=it.unit,
            current_stock=float(it.current_stock),
            reorder_level=float(it.reorder_level),
            is_low_stock=it.current_stock <= it.reorder_level,
            average_unit_cost=float(it.average_unit_cost),
            estimated_stock_value=round(float(it.current_stock * it.average_unit_cost), 2),
            notes=it.notes,
        )
        for it in rows
    ]


async def create_inventory_item(
    db: AsyncSession, school_id: UUID, payload: FoodInventoryItemCreate
) -> FoodInventoryItemOut:
    name = payload.name.strip()
    existing = (
        await db.execute(
            select(FoodInventoryItem).where(
                FoodInventoryItem.school_id == school_id, FoodInventoryItem.name == name
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Food item '{name}' already exists in inventory",
        )
    item = FoodInventoryItem(
        school_id=school_id,
        name=name,
        category=payload.category.value,
        unit=payload.unit.strip(),
        current_stock=Decimal("0.00"),
        reorder_level=_dec(payload.reorder_level),
        average_unit_cost=Decimal("0.00"),
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(item)
    await db.flush()
    items = await list_inventory_items(db, school_id)
    return next(i for i in items if i.id == item.id)


def _can_receive_food_stock(ctx: TenantContext) -> bool:
    """Separation of duties: ONLY Storekeeper (inventory), Bursar, Principal, or School Admin."""
    if ctx.is_platform_override or ctx.role in FINANCE_ROLES:
        return True
    return (
        ctx.role == SchoolRole.NON_TEACHING_STAFF
        and ctx.department == StaffDepartment.INVENTORY.value
    )


def _can_record_food_usage(ctx: TenantContext) -> bool:
    """Separation of duties: ONLY Cateress (catering), Principal, or School Admin."""
    if ctx.is_platform_override or ctx.role in ADMIN_OR_HEADMASTER_ROLES:
        return True
    return (
        ctx.role == SchoolRole.NON_TEACHING_STAFF
        and ctx.department == StaffDepartment.CATERING.value
    )


async def record_stock_transaction(
    db: AsyncSession, ctx: TenantContext, payload: FoodStockTransactionCreate
) -> FoodStockTransactionOut:
    # Enforce strict separation of duties between receiving deliveries and kitchen usage
    if payload.transaction_type in {StockTransactionType.STOCK_IN, StockTransactionType.ADJUSTMENT}:
        if not _can_receive_food_stock(ctx):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Separation of duties: receiving food deliveries (stock-in) is restricted "
                    "to the Storekeeper (inventory) or Bursar; catering staff record usage only."
                ),
            )
    else:
        if not _can_record_food_usage(ctx):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Separation of duties: recording kitchen usage/wastage is restricted "
                    "to Catering staff; Storekeepers issue stock via pending stock requests."
                ),
            )

    item = (
        await db.execute(
            select(FoodInventoryItem).where(
                FoodInventoryItem.school_id == ctx.school.id,
                FoodInventoryItem.id == payload.item_id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found")

    budget: FoodBudget | None = None
    if payload.budget_id is not None:
        budget = (
            await db.execute(
                select(FoodBudget).where(
                    FoodBudget.school_id == ctx.school.id, FoodBudget.id == payload.budget_id
                )
            )
        ).scalar_one_or_none()
        if budget is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Food budget not found"
            )

    qty = _dec(payload.quantity)
    unit_cost = _dec(payload.unit_cost)
    total_cost = (qty * unit_cost).quantize(Decimal("0.01"))

    if payload.transaction_type == StockTransactionType.STOCK_IN:
        prev_val = item.current_stock * item.average_unit_cost
        new_stock = item.current_stock + qty
        if new_stock > 0 and unit_cost > 0:
            item.average_unit_cost = ((prev_val + total_cost) / new_stock).quantize(Decimal("0.01"))
        item.current_stock = new_stock
        if budget is not None and total_cost > 0:
            budget.spent_amount += total_cost
    elif payload.transaction_type in {StockTransactionType.STOCK_OUT, StockTransactionType.WASTAGE}:
        if item.current_stock < qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Insufficient stock for {item.name} "
                    f"(available: {float(item.current_stock)} {item.unit})"
                ),
            )
        item.current_stock -= qty
        if total_cost == 0 and item.average_unit_cost > 0:
            unit_cost = item.average_unit_cost
            total_cost = (qty * unit_cost).quantize(Decimal("0.01"))
    else:
        item.current_stock = qty

    tx = FoodStockTransaction(
        school_id=ctx.school.id,
        item_id=item.id,
        budget_id=budget.id if budget else None,
        transaction_type=payload.transaction_type.value,
        quantity=qty,
        unit_cost=unit_cost,
        total_cost=total_cost,
        supplier_name=payload.supplier_name.strip() if payload.supplier_name else None,
        delivery_note_ref=payload.delivery_note_ref.strip() if payload.delivery_note_ref else None,
        transaction_date=payload.transaction_date or date.today(),
        notes=payload.notes.strip() if payload.notes else None,
        recorded_by_user_id=ctx.user.id,
    )
    db.add(tx)
    await db.flush()
    txs = await list_stock_transactions(db, ctx.school.id)
    return next(t for t in txs if t.id == tx.id)


async def list_stock_transactions(
    db: AsyncSession,
    school_id: UUID,
    *,
    budget_id: UUID | None = None,
    item_id: UUID | None = None,
) -> list[FoodStockTransactionOut]:
    stmt = (
        select(
            FoodStockTransaction,
            FoodInventoryItem.name,
            FoodInventoryItem.unit,
            FoodBudget.title,
            User.full_name,
        )
        .select_from(FoodStockTransaction)
        .join(FoodInventoryItem, FoodInventoryItem.id == FoodStockTransaction.item_id)
        .outerjoin(FoodBudget, FoodBudget.id == FoodStockTransaction.budget_id)
        .outerjoin(User, User.id == FoodStockTransaction.recorded_by_user_id)
        .where(FoodStockTransaction.school_id == school_id)
    )
    if budget_id is not None:
        stmt = stmt.where(FoodStockTransaction.budget_id == budget_id)
    if item_id is not None:
        stmt = stmt.where(FoodStockTransaction.item_id == item_id)

    rows = (
        await db.execute(
            stmt.order_by(
                FoodStockTransaction.transaction_date.desc(),
                FoodStockTransaction.created_at.desc(),
            )
        )
    ).all()
    return [
        FoodStockTransactionOut(
            id=tx.id,
            item_id=tx.item_id,
            item_name=i_name,
            item_unit=i_unit,
            budget_id=tx.budget_id,
            budget_title=b_title,
            transaction_type=StockTransactionType(tx.transaction_type),
            quantity=float(tx.quantity),
            unit_cost=float(tx.unit_cost),
            total_cost=float(tx.total_cost),
            supplier_name=tx.supplier_name,
            delivery_note_ref=tx.delivery_note_ref,
            transaction_date=tx.transaction_date,
            notes=tx.notes,
            recorded_by_name=u_name,
            created_at=tx.created_at,
        )
        for tx, i_name, i_unit, b_title, u_name in rows
    ]


async def list_meal_timetable(db: AsyncSession, school_id: UUID) -> list[MealTimetableOut]:
    rows = (
        (
            await db.execute(
                select(MealTimetableEntry)
                .where(MealTimetableEntry.school_id == school_id)
                .order_by(MealTimetableEntry.day_of_week.asc(), MealTimetableEntry.meal_slot.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        MealTimetableOut(
            id=m.id,
            day_of_week=m.day_of_week,
            meal_slot=MealSlot(m.meal_slot),
            audience=m.audience,
            menu_description=m.menu_description,
            serving_time=m.serving_time,
            notes=m.notes,
        )
        for m in rows
    ]


async def upsert_meal_timetable(
    db: AsyncSession, school_id: UUID, payload: MealTimetableUpsert
) -> MealTimetableOut:
    existing = (
        await db.execute(
            select(MealTimetableEntry).where(
                MealTimetableEntry.school_id == school_id,
                MealTimetableEntry.day_of_week == payload.day_of_week,
                MealTimetableEntry.meal_slot == payload.meal_slot.value,
                MealTimetableEntry.audience == payload.audience,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = MealTimetableEntry(
            school_id=school_id,
            day_of_week=payload.day_of_week,
            meal_slot=payload.meal_slot.value,
            audience=payload.audience,
            menu_description=payload.menu_description.strip(),
            serving_time=payload.serving_time.strip() if payload.serving_time else None,
            notes=payload.notes.strip() if payload.notes else None,
        )
        db.add(existing)
    else:
        existing.menu_description = payload.menu_description.strip()
        existing.serving_time = payload.serving_time.strip() if payload.serving_time else None
        existing.notes = payload.notes.strip() if payload.notes else None
    await db.flush()
    return MealTimetableOut(
        id=existing.id,
        day_of_week=existing.day_of_week,
        meal_slot=MealSlot(existing.meal_slot),
        audience=existing.audience,
        menu_description=existing.menu_description,
        serving_time=existing.serving_time,
        notes=existing.notes,
    )


# --- Separation-of-Duties Food Stock Requisitions (Cateress -> Storekeeper) ---


async def list_stock_requests(
    db: AsyncSession,
    school_id: UUID,
    *,
    req_status: FoodStockRequestStatus | None = None,
) -> list[FoodStockRequestOut]:
    stmt = (
        select(
            FoodStockRequest,
            FoodInventoryItem.name,
            FoodInventoryItem.unit,
            FoodInventoryItem.current_stock,
        )
        .select_from(FoodStockRequest)
        .join(FoodInventoryItem, FoodInventoryItem.id == FoodStockRequest.item_id)
        .where(FoodStockRequest.school_id == school_id)
    )
    if req_status is not None:
        stmt = stmt.where(FoodStockRequest.status == req_status.value)

    rows = (await db.execute(stmt.order_by(FoodStockRequest.created_at.desc()))).all()
    user_ids = {r[0].requested_by_user_id for r in rows} | {
        r[0].fulfilled_by_user_id for r in rows if r[0].fulfilled_by_user_id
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
        FoodStockRequestOut(
            id=req.id,
            item_id=req.item_id,
            item_name=i_name,
            item_unit=i_unit,
            current_stock=float(cur_stock),
            quantity_requested=float(req.quantity_requested),
            purpose=req.purpose,
            needed_date=req.needed_date,
            status=FoodStockRequestStatus(req.status),
            requested_by_name=names.get(req.requested_by_user_id),
            fulfilled_by_name=(
                names.get(req.fulfilled_by_user_id) if req.fulfilled_by_user_id else None
            ),
            fulfilled_at=req.fulfilled_at,
            notes=req.notes,
            created_at=req.created_at,
        )
        for req, i_name, i_unit, cur_stock in rows
    ]


async def create_stock_request(
    db: AsyncSession, ctx: TenantContext, payload: FoodStockRequestCreate
) -> FoodStockRequestOut:
    """Cateress submits an ingredient requisition from the school food store."""
    item = (
        await db.execute(
            select(FoodInventoryItem).where(
                FoodInventoryItem.school_id == ctx.school.id,
                FoodInventoryItem.id == payload.item_id,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found")

    req = FoodStockRequest(
        school_id=ctx.school.id,
        item_id=item.id,
        quantity_requested=_dec(payload.quantity_requested),
        purpose=payload.purpose.strip(),
        needed_date=payload.needed_date or date.today(),
        status=FoodStockRequestStatus.PENDING.value,
        requested_by_user_id=ctx.user.id,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(req)
    await db.flush()
    items = await list_stock_requests(db, ctx.school.id)
    return next(i for i in items if i.id == req.id)


async def fulfill_stock_request(
    db: AsyncSession,
    ctx: TenantContext,
    request_id: UUID,
    payload: FoodStockRequestFulfill,
) -> FoodStockRequestOut:
    """Storekeeper issues/rejects a Cateress stock request and logs an auditable stock-out."""
    req = (
        await db.execute(
            select(FoodStockRequest).where(
                FoodStockRequest.school_id == ctx.school.id,
                FoodStockRequest.id == request_id,
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stock request not found")
    if req.status != FoodStockRequestStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Stock request is already {req.status}",
        )

    now = datetime.now(UTC)
    if payload.decision == FoodStockRequestStatus.ISSUED.value:
        item = (
            await db.execute(
                select(FoodInventoryItem).where(
                    FoodInventoryItem.school_id == ctx.school.id,
                    FoodInventoryItem.id == req.item_id,
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found")
        if item.current_stock < req.quantity_requested:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Insufficient store stock for {item.name} "
                    f"(available: {float(item.current_stock)} {item.unit})"
                ),
            )
        item.current_stock -= req.quantity_requested
        unit_cost = item.average_unit_cost
        total_cost = (req.quantity_requested * unit_cost).quantize(Decimal("0.01"))
        db.add(
            FoodStockTransaction(
                school_id=ctx.school.id,
                item_id=item.id,
                budget_id=None,
                transaction_type=StockTransactionType.STOCK_OUT.value,
                quantity=req.quantity_requested,
                unit_cost=unit_cost,
                total_cost=total_cost,
                transaction_date=date.today(),
                notes=f"Store issue for requisition: {req.purpose}",
                recorded_by_user_id=ctx.user.id,
            )
        )

    req.status = payload.decision
    req.fulfilled_by_user_id = ctx.user.id
    req.fulfilled_at = now
    if payload.notes:
        req.notes = payload.notes.strip()
    await db.flush()
    items = await list_stock_requests(db, ctx.school.id)
    return next(i for i in items if i.id == req.id)
