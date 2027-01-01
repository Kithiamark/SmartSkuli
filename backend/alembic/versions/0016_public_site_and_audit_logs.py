"""Add School Public Marketing Site, Admissions Inquiries & System Audit Logs with RLS

Revision ID: 0016_public_site_and_audit_logs
Revises: 0015_complaints_support_comms
Create Date: 2026-12-30 13:55:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0016_public_site_and_audit_logs"
down_revision: str | None = "0015_complaints_support_comms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE7_TABLES = ("school_public_sites", "admissions_inquiries", "system_audit_logs")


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

    # 1. School Public Marketing Sites
    op.create_table(
        "school_public_sites",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "template_key", sa.String(length=32), nullable=False, server_default="modern_orange"
        ),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("tagline", sa.String(length=200), nullable=True),
        sa.Column("hero_headline", sa.String(length=200), nullable=True),
        sa.Column("hero_subheadline", sa.Text(), nullable=True),
        sa.Column("about_text", sa.Text(), nullable=True),
        sa.Column("mission_text", sa.Text(), nullable=True),
        sa.Column("vision_text", sa.Text(), nullable=True),
        sa.Column("admissions_info", sa.Text(), nullable=True),
        sa.Column("contact_email", sa.String(length=160), nullable=True),
        sa.Column("contact_phone", sa.String(length=40), nullable=True),
        sa.Column("physical_address", sa.String(length=255), nullable=True),
        sa.Column("accent_color", sa.String(length=16), nullable=False, server_default="#EA580C"),
        sa.Column("custom_routes_json", jsonb, nullable=False, server_default="[]"),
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
        sa.UniqueConstraint("school_id", name="uq_school_public_sites_school"),
    )

    # 2. Admissions Inquiries
    op.create_table(
        "admissions_inquiries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("parent_name", sa.String(length=140), nullable=False),
        sa.Column("parent_phone", sa.String(length=32), nullable=False),
        sa.Column("parent_email", sa.String(length=160), nullable=True),
        sa.Column("learner_name", sa.String(length=140), nullable=False),
        sa.Column("target_grade", sa.String(length=60), nullable=True),
        sa.Column(
            "boarding_preference", sa.String(length=16), nullable=False, server_default="day"
        ),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="new"),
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
    op.create_index("ix_admissions_inquiries_school", "admissions_inquiries", ["school_id"])

    # 3. System Audit Logs
    op.create_table(
        "system_audit_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_name", sa.String(length=140), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=60), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("details_json", jsonb, nullable=False, server_default="{}"),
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
    op.create_index("ix_system_audit_logs_school", "system_audit_logs", ["school_id"])

    for tbl in PHASE7_TABLES:
        _enable_strict_tenant_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(PHASE7_TABLES):
        _disable_tenant_rls(tbl)
        op.drop_table(tbl)
