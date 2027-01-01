from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.cocurricular.models import (
    CompetitionLevel,
    EventCategory,
    EventStatus,
    KitCategory,
    KitIssueStatus,
)


class EventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    category: EventCategory = EventCategory.SPORTS
    sport_or_club: str | None = Field(default=None, max_length=80)
    competition_level: CompetitionLevel = CompetitionLevel.SCHOOL
    event_date: date
    end_date: date | None = None
    start_time: str | None = Field(default=None, max_length=24)
    venue: str | None = Field(default=None, max_length=160)
    patron_or_coach: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class EventUpdate(BaseModel):
    status: EventStatus | None = None
    results_summary: str | None = Field(default=None, max_length=1000)
    venue: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)


class ParticipantCreate(BaseModel):
    student_id: UUID
    role_or_position: str | None = Field(default=None, max_length=80)
    award_or_remark: str | None = Field(default=None, max_length=160)


class ParticipantOut(BaseModel):
    id: UUID
    event_id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    nemis_upi: str | None = None
    role_or_position: str | None = None
    attendance_status: str
    award_or_remark: str | None = None


class EventOut(BaseModel):
    id: UUID
    title: str
    category: EventCategory
    sport_or_club: str | None = None
    competition_level: CompetitionLevel
    event_date: date
    end_date: date | None = None
    start_time: str | None = None
    venue: str | None = None
    patron_or_coach: str | None = None
    status: EventStatus
    results_summary: str | None = None
    notes: str | None = None
    participants: list[ParticipantOut] = Field(default_factory=list)
    created_at: datetime


class SportsKitItemCreate(BaseModel):
    item_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=140)
    category: KitCategory = KitCategory.JERSEY_UNIFORM
    sport_name: str | None = Field(default=None, max_length=80)
    size_or_spec: str | None = Field(default=None, max_length=60)
    total_quantity: int = Field(ge=0, le=5000)
    condition: str = Field(default="good", pattern="^(good|fair|needs_repair)$")
    storage_location: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class SportsKitItemOut(BaseModel):
    id: UUID
    item_code: str
    name: str
    category: KitCategory
    sport_name: str | None = None
    size_or_spec: str | None = None
    total_quantity: int
    available_quantity: int
    issued_quantity: int
    condition: str
    storage_location: str | None = None
    notes: str | None = None


class SportsKitIssueCreate(BaseModel):
    kit_item_id: UUID
    student_id: UUID | None = None
    staff_membership_id: UUID | None = None
    issued_to_label: str | None = Field(default=None, max_length=140)
    quantity_issued: int = Field(ge=1, le=500)
    issued_date: date | None = None
    expected_return_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class SportsKitReturnRequest(BaseModel):
    quantity_returned: int = Field(ge=1, le=500)
    return_condition: str = Field(default="good", pattern="^(good|fair|damaged|lost)$")
    returned_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class SportsKitIssueOut(BaseModel):
    id: UUID
    kit_item_id: UUID
    kit_item_code: str
    kit_item_name: str
    student_id: UUID | None = None
    issued_to_label: str
    quantity_issued: int
    quantity_returned: int
    issued_date: date
    expected_return_date: date | None = None
    returned_date: date | None = None
    return_condition: str | None = None
    status: KitIssueStatus
    issued_by_name: str | None = None
    notes: str | None = None
