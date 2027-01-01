from collections import defaultdict
from datetime import date
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.modules.auth.models import SchoolMembership, User
from app.modules.cocurricular.models import (
    CoCurricularEvent,
    CoCurricularParticipant,
    CompetitionLevel,
    EventCategory,
    EventStatus,
    KitCategory,
    KitIssueStatus,
    SportsKitIssue,
    SportsKitItem,
)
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
from app.modules.students.models import Student


async def list_events(
    db: AsyncSession, school_id: UUID, *, category: EventCategory | None = None
) -> list[EventOut]:
    stmt = select(CoCurricularEvent).where(CoCurricularEvent.school_id == school_id)
    if category is not None:
        stmt = stmt.where(CoCurricularEvent.category == category.value)
    events = list(
        (await db.execute(stmt.order_by(CoCurricularEvent.event_date.desc()))).scalars().all()
    )
    if not events:
        return []

    event_ids = [e.id for e in events]
    p_rows = (
        await db.execute(
            select(CoCurricularParticipant, Student)
            .select_from(CoCurricularParticipant)
            .join(Student, Student.id == CoCurricularParticipant.student_id)
            .where(
                CoCurricularParticipant.school_id == school_id,
                CoCurricularParticipant.event_id.in_(event_ids),
            )
            .order_by(Student.first_name.asc())
        )
    ).all()
    by_event: dict[UUID, list[ParticipantOut]] = defaultdict(list)
    for part, st in p_rows:
        by_event[part.event_id].append(
            ParticipantOut(
                id=part.id,
                event_id=part.event_id,
                student_id=st.id,
                student_name=st.full_name,
                admission_number=st.admission_number,
                nemis_upi=st.nemis_upi,
                role_or_position=part.role_or_position,
                attendance_status=part.attendance_status,
                award_or_remark=part.award_or_remark,
            )
        )

    return [
        EventOut(
            id=e.id,
            title=e.title,
            category=EventCategory(e.category),
            sport_or_club=e.sport_or_club,
            competition_level=CompetitionLevel(e.competition_level),
            event_date=e.event_date,
            end_date=e.end_date,
            start_time=e.start_time,
            venue=e.venue,
            patron_or_coach=e.patron_or_coach,
            status=EventStatus(e.status),
            results_summary=e.results_summary,
            notes=e.notes,
            participants=by_event.get(e.id, []),
            created_at=e.created_at,
        )
        for e in events
    ]


async def create_event(db: AsyncSession, ctx: TenantContext, payload: EventCreate) -> EventOut:
    ev = CoCurricularEvent(
        school_id=ctx.school.id,
        title=payload.title.strip(),
        category=payload.category.value,
        sport_or_club=payload.sport_or_club.strip() if payload.sport_or_club else None,
        competition_level=payload.competition_level.value,
        event_date=payload.event_date,
        end_date=payload.end_date,
        start_time=payload.start_time.strip() if payload.start_time else None,
        venue=payload.venue.strip() if payload.venue else None,
        patron_or_coach=payload.patron_or_coach.strip() if payload.patron_or_coach else None,
        notes=payload.notes.strip() if payload.notes else None,
        created_by_user_id=ctx.user.id,
    )
    db.add(ev)
    await db.flush()
    items = await list_events(db, ctx.school.id)
    return next(i for i in items if i.id == ev.id)


async def update_event(
    db: AsyncSession, school_id: UUID, event_id: UUID, payload: EventUpdate
) -> EventOut:
    ev = (
        await db.execute(
            select(CoCurricularEvent).where(
                CoCurricularEvent.school_id == school_id, CoCurricularEvent.id == event_id
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    if payload.status is not None:
        ev.status = payload.status.value
    if payload.results_summary is not None:
        ev.results_summary = payload.results_summary.strip() or None
    if payload.venue is not None:
        ev.venue = payload.venue.strip() or None
    if payload.notes is not None:
        ev.notes = payload.notes.strip() or None
    await db.flush()
    items = await list_events(db, school_id)
    return next(i for i in items if i.id == ev.id)


async def add_participant(
    db: AsyncSession, school_id: UUID, event_id: UUID, payload: ParticipantCreate
) -> ParticipantOut:
    ev = (
        await db.execute(
            select(CoCurricularEvent).where(
                CoCurricularEvent.school_id == school_id, CoCurricularEvent.id == event_id
            )
        )
    ).scalar_one_or_none()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    student = (
        await db.execute(
            select(Student).where(Student.school_id == school_id, Student.id == payload.student_id)
        )
    ).scalar_one_or_none()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    existing = (
        await db.execute(
            select(CoCurricularParticipant).where(
                CoCurricularParticipant.school_id == school_id,
                CoCurricularParticipant.event_id == event_id,
                CoCurricularParticipant.student_id == student.id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = CoCurricularParticipant(
            school_id=school_id,
            event_id=event_id,
            student_id=student.id,
            role_or_position=payload.role_or_position.strip() if payload.role_or_position else None,
            award_or_remark=payload.award_or_remark.strip() if payload.award_or_remark else None,
        )
        db.add(existing)
    else:
        existing.role_or_position = (
            payload.role_or_position.strip() if payload.role_or_position else None
        )
        existing.award_or_remark = (
            payload.award_or_remark.strip() if payload.award_or_remark else None
        )
    await db.flush()
    return ParticipantOut(
        id=existing.id,
        event_id=existing.event_id,
        student_id=student.id,
        student_name=student.full_name,
        admission_number=student.admission_number,
        nemis_upi=student.nemis_upi,
        role_or_position=existing.role_or_position,
        attendance_status=existing.attendance_status,
        award_or_remark=existing.award_or_remark,
    )


async def remove_participant(db: AsyncSession, school_id: UUID, participant_id: UUID) -> None:
    part = (
        await db.execute(
            select(CoCurricularParticipant).where(
                CoCurricularParticipant.school_id == school_id,
                CoCurricularParticipant.id == participant_id,
            )
        )
    ).scalar_one_or_none()
    if part is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Participant not found")
    await db.delete(part)
    await db.flush()


# --- Sports Kits & Equipment Inventory ---


async def list_kit_items(db: AsyncSession, school_id: UUID) -> list[SportsKitItemOut]:
    rows = (
        (
            await db.execute(
                select(SportsKitItem)
                .where(SportsKitItem.school_id == school_id)
                .order_by(SportsKitItem.item_code.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        SportsKitItemOut(
            id=k.id,
            item_code=k.item_code,
            name=k.name,
            category=KitCategory(k.category),
            sport_name=k.sport_name,
            size_or_spec=k.size_or_spec,
            total_quantity=k.total_quantity,
            available_quantity=k.available_quantity,
            issued_quantity=max(0, k.total_quantity - k.available_quantity),
            condition=k.condition,
            storage_location=k.storage_location,
            notes=k.notes,
        )
        for k in rows
    ]


async def create_kit_item(
    db: AsyncSession, school_id: UUID, payload: SportsKitItemCreate
) -> SportsKitItemOut:
    code = payload.item_code.strip().upper()
    existing = (
        await db.execute(
            select(SportsKitItem).where(
                SportsKitItem.school_id == school_id, SportsKitItem.item_code == code
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Sports kit code '{code}' already exists",
        )
    kit = SportsKitItem(
        school_id=school_id,
        item_code=code,
        name=payload.name.strip(),
        category=payload.category.value,
        sport_name=payload.sport_name.strip() if payload.sport_name else None,
        size_or_spec=payload.size_or_spec.strip() if payload.size_or_spec else None,
        total_quantity=payload.total_quantity,
        available_quantity=payload.total_quantity,
        condition=payload.condition,
        storage_location=payload.storage_location.strip() if payload.storage_location else None,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(kit)
    await db.flush()
    items = await list_kit_items(db, school_id)
    return next(i for i in items if i.id == kit.id)


async def list_kit_issues(
    db: AsyncSession, school_id: UUID, *, open_only: bool = False
) -> list[SportsKitIssueOut]:
    stmt = (
        select(SportsKitIssue, SportsKitItem.item_code, SportsKitItem.name, User.full_name)
        .select_from(SportsKitIssue)
        .join(SportsKitItem, SportsKitItem.id == SportsKitIssue.kit_item_id)
        .outerjoin(User, User.id == SportsKitIssue.issued_by_user_id)
        .where(SportsKitIssue.school_id == school_id)
    )
    if open_only:
        stmt = stmt.where(
            SportsKitIssue.status.in_(
                [KitIssueStatus.ISSUED.value, KitIssueStatus.PARTIALLY_RETURNED.value]
            )
        )
    rows = (await db.execute(stmt.order_by(SportsKitIssue.issued_date.desc()))).all()
    return [
        SportsKitIssueOut(
            id=iss.id,
            kit_item_id=iss.kit_item_id,
            kit_item_code=code,
            kit_item_name=name,
            student_id=iss.student_id,
            issued_to_label=iss.issued_to_label,
            quantity_issued=iss.quantity_issued,
            quantity_returned=iss.quantity_returned,
            issued_date=iss.issued_date,
            expected_return_date=iss.expected_return_date,
            returned_date=iss.returned_date,
            return_condition=iss.return_condition,
            status=KitIssueStatus(iss.status),
            issued_by_name=issuer_name,
            notes=iss.notes,
        )
        for iss, code, name, issuer_name in rows
    ]


async def issue_sports_kit(
    db: AsyncSession, ctx: TenantContext, payload: SportsKitIssueCreate
) -> SportsKitIssueOut:
    kit = (
        await db.execute(
            select(SportsKitItem).where(
                SportsKitItem.school_id == ctx.school.id, SportsKitItem.id == payload.kit_item_id
            )
        )
    ).scalar_one_or_none()
    if kit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sports kit not found")
    if kit.available_quantity < payload.quantity_issued:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only {kit.available_quantity} unit(s) of {kit.name} available to issue",
        )

    label = (payload.issued_to_label or "").strip()
    if payload.student_id is not None:
        st = (
            await db.execute(
                select(Student).where(
                    Student.school_id == ctx.school.id, Student.id == payload.student_id
                )
            )
        ).scalar_one_or_none()
        if st is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
        if not label:
            label = f"{st.full_name} ({st.admission_number})"
    elif payload.staff_membership_id is not None:
        mem_row = (
            await db.execute(
                select(User.full_name)
                .select_from(SchoolMembership)
                .join(User, User.id == SchoolMembership.user_id)
                .where(
                    SchoolMembership.school_id == ctx.school.id,
                    SchoolMembership.id == payload.staff_membership_id,
                )
            )
        ).scalar_one_or_none()
        if mem_row and not label:
            label = f"Coach / Staff: {mem_row}"
    if not label:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Specify a student, coach/staff member, or team recipient label",
        )

    kit.available_quantity -= payload.quantity_issued
    issue = SportsKitIssue(
        school_id=ctx.school.id,
        kit_item_id=kit.id,
        student_id=payload.student_id,
        staff_membership_id=payload.staff_membership_id,
        issued_to_label=label,
        quantity_issued=payload.quantity_issued,
        quantity_returned=0,
        issued_date=payload.issued_date or date.today(),
        expected_return_date=payload.expected_return_date,
        status=KitIssueStatus.ISSUED.value,
        issued_by_user_id=ctx.user.id,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(issue)
    await db.flush()
    items = await list_kit_issues(db, ctx.school.id)
    return next(i for i in items if i.id == issue.id)


async def return_sports_kit(
    db: AsyncSession,
    school_id: UUID,
    issue_id: UUID,
    payload: SportsKitReturnRequest,
) -> SportsKitIssueOut:
    issue = (
        await db.execute(
            select(SportsKitIssue).where(
                SportsKitIssue.school_id == school_id, SportsKitIssue.id == issue_id
            )
        )
    ).scalar_one_or_none()
    if issue is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kit issue not found")

    outstanding = issue.quantity_issued - issue.quantity_returned
    if payload.quantity_returned > outstanding:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot return more than {outstanding} outstanding unit(s)",
        )

    kit = (
        await db.execute(select(SportsKitItem).where(SportsKitItem.id == issue.kit_item_id))
    ).scalar_one()

    issue.quantity_returned += payload.quantity_returned
    issue.returned_date = payload.returned_date or date.today()
    issue.return_condition = payload.return_condition
    if payload.notes:
        issue.notes = payload.notes.strip()

    if payload.return_condition == "lost":
        kit.total_quantity = max(0, kit.total_quantity - payload.quantity_returned)
        issue.status = KitIssueStatus.LOST_DAMAGED.value
    else:
        kit.available_quantity = min(
            kit.total_quantity, kit.available_quantity + payload.quantity_returned
        )
        if issue.quantity_returned >= issue.quantity_issued:
            issue.status = (
                KitIssueStatus.LOST_DAMAGED.value
                if payload.return_condition == "damaged"
                else KitIssueStatus.RETURNED.value
            )
        else:
            issue.status = KitIssueStatus.PARTIALLY_RETURNED.value

    await db.flush()
    items = await list_kit_issues(db, school_id)
    return next(i for i in items if i.id == issue.id)
