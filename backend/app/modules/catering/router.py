from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ADMIN_OR_HEADMASTER_ROLES,
    ALL_STAFF_ROLES,
    FINANCE_ROLES,
    TenantContext,
    require_departments,
    require_school_roles,
)
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.catering.models import FoodStockRequestStatus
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
from app.modules.catering.service import (
    create_food_budget,
    create_inventory_item,
    create_stock_request,
    fulfill_stock_request,
    list_food_budgets,
    list_inventory_items,
    list_meal_timetable,
    list_stock_requests,
    list_stock_transactions,
    record_stock_transaction,
    upsert_meal_timetable,
)

router = APIRouter(
    prefix="/catering",
    tags=["Whole-School Food Budget, Catering & Meal Timetable (Tenant-Scoped)"],
)

CateringManagers = Annotated[
    TenantContext,
    Depends(
        require_departments(
            StaffDepartment.CATERING, StaffDepartment.INVENTORY, allow_roles=FINANCE_ROLES
        )
    ),
]
Storekeepers = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.INVENTORY, allow_roles=FINANCE_ROLES)),
]
KitchenStaff = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.CATERING, allow_roles=ADMIN_OR_HEADMASTER_ROLES)),
]
StaffOrGuardian = Annotated[
    TenantContext,
    Depends(require_school_roles(*ALL_STAFF_ROLES, SchoolRole.GUARDIAN)),
]


@router.get("/budgets", response_model=list[FoodBudgetOut])
async def get_food_budgets(
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[FoodBudgetOut]:
    """Whole-school food budgets tracked against actual procurement spend."""
    return await list_food_budgets(db, ctx.school.id)


@router.post("/budgets", response_model=FoodBudgetOut, status_code=status.HTTP_201_CREATED)
async def add_food_budget(
    payload: FoodBudgetCreate,
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FoodBudgetOut:
    return await create_food_budget(db, ctx.school.id, payload)


@router.get("/inventory", response_model=list[FoodInventoryItemOut])
async def get_food_inventory(
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[FoodInventoryItemOut]:
    return await list_inventory_items(db, ctx.school.id)


@router.post("/inventory", response_model=FoodInventoryItemOut, status_code=status.HTTP_201_CREATED)
async def add_food_inventory_item(
    payload: FoodInventoryItemCreate,
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FoodInventoryItemOut:
    return await create_inventory_item(db, ctx.school.id, payload)


@router.get("/transactions", response_model=list[FoodStockTransactionOut])
async def get_stock_transactions(
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
    budget_id: Annotated[UUID | None, Query()] = None,
    item_id: Annotated[UUID | None, Query()] = None,
) -> list[FoodStockTransactionOut]:
    return await list_stock_transactions(db, ctx.school.id, budget_id=budget_id, item_id=item_id)


@router.post(
    "/transactions", response_model=FoodStockTransactionOut, status_code=status.HTTP_201_CREATED
)
async def log_stock_transaction(
    payload: FoodStockTransactionCreate,
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FoodStockTransactionOut:
    """Log food Stock-In delivery (auto-updates stock & budget spend) or Kitchen Stock-Out."""
    return await record_stock_transaction(db, ctx, payload)


@router.get("/meal-timetable", response_model=list[MealTimetableOut])
async def get_meal_timetable(
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[MealTimetableOut]:
    """Weekly school meal timetable (visible to Staff and Parents)."""
    return await list_meal_timetable(db, ctx.school.id)


@router.put("/meal-timetable", response_model=MealTimetableOut)
async def save_meal_timetable_slot(
    payload: MealTimetableUpsert,
    ctx: KitchenStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MealTimetableOut:
    """Update weekly meal plan (Catering staff / Kitchen manager or Leadership)."""
    return await upsert_meal_timetable(db, ctx.school.id, payload)


@router.get("/stock-requests", response_model=list[FoodStockRequestOut])
async def get_stock_requests(
    ctx: CateringManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
    req_status: Annotated[FoodStockRequestStatus | None, Query(alias="status")] = None,
) -> list[FoodStockRequestOut]:
    """List kitchen ingredient requisitions submitted by Cateress for Storekeeper fulfillment."""
    return await list_stock_requests(db, ctx.school.id, req_status=req_status)


@router.post(
    "/stock-requests",
    response_model=FoodStockRequestOut,
    status_code=status.HTTP_201_CREATED,
)
async def submit_stock_request(
    payload: FoodStockRequestCreate,
    ctx: KitchenStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FoodStockRequestOut:
    """Cateress requests food ingredients from the school store."""
    return await create_stock_request(db, ctx, payload)


@router.post("/stock-requests/{request_id}/fulfill", response_model=FoodStockRequestOut)
async def issue_or_reject_stock_request(
    request_id: UUID,
    payload: FoodStockRequestFulfill,
    ctx: Storekeepers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FoodStockRequestOut:
    """Storekeeper (inventory) issues stock for a kitchen request or rejects it."""
    return await fulfill_stock_request(db, ctx, request_id, payload)
