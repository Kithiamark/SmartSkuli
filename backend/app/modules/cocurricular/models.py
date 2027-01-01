from datetime import date
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class EventCategory(StrEnum):
    SPORTS = "sports"
    MUSIC_DRAMA = "music_drama"
    CLUBS_SOCIETIES = "clubs_societies"
    SCIENCE_CONGRESS = "science_congress"
    SCOUTING = "scouting"
    OTHER = "other"


class CompetitionLevel(StrEnum):
    SCHOOL = "school"
    SUB_COUNTY = "sub_county"
    COUNTY = "county"
    REGIONAL = "regional"
    NATIONAL = "national"
    FEASSSA = "feasssa"


class EventStatus(StrEnum):
    UPCOMING = "upcoming"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class KitCategory(StrEnum):
    JERSEY_UNIFORM = "jersey_uniform"
    BALL = "ball"
    FOOTWEAR = "footwear"
    PROTECTIVE_GEAR = "protective_gear"
    EQUIPMENT = "equipment"
    OTHER = "other"


class KitIssueStatus(StrEnum):
    ISSUED = "issued"
    PARTIALLY_RETURNED = "partially_returned"
    RETURNED = "returned"
    LOST_DAMAGED = "lost_damaged"


class CoCurricularEvent(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Sports fixtures (KSSSA), music/drama festivals, clubs & co-curricular calendar."""

    __tablename__ = "cocurricular_events"

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(
        String(28), nullable=False, default=EventCategory.SPORTS.value, index=True
    )
    sport_or_club: Mapped[str | None] = mapped_column(String(80), nullable=True)
    competition_level: Mapped[str] = mapped_column(
        String(20), nullable=False, default=CompetitionLevel.SCHOOL.value
    )
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[str | None] = mapped_column(String(24), nullable=True)
    venue: Mapped[str | None] = mapped_column(String(160), nullable=True)
    patron_or_coach: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=EventStatus.UPCOMING.value
    )
    results_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class CoCurricularParticipant(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Student registered for a sports event or co-curricular activity (with role & award)."""

    __tablename__ = "cocurricular_participants"
    __table_args__ = (
        UniqueConstraint("school_id", "event_id", "student_id", name="uq_cocurricular_participant"),
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cocurricular_events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_or_position: Mapped[str | None] = mapped_column(String(80), nullable=True)
    attendance_status: Mapped[str] = mapped_column(String(20), nullable=False, default="registered")
    award_or_remark: Mapped[str | None] = mapped_column(String(160), nullable=True)


class SportsKitItem(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """School games kit & sports equipment stock (jerseys, match balls, spikes, nets)."""

    __tablename__ = "sports_kit_items"
    __table_args__ = (UniqueConstraint("school_id", "item_code", name="uq_sports_kit_code"),)

    item_code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(
        String(28), nullable=False, default=KitCategory.JERSEY_UNIFORM.value
    )
    sport_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    size_or_spec: Mapped[str | None] = mapped_column(String(60), nullable=True)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    condition: Mapped[str] = mapped_column(String(24), nullable=False, default="good")
    storage_location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class SportsKitIssue(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """Tracks check-out and post-tournament return of school sports kits & equipment."""

    __tablename__ = "sports_kit_issues"

    kit_item_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sports_kit_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    staff_membership_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("school_memberships.id", ondelete="SET NULL"),
        nullable=True,
    )
    issued_to_label: Mapped[str] = mapped_column(String(140), nullable=False)
    quantity_issued: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    quantity_returned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issued_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_return_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    returned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    return_condition: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=KitIssueStatus.ISSUED.value, index=True
    )
    issued_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
