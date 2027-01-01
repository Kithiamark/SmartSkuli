"""Add syllabus_topics (topics / CBC strands) table with PostgreSQL RLS

Revision ID: 0005_academics_syllabus_topics
Revises: 0004_timetables_notifications
Create Date: 2026-12-25 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_academics_syllabus_topics"
down_revision: str | Sequence[str] | None = "0004_timetables_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "syllabus_topics",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "grade_level_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("grade_levels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("term_number", sa.Integer(), nullable=True),
        sa.Column("topic_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("strand_code", sa.String(length=32), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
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
            "grade_level_id",
            "subject_id",
            "title",
            name="uq_syllabus_topics_grade_subject_title",
        ),
    )
    op.create_index("ix_syllabus_topics_school_id", "syllabus_topics", ["school_id"])
    op.create_index("ix_syllabus_topics_grade_level_id", "syllabus_topics", ["grade_level_id"])
    op.create_index("ix_syllabus_topics_subject_id", "syllabus_topics", ["subject_id"])

    op.execute("ALTER TABLE syllabus_topics ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE syllabus_topics FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY syllabus_topics_tenant_isolation ON syllabus_topics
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
    op.execute("DROP POLICY IF EXISTS syllabus_topics_tenant_isolation ON syllabus_topics")
    op.drop_table("syllabus_topics")
