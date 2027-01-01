"""Add Kenya Senior School Pathways, KEMIS fields & ODPC compliance tables

Revision ID: 0019_kenya_pathways_kemis_odpc
Revises: 0018_roles_duties_exeats
Create Date: 2026-12-31 12:35:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019_kenya_pathways_kemis_odpc"
down_revision: str | None = "0018_roles_duties_exeats"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RLS_TABLES = (
    "student_pathway_selections",
    "student_subject_selections",
    "student_guardian_consents",
    "medical_access_logs",
    "school_data_retention_policies",
)


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
    op.execute(
        f"""
        CREATE POLICY {table}_tenant_isolation ON {table}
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


def _disable_rls(table: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")


def upgrade() -> None:
    # 1. Subject pathway tag (core | stem | social_sciences | arts_sports)
    op.add_column(
        "subjects",
        sa.Column("pathway_code", sa.String(length=32), nullable=True),
    )

    # 2. Additional official KEMIS learner fields (non-destructive)
    op.add_column(
        "students",
        sa.Column("nationality", sa.String(length=60), nullable=False, server_default="Kenyan"),
    )
    op.add_column(
        "students",
        sa.Column("county_of_birth", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "students",
        sa.Column("sub_county_of_birth", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "students",
        sa.Column("orphan_status", sa.String(length=24), nullable=True),
    )
    op.add_column(
        "students",
        sa.Column("religion", sa.String(length=40), nullable=True),
    )

    # 3. Grades 10–12 CBC Senior School Pathway selection per learner per academic year
    op.create_table(
        "student_pathway_selections",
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
        sa.Column("pathway_code", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "selected_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            name="uq_student_pathway_year",
        ),
    )
    op.create_index(
        "ix_student_pathway_school_student",
        "student_pathway_selections",
        ["school_id", "student_id"],
    )

    # 4. Grades 10–12 explicit per-learner subject selections (core + chosen pathway electives)
    op.create_table(
        "student_subject_selections",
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
            "subject_id",
            sa.Uuid(),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_core", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "selected_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "school_id",
            "student_id",
            "academic_year_id",
            "subject_id",
            name="uq_student_subject_selection_year",
        ),
    )
    op.create_index(
        "ix_student_subject_sel_school_student",
        "student_subject_selections",
        ["school_id", "student_id"],
    )

    # 5. ODPC Children's Data — Guardian Consent Records
    op.create_table(
        "student_guardian_consents",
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
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("guardian_name", sa.String(length=140), nullable=True),
        sa.Column(
            "guardian_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "recorded_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "school_id",
            "student_id",
            "purpose",
            name="uq_student_consent_purpose",
        ),
    )
    op.create_index(
        "ix_student_consents_school_student",
        "student_guardian_consents",
        ["school_id", "student_id"],
    )

    # 6. ODPC Immutable Medical Access Audit Logs
    op.create_table(
        "medical_access_logs",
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
            "actor_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_name", sa.String(length=140), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("actor_department", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("resource", sa.String(length=40), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_medical_access_school_student_created",
        "medical_access_logs",
        ["school_id", "student_id", "created_at"],
    )

    # 7. ODPC Data Retention & DPO Policy per School
    op.create_table(
        "school_data_retention_policies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("academic_records_years", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("medical_records_years", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("discipline_records_years", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("finance_records_years", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("admissions_inquiries_years", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("inactive_guardian_years", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("dpo_name", sa.String(length=140), nullable=True),
        sa.Column("dpo_email", sa.String(length=160), nullable=True),
        sa.Column("odpc_registration_number", sa.String(length=80), nullable=True),
        sa.Column("child_data_safeguards_note", sa.Text(), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    for tbl in RLS_TABLES:
        _enable_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(RLS_TABLES):
        _disable_rls(tbl)
        op.drop_table(tbl)

    for col in (
        "religion",
        "orphan_status",
        "sub_county_of_birth",
        "county_of_birth",
        "nationality",
    ):
        op.drop_column("students", col)
    op.drop_column("subjects", "pathway_code")
