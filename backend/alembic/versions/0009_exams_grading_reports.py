"""Add Zeraki-style grading tables + CAT Google Docs/upload fields

Revision ID: 0009_exams_grading_reports
Revises: 0008_learning_notes_cats
Create Date: 2026-12-25 15:35:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_exams_grading_reports"
down_revision: str | Sequence[str] | None = "0008_learning_notes_cats"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GRADING_TABLES = (
    "grading_schemes",
    "exam_cycles",
    "exam_marks",
    "term_report_remarks",
)


def _enable_rls(table_name: str) -> None:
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


def upgrade() -> None:
    jsonb = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    # 1. Extend cat_assessments with KNEC header, Google Docs link, upload & marking scheme
    op.add_column("cat_assessments", sa.Column("paper_code", sa.String(length=32), nullable=True))
    op.add_column(
        "cat_assessments", sa.Column("department_name", sa.String(length=120), nullable=True)
    )
    op.add_column("cat_assessments", sa.Column("exam_date", sa.Date(), nullable=True))
    op.add_column("cat_assessments", sa.Column("google_doc_url", sa.Text(), nullable=True))
    op.add_column(
        "cat_assessments", sa.Column("attachment_name", sa.String(length=200), nullable=True)
    )
    op.add_column("cat_assessments", sa.Column("attachment_data_url", sa.Text(), nullable=True))
    op.add_column("cat_assessments", sa.Column("marking_scheme_markdown", sa.Text(), nullable=True))

    # 2. Grading Schemes (CBC 8-Point EE1-BE2 & KNEC 8-4-4 12-Point A-E)
    op.create_table(
        "grading_schemes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("curriculum_preset", sa.String(length=16), nullable=False, server_default="cbc"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("bands_json", jsonb, nullable=False, server_default="[]"),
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
        sa.UniqueConstraint("school_id", "name", name="uq_grading_schemes_school_name"),
    )
    op.create_index("ix_grading_schemes_school_id", "grading_schemes", ["school_id"])

    # 3. Termly Exam Cycles (Opener, CAT 1, Mid-Term, End-Term, Mock)
    op.create_table(
        "exam_cycles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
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
            sa.ForeignKey("terms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("exam_type", sa.String(length=20), nullable=False, server_default="cat"),
        sa.Column("weight_percent", sa.Numeric(5, 2), nullable=False, server_default="100"),
        sa.Column("max_score", sa.Numeric(6, 2), nullable=False, server_default="100"),
        sa.Column("exam_date", sa.Date(), nullable=True),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.UniqueConstraint("school_id", "term_id", "name", name="uq_exam_cycles_term_name"),
    )
    op.create_index("ix_exam_cycles_school_id", "exam_cycles", ["school_id"])
    op.create_index("ix_exam_cycles_academic_year_id", "exam_cycles", ["academic_year_id"])
    op.create_index("ix_exam_cycles_term_id", "exam_cycles", ["term_id"])

    # 4. Bulk Exam Marks
    op.create_table(
        "exam_marks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "exam_cycle_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("exam_cycles.id", ondelete="CASCADE"),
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
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("raw_score", sa.Numeric(6, 2), nullable=True),
        sa.Column("max_score", sa.Numeric(6, 2), nullable=False, server_default="100"),
        sa.Column("percentage", sa.Numeric(5, 2), nullable=True),
        sa.Column("grade_label", sa.String(length=16), nullable=True),
        sa.Column("points", sa.Numeric(4, 1), nullable=True),
        sa.Column("is_absent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("remarks", sa.String(length=255), nullable=True),
        sa.Column(
            "recorded_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.UniqueConstraint(
            "school_id",
            "exam_cycle_id",
            "student_id",
            "subject_id",
            name="uq_exam_marks_cycle_student_subject",
        ),
    )
    op.create_index("ix_exam_marks_school_id", "exam_marks", ["school_id"])
    op.create_index("ix_exam_marks_exam_cycle_id", "exam_marks", ["exam_cycle_id"])
    op.create_index("ix_exam_marks_student_id", "exam_marks", ["student_id"])
    op.create_index("ix_exam_marks_stream_id", "exam_marks", ["stream_id"])
    op.create_index("ix_exam_marks_subject_id", "exam_marks", ["subject_id"])

    # 5. Term Report Remarks & CBC Core Competencies
    op.create_table(
        "term_report_remarks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "term_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("terms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("class_teacher_remark", sa.Text(), nullable=True),
        sa.Column("principal_remark", sa.Text(), nullable=True),
        sa.Column("competencies_json", jsonb, nullable=False, server_default="{}"),
        sa.Column(
            "updated_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.UniqueConstraint("school_id", "term_id", "student_id", name="uq_term_report_remarks"),
    )
    op.create_index("ix_term_report_remarks_school_id", "term_report_remarks", ["school_id"])
    op.create_index("ix_term_report_remarks_term_id", "term_report_remarks", ["term_id"])
    op.create_index("ix_term_report_remarks_student_id", "term_report_remarks", ["student_id"])

    for tbl in GRADING_TABLES:
        _enable_rls(tbl)


def downgrade() -> None:
    for tbl in reversed(GRADING_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
        op.drop_table(tbl)

    for col in (
        "marking_scheme_markdown",
        "attachment_data_url",
        "attachment_name",
        "google_doc_url",
        "exam_date",
        "department_name",
        "paper_code",
    ):
        op.drop_column("cat_assessments", col)
