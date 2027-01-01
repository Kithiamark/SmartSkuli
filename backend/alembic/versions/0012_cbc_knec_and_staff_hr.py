"""Add CAT difficulty/strands and Staff HR (profiles, leave, duty_rotas) with RLS

Revision ID: 0012_cbc_knec_and_staff_hr
Revises: 0011_learners_boarding_disc_med
Create Date: 2026-12-27 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_cbc_knec_and_staff_hr"
down_revision: str | None = "0011_learners_boarding_disc_med"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STAFF_TABLES = ("staff_profiles", "staff_leave_requests", "duty_rotas")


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

    # 1. Extend CAT assessments & questions with difficulty levels & covered CBC strands/topics
    op.add_column(
        "cat_assessments",
        sa.Column(
            "difficulty_level",
            sa.String(length=20),
            nullable=False,
            server_default="medium",
        ),
    )
    op.add_column(
        "cat_assessments",
        sa.Column("covered_topics_json", jsonb, nullable=False, server_default="[]"),
    )
    op.add_column(
        "cat_questions",
        sa.Column(
            "difficulty_level",
            sa.String(length=20),
            nullable=False,
            server_default="medium",
        ),
    )
    op.add_column(
        "cat_questions",
        sa.Column("bloom_level", sa.String(length=24), nullable=True),
    )

    # 2. Staff HR Profiles (Teaching TSC + Non-Teaching HR & Insurance)
    op.create_table(
        "staff_profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "membership_id",
            sa.Uuid(),
            sa.ForeignKey("school_memberships.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "staff_category", sa.String(length=20), nullable=False, server_default="teaching"
        ),
        sa.Column("designation", sa.String(length=120), nullable=True),
        sa.Column("tsc_number", sa.String(length=40), nullable=True),
        sa.Column("tsc_employment_terms", sa.String(length=24), nullable=True),
        sa.Column("job_group", sa.String(length=16), nullable=True),
        sa.Column("qualification", sa.String(length=120), nullable=True),
        sa.Column("tpad_status", sa.String(length=40), nullable=True),
        sa.Column("national_id_number", sa.String(length=32), nullable=True),
        sa.Column("kra_pin", sa.String(length=32), nullable=True),
        sa.Column("date_hired", sa.Date(), nullable=True),
        sa.Column("insurance_provider", sa.String(length=120), nullable=True),
        sa.Column("insurance_policy_number", sa.String(length=64), nullable=True),
        sa.Column("next_of_kin_name", sa.String(length=120), nullable=True),
        sa.Column("next_of_kin_phone", sa.String(length=32), nullable=True),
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
        sa.UniqueConstraint("school_id", "membership_id", name="uq_staff_profiles_membership"),
    )
    op.create_index("ix_staff_profiles_school", "staff_profiles", ["school_id"])
    op.create_index("ix_staff_profiles_category", "staff_profiles", ["staff_category"])
    op.create_index("ix_staff_profiles_tsc", "staff_profiles", ["tsc_number"])

    # 3. Staff Leave Requests
    op.create_table(
        "staff_leave_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "membership_id",
            sa.Uuid(),
            sa.ForeignKey("school_memberships.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("leave_type", sa.String(length=24), nullable=False, server_default="annual"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("days_requested", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column(
            "reviewed_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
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
    op.create_index("ix_staff_leave_school", "staff_leave_requests", ["school_id"])
    op.create_index("ix_staff_leave_status", "staff_leave_requests", ["status"])

    # 4. Weekly Duty Rotas & Non-Teaching Shift Schedules
    op.create_table(
        "duty_rotas",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "membership_id",
            sa.Uuid(),
            sa.ForeignKey("school_memberships.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rota_type", sa.String(length=28), nullable=False, server_default="teacher_on_duty"
        ),
        sa.Column("week_start_date", sa.Date(), nullable=False),
        sa.Column("week_end_date", sa.Date(), nullable=False),
        sa.Column("shift_label", sa.String(length=80), nullable=False),
        sa.Column("area_or_station", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "assigned_by_user_id",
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
    op.create_index("ix_duty_rotas_school", "duty_rotas", ["school_id"])
    op.create_index("ix_duty_rotas_week", "duty_rotas", ["week_start_date"])

    for tbl in STAFF_TABLES:
        _enable_strict_tenant_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(STAFF_TABLES):
        _disable_tenant_rls(tbl)
        op.drop_table(tbl)

    op.drop_column("cat_questions", "bloom_level")
    op.drop_column("cat_questions", "difficulty_level")
    op.drop_column("cat_assessments", "covered_topics_json")
    op.drop_column("cat_assessments", "difficulty_level")
