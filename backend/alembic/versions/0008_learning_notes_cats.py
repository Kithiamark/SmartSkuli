"""Add Zeraki-style learning_resources, cat_assessments, cat_questions, and cat_submissions with RLS

Revision ID: 0008_learning_notes_cats
Revises: 0007_teacher_staff_numbers
Create Date: 2026-12-25 15:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_learning_notes_cats"
down_revision: str | Sequence[str] | None = "0007_teacher_staff_numbers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enable_shared_catalog_rls(table_name: str) -> None:
    """
    Allows any school to SELECT its own private items PLUS published `saas_shared` items,
    while INSERT/UPDATE/DELETE are restricted strictly to the owning school or platform admin.
    """
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_select_policy ON {table_name}
        FOR SELECT
        USING (
            current_setting('app.is_platform_admin', true) = 'true'
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
            OR (visibility = 'saas_shared' AND is_published = true)
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY {table_name}_write_policy ON {table_name}
        FOR ALL
        USING (
            current_setting('app.is_platform_admin', true) = 'true'
            OR (
                school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
                AND visibility = 'school_private'
            )
        )
        WITH CHECK (
            current_setting('app.is_platform_admin', true) = 'true'
            OR (
                school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
                AND visibility = 'school_private'
            )
        )
        """
    )


def upgrade() -> None:
    jsonb = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.create_table(
        "learning_resources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "visibility", sa.String(length=24), nullable=False, server_default="school_private"
        ),
        sa.Column("curriculum_preset", sa.String(length=16), nullable=False, server_default="all"),
        sa.Column(
            "grade_level_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("grade_levels.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("grade_code", sa.String(length=20), nullable=True),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("subject_code", sa.String(length=24), nullable=False),
        sa.Column("subject_name", sa.String(length=120), nullable=False),
        sa.Column(
            "syllabus_topic_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("syllabus_topics.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("topic_title", sa.String(length=160), nullable=True),
        sa.Column(
            "resource_type", sa.String(length=24), nullable=False, server_default="study_note"
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.String(length=400), nullable=True),
        sa.Column("content_markdown", sa.Text(), nullable=True),
        sa.Column("external_url", sa.Text(), nullable=True),
        sa.Column("exam_year", sa.Integer(), nullable=True),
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
    )
    op.create_index("ix_learning_resources_school_id", "learning_resources", ["school_id"])
    op.create_index("ix_learning_resources_visibility", "learning_resources", ["visibility"])
    op.create_index("ix_learning_resources_subject_code", "learning_resources", ["subject_code"])
    op.create_index("ix_learning_resources_resource_type", "learning_resources", ["resource_type"])

    op.create_table(
        "cat_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "visibility", sa.String(length=24), nullable=False, server_default="school_private"
        ),
        sa.Column("curriculum_preset", sa.String(length=16), nullable=False, server_default="all"),
        sa.Column(
            "grade_level_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("grade_levels.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("grade_code", sa.String(length=20), nullable=True),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("subject_code", sa.String(length=24), nullable=False),
        sa.Column("subject_name", sa.String(length=120), nullable=False),
        sa.Column(
            "syllabus_topic_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("syllabus_topics.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("topic_title", sa.String(length=160), nullable=True),
        sa.Column(
            "term_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("terms.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column(
            "assessment_type", sa.String(length=24), nullable=False, server_default="topical_quiz"
        ),
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("total_marks", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("sync_to_gradebook", sa.Boolean(), nullable=False, server_default="true"),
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
    )
    op.create_index("ix_cat_assessments_school_id", "cat_assessments", ["school_id"])
    op.create_index("ix_cat_assessments_visibility", "cat_assessments", ["visibility"])
    op.create_index("ix_cat_assessments_subject_code", "cat_assessments", ["subject_code"])

    op.create_table(
        "cat_questions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("cat_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("question_type", sa.String(length=20), nullable=False, server_default="mcq"),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options_json", jsonb, nullable=False, server_default="[]"),
        sa.Column("correct_option", sa.String(length=8), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("marks", sa.Numeric(5, 2), nullable=False, server_default="1"),
        sa.Column("topic_tag", sa.String(length=120), nullable=True),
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
    )
    op.create_index("ix_cat_questions_school_id", "cat_questions", ["school_id"])
    op.create_index("ix_cat_questions_assessment_id", "cat_questions", ["assessment_id"])

    op.create_table(
        "cat_submissions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("cat_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "submitted_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("answers_json", jsonb, nullable=False, server_default="{}"),
        sa.Column("auto_score", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("manual_score", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("total_score", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("max_score", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("percentage", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("grade_label", sa.String(length=16), nullable=False, server_default="BE"),
        sa.Column("status", sa.String(length=28), nullable=False, server_default="graded"),
        sa.Column("synced_to_gradebook", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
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
    )
    op.create_index("ix_cat_submissions_school_id", "cat_submissions", ["school_id"])
    op.create_index("ix_cat_submissions_assessment_id", "cat_submissions", ["assessment_id"])
    op.create_index("ix_cat_submissions_student_id", "cat_submissions", ["student_id"])
    op.create_index("ix_cat_submissions_status", "cat_submissions", ["status"])

    # Enable PostgreSQL RLS on all 4 learning tables
    _enable_shared_catalog_rls("learning_resources")
    _enable_shared_catalog_rls("cat_assessments")

    # cat_questions: selectable if shared (school_id IS NULL) or owned by active school
    op.execute("ALTER TABLE cat_questions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE cat_questions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY cat_questions_select_policy ON cat_questions
        FOR SELECT
        USING (
            current_setting('app.is_platform_admin', true) = 'true'
            OR school_id IS NULL
            OR school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY cat_questions_write_policy ON cat_questions
        FOR ALL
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

    # cat_submissions: strictly tenant-isolated per school
    op.execute("ALTER TABLE cat_submissions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE cat_submissions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY cat_submissions_tenant_isolation ON cat_submissions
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


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS cat_submissions_tenant_isolation ON cat_submissions")
    op.drop_table("cat_submissions")

    op.execute("DROP POLICY IF EXISTS cat_questions_write_policy ON cat_questions")
    op.execute("DROP POLICY IF EXISTS cat_questions_select_policy ON cat_questions")
    op.drop_table("cat_questions")

    op.execute("DROP POLICY IF EXISTS cat_assessments_write_policy ON cat_assessments")
    op.execute("DROP POLICY IF EXISTS cat_assessments_select_policy ON cat_assessments")
    op.drop_table("cat_assessments")

    op.execute("DROP POLICY IF EXISTS learning_resources_write_policy ON learning_resources")
    op.execute("DROP POLICY IF EXISTS learning_resources_select_policy ON learning_resources")
    op.drop_table("learning_resources")
