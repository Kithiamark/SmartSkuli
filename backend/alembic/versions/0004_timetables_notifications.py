"""Notifications, timetables, lesson reminders, and teacher attendance + RLS

Revision ID: 0004_timetables_notifications
Revises: 0003_students_and_records
Create Date: 2026-12-25 12:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_timetables_notifications"
down_revision: str | Sequence[str] | None = "0003_students_and_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "notifications",
    "timetable_slots",
    "lesson_reminder_logs",
    "teacher_daily_attendance",
    "teacher_lesson_checkins",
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
        "notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(length=24), nullable=False, server_default="in_app"),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="general"),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "delivery_status", sa.String(length=24), nullable=False, server_default="delivered"
        ),
        *_ts_columns(),
    )
    op.create_index("ix_notifications_school_id", "notifications", ["school_id"])
    op.create_index("ix_notifications_recipient_user_id", "notifications", ["recipient_user_id"])
    op.create_index("ix_notifications_category", "notifications", ["category"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])

    op.create_table(
        "timetable_slots",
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
            "stream_subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("stream_subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("room", sa.String(length=60), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        *_ts_columns(),
    )
    op.create_index("ix_timetable_slots_school_id", "timetable_slots", ["school_id"])
    op.create_index("ix_timetable_slots_term_id", "timetable_slots", ["term_id"])
    op.create_index(
        "ix_timetable_slots_stream_subject_id", "timetable_slots", ["stream_subject_id"]
    )
    op.create_index("ix_timetable_slots_day_of_week", "timetable_slots", ["day_of_week"])

    op.create_table(
        "lesson_reminder_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "timetable_slot_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("timetable_slots.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("lesson_date", sa.Date(), nullable=False),
        sa.Column("recipient_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        *_ts_columns(),
        sa.UniqueConstraint(
            "school_id",
            "timetable_slot_id",
            "lesson_date",
            name="uq_lesson_reminder_slot_date",
        ),
    )
    op.create_index("ix_lesson_reminder_logs_school_id", "lesson_reminder_logs", ["school_id"])
    op.create_index(
        "ix_lesson_reminder_logs_timetable_slot_id",
        "lesson_reminder_logs",
        ["timetable_slot_id"],
    )
    op.create_index("ix_lesson_reminder_logs_lesson_date", "lesson_reminder_logs", ["lesson_date"])

    op.create_table(
        "teacher_daily_attendance",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "teacher_membership_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("school_memberships.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="present"),
        sa.Column("check_in_time", sa.Time(), nullable=True),
        sa.Column("check_out_time", sa.Time(), nullable=True),
        sa.Column("remarks", sa.String(length=255), nullable=True),
        sa.Column(
            "marked_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_ts_columns(),
        sa.UniqueConstraint(
            "school_id",
            "teacher_membership_id",
            "attendance_date",
            name="uq_teacher_daily_attendance_date",
        ),
    )
    op.create_index(
        "ix_teacher_daily_attendance_school_id", "teacher_daily_attendance", ["school_id"]
    )
    op.create_index(
        "ix_teacher_daily_attendance_teacher_membership_id",
        "teacher_daily_attendance",
        ["teacher_membership_id"],
    )
    op.create_index(
        "ix_teacher_daily_attendance_attendance_date",
        "teacher_daily_attendance",
        ["attendance_date"],
    )

    op.create_table(
        "teacher_lesson_checkins",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "timetable_slot_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("timetable_slots.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("lesson_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="taught"),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "substitute_teacher_membership_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("school_memberships.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "recorded_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_ts_columns(),
        sa.UniqueConstraint(
            "school_id",
            "timetable_slot_id",
            "lesson_date",
            name="uq_teacher_lesson_checkin_slot_date",
        ),
    )
    op.create_index(
        "ix_teacher_lesson_checkins_school_id", "teacher_lesson_checkins", ["school_id"]
    )
    op.create_index(
        "ix_teacher_lesson_checkins_timetable_slot_id",
        "teacher_lesson_checkins",
        ["timetable_slot_id"],
    )
    op.create_index(
        "ix_teacher_lesson_checkins_lesson_date", "teacher_lesson_checkins", ["lesson_date"]
    )

    for table in TENANT_TABLES:
        _enable_tenant_rls(table)


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.drop_table(table)
