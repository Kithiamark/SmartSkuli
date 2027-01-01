"""Add membership department, attendance_flags & whatsapp_logs with FORCE RLS

Revision ID: 0010_rbac_attendance_whatsapp
Revises: 0009_exams_grading_reports
Create Date: 2026-12-25 18:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_rbac_attendance_whatsapp"
down_revision: str | None = "0009_exams_grading_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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

    # 1. Add department column to school_memberships for Non-Teaching Staff scoping
    op.add_column(
        "school_memberships", sa.Column("department", sa.String(length=32), nullable=True)
    )
    op.create_index("ix_school_memberships_department", "school_memberships", ["department"])

    # 2. Automated Attendance Escalation Flags
    op.create_table(
        "attendance_flags",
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
            "stream_id",
            sa.Uuid(),
            sa.ForeignKey("streams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column(
            "flag_type",
            sa.String(length=32),
            nullable=False,
            server_default="unexcused_absence",
        ),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("consecutive_days", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
        sa.Column("parent_notified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("whatsapp_status", sa.String(length=24), nullable=True),
        sa.Column(
            "resolved_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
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
            "school_id",
            "student_id",
            "attendance_date",
            name="uq_attendance_flags_student_date",
        ),
    )
    op.create_index("ix_attendance_flags_school_id", "attendance_flags", ["school_id"])
    op.create_index("ix_attendance_flags_student_id", "attendance_flags", ["student_id"])
    op.create_index("ix_attendance_flags_stream_id", "attendance_flags", ["stream_id"])
    op.create_index("ix_attendance_flags_date", "attendance_flags", ["attendance_date"])
    op.create_index("ix_attendance_flags_status", "attendance_flags", ["status"])

    # 3. WhatsApp Outbound Delivery Log
    op.create_table(
        "whatsapp_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("recipient_phone", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="general"),
        sa.Column("message_body", sa.Text(), nullable=False),
        sa.Column(
            "provider_mode", sa.String(length=24), nullable=False, server_default="sandbox_mock"
        ),
        sa.Column("external_message_id", sa.String(length=120), nullable=True),
        sa.Column(
            "delivery_status", sa.String(length=24), nullable=False, server_default="delivered"
        ),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("metadata_json", jsonb, nullable=False, server_default="{}"),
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
    op.create_index("ix_whatsapp_logs_school_id", "whatsapp_logs", ["school_id"])
    op.create_index("ix_whatsapp_logs_recipient_user_id", "whatsapp_logs", ["recipient_user_id"])
    op.create_index("ix_whatsapp_logs_recipient_phone", "whatsapp_logs", ["recipient_phone"])
    op.create_index("ix_whatsapp_logs_category", "whatsapp_logs", ["category"])
    op.create_index("ix_whatsapp_logs_delivery_status", "whatsapp_logs", ["delivery_status"])

    for tbl in ("attendance_flags", "whatsapp_logs"):
        _enable_strict_tenant_rls(tbl)


def downgrade() -> None:
    for tbl in ("whatsapp_logs", "attendance_flags"):
        _disable_tenant_rls(tbl)
        op.drop_table(tbl)

    op.drop_index("ix_school_memberships_department", table_name="school_memberships")
    op.drop_column("school_memberships", "department")
