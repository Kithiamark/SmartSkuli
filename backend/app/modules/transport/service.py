from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole
from app.modules.academics.models import AcademicYear
from app.modules.students.models import Student, StudentGuardian
from app.modules.transport.models import (
    StudentTransportAssignment,
    TransportRoute,
    TransportStop,
    TransportTripMode,
)
from app.modules.transport.schemas import (
    StudentTransportOut,
    StudentTransportUpsert,
    TransportRouteCreate,
    TransportRouteOut,
    TransportRouteUpdate,
    TransportStopCreate,
    TransportStopOut,
)


async def _get_active_year(db: AsyncSession, school_id: UUID) -> AcademicYear:
    year = (
        (
            await db.execute(
                select(AcademicYear)
                .where(AcademicYear.school_id == school_id)
                .order_by(AcademicYear.is_current.desc(), AcademicYear.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    if year is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No academic year configured for this school yet",
        )
    return year


async def list_transport_routes(db: AsyncSession, school_id: UUID) -> list[TransportRouteOut]:
    routes = list(
        (
            await db.execute(
                select(TransportRoute)
                .options(selectinload(TransportRoute.stops))
                .where(TransportRoute.school_id == school_id)
                .order_by(TransportRoute.code.asc(), TransportRoute.name.asc())
            )
        )
        .scalars()
        .all()
    )
    assignments = (
        (
            await db.execute(
                select(StudentTransportAssignment).where(
                    StudentTransportAssignment.school_id == school_id,
                    StudentTransportAssignment.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    route_counts: dict[UUID, int] = defaultdict(int)
    stop_counts: dict[UUID, int] = defaultdict(int)
    for a in assignments:
        route_counts[a.route_id] += 1
        if a.stop_id:
            stop_counts[a.stop_id] += 1

    return [
        TransportRouteOut(
            id=r.id,
            name=r.name,
            code=r.code,
            zone_label=r.zone_label,
            vehicle_reg=r.vehicle_reg,
            driver_name=r.driver_name,
            driver_phone=r.driver_phone,
            attendant_name=r.attendant_name,
            capacity=r.capacity,
            termly_fee_two_way=float(r.termly_fee_two_way),
            termly_fee_one_way=float(r.termly_fee_one_way),
            departure_time=r.departure_time,
            return_time=r.return_time,
            color_hex=r.color_hex,
            is_active=r.is_active,
            notes=r.notes,
            assigned_students_count=route_counts.get(r.id, 0),
            stops=[
                TransportStopOut(
                    id=s.id,
                    route_id=s.route_id,
                    name=s.name,
                    landmark=s.landmark,
                    stop_order=s.stop_order,
                    latitude=s.latitude,
                    longitude=s.longitude,
                    pickup_time=s.pickup_time,
                    dropoff_time=s.dropoff_time,
                    zone_fee_override=(
                        float(s.zone_fee_override) if s.zone_fee_override is not None else None
                    ),
                    assigned_students_count=stop_counts.get(s.id, 0),
                )
                for s in r.stops
            ],
        )
        for r in routes
    ]


async def create_transport_route(
    db: AsyncSession, school_id: UUID, payload: TransportRouteCreate
) -> TransportRouteOut:
    code = payload.code.strip().upper()
    existing = (
        await db.execute(
            select(TransportRoute).where(
                TransportRoute.school_id == school_id, TransportRoute.code == code
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transport route code '{code}' already exists",
        )
    route = TransportRoute(
        school_id=school_id,
        name=payload.name.strip(),
        code=code,
        zone_label=payload.zone_label.strip() if payload.zone_label else None,
        vehicle_reg=payload.vehicle_reg.strip().upper() if payload.vehicle_reg else None,
        driver_name=payload.driver_name.strip() if payload.driver_name else None,
        driver_phone=payload.driver_phone.strip() if payload.driver_phone else None,
        attendant_name=payload.attendant_name.strip() if payload.attendant_name else None,
        capacity=payload.capacity,
        termly_fee_two_way=Decimal(str(round(payload.termly_fee_two_way, 2))),
        termly_fee_one_way=Decimal(str(round(payload.termly_fee_one_way, 2))),
        departure_time=payload.departure_time.strip() if payload.departure_time else None,
        return_time=payload.return_time.strip() if payload.return_time else None,
        color_hex=payload.color_hex.strip() or "#EA580C",
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(route)
    await db.flush()
    routes = await list_transport_routes(db, school_id)
    return next(r for r in routes if r.id == route.id)


async def update_transport_route(
    db: AsyncSession, school_id: UUID, route_id: UUID, payload: TransportRouteUpdate
) -> TransportRouteOut:
    route = (
        await db.execute(
            select(TransportRoute).where(
                TransportRoute.school_id == school_id, TransportRoute.id == route_id
            )
        )
    ).scalar_one_or_none()
    if route is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")

    if payload.name is not None:
        route.name = payload.name.strip()
    if payload.zone_label is not None:
        route.zone_label = payload.zone_label.strip() or None
    if payload.vehicle_reg is not None:
        route.vehicle_reg = payload.vehicle_reg.strip().upper() or None
    if payload.driver_name is not None:
        route.driver_name = payload.driver_name.strip() or None
    if payload.driver_phone is not None:
        route.driver_phone = payload.driver_phone.strip() or None
    if payload.attendant_name is not None:
        route.attendant_name = payload.attendant_name.strip() or None
    if payload.capacity is not None:
        route.capacity = payload.capacity
    if payload.termly_fee_two_way is not None:
        route.termly_fee_two_way = Decimal(str(round(payload.termly_fee_two_way, 2)))
    if payload.termly_fee_one_way is not None:
        route.termly_fee_one_way = Decimal(str(round(payload.termly_fee_one_way, 2)))
    if payload.departure_time is not None:
        route.departure_time = payload.departure_time.strip() or None
    if payload.return_time is not None:
        route.return_time = payload.return_time.strip() or None
    if payload.color_hex is not None:
        route.color_hex = payload.color_hex.strip() or "#EA580C"
    if payload.is_active is not None:
        route.is_active = payload.is_active
    if payload.notes is not None:
        route.notes = payload.notes.strip() or None

    await db.flush()
    routes = await list_transport_routes(db, school_id)
    return next(r for r in routes if r.id == route.id)


async def add_transport_stop(
    db: AsyncSession, school_id: UUID, route_id: UUID, payload: TransportStopCreate
) -> TransportStopOut:
    route = (
        await db.execute(
            select(TransportRoute).where(
                TransportRoute.school_id == school_id, TransportRoute.id == route_id
            )
        )
    ).scalar_one_or_none()
    if route is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")

    stop = TransportStop(
        school_id=school_id,
        route_id=route.id,
        name=payload.name.strip(),
        landmark=payload.landmark.strip() if payload.landmark else None,
        stop_order=payload.stop_order,
        latitude=payload.latitude,
        longitude=payload.longitude,
        pickup_time=payload.pickup_time.strip() if payload.pickup_time else None,
        dropoff_time=payload.dropoff_time.strip() if payload.dropoff_time else None,
        zone_fee_override=(
            Decimal(str(round(payload.zone_fee_override, 2)))
            if payload.zone_fee_override is not None
            else None
        ),
    )
    db.add(stop)
    await db.flush()
    return TransportStopOut(
        id=stop.id,
        route_id=stop.route_id,
        name=stop.name,
        landmark=stop.landmark,
        stop_order=stop.stop_order,
        latitude=stop.latitude,
        longitude=stop.longitude,
        pickup_time=stop.pickup_time,
        dropoff_time=stop.dropoff_time,
        zone_fee_override=(
            float(stop.zone_fee_override) if stop.zone_fee_override is not None else None
        ),
        assigned_students_count=0,
    )


async def delete_transport_stop(db: AsyncSession, school_id: UUID, stop_id: UUID) -> None:
    stop = (
        await db.execute(
            select(TransportStop).where(
                TransportStop.school_id == school_id, TransportStop.id == stop_id
            )
        )
    ).scalar_one_or_none()
    if stop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stop not found")
    await db.delete(stop)
    await db.flush()


async def list_student_transport_assignments(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    route_id: UUID | None = None,
    student_id: UUID | None = None,
) -> list[StudentTransportOut]:
    stmt = (
        select(
            StudentTransportAssignment,
            Student,
            AcademicYear,
            TransportRoute,
            TransportStop,
        )
        .select_from(StudentTransportAssignment)
        .join(Student, Student.id == StudentTransportAssignment.student_id)
        .join(AcademicYear, AcademicYear.id == StudentTransportAssignment.academic_year_id)
        .join(TransportRoute, TransportRoute.id == StudentTransportAssignment.route_id)
        .outerjoin(TransportStop, TransportStop.id == StudentTransportAssignment.stop_id)
        .where(StudentTransportAssignment.school_id == ctx.school.id)
    )

    if ctx.role == SchoolRole.GUARDIAN and not ctx.is_platform_override:
        if ctx.membership is None:
            return []
        linked_ids = list(
            (
                await db.execute(
                    select(StudentGuardian.student_id).where(
                        StudentGuardian.school_id == ctx.school.id,
                        StudentGuardian.guardian_membership_id == ctx.membership.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if not linked_ids:
            return []
        stmt = stmt.where(StudentTransportAssignment.student_id.in_(linked_ids))

    if route_id is not None:
        stmt = stmt.where(StudentTransportAssignment.route_id == route_id)
    if student_id is not None:
        stmt = stmt.where(StudentTransportAssignment.student_id == student_id)

    rows = (
        await db.execute(stmt.order_by(TransportRoute.code.asc(), Student.first_name.asc()))
    ).all()

    return [
        StudentTransportOut(
            id=assign.id,
            student_id=st.id,
            student_name=st.full_name,
            admission_number=st.admission_number,
            academic_year_id=yr.id,
            academic_year_name=yr.name,
            route_id=rt.id,
            route_name=rt.name,
            route_code=rt.code,
            vehicle_reg=rt.vehicle_reg,
            driver_name=rt.driver_name,
            driver_phone=rt.driver_phone,
            stop_id=stp.id if stp else None,
            stop_name=stp.name if stp else None,
            stop_landmark=stp.landmark if stp else None,
            stop_latitude=stp.latitude if stp else None,
            stop_longitude=stp.longitude if stp else None,
            pickup_time=(stp.pickup_time if stp and stp.pickup_time else rt.departure_time),
            dropoff_time=(stp.dropoff_time if stp and stp.dropoff_time else rt.return_time),
            trip_mode=TransportTripMode(assign.trip_mode),
            agreed_termly_fee=float(assign.agreed_termly_fee),
            pickup_notes=assign.pickup_notes,
            is_active=assign.is_active,
        )
        for assign, st, yr, rt, stp in rows
    ]


async def upsert_student_transport(
    db: AsyncSession, ctx: TenantContext, payload: StudentTransportUpsert
) -> StudentTransportOut:
    student = (
        await db.execute(
            select(Student).where(
                Student.school_id == ctx.school.id, Student.id == payload.student_id
            )
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    if payload.academic_year_id is not None:
        year = (
            await db.execute(
                select(AcademicYear).where(
                    AcademicYear.school_id == ctx.school.id,
                    AcademicYear.id == payload.academic_year_id,
                )
            )
        ).scalar_one_or_none()
        if year is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Academic year not found"
            )
    else:
        year = await _get_active_year(db, ctx.school.id)

    route = (
        await db.execute(
            select(TransportRoute).where(
                TransportRoute.school_id == ctx.school.id, TransportRoute.id == payload.route_id
            )
        )
    ).scalar_one_or_none()
    if route is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transport route not found"
        )

    stop: TransportStop | None = None
    if payload.stop_id is not None:
        stop = (
            await db.execute(
                select(TransportStop).where(
                    TransportStop.school_id == ctx.school.id,
                    TransportStop.id == payload.stop_id,
                    TransportStop.route_id == route.id,
                )
            )
        ).scalar_one_or_none()
        if stop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stop not found on the selected route",
            )

    # Determine termly transport fee: custom override > stop zone override > route 2-way/1-way
    if payload.custom_termly_fee is not None:
        fee = Decimal(str(round(payload.custom_termly_fee, 2)))
    elif stop is not None and stop.zone_fee_override is not None:
        fee = stop.zone_fee_override
        if payload.trip_mode != TransportTripMode.TWO_WAY:
            fee = (fee * Decimal("0.65")).quantize(Decimal("0.01"))
    elif payload.trip_mode == TransportTripMode.TWO_WAY:
        fee = route.termly_fee_two_way
    else:
        fee = (
            route.termly_fee_one_way
            if route.termly_fee_one_way > 0
            else (route.termly_fee_two_way * Decimal("0.65")).quantize(Decimal("0.01"))
        )

    existing = (
        await db.execute(
            select(StudentTransportAssignment).where(
                StudentTransportAssignment.school_id == ctx.school.id,
                StudentTransportAssignment.student_id == student.id,
                StudentTransportAssignment.academic_year_id == year.id,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = StudentTransportAssignment(
            school_id=ctx.school.id,
            student_id=student.id,
            academic_year_id=year.id,
            route_id=route.id,
            stop_id=stop.id if stop else None,
            trip_mode=payload.trip_mode.value,
            agreed_termly_fee=fee,
            pickup_notes=payload.pickup_notes.strip() if payload.pickup_notes else None,
            is_active=True,
        )
        db.add(existing)
    else:
        existing.route_id = route.id
        existing.stop_id = stop.id if stop else None
        existing.trip_mode = payload.trip_mode.value
        existing.agreed_termly_fee = fee
        existing.pickup_notes = payload.pickup_notes.strip() if payload.pickup_notes else None
        existing.is_active = True

    await db.flush()
    items = await list_student_transport_assignments(db, ctx, student_id=student.id)
    return next(item for item in items if item.id == existing.id)


async def delete_student_transport(db: AsyncSession, school_id: UUID, assignment_id: UUID) -> None:
    existing = (
        await db.execute(
            select(StudentTransportAssignment).where(
                StudentTransportAssignment.school_id == school_id,
                StudentTransportAssignment.id == assignment_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transport assignment not found"
        )
    await db.delete(existing)
    await db.flush()
