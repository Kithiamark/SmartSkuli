from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ALL_STAFF_ROLES,
    SENIOR_ACADEMIC_ROLES,
    TenantContext,
    require_school_roles,
)
from app.modules.staff.models import DutyRotaType, LeaveStatus, StaffCategory
from app.modules.staff.schemas import (
    DutyRotaCreate,
    DutyRotaOut,
    LeaveRequestCreate,
    LeaveRequestOut,
    LeaveReviewRequest,
    StaffProfileOut,
    StaffProfileUpsert,
)
from app.modules.staff.service import (
    create_duty_rota,
    create_leave_request,
    delete_duty_rota,
    list_duty_rotas,
    list_leave_requests,
    list_staff_profiles,
    review_leave_request,
    upsert_staff_profile,
)

router = APIRouter(prefix="/staff", tags=["Staff HR, TSC, Leave & Duty Rotas (Tenant-Scoped)"])

AllStaff = Annotated[TenantContext, Depends(require_school_roles(*ALL_STAFF_ROLES))]
SeniorLeadership = Annotated[TenantContext, Depends(require_school_roles(*SENIOR_ACADEMIC_ROLES))]


@router.get("/profiles", response_model=list[StaffProfileOut])
async def get_staff_profiles(
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    category: Annotated[StaffCategory | None, Query()] = None,
) -> list[StaffProfileOut]:
    """List teaching (TSC) and non-teaching staff profiles with insurance & subject counts."""
    return await list_staff_profiles(db, ctx.school.id, category=category)


@router.put("/profiles/{membership_id}", response_model=StaffProfileOut)
async def save_staff_profile(
    membership_id: UUID,
    payload: StaffProfileUpsert,
    ctx: SeniorLeadership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StaffProfileOut:
    """Create or update a staff member's TSC details, designation, department & insurance."""
    return await upsert_staff_profile(db, ctx, membership_id, payload)


@router.get("/leave", response_model=list[LeaveRequestOut])
async def get_leave_requests(
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    leave_status: Annotated[LeaveStatus | None, Query(alias="status")] = None,
) -> list[LeaveRequestOut]:
    """List leave requests (leadership sees all school staff; other staff see own requests)."""
    return await list_leave_requests(db, ctx, leave_status=leave_status)


@router.post("/leave", response_model=LeaveRequestOut, status_code=status.HTTP_201_CREATED)
async def submit_leave_request(
    payload: LeaveRequestCreate,
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LeaveRequestOut:
    return await create_leave_request(db, ctx, payload)


@router.patch("/leave/{leave_id}/review", response_model=LeaveRequestOut)
async def decide_leave_request(
    leave_id: UUID,
    payload: LeaveReviewRequest,
    ctx: SeniorLeadership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LeaveRequestOut:
    """Approve or reject a staff leave application (Senior Teacher / Headmaster / Admin)."""
    return await review_leave_request(db, ctx, leave_id, payload)


@router.get("/duty-rotas", response_model=list[DutyRotaOut])
async def get_duty_rotas(
    ctx: AllStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    rota_type: Annotated[DutyRotaType | None, Query()] = None,
) -> list[DutyRotaOut]:
    return await list_duty_rotas(db, ctx.school.id, rota_type=rota_type)


@router.post("/duty-rotas", response_model=DutyRotaOut, status_code=status.HTTP_201_CREATED)
async def add_duty_rota(
    payload: DutyRotaCreate,
    ctx: SeniorLeadership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DutyRotaOut:
    return await create_duty_rota(db, ctx, payload)


@router.delete("/duty-rotas/{rota_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_duty_rota(
    rota_id: UUID,
    ctx: SeniorLeadership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_duty_rota(db, ctx.school.id, rota_id)
