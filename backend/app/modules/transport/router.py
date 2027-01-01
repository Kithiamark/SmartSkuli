from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ALL_STAFF_ROLES,
    FINANCE_ROLES,
    TenantContext,
    require_departments,
    require_school_roles,
)
from app.core.rbac import SchoolRole, StaffDepartment
from app.modules.transport.schemas import (
    StudentTransportOut,
    StudentTransportUpsert,
    TransportRouteCreate,
    TransportRouteOut,
    TransportRouteUpdate,
    TransportStopCreate,
    TransportStopOut,
)
from app.modules.transport.service import (
    add_transport_stop,
    create_transport_route,
    delete_student_transport,
    delete_transport_stop,
    list_student_transport_assignments,
    list_transport_routes,
    update_transport_route,
    upsert_student_transport,
)

router = APIRouter(prefix="/transport", tags=["Transport & Drop-Off Maps (Tenant-Scoped)"])

StaffOrGuardian = Annotated[
    TenantContext,
    Depends(require_school_roles(*ALL_STAFF_ROLES, SchoolRole.GUARDIAN)),
]
TransportManagers = Annotated[
    TenantContext,
    Depends(require_departments(StaffDepartment.TRANSPORT, allow_roles=FINANCE_ROLES)),
]


@router.get("/routes", response_model=list[TransportRouteOut])
async def get_routes(
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[TransportRouteOut]:
    """List all transport routes with geo-located stops for interactive drop-off maps."""
    return await list_transport_routes(db, ctx.school.id)


@router.post("/routes", response_model=TransportRouteOut, status_code=status.HTTP_201_CREATED)
async def add_route(
    payload: TransportRouteCreate,
    ctx: TransportManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TransportRouteOut:
    return await create_transport_route(db, ctx.school.id, payload)


@router.patch("/routes/{route_id}", response_model=TransportRouteOut)
async def edit_route(
    route_id: UUID,
    payload: TransportRouteUpdate,
    ctx: TransportManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TransportRouteOut:
    return await update_transport_route(db, ctx.school.id, route_id, payload)


@router.post(
    "/routes/{route_id}/stops",
    response_model=TransportStopOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_stop(
    route_id: UUID,
    payload: TransportStopCreate,
    ctx: TransportManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TransportStopOut:
    return await add_transport_stop(db, ctx.school.id, route_id, payload)


@router.delete("/stops/{stop_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_stop(
    stop_id: UUID,
    ctx: TransportManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_transport_stop(db, ctx.school.id, stop_id)


@router.get("/assignments", response_model=list[StudentTransportOut])
async def get_student_assignments(
    ctx: StaffOrGuardian,
    db: Annotated[AsyncSession, Depends(get_db)],
    route_id: Annotated[UUID | None, Query()] = None,
    student_id: Annotated[UUID | None, Query()] = None,
) -> list[StudentTransportOut]:
    """List student transport & drop-off assignments (guardians see only linked children)."""
    return await list_student_transport_assignments(
        db, ctx, route_id=route_id, student_id=student_id
    )


@router.put("/assignments", response_model=StudentTransportOut)
async def assign_student_transport(
    payload: StudentTransportUpsert,
    ctx: TransportManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StudentTransportOut:
    """Assign or update a learner's bus route, drop-off stop, and termly transport fee."""
    return await upsert_student_transport(db, ctx, payload)


@router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student_transport(
    assignment_id: UUID,
    ctx: TransportManagers,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_student_transport(db, ctx.school.id, assignment_id)
