"""Comprehensive student profiles, enrollments, guardians, medical, discipline, attendance + RLS

Revision ID: 0003_students_and_records
Revises: 0002_academics_structure
Create Date: 2026-12-25 12:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_students_and_records"
down_revision: str | Sequence[str] | None = "0002_academics_structure"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "students",
    "student_enrollments",
    "student_guardians",
    "student_medical_profiles",
    "student_clinic_visits",
    "discipline_records",
    "student_attendance",
)


def _enable_tenant_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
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
        )
        """
    )


def _ts_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "students",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("admission_number", sa.String(length=40), nullable=False),
        sa.Column("nemis_upi", sa.String(length=40), nullable=True),
        sa.Column("first_name", sa.String(length=80), nullable=False),
        sa.Column("middle_name", sa.String(length=80), nullable=True),
        sa.Column("last_name", sa.String(length=80), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("gender", sa.String(length=16), nullable=False, server_default="other"),
        sa.Column("admission_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("boarding_status", sa.String(length=16), nullable=False, server_default="day"),
        sa.Column("home_address", sa.Text(), nullable=True),
        sa.Column("previous_school", sa.String(length=160), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_ts_columns(),
        sa.UniqueConstraint("school_id", "admission_number", name="uq_students_school_adm_no"),
        sa.UniqueConstraint("school_id", "nemis_upi", name="uq_students_school_nemis_upi"),
    )
    op.create_index("ix_students_school_id", "students", ["school_id"])
    op.create_index("ix_students_user_id", "students", ["user_id"])
    op.create_index("ix_students_admission_number", "students", ["admission_number"])
    op.create_index("ix_students_status", "students", ["status"])

    op.create_table(
        "student_enrollments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "academic_year_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("academic_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "stream_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("streams.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("enrolled_on", sa.Date(), nullable=False),
        *_ts_columns(),
        sa.UniqueConstraint(
            "school_id", "student_id", "academic_year_id", name="uq_enrollments_student_year"
        ),
    )
    op.create_index("ix_student_enrollments_school_id", "student_enrollments", ["school_id"])
    op.create_index("ix_student_enrollments_student_id", "student_enrollments", ["student_id"])
    op.create_index(
        "ix_student_enrollments_academic_year_id", "student_enrollments", ["academic_year_id"]
    )
    op.create_index("ix_student_enrollments_stream_id", "student_enrollments", ["stream_id"])

    op.create_table(
        "student_guardians",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "guardian_membership_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("school_memberships.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "relationship_type", sa.String(length=24), nullable=False, server_default="guardian"
        ),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_pickup", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "receives_notifications", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        *_ts_columns(),
        sa.UniqueConstraint(
            "school_id", "student_id", "guardian_membership_id", name="uq_student_guardians_pair"
        ),
    )
    op.create_index("ix_student_guardians_school_id", "student_guardians", ["school_id"])
    op.create_index("ix_student_guardians_student_id", "student_guardians", ["student_id"])
    op.create_index(
        "ix_student_guardians_guardian_membership_id",
        "student_guardians",
        ["guardian_membership_id"],
    )

    op.create_table(
        "student_medical_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("blood_group", sa.String(length=8), nullable=True),
        sa.Column("allergies", sa.Text(), nullable=True),
        sa.Column("chronic_conditions", sa.Text(), nullable=True),
        sa.Column("medications", sa.Text(), nullable=True),
        sa.Column("special_needs", sa.Text(), nullable=True),
        sa.Column("doctor_name", sa.String(length=120), nullable=True),
        sa.Column("doctor_phone", sa.String(length=32), nullable=True),
        sa.Column("insurance_provider", sa.String(length=120), nullable=True),
        sa.Column("insurance_number", sa.String(length=60), nullable=True),
        sa.Column("emergency_contact_name", sa.String(length=120), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=32), nullable=True),
        sa.Column("emergency_contact_relationship", sa.String(length=40), nullable=True),
        *_ts_columns(),
        sa.UniqueConstraint("school_id", "student_id", name="uq_medical_profiles_student"),
    )
    op.create_index(
        "ix_student_medical_profiles_school_id", "student_medical_profiles", ["school_id"]
    )
    op.create_index(
        "ix_student_medical_profiles_student_id", "student_medical_profiles", ["student_id"]
    )

    op.create_table(
        "student_clinic_visits",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recorded_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("symptoms", sa.Text(), nullable=False),
        sa.Column("action_taken", sa.Text(), nullable=False),
        sa.Column(
            "referred_to_hospital", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("parent_notified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        *_ts_columns(),
    )
    op.create_index("ix_student_clinic_visits_school_id", "student_clinic_visits", ["school_id"])
    op.create_index("ix_student_clinic_visits_student_id", "student_clinic_visits", ["student_id"])
    op.create_index("ix_student_clinic_visits_visit_date", "student_clinic_visits", ["visit_date"])

    op.create_table(
        "discipline_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reported_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("incident_date", sa.Date(), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False, server_default="minor"),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="low"),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("action_taken", sa.Text(), nullable=True),
        sa.Column(
            "approval_status", sa.String(length=24), nullable=False, server_default="approved"
        ),
        sa.Column(
            "approved_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column(
            "visible_to_guardian", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("parent_notified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("resolution_status", sa.String(length=24), nullable=False, server_default="open"),
        *_ts_columns(),
    )
    op.create_index("ix_discipline_records_school_id", "discipline_records", ["school_id"])
    op.create_index("ix_discipline_records_student_id", "discipline_records", ["student_id"])
    op.create_index("ix_discipline_records_incident_date", "discipline_records", ["incident_date"])
    op.create_index(
        "ix_discipline_records_approval_status", "discipline_records", ["approval_status"]
    )

    op.create_table(
        "student_attendance",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "stream_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("streams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "academic_year_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("academic_years.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "term_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("terms.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="present"),
        sa.Column("remarks", sa.String(length=255), nullable=True),
        sa.Column(
            "marked_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_ts_columns(),
        sa.UniqueConstraint(
            "school_id", "student_id", "attendance_date", name="uq_student_attendance_daily"
        ),
    )
    op.create_index("ix_student_attendance_school_id", "student_attendance", ["school_id"])
    op.create_index("ix_student_attendance_student_id", "student_attendance", ["student_id"])
    op.create_index("ix_student_attendance_stream_id", "student_attendance", ["stream_id"])
    op.create_index(
        "ix_student_attendance_academic_year_id", "student_attendance", ["academic_year_id"]
    )
    op.create_index("ix_student_attendance_term_id", "student_attendance", ["term_id"])
    op.create_index(
        "ix_student_attendance_attendance_date", "student_attendance", ["attendance_date"]
    )

    for table in TENANT_TABLES:
        _enable_tenant_rls(table)


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.drop_table(table)
