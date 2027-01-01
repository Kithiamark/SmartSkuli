from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ALL_STAFF_ROLES,
    TEACHING_STAFF_ROLES,
    TenantContext,
    require_departments,
    require_school_roles,
)
from app.core.rbac import SchoolRole, StaffDepartment, StaffDuty
from app.modules.cocurricular.models import EventCategory
from app.modules.cocurricular.schemas import (
    EventCreate,
    EventOut,
    EventUpdate,
    ParticipantCreate,
    ParticipantOut,
    SportsKitIssueCreate,
    SportsKitIssueOut,
    SportsKitItemCreate,
    SportsKitItemOut,
    SportsKitReturnRequest,
)
from app.modules.cocurricular.service import (
    add_participant,
    create_event,
    create_kit_item,
    issue_sports_kit,
    list_events,
    list_kit_issues,
    list_kit_items,
    remove_participant,
    return_sports_kit,
    update_event,
)

router = APIRouter(
    prefix="/cocurricular",
    tags=["Games, Sports Kits & Co-Curricular Activities (Tenant-Scoped)"],
)

StaffOrGuardian = Annotated[
    TenantContext,
    Depends(require_school_roles(*ALL_STAFF_ROLES, SchoolRole.GUARDIAN)),
]
GamesAndKitManagers = Annotated[
    TenantContext,
    Depends(
        require_departments(
            StaffDepartment.INVENTORY,
            allow_roles=TEACHING_STAFF_ROLES,
            allow_duties=(StaffDuty.GAMES_TEACHER,),
        )
    ),
]


@router.get("/events", response_model=list[EventOut])
async def get_events(
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
    category: Annotated[EventCategory | None, Query()] = None,
) -> list[EventOut]:
    """List games/sports fixtures and co-curricular events with registered student squads."""
    return await list_events(db, ctx.school.id, category=category)


@router.post("/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def create_cocurricular_event(
    payload: EventCreate,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EventOut:
    return await create_event(db, ctx, payload)


@router.patch("/events/{event_id}", response_model=EventOut)
async def edit_cocurricular_event(
    event_id: UUID,
    payload: EventUpdate,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EventOut:
    return await update_event(db, ctx.school.id, event_id, payload)


@router.post(
    "/events/{event_id}/participants",
    response_model=ParticipantOut,
    status_code=status.HTTP_201_CREATED,
)
async def register_event_participant(
    event_id: UUID,
    payload: ParticipantCreate,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ParticipantOut:
    return await add_participant(db, ctx.school.id, event_id, payload)


@router.delete("/participants/{participant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unregister_event_participant(
    participant_id: UUID,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await remove_participant(db, ctx.school.id, participant_id)


@router.get("/kits", response_model=list[SportsKitItemOut])
async def get_sports_kits(
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SportsKitItemOut]:
    return await list_kit_items(db, ctx.school.id)


@router.post("/kits", response_model=SportsKitItemOut, status_code=status.HTTP_201_CREATED)
async def add_sports_kit(
    payload: SportsKitItemCreate,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SportsKitItemOut:
    return await create_kit_item(db, ctx.school.id, payload)


@router.get("/kit-issues", response_model=list[SportsKitIssueOut])
async def get_kit_issues(
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
    open_only: Annotated[bool, Query()] = False,
) -> list[SportsKitIssueOut]:
    return await list_kit_issues(db, ctx.school.id, open_only=open_only)


@router.post("/kit-issues", response_model=SportsKitIssueOut, status_code=status.HTTP_201_CREATED)
async def checkout_sports_kit(
    payload: SportsKitIssueCreate,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SportsKitIssueOut:
    """Issue sports kits/equipment to a student, coach, or team (auto-decrements stock)."""
    return await issue_sports_kit(db, ctx, payload)


@router.patch("/kit-issues/{issue_id}/return", response_model=SportsKitIssueOut)
async def checkin_sports_kit(
    issue_id: UUID,
    payload: SportsKitReturnRequest,
    ctx: GamesAndKitManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SportsKitIssueOut:
    """Record post-tournament kit return (supports partial returns & damaged/lost audit)."""
    return await return_sports_kit(db, ctx.school.id, issue_id, payload)
