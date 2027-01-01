"""Add learner lifecycle, NEMIS fields, boarding houses/checklists & immunizations

Revision ID: 0011_learners_boarding_disc_med
Revises: 0010_rbac_attendance_whatsapp
Create Date: 2026-12-27 10:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_learners_boarding_disc_med"
down_revision: str | None = "0010_rbac_attendance_whatsapp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TABLES = (
    "student_lifecycle_events",
    "boarding_houses",
    "student_boarding_assignments",
    "student_requirement_checklists",
    "student_immunizations",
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
    # 1. Extend students with NEMIS birth cert, KNEC assessment no & graduation tracking
    op.add_column(
        "students", sa.Column("birth_certificate_number", sa.String(length=40), nullable=True)
    )
    op.add_column(
        "students", sa.Column("knec_assessment_number", sa.String(length=40), nullable=True)
    )
    op.add_column("students", sa.Column("graduation_year", sa.Integer(), nullable=True))
    op.add_column(
        "students",
        sa.Column(
            "graduation_status",
            sa.String(length=24),
            nullable=True,
            server_default="not_graduated",
        ),
    )

    # 2. Extend discipline_records with suspension/expulsion effective dates & auto status flag
    op.add_column("discipline_records", sa.Column("effective_start_date", sa.Date(), nullable=True))
    op.add_column("discipline_records", sa.Column("effective_end_date", sa.Date(), nullable=True))
    op.add_column(
        "discipline_records",
        sa.Column(
            "auto_updated_student_status",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    # 3. Student Lifecycle Events (transfers in/out, class repeats, graduation, reinstatement)
    op.create_table(
        "student_lifecycle_events",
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
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column(
            "from_stream_id",
            sa.Uuid(),
            sa.ForeignKey("streams.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "to_stream_id",
            sa.Uuid(),
            sa.ForeignKey("streams.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("external_school_name", sa.String(length=160), nullable=True),
        sa.Column("clearance_reference", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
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
    op.create_index("ix_lifecycle_events_school", "student_lifecycle_events", ["school_id"])
    op.create_index("ix_lifecycle_events_student", "student_lifecycle_events", ["student_id"])
    op.create_index("ix_lifecycle_events_type", "student_lifecycle_events", ["event_type"])

    # 4. Boarding Houses / Dormitories
    op.create_table(
        "boarding_houses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column(
            "gender_restriction", sa.String(length=16), nullable=False, server_default="mixed"
        ),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="40"),
        sa.Column("patron_or_matron", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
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
        sa.UniqueConstraint("school_id", "name", name="uq_boarding_houses_school_name"),
    )
    op.create_index("ix_boarding_houses_school", "boarding_houses", ["school_id"])

    # 5. Student Boarding Assignments
    op.create_table(
        "student_boarding_assignments",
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
            "house_id",
            sa.Uuid(),
            sa.ForeignKey("boarding_houses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "academic_year_id",
            sa.Uuid(),
            sa.ForeignKey("academic_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("bed_number", sa.String(length=32), nullable=True),
        sa.Column("assigned_on", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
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
            "academic_year_id",
            name="uq_boarding_assign_student_year",
        ),
    )
    op.create_index("ix_boarding_assign_school", "student_boarding_assignments", ["school_id"])
    op.create_index("ix_boarding_assign_house", "student_boarding_assignments", ["house_id"])

    # 6. Boarding / Day Requirement Checklists
    op.create_table(
        "student_requirement_checklists",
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
        sa.Column("boarding_type", sa.String(length=16), nullable=False, server_default="day"),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="uniform"),
        sa.Column("item_name", sa.String(length=140), nullable=False),
        sa.Column("required_quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "updated_by_user_id",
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
    op.create_index("ix_req_checklists_school", "student_requirement_checklists", ["school_id"])
    op.create_index("ix_req_checklists_student", "student_requirement_checklists", ["student_id"])

    # 7. Student Immunizations
    op.create_table(
        "student_immunizations",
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
        sa.Column("vaccine_name", sa.String(length=120), nullable=False),
        sa.Column("dose_label", sa.String(length=40), nullable=True),
        sa.Column("administered_date", sa.Date(), nullable=False),
        sa.Column("next_due_date", sa.Date(), nullable=True),
        sa.Column("provider_or_clinic", sa.String(length=140), nullable=True),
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
    op.create_index("ix_immunizations_school", "student_immunizations", ["school_id"])
    op.create_index("ix_immunizations_student", "student_immunizations", ["student_id"])

    for tbl in NEW_TABLES:
        _enable_strict_tenant_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(NEW_TABLES):
        _disable_tenant_rls(tbl)
        op.drop_table(tbl)

    op.drop_column("discipline_records", "auto_updated_student_status")
    op.drop_column("discipline_records", "effective_end_date")
    op.drop_column("discipline_records", "effective_start_date")

    op.drop_column("students", "graduation_status")
    op.drop_column("students", "graduation_year")
    op.drop_column("students", "knec_assessment_number")
    op.drop_column("students", "birth_certificate_number")
