"""Add multi-role, assignable duties & Matron boarding exeats

Revision ID: 0018_roles_duties_exeats
Revises: 0017_security_governance
Create Date: 2026-12-30 21:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0018_roles_duties_exeats"
down_revision: str | None = "0017_security_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    jsonb = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    # 1. Multi-role & assignable duties on school_memberships
    op.add_column(
        "school_memberships",
        sa.Column("extra_roles_json", jsonb, nullable=False, server_default="[]"),
    )
    op.add_column(
        "school_memberships",
        sa.Column("duties_json", jsonb, nullable=False, server_default="[]"),
    )

    # 2. Boarder Leave-Outs / Exeats (managed by Matron / Boarding Master & Leadership)
    op.create_table(
        "boarding_exeats",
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
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("destination", sa.String(length=200), nullable=True),
        sa.Column("departure_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expected_return_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_return_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("escort_name", sa.String(length=140), nullable=True),
        sa.Column("escort_phone", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="approved"),
        sa.Column(
            "approved_by_user_id",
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
    op.create_index("ix_boarding_exeats_school_status", "boarding_exeats", ["school_id", "status"])

    op.execute("ALTER TABLE boarding_exeats ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE boarding_exeats FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY boarding_exeats_tenant_isolation ON boarding_exeats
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


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS boarding_exeats_tenant_isolation ON boarding_exeats;")
    op.execute("ALTER TABLE boarding_exeats DISABLE ROW LEVEL SECURITY;")
    op.drop_table("boarding_exeats")
    op.drop_column("school_memberships", "duties_json")
    op.drop_column("school_memberships", "extra_roles_json")
