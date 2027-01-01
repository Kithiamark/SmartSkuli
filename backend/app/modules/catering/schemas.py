from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.catering.models import (
    FoodCategory,
    FoodStockRequestStatus,
    MealSlot,
    StockTransactionType,
)


class FoodBudgetCreate(BaseModel):
    term_id: UUID | None = None
    title: str = Field(min_length=2, max_length=140)
    allocated_amount: float = Field(gt=0)
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class FoodBudgetOut(BaseModel):
    id: UUID
    term_id: UUID | None = None
    term_name: str | None = None
    title: str
    allocated_amount: float
    spent_amount: float
    remaining_amount: float
    utilization_percent: float
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = None
    is_active: bool


class FoodInventoryItemCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: FoodCategory = FoodCategory.GRAINS_CEREALS
    unit: str = Field(default="kg", min_length=1, max_length=24)
    reorder_level: float = Field(default=20.0, ge=0)
    notes: str | None = Field(default=None, max_length=255)


class FoodInventoryItemOut(BaseModel):
    id: UUID
    name: str
    category: FoodCategory
    unit: str
    current_stock: float
    reorder_level: float
    is_low_stock: bool
    average_unit_cost: float
    estimated_stock_value: float
    notes: str | None = None


class FoodStockTransactionCreate(BaseModel):
    item_id: UUID
    budget_id: UUID | None = None
    transaction_type: StockTransactionType = StockTransactionType.STOCK_IN
    quantity: float = Field(gt=0)
    unit_cost: float = Field(default=0.0, ge=0)
    supplier_name: str | None = Field(default=None, max_length=140)
    delivery_note_ref: str | None = Field(default=None, max_length=64)
    transaction_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class FoodStockTransactionOut(BaseModel):
    id: UUID
    item_id: UUID
    item_name: str
    item_unit: str
    budget_id: UUID | None = None
    budget_title: str | None = None
    transaction_type: StockTransactionType
    quantity: float
    unit_cost: float
    total_cost: float
    supplier_name: str | None = None
    delivery_note_ref: str | None = None
    transaction_date: date
    notes: str | None = None
    recorded_by_name: str | None = None
    created_at: datetime


class MealTimetableUpsert(BaseModel):
    day_of_week: int = Field(ge=1, le=7)
    meal_slot: MealSlot
    audience: str = Field(default="all", pattern="^(all|boarding|day)$")
    menu_description: str = Field(min_length=2, max_length=300)
    serving_time: str | None = Field(default=None, max_length=24)
    notes: str | None = Field(default=None, max_length=255)


class MealTimetableOut(BaseModel):
    id: UUID
    day_of_week: int
    meal_slot: MealSlot
    audience: str
    menu_description: str
    serving_time: str | None = None
    notes: str | None = None


class FoodStockRequestCreate(BaseModel):
    item_id: UUID
    quantity_requested: float = Field(gt=0)
    purpose: str = Field(min_length=3, max_length=255)
    needed_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class FoodStockRequestFulfill(BaseModel):
    decision: str = Field(pattern="^(issued|rejected)$")
    notes: str | None = Field(default=None, max_length=500)


class FoodStockRequestOut(BaseModel):
    id: UUID
    item_id: UUID
    item_name: str
    item_unit: str
    current_stock: float
    quantity_requested: float
    purpose: str
    needed_date: date
    status: FoodStockRequestStatus
    requested_by_name: str | None = None
    fulfilled_by_name: str | None = None
    fulfilled_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
