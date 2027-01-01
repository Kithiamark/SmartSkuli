from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class FoodCategory(StrEnum):
    GRAINS_CEREALS = "grains_cereals"
    LEGUMES_PROTEINS = "legumes_proteins"
    VEGETABLES_FRUITS = "vegetables_fruits"
    DAIRY = "dairy"
    OILS_SPICES = "oils_spices"
    FUEL_UTILITIES = "fuel_utilities"
    OTHER = "other"


class StockTransactionType(StrEnum):
    STOCK_IN = "stock_in"
    STOCK_OUT = "stock_out"
    WASTAGE = "wastage"
    ADJUSTMENT = "adjustment"


class MealSlot(StrEnum):
    BREAKFAST = "breakfast"
    MID_MORNING = "mid_morning"
    LUNCH = "lunch"
    SUPPER = "supper"


class FoodStockRequestStatus(StrEnum):
    PENDING = "pending"
    ISSUED = "issued"
    REJECTED = "rejected"


class FoodBudget(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Whole-school catering budget per term/period tracked against procurement spend."""

    __tablename__ = "food_budgets"

    academic_year_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    term_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("terms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    spent_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FoodInventoryItem(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Master food store item with live stock balance, unit, and low-stock reorder level."""

    __tablename__ = "food_inventory_items"
    __table_args__ = (UniqueConstraint("school_id", "name", name="uq_food_inventory_name"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(
        String(28), nullable=False, default=FoodCategory.GRAINS_CEREALS.value
    )
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="kg")
    current_stock: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    reorder_level: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("20.00")
    )
    average_unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)


class FoodStockTransaction(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Stock-In deliveries (with supplier & unit cost) and daily Kitchen Stock-Out ledger."""

    __tablename__ = "food_stock_transactions"

    item_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("food_inventory_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    budget_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("food_budgets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    transaction_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=StockTransactionType.STOCK_IN.value, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    supplier_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    delivery_note_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class MealTimetableEntry(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Weekly school meal timetable (Mon–Sun × Breakfast / Mid-Morning / Lunch / Supper)."""

    __tablename__ = "meal_timetables"
    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "day_of_week",
            "meal_slot",
            "audience",
            name="uq_meal_timetable_slot",
        ),
    )

    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=Mon .. 7=Sun
    meal_slot: Mapped[str] = mapped_column(String(20), nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    menu_description: Mapped[str] = mapped_column(String(300), nullable=False)
    serving_time: Mapped[str | None] = mapped_column(String(24), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)


class FoodStockRequest(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """
    Separation-of-duties stock requisition: Cateress requests ingredients from Store;
    Storekeeper (inventory department) reviews and issues stock from the store.
    """

    __tablename__ = "food_stock_requests"

    item_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("food_inventory_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity_requested: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    purpose: Mapped[str] = mapped_column(String(255), nullable=False)
    needed_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FoodStockRequestStatus.PENDING.value, index=True
    )
    requested_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    fulfilled_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
