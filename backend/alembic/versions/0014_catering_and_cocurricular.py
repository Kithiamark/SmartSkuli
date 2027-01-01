"""Add Catering (Food Budget, Inventory, Meal Timetable) & Co-Curricular (Events, Kits) with RLS

Revision ID: 0014_catering_and_cocurricular
Revises: 0013_finance_and_transport
Create Date: 2026-12-30 13:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_catering_and_cocurricular"
down_revision: str | None = "0013_finance_and_transport"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE5_TABLES = (
    "food_budgets",
    "food_inventory_items",
    "food_stock_transactions",
    "meal_timetables",
    "cocurricular_events",
    "cocurricular_participants",
    "sports_kit_items",
    "sports_kit_issues",
)


def _enable_strict_tenant_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
    op.execute(
        f"""
        CREATE POLICY {table_name}_tenant_isolation ON {table_name}
        USING (
            current_setting('app.is_platform_admin', true) = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
        )
        WITH CHECK (
            current_setting('app.is_platform_admin', true) = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
        );
        """
    )


def _disable_tenant_rls(table_name: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name};")
    op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY;")


def upgrade() -> None:
    # 1. Food Budgets
    op.create_table(
        "food_budgets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "academic_year_id",
            sa.Uuid(),
            sa.ForeignKey("academic_years.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "term_id",
            sa.Uuid(),
            sa.ForeignKey("terms.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("spent_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_food_budgets_school", "food_budgets", ["school_id"])

    # 2. Food Inventory Items
    op.create_table(
        "food_inventory_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "category", sa.String(length=28), nullable=False, server_default="grains_cereals"
        ),
        sa.Column("unit", sa.String(length=24), nullable=False, server_default="kg"),
        sa.Column("current_stock", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("reorder_level", sa.Numeric(12, 2), nullable=False, server_default="20.00"),
        sa.Column("average_unit_cost", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("school_id", "name", name="uq_food_inventory_name"),
    )

    # 3. Food Stock Transactions
    op.create_table(
        "food_stock_transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("food_inventory_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "budget_id",
            sa.Uuid(),
            sa.ForeignKey("food_budgets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "transaction_type", sa.String(length=20), nullable=False, server_default="stock_in"
        ),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_cost", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("supplier_name", sa.String(length=140), nullable=True),
        sa.Column("delivery_note_ref", sa.String(length=64), nullable=True),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "recorded_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_food_tx_item", "food_stock_transactions", ["item_id"])

    # 4. Meal Timetables
    op.create_table(
        "meal_timetables",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("meal_slot", sa.String(length=20), nullable=False),
        sa.Column("audience", sa.String(length=16), nullable=False, server_default="all"),
        sa.Column("menu_description", sa.String(length=300), nullable=False),
        sa.Column("serving_time", sa.String(length=24), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "school_id", "day_of_week", "meal_slot", "audience", name="uq_meal_timetable_slot"
        ),
    )

    # 5. Co-Curricular & Sports Events
    op.create_table(
        "cocurricular_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=28), nullable=False, server_default="sports"),
        sa.Column("sport_or_club", sa.String(length=80), nullable=True),
        sa.Column(
            "competition_level", sa.String(length=20), nullable=False, server_default="school"
        ),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("start_time", sa.String(length=24), nullable=True),
        sa.Column("venue", sa.String(length=160), nullable=True),
        sa.Column("patron_or_coach", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="upcoming"),
        sa.Column("results_summary", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_cocurricular_events_date", "cocurricular_events", ["school_id", "event_date"]
    )

    # 6. Co-Curricular Participants
    op.create_table(
        "cocurricular_participants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "event_id",
            sa.Uuid(),
            sa.ForeignKey("cocurricular_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role_or_position", sa.String(length=80), nullable=True),
        sa.Column(
            "attendance_status", sa.String(length=20), nullable=False, server_default="registered"
        ),
        sa.Column("award_or_remark", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "school_id", "event_id", "student_id", name="uq_cocurricular_participant"
        ),
    )

    # 7. Sports Kit Items
    op.create_table(
        "sports_kit_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("item_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column(
            "category", sa.String(length=28), nullable=False, server_default="jersey_uniform"
        ),
        sa.Column("sport_name", sa.String(length=80), nullable=True),
        sa.Column("size_or_spec", sa.String(length=60), nullable=True),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("condition", sa.String(length=24), nullable=False, server_default="good"),
        sa.Column("storage_location", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("school_id", "item_code", name="uq_sports_kit_code"),
    )

    # 8. Sports Kit Issues
    op.create_table(
        "sports_kit_issues",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "kit_item_id",
            sa.Uuid(),
            sa.ForeignKey("sports_kit_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "staff_membership_id",
            sa.Uuid(),
            sa.ForeignKey("school_memberships.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("issued_to_label", sa.String(length=140), nullable=False),
        sa.Column("quantity_issued", sa.Integer(), nullable=False, default=1),
        sa.Column("quantity_returned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("issued_date", sa.Date(), nullable=False),
        sa.Column("expected_return_date", sa.Date(), nullable=True),
        sa.Column("returned_date", sa.Date(), nullable=True),
        sa.Column("return_condition", sa.String(length=24), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="issued"),
        sa.Column(
            "issued_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_sports_kit_issues_item", "sports_kit_issues", ["kit_item_id"])

    for tbl in PHASE5_TABLES:
        _enable_strict_tenant_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(PHASE5_TABLES):
        _disable_tenant_rls(tbl)
        op.drop_table(tbl)
