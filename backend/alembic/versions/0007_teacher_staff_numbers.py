"""Add teacher/staff number to school_memberships for timetable clash prevention

Revision ID: 0007_teacher_staff_numbers
Revises: 0006_student_hub_enhancements
Create Date: 2026-12-25 14:48:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_teacher_staff_numbers"
down_revision: str | Sequence[str] | None = "0006_student_hub_enhancements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "school_memberships",
        sa.Column("staff_number", sa.String(length=32), nullable=True),
    )
    op.create_index(
        "ix_school_memberships_staff_number",
        "school_memberships",
        ["staff_number"],
    )
    op.create_unique_constraint(
        "uq_school_memberships_staff_number",
        "school_memberships",
        ["school_id", "staff_number"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_school_memberships_staff_number",
        "school_memberships",
        type_="unique",
    )
    op.drop_index("ix_school_memberships_staff_number", table_name="school_memberships")
    op.drop_column("school_memberships", "staff_number")
