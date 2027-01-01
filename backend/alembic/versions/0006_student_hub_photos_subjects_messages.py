"""Add student photo_url, subject exemptions, subject scores, and parent-teacher messages with RLS

Revision ID: 0006_student_hub_enhancements
Revises: 0005_academics_syllabus_topics
Create Date: 2026-12-25 14:25:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_student_hub_enhancements"
down_revision: str | Sequence[str] | None = "0005_academics_syllabus_topics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TENANT_TABLES = (
    "student_subject_exemptions",
    "student_subject_scores",
    "student_teacher_messages",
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
    op.add_column("students", sa.Column("photo_url", sa.Text(), nullable=True))

    op.create_table(
        "student_subject_exemptions",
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
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=255), nullable=True),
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
            "student_id",
            "academic_year_id",
            "subject_id",
            name="uq_student_subject_exemption",
        ),
    )
    op.create_index(
        "ix_student_subject_exemptions_school_id", "student_subject_exemptions", ["school_id"]
    )
    op.create_index(
        "ix_student_subject_exemptions_student_id", "student_subject_exemptions", ["student_id"]
    )
    op.create_index(
        "ix_student_subject_exemptions_academic_year_id",
        "student_subject_exemptions",
        ["academic_year_id"],
    )
    op.create_index(
        "ix_student_subject_exemptions_subject_id", "student_subject_exemptions", ["subject_id"]
    )

    op.create_table(
        "student_subject_scores",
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
            "term_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("terms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("assessment_name", sa.String(length=80), nullable=False),
        sa.Column("score", sa.Numeric(5, 2), nullable=False),
        sa.Column("max_score", sa.Numeric(5, 2), nullable=False, server_default="100"),
        sa.Column("grade_label", sa.String(length=16), nullable=True),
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
            "student_id",
            "term_id",
            "subject_id",
            "assessment_name",
            name="uq_student_subject_score_term_assessment",
        ),
    )
    op.create_index("ix_student_subject_scores_school_id", "student_subject_scores", ["school_id"])
    op.create_index(
        "ix_student_subject_scores_student_id", "student_subject_scores", ["student_id"]
    )
    op.create_index("ix_student_subject_scores_term_id", "student_subject_scores", ["term_id"])
    op.create_index(
        "ix_student_subject_scores_subject_id", "student_subject_scores", ["subject_id"]
    )

    op.create_table(
        "student_teacher_messages",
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
            "sender_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sender_role", sa.String(length=24), nullable=False),
        sa.Column(
            "recipient_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("subject", sa.String(length=120), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default="false"),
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
    op.create_index(
        "ix_student_teacher_messages_school_id", "student_teacher_messages", ["school_id"]
    )
    op.create_index(
        "ix_student_teacher_messages_student_id", "student_teacher_messages", ["student_id"]
    )
    op.create_index(
        "ix_student_teacher_messages_sender_user_id",
        "student_teacher_messages",
        ["sender_user_id"],
    )
    op.create_index(
        "ix_student_teacher_messages_recipient_user_id",
        "student_teacher_messages",
        ["recipient_user_id"],
    )

    for table in NEW_TENANT_TABLES:
        _enable_rls(table)


def downgrade() -> None:
    for table in reversed(NEW_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.drop_table(table)
    op.drop_column("students", "photo_url")
