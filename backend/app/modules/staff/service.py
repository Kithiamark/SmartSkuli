from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole
from app.modules.academics.models import StreamSubject
from app.modules.academics.service import TEACHING_ROLES
from app.modules.auth.models import SchoolMembership, User
from app.modules.notifications.models import NotificationCategory, NotificationChannel
from app.modules.notifications.providers import NotificationMessage, notification_dispatcher
from app.modules.staff.models import (
    DutyRota,
    DutyRotaType,
    LeaveStatus,
    LeaveType,
    StaffCategory,
    StaffLeaveRequest,
    StaffProfile,
)
from app.modules.staff.schemas import (
    DutyRotaCreate,
    DutyRotaOut,
    LeaveRequestCreate,
    LeaveRequestOut,
    LeaveReviewRequest,
    StaffProfileOut,
    StaffProfileUpsert,
)

EXCLUDED_NON_STAFF_ROLES = {SchoolRole.GUARDIAN.value, SchoolRole.STUDENT.value}


def _infer_staff_category(role: str) -> StaffCategory:
    return StaffCategory.TEACHING if role in TEACHING_ROLES else StaffCategory.NON_TEACHING


async def _load_user_names(db: AsyncSession, ids: set[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))).all()
    return {uid: name for uid, name in rows}


async def list_staff_profiles(
    db: AsyncSession,
    school_id: UUID,
    *,
    category: StaffCategory | None = None,
) -> list[StaffProfileOut]:
    rows = (
        await db.execute(
            select(SchoolMembership, User)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.school_id == school_id,
                SchoolMembership.role.notin_(EXCLUDED_NON_STAFF_ROLES),
            )
            .order_by(User.full_name.asc())
        )
    ).all()

    mem_ids = [m.id for m, _ in rows]
    profiles_by_mem = (
        {
            p.membership_id: p
            for p in (
                await db.execute(
                    select(StaffProfile).where(
                        StaffProfile.school_id == school_id,
                        StaffProfile.membership_id.in_(mem_ids),
                    )
                )
            )
            .scalars()
            .all()
        }
        if mem_ids
        else {}
    )

    subj_counts_rows = (
        (
            await db.execute(
                select(StreamSubject.teacher_membership_id, func.count(StreamSubject.id))
                .where(
                    StreamSubject.school_id == school_id,
                    StreamSubject.teacher_membership_id.in_(mem_ids),
                )
                .group_by(StreamSubject.teacher_membership_id)
            )
        ).all()
        if mem_ids
        else []
    )
    subj_counts = {mid: int(cnt) for mid, cnt in subj_counts_rows if mid is not None}

    result: list[StaffProfileOut] = []
    for mem, user in rows:
        prof = profiles_by_mem.get(mem.id)
        cat = (
            StaffCategory(prof.staff_category)
            if prof is not None
            else _infer_staff_category(mem.role)
        )
        if category is not None and cat != category:
            continue
        result.append(
            StaffProfileOut(
                membership_id=mem.id,
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                phone=user.phone,
                role=SchoolRole(mem.role),
                staff_number=mem.staff_number,
                department=mem.department,
                staff_category=cat,
                designation=prof.designation if prof else None,
                tsc_number=prof.tsc_number if prof else None,
                tsc_employment_terms=prof.tsc_employment_terms if prof else None,
                job_group=prof.job_group if prof else None,
                qualification=prof.qualification if prof else None,
                tpad_status=prof.tpad_status if prof else None,
                national_id_number=prof.national_id_number if prof else None,
                kra_pin=prof.kra_pin if prof else None,
                date_hired=prof.date_hired if prof else None,
                insurance_provider=prof.insurance_provider if prof else None,
                insurance_policy_number=prof.insurance_policy_number if prof else None,
                next_of_kin_name=prof.next_of_kin_name if prof else None,
                next_of_kin_phone=prof.next_of_kin_phone if prof else None,
                notes=prof.notes if prof else None,
                assigned_subjects_count=subj_counts.get(mem.id, 0),
                is_active=mem.is_active and user.is_active,
            )
        )
    return result


async def upsert_staff_profile(
    db: AsyncSession,
    ctx: TenantContext,
    membership_id: UUID,
    payload: StaffProfileUpsert,
) -> StaffProfileOut:
    row = (
        await db.execute(
            select(SchoolMembership, User)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.id == membership_id,
                SchoolMembership.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Staff membership not found"
        )
    mem, _user = row
    if mem.role in EXCLUDED_NON_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="HR profiles apply only to teaching and non-teaching staff",
        )

    if payload.department is not None:
        mem.department = payload.department.value

    prof = (
        await db.execute(
            select(StaffProfile).where(
                StaffProfile.school_id == ctx.school.id,
                StaffProfile.membership_id == mem.id,
            )
        )
    ).scalar_one_or_none()

    cat_val = (
        payload.staff_category.value
        if payload.staff_category is not None
        else _infer_staff_category(mem.role).value
    )
    if prof is None:
        prof = StaffProfile(
            school_id=ctx.school.id,
            membership_id=mem.id,
            staff_category=cat_val,
        )
        db.add(prof)
    elif payload.staff_category is not None:
        prof.staff_category = payload.staff_category.value

    fields = payload.model_fields_set
    str_attrs = (
        "designation",
        "tsc_number",
        "job_group",
        "qualification",
        "tpad_status",
        "national_id_number",
        "kra_pin",
        "insurance_provider",
        "insurance_policy_number",
        "next_of_kin_name",
        "next_of_kin_phone",
        "notes",
    )
    for attr in str_attrs:
        if attr in fields:
            val = getattr(payload, attr)
            setattr(prof, attr, val.strip() if isinstance(val, str) and val.strip() else None)
    if "tsc_employment_terms" in fields:
        prof.tsc_employment_terms = (
            payload.tsc_employment_terms.value if payload.tsc_employment_terms else None
        )
    if "date_hired" in fields:
        prof.date_hired = payload.date_hired

    await db.flush()
    profiles = await list_staff_profiles(db, ctx.school.id)
    return next(p for p in profiles if p.membership_id == mem.id)


# --- Leave Management ---


async def list_leave_requests(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    leave_status: LeaveStatus | None = None,
) -> list[LeaveRequestOut]:
    is_approver = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
        SchoolRole.SENIOR_TEACHER,
    }
    stmt = (
        select(StaffLeaveRequest, SchoolMembership, User)
        .join(SchoolMembership, StaffLeaveRequest.membership_id == SchoolMembership.id)
        .join(User, SchoolMembership.user_id == User.id)
        .where(StaffLeaveRequest.school_id == ctx.school.id)
    )
    if not is_approver:
        if ctx.membership is None:
            return []
        stmt = stmt.where(StaffLeaveRequest.membership_id == ctx.membership.id)
    if leave_status is not None:
        stmt = stmt.where(StaffLeaveRequest.status == leave_status.value)

    rows = (await db.execute(stmt.order_by(StaffLeaveRequest.created_at.desc()))).all()
    reviewer_ids = {r.reviewed_by_user_id for r, _, _ in rows if r.reviewed_by_user_id}
    names = await _load_user_names(db, reviewer_ids)

    return [
        LeaveRequestOut(
            id=req.id,
            membership_id=mem.id,
            staff_name=u.full_name,
            staff_number=mem.staff_number,
            role=mem.role,
            department=mem.department,
            leave_type=LeaveType(req.leave_type),
            start_date=req.start_date,
            end_date=req.end_date,
            days_requested=req.days_requested,
            reason=req.reason,
            status=LeaveStatus(req.status),
            reviewed_by_name=(
                names.get(req.reviewed_by_user_id) if req.reviewed_by_user_id else None
            ),
            reviewed_at=req.reviewed_at,
            review_notes=req.review_notes,
            created_at=req.created_at,
        )
        for req, mem, u in rows
    ]


async def create_leave_request(
    db: AsyncSession,
    ctx: TenantContext,
    payload: LeaveRequestCreate,
) -> LeaveRequestOut:
    if ctx.membership is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only active school staff members can submit leave requests",
        )
    if payload.end_date < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Leave end_date must be on or after start_date",
        )
    days = (payload.end_date - payload.start_date).days + 1
    req = StaffLeaveRequest(
        school_id=ctx.school.id,
        membership_id=ctx.membership.id,
        leave_type=payload.leave_type.value,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days_requested=days,
        reason=payload.reason.strip(),
        status=LeaveStatus.PENDING.value,
    )
    db.add(req)
    await db.flush()

    # Notify Senior Teachers & Headmaster/Principal of pending leave request
    approver_uids = list(
        (
            await db.execute(
                select(SchoolMembership.user_id).where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.is_active.is_(True),
                    SchoolMembership.role.in_(
                        [SchoolRole.PRINCIPAL.value, SchoolRole.SENIOR_TEACHER.value]
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    for uid in set(approver_uids):
        if uid == ctx.user.id:
            continue
        await notification_dispatcher.send(
            db,
            NotificationMessage(
                school_id=ctx.school.id,
                recipient_user_id=uid,
                category=NotificationCategory.GENERAL,
                title=f"Leave Request ({days}d {payload.leave_type.value}): {ctx.user.full_name}",
                body=(
                    f"{ctx.user.full_name} requested {days} day(s) of {payload.leave_type.value} "
                    f"leave ({payload.start_date} to {payload.end_date})."
                ),
                metadata={"leave_request_id": str(req.id)},
            ),
            channels=(NotificationChannel.IN_APP,),
        )

    return LeaveRequestOut(
        id=req.id,
        membership_id=ctx.membership.id,
        staff_name=ctx.user.full_name,
        staff_number=ctx.membership.staff_number,
        role=ctx.membership.role,
        department=ctx.membership.department,
        leave_type=LeaveType(req.leave_type),
        start_date=req.start_date,
        end_date=req.end_date,
        days_requested=req.days_requested,
        reason=req.reason,
        status=LeaveStatus(req.status),
        created_at=req.created_at,
    )


async def review_leave_request(
    db: AsyncSession,
    ctx: TenantContext,
    leave_id: UUID,
    payload: LeaveReviewRequest,
) -> LeaveRequestOut:
    if payload.decision not in {LeaveStatus.APPROVED, LeaveStatus.REJECTED}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision must be 'approved' or 'rejected'",
        )
    row = (
        await db.execute(
            select(StaffLeaveRequest, SchoolMembership, User)
            .join(SchoolMembership, StaffLeaveRequest.membership_id == SchoolMembership.id)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                StaffLeaveRequest.id == leave_id,
                StaffLeaveRequest.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Leave request not found")
    req, mem, staff_user = row
    req.status = payload.decision.value
    req.reviewed_by_user_id = ctx.user.id
    req.reviewed_at = datetime.now(UTC)
    if payload.review_notes is not None:
        req.review_notes = payload.review_notes.strip() or None
    await db.flush()

    await notification_dispatcher.send(
        db,
        NotificationMessage(
            school_id=ctx.school.id,
            recipient_user_id=staff_user.id,
            category=NotificationCategory.GENERAL,
            title=f"Leave Request {payload.decision.value.title()}",
            body=(
                f"Your {req.leave_type} leave ({req.start_date} to {req.end_date}) was "
                f"{payload.decision.value} by {ctx.user.full_name}."
            ),
            metadata={"leave_request_id": str(req.id)},
        ),
        channels=(NotificationChannel.IN_APP,),
    )

    return LeaveRequestOut(
        id=req.id,
        membership_id=mem.id,
        staff_name=staff_user.full_name,
        staff_number=mem.staff_number,
        role=mem.role,
        department=mem.department,
        leave_type=LeaveType(req.leave_type),
        start_date=req.start_date,
        end_date=req.end_date,
        days_requested=req.days_requested,
        reason=req.reason,
        status=LeaveStatus(req.status),
        reviewed_by_name=ctx.user.full_name,
        reviewed_at=req.reviewed_at,
        review_notes=req.review_notes,
        created_at=req.created_at,
    )


# --- Duty Rotas & Shifts ---


async def list_duty_rotas(
    db: AsyncSession,
    school_id: UUID,
    *,
    rota_type: DutyRotaType | None = None,
) -> list[DutyRotaOut]:
    stmt = (
        select(DutyRota, SchoolMembership, User)
        .join(SchoolMembership, DutyRota.membership_id == SchoolMembership.id)
        .join(User, SchoolMembership.user_id == User.id)
        .where(DutyRota.school_id == school_id)
    )
    if rota_type is not None:
        stmt = stmt.where(DutyRota.rota_type == rota_type.value)

    rows = (
        await db.execute(stmt.order_by(DutyRota.week_start_date.desc(), User.full_name.asc()))
    ).all()
    assigner_ids = {r.assigned_by_user_id for r, _, _ in rows if r.assigned_by_user_id}
    names = await _load_user_names(db, assigner_ids)
    return [
        DutyRotaOut(
            id=r.id,
            membership_id=mem.id,
            staff_name=u.full_name,
            staff_number=mem.staff_number,
            role=mem.role,
            department=mem.department,
            rota_type=DutyRotaType(r.rota_type),
            week_start_date=r.week_start_date,
            week_end_date=r.week_end_date,
            shift_label=r.shift_label,
            area_or_station=r.area_or_station,
            notes=r.notes,
            assigned_by_name=names.get(r.assigned_by_user_id) if r.assigned_by_user_id else None,
            created_at=r.created_at,
        )
        for r, mem, u in rows
    ]


async def create_duty_rota(
    db: AsyncSession,
    ctx: TenantContext,
    payload: DutyRotaCreate,
) -> DutyRotaOut:
    if payload.week_end_date < payload.week_start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="week_end_date must be on or after week_start_date",
        )
    row = (
        await db.execute(
            select(SchoolMembership, User)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.id == payload.membership_id,
                SchoolMembership.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff member not found")
    mem, u = row
    rota = DutyRota(
        school_id=ctx.school.id,
        membership_id=mem.id,
        rota_type=payload.rota_type.value,
        week_start_date=payload.week_start_date,
        week_end_date=payload.week_end_date,
        shift_label=payload.shift_label.strip(),
        area_or_station=payload.area_or_station.strip() if payload.area_or_station else None,
        notes=payload.notes.strip() if payload.notes else None,
        assigned_by_user_id=ctx.user.id,
    )
    db.add(rota)
    await db.flush()
    return DutyRotaOut(
        id=rota.id,
        membership_id=mem.id,
        staff_name=u.full_name,
        staff_number=mem.staff_number,
        role=mem.role,
        department=mem.department,
        rota_type=DutyRotaType(rota.rota_type),
        week_start_date=rota.week_start_date,
        week_end_date=rota.week_end_date,
        shift_label=rota.shift_label,
        area_or_station=rota.area_or_station,
        notes=rota.notes,
        assigned_by_name=ctx.user.full_name,
        created_at=rota.created_at,
    )


async def delete_duty_rota(db: AsyncSession, school_id: UUID, rota_id: UUID) -> None:
    rota = (
        await db.execute(
            select(DutyRota).where(DutyRota.id == rota_id, DutyRota.school_id == school_id)
        )
    ).scalar_one_or_none()
    if rota is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duty rota not found")
    await db.delete(rota)
    await db.flush()
