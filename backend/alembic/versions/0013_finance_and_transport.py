"""Add Bursar Finance (M-Pesa/Bank/Visa, Installments, Ledger) & Transport tables with RLS

Revision ID: 0013_finance_and_transport
Revises: 0012_cbc_knec_and_staff_hr
Create Date: 2026-12-30 12:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_finance_and_transport"
down_revision: str | None = "0012_cbc_knec_and_staff_hr"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE4_TABLES = (
    "transport_routes",
    "transport_stops",
    "student_transport_assignments",
    "school_payment_configs",
    "fee_structures",
    "student_fee_invoices",
    "fee_installment_plans",
    "fee_payments",
    "fee_ledger_entries",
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
    jsonb = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    # 1. Transport Routes
    op.create_table(
        "transport_routes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("zone_label", sa.String(length=60), nullable=True),
        sa.Column("vehicle_reg", sa.String(length=32), nullable=True),
        sa.Column("driver_name", sa.String(length=120), nullable=True),
        sa.Column("driver_phone", sa.String(length=32), nullable=True),
        sa.Column("attendant_name", sa.String(length=120), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="33"),
        sa.Column("termly_fee_two_way", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("termly_fee_one_way", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("departure_time", sa.String(length=16), nullable=True),
        sa.Column("return_time", sa.String(length=16), nullable=True),
        sa.Column("color_hex", sa.String(length=16), nullable=False, server_default="#EA580C"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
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
        sa.UniqueConstraint("school_id", "code", name="uq_transport_routes_code"),
    )
    op.create_index("ix_transport_routes_school", "transport_routes", ["school_id"])

    # 2. Transport Stops
    op.create_table(
        "transport_stops",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "route_id",
            sa.Uuid(),
            sa.ForeignKey("transport_routes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("landmark", sa.String(length=160), nullable=True),
        sa.Column("stop_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("pickup_time", sa.String(length=16), nullable=True),
        sa.Column("dropoff_time", sa.String(length=16), nullable=True),
        sa.Column("zone_fee_override", sa.Numeric(12, 2), nullable=True),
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
    op.create_index("ix_transport_stops_route", "transport_stops", ["route_id"])

    # 3. Student Transport Assignments
    op.create_table(
        "student_transport_assignments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "academic_year_id",
            sa.Uuid(),
            sa.ForeignKey("academic_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "route_id",
            sa.Uuid(),
            sa.ForeignKey("transport_routes.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "stop_id",
            sa.Uuid(),
            sa.ForeignKey("transport_stops.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("trip_mode", sa.String(length=20), nullable=False, server_default="two_way"),
        sa.Column("agreed_termly_fee", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("pickup_notes", sa.String(length=255), nullable=True),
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
        sa.UniqueConstraint(
            "school_id", "student_id", "academic_year_id", name="uq_student_transport_year"
        ),
    )
    op.create_index("ix_student_transport_student", "student_transport_assignments", ["student_id"])

    # 4. School Payment Configs (Per-School M-Pesa Paybill/Till + Bank + Visa)
    op.create_table(
        "school_payment_configs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mpesa_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "mpesa_mode", sa.String(length=24), nullable=False, server_default="sandbox_mock"
        ),
        sa.Column(
            "mpesa_channel_type", sa.String(length=16), nullable=False, server_default="paybill"
        ),
        sa.Column("mpesa_shortcode", sa.String(length=24), nullable=True),
        sa.Column("mpesa_till_number", sa.String(length=24), nullable=True),
        sa.Column("mpesa_account_prefix", sa.String(length=24), nullable=True),
        sa.Column("mpesa_consumer_key_enc", sa.Text(), nullable=True),
        sa.Column("mpesa_consumer_secret_enc", sa.Text(), nullable=True),
        sa.Column("mpesa_passkey_enc", sa.Text(), nullable=True),
        sa.Column("mpesa_callback_url", sa.String(length=300), nullable=True),
        sa.Column("bank_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("bank_name", sa.String(length=120), nullable=True),
        sa.Column("bank_branch", sa.String(length=120), nullable=True),
        sa.Column("bank_account_name", sa.String(length=160), nullable=True),
        sa.Column("bank_account_number", sa.String(length=64), nullable=True),
        sa.Column("bank_paybill_or_swift", sa.String(length=40), nullable=True),
        sa.Column("visa_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("visa_mode", sa.String(length=24), nullable=False, server_default="sandbox_mock"),
        sa.Column("visa_merchant_id", sa.String(length=80), nullable=True),
        sa.Column("visa_api_key_enc", sa.Text(), nullable=True),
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
        sa.UniqueConstraint("school_id", name="uq_school_payment_configs_school"),
    )

    # 5. Fee Structures
    op.create_table(
        "fee_structures",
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
            sa.ForeignKey("academic_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "term_id",
            sa.Uuid(),
            sa.ForeignKey("terms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "grade_level_id",
            sa.Uuid(),
            sa.ForeignKey("grade_levels.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("boarding_status", sa.String(length=16), nullable=False, server_default="all"),
        sa.Column("items_json", jsonb, nullable=False, server_default="[]"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("due_date", sa.Date(), nullable=True),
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
    op.create_index("ix_fee_structures_term", "fee_structures", ["school_id", "term_id"])

    # 6. Student Fee Invoices
    op.create_table(
        "student_fee_invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "academic_year_id",
            sa.Uuid(),
            sa.ForeignKey("academic_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "term_id",
            sa.Uuid(),
            sa.ForeignKey("terms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("invoice_number", sa.String(length=40), nullable=False),
        sa.Column(
            "tuition_and_core_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"
        ),
        sa.Column("boarding_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("transport_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("other_charges_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_billed", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_paid", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("balance", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("extended_due_date", sa.Date(), nullable=True),
        sa.Column("extension_reason", sa.Text(), nullable=True),
        sa.Column(
            "extension_approved_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="unpaid"),
        sa.Column("line_items_json", jsonb, nullable=False, server_default="[]"),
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
        sa.UniqueConstraint(
            "school_id", "student_id", "term_id", name="uq_student_fee_invoice_term"
        ),
        sa.UniqueConstraint("school_id", "invoice_number", name="uq_student_fee_invoice_number"),
    )
    op.create_index("ix_student_fee_invoices_student", "student_fee_invoices", ["student_id"])
    op.create_index(
        "ix_student_fee_invoices_status", "student_fee_invoices", ["school_id", "status"]
    )

    # 7. Fee Installment Plans
    op.create_table(
        "fee_installment_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("student_fee_invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("installment_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("amount_due", sa.Numeric(12, 2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("extended_due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column(
            "approved_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    )
    op.create_index("ix_fee_installments_invoice", "fee_installment_plans", ["invoice_id"])

    # 8. Fee Payments
    op.create_table(
        "fee_payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("student_fee_invoices.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("receipt_number", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="KES"),
        sa.Column("external_reference", sa.String(length=80), nullable=True),
        sa.Column("checkout_request_id", sa.String(length=100), nullable=True),
        sa.Column("payer_name", sa.String(length=120), nullable=True),
        sa.Column("payer_phone", sa.String(length=32), nullable=True),
        sa.Column("account_reference", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="completed"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "reconciled_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("raw_payload_json", jsonb, nullable=False, server_default="{}"),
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
        sa.UniqueConstraint("school_id", "receipt_number", name="uq_fee_payments_receipt"),
        sa.UniqueConstraint("school_id", "external_reference", name="uq_fee_payments_external_ref"),
    )
    op.create_index("ix_fee_payments_student", "fee_payments", ["student_id"])
    op.create_index("ix_fee_payments_status", "fee_payments", ["school_id", "status"])

    # 9. Fee Ledger Entries
    op.create_table(
        "fee_ledger_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("student_fee_invoices.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "payment_id",
            sa.Uuid(),
            sa.ForeignKey("fee_payments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("entry_type", sa.String(length=24), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("debit_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("credit_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("running_balance", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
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
    op.create_index("ix_fee_ledger_student", "fee_ledger_entries", ["student_id"])

    for tbl in PHASE4_TABLES:
        _enable_strict_tenant_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(PHASE4_TABLES):
        _disable_tenant_rls(tbl)
        op.drop_table(tbl)
