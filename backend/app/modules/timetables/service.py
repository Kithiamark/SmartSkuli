from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.rbac import SchoolRole
from app.modules.academics.models import GradeLevel, Stream, StreamSubject, Subject, Term
from app.modules.academics.service import TEACHING_ROLES
from app.modules.auth.models import SchoolMembership, User
from app.modules.timetables.models import (
    LessonCheckinStatus,
    TeacherAttendanceStatus,
    TeacherDailyAttendance,
    TeacherLessonCheckin,
    TimetableSlot,
)
from app.modules.timetables.schemas import (
    DailyLessonStatusOut,
    LessonCheckinUpsert,
    TeacherDailyAttendanceOut,
    TeacherDailyAttendanceUpsert,
    TimetableSlotCreate,
    TimetableSlotOut,
    TimetableSlotUpdate,
)


async def _load_member_info(
    db: AsyncSession, school_id: UUID
) -> dict[UUID, tuple[str, str, str | None]]:
    rows = (
        await db.execute(
            select(SchoolMembership.id, User.full_name, User.email, SchoolMembership.staff_number)
            .join(User, SchoolMembership.user_id == User.id)
            .where(SchoolMembership.school_id == school_id)
        )
    ).all()
    return {mid: (full_name, email, staff_no) for mid, full_name, email, staff_no in rows}


def _format_teacher_with_number(
    member_id: UUID | None,
    member_info: dict[UUID, tuple[str, str, str | None]],
) -> tuple[str | None, str | None]:
    if member_id is None:
        return None, None
    info = member_info.get(member_id)
    if info is None:
        return None, None
    return info[0], info[2]


async def _resolve_term(db: AsyncSession, school_id: UUID, term_id: UUID | None) -> Term:
    if term_id is not None:
        term = (
            await db.execute(select(Term).where(Term.id == term_id, Term.school_id == school_id))
        ).scalar_one_or_none()
        if term is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
        return term

    current = (
        (
            await db.execute(
                select(Term)
                .where(Term.school_id == school_id)
                .order_by(Term.is_current.desc(), Term.start_date.desc())
            )
        )
        .scalars()
        .first()
    )
    if current is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No term exists yet. Create one in Academics first.",
        )
    return current


async def _assert_no_slot_conflicts(
    db: AsyncSession,
    *,
    school_id: UUID,
    term_id: UUID,
    ss: StreamSubject,
    stream: Stream,
    grade: GradeLevel,
    day_of_week: int,
    start_time,
    end_time,
    room: str | None,
    member_info: dict[UUID, tuple[str, str, str | None]],
    exclude_slot_id: UUID | None = None,
) -> None:
    """
    3-way overlap conflict detection on (term, day_of_week, overlapping time range):
    1. Stream double-booking
    2. Teacher double-booking (matched by Teacher Number `staff_number` OR membership ID)
    3. Room/Lab double-booking (case-insensitive)
    """
    stmt = (
        select(TimetableSlot, StreamSubject, Stream, GradeLevel, Subject)
        .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
        .join(Stream, StreamSubject.stream_id == Stream.id)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .join(Subject, StreamSubject.subject_id == Subject.id)
        .where(
            TimetableSlot.school_id == school_id,
            TimetableSlot.term_id == term_id,
            TimetableSlot.day_of_week == day_of_week,
            TimetableSlot.start_time < end_time,
            TimetableSlot.end_time > start_time,
        )
    )
    if exclude_slot_id is not None:
        stmt = stmt.where(TimetableSlot.id != exclude_slot_id)

    overlapping_rows = (await db.execute(stmt)).all()
    normalized_room = room.strip().lower() if room and room.strip() else None
    t_name, t_staff_no = _format_teacher_with_number(ss.teacher_membership_id, member_info)

    for ex_slot, ex_ss, ex_stream, ex_grade, ex_subject in overlapping_rows:
        time_window = f"{ex_slot.start_time.strftime('%H:%M')}–{ex_slot.end_time.strftime('%H:%M')}"
        ex_label = f"{ex_grade.name} {ex_stream.name} {ex_subject.name} ({time_window})"

        # 1. Stream double-booking conflict
        if ex_ss.stream_id == ss.stream_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Stream conflict: {grade.name} {stream.name} already has {ex_label}.",
            )

        # 2. Teacher double-booking conflict (enforced by Teacher Number and membership ID)
        ex_t_name, ex_t_staff_no = _format_teacher_with_number(
            ex_ss.teacher_membership_id, member_info
        )
        same_teacher_by_id = (
            ss.teacher_membership_id is not None
            and ex_ss.teacher_membership_id == ss.teacher_membership_id
        )
        same_teacher_by_number = (
            t_staff_no is not None
            and ex_t_staff_no is not None
            and t_staff_no.strip().upper() == ex_t_staff_no.strip().upper()
        )
        if same_teacher_by_id or same_teacher_by_number:
            badge = f" ({t_staff_no})" if t_staff_no else ""
            display_name = t_name or ex_t_name or "Teacher"
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Teacher conflict: {display_name}{badge} is already scheduled for {ex_label}."
                ),
            )

        # 3. Room / Lab double-booking conflict
        ex_room = ex_slot.room.strip().lower() if ex_slot.room else None
        if normalized_room is not None and ex_room == normalized_room:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Room conflict: '{room.strip()}' is already booked for {ex_label}.",
            )


async def create_timetable_slot(
    db: AsyncSession,
    school_id: UUID,
    payload: TimetableSlotCreate,
) -> TimetableSlotOut:
    term = await _resolve_term(db, school_id, payload.term_id)

    ss_row = (
        await db.execute(
            select(StreamSubject, Stream, GradeLevel, Subject)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .join(Subject, StreamSubject.subject_id == Subject.id)
            .where(
                StreamSubject.id == payload.stream_subject_id,
                StreamSubject.school_id == school_id,
            )
        )
    ).first()
    if ss_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stream-subject assignment not found in this school",
        )
    ss, stream, grade, subject = ss_row
    member_info = await _load_member_info(db, school_id)

    await _assert_no_slot_conflicts(
        db,
        school_id=school_id,
        term_id=term.id,
        ss=ss,
        stream=stream,
        grade=grade,
        day_of_week=payload.day_of_week,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room,
        member_info=member_info,
    )

    slot = TimetableSlot(
        school_id=school_id,
        term_id=term.id,
        stream_subject_id=ss.id,
        day_of_week=payload.day_of_week,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room.strip() if payload.room and payload.room.strip() else None,
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
    )
    db.add(slot)
    await db.flush()

    t_name, t_staff_no = _format_teacher_with_number(ss.teacher_membership_id, member_info)
    return TimetableSlotOut(
        id=slot.id,
        term_id=term.id,
        term_name=term.name,
        stream_subject_id=ss.id,
        stream_id=stream.id,
        stream_label=f"{grade.name} {stream.name}",
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        teacher_membership_id=ss.teacher_membership_id,
        teacher_name=t_name,
        teacher_staff_number=t_staff_no,
        day_of_week=slot.day_of_week,
        start_time=slot.start_time,
        end_time=slot.end_time,
        room=slot.room,
        notes=slot.notes,
    )


async def update_timetable_slot(
    db: AsyncSession,
    school_id: UUID,
    slot_id: UUID,
    payload: TimetableSlotUpdate,
) -> TimetableSlotOut:
    existing_row = (
        await db.execute(
            select(TimetableSlot, Term)
            .join(Term, TimetableSlot.term_id == Term.id)
            .where(TimetableSlot.id == slot_id, TimetableSlot.school_id == school_id)
        )
    ).first()
    if existing_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Timetable slot not found"
        )
    slot, term = existing_row
    fields = payload.model_fields_set

    next_ss_id = (
        payload.stream_subject_id
        if "stream_subject_id" in fields and payload.stream_subject_id is not None
        else slot.stream_subject_id
    )
    next_day = (
        payload.day_of_week
        if "day_of_week" in fields and payload.day_of_week is not None
        else slot.day_of_week
    )
    next_start = (
        payload.start_time
        if "start_time" in fields and payload.start_time is not None
        else slot.start_time
    )
    next_end = (
        payload.end_time if "end_time" in fields and payload.end_time is not None else slot.end_time
    )
    if next_end <= next_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be strictly after start_time",
        )
    next_room = (
        (payload.room.strip() if payload.room and payload.room.strip() else None)
        if "room" in fields
        else slot.room
    )
    next_notes = (
        (payload.notes.strip() if payload.notes and payload.notes.strip() else None)
        if "notes" in fields
        else slot.notes
    )

    ss_row = (
        await db.execute(
            select(StreamSubject, Stream, GradeLevel, Subject)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .join(Subject, StreamSubject.subject_id == Subject.id)
            .where(
                StreamSubject.id == next_ss_id,
                StreamSubject.school_id == school_id,
            )
        )
    ).first()
    if ss_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stream-subject assignment not found in this school",
        )
    ss, stream, grade, subject = ss_row
    member_info = await _load_member_info(db, school_id)

    await _assert_no_slot_conflicts(
        db,
        school_id=school_id,
        term_id=term.id,
        ss=ss,
        stream=stream,
        grade=grade,
        day_of_week=next_day,
        start_time=next_start,
        end_time=next_end,
        room=next_room,
        member_info=member_info,
        exclude_slot_id=slot.id,
    )

    slot.stream_subject_id = ss.id
    slot.day_of_week = next_day
    slot.start_time = next_start
    slot.end_time = next_end
    slot.room = next_room
    slot.notes = next_notes
    await db.flush()

    t_name, t_staff_no = _format_teacher_with_number(ss.teacher_membership_id, member_info)
    return TimetableSlotOut(
        id=slot.id,
        term_id=term.id,
        term_name=term.name,
        stream_subject_id=ss.id,
        stream_id=stream.id,
        stream_label=f"{grade.name} {stream.name}",
        subject_id=subject.id,
        subject_name=subject.name,
        subject_code=subject.code,
        teacher_membership_id=ss.teacher_membership_id,
        teacher_name=t_name,
        teacher_staff_number=t_staff_no,
        day_of_week=slot.day_of_week,
        start_time=slot.start_time,
        end_time=slot.end_time,
        room=slot.room,
        notes=slot.notes,
    )


async def list_timetable_slots(
    db: AsyncSession,
    school_id: UUID,
    *,
    term_id: UUID | None = None,
    stream_id: UUID | None = None,
    teacher_membership_id: UUID | None = None,
    day_of_week: int | None = None,
) -> list[TimetableSlotOut]:
    member_info = await _load_member_info(db, school_id)

    stmt = (
        select(TimetableSlot, Term, StreamSubject, Stream, GradeLevel, Subject)
        .join(Term, TimetableSlot.term_id == Term.id)
        .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
        .join(Stream, StreamSubject.stream_id == Stream.id)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .join(Subject, StreamSubject.subject_id == Subject.id)
        .where(TimetableSlot.school_id == school_id)
        .order_by(
            TimetableSlot.day_of_week.asc(),
            TimetableSlot.start_time.asc(),
            GradeLevel.level_order.asc(),
            Stream.name.asc(),
        )
    )
    if term_id is not None:
        stmt = stmt.where(TimetableSlot.term_id == term_id)
    if stream_id is not None:
        stmt = stmt.where(StreamSubject.stream_id == stream_id)
    if teacher_membership_id is not None:
        stmt = stmt.where(StreamSubject.teacher_membership_id == teacher_membership_id)
    if day_of_week is not None:
        stmt = stmt.where(TimetableSlot.day_of_week == day_of_week)

    rows = (await db.execute(stmt)).all()
    results: list[TimetableSlotOut] = []
    for slot, term, ss, stream, grade, subject in rows:
        t_name, t_staff_no = _format_teacher_with_number(ss.teacher_membership_id, member_info)
        results.append(
            TimetableSlotOut(
                id=slot.id,
                term_id=term.id,
                term_name=term.name,
                stream_subject_id=ss.id,
                stream_id=stream.id,
                stream_label=f"{grade.name} {stream.name}",
                subject_id=subject.id,
                subject_name=subject.name,
                subject_code=subject.code,
                teacher_membership_id=ss.teacher_membership_id,
                teacher_name=t_name,
                teacher_staff_number=t_staff_no,
                day_of_week=slot.day_of_week,
                start_time=slot.start_time,
                end_time=slot.end_time,
                room=slot.room,
                notes=slot.notes,
            )
        )
    return results


async def delete_timetable_slot(db: AsyncSession, school_id: UUID, slot_id: UUID) -> None:
    slot = (
        await db.execute(
            select(TimetableSlot).where(
                TimetableSlot.id == slot_id, TimetableSlot.school_id == school_id
            )
        )
    ).scalar_one_or_none()
    if slot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Timetable slot not found"
        )
    await db.delete(slot)
    await db.flush()


# --- Teacher Daily Attendance ---


async def upsert_teacher_daily_attendance(
    db: AsyncSession,
    ctx: TenantContext,
    payload: TeacherDailyAttendanceUpsert,
) -> TeacherDailyAttendanceOut:
    is_admin = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
    }

    target_membership_id = payload.teacher_membership_id
    if target_membership_id is None:
        if ctx.membership is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="teacher_membership_id is required",
            )
        target_membership_id = ctx.membership.id

    if not is_admin:
        if ctx.membership is None or target_membership_id != ctx.membership.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teachers can only record their own daily attendance",
            )

    row = (
        await db.execute(
            select(SchoolMembership, User)
            .join(User, SchoolMembership.user_id == User.id)
            .where(
                SchoolMembership.id == target_membership_id,
                SchoolMembership.school_id == ctx.school.id,
                SchoolMembership.is_active.is_(True),
            )
        )
    ).first()
    if row is None or row[0].role not in TEACHING_ROLES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching staff member not found in this school",
        )
    membership, user = row

    existing = (
        await db.execute(
            select(TeacherDailyAttendance).where(
                TeacherDailyAttendance.school_id == ctx.school.id,
                TeacherDailyAttendance.teacher_membership_id == membership.id,
                TeacherDailyAttendance.attendance_date == payload.attendance_date,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = TeacherDailyAttendance(
            school_id=ctx.school.id,
            teacher_membership_id=membership.id,
            attendance_date=payload.attendance_date,
            status=payload.status.value,
            check_in_time=payload.check_in_time,
            check_out_time=payload.check_out_time,
            remarks=payload.remarks.strip() if payload.remarks else None,
            marked_by_user_id=ctx.user.id,
        )
        db.add(existing)
    else:
        existing.status = payload.status.value
        if payload.check_in_time is not None:
            existing.check_in_time = payload.check_in_time
        if payload.check_out_time is not None:
            existing.check_out_time = payload.check_out_time
        if payload.remarks is not None:
            existing.remarks = payload.remarks.strip() or None
        existing.marked_by_user_id = ctx.user.id

    await db.flush()
    return TeacherDailyAttendanceOut(
        id=existing.id,
        teacher_membership_id=membership.id,
        teacher_name=user.full_name,
        teacher_email=user.email,
        teacher_staff_number=membership.staff_number,
        attendance_date=existing.attendance_date,
        status=TeacherAttendanceStatus(existing.status),
        check_in_time=existing.check_in_time,
        check_out_time=existing.check_out_time,
        remarks=existing.remarks,
    )


async def list_teacher_daily_attendance(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    attendance_date: date,
) -> list[TeacherDailyAttendanceOut]:
    is_admin = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
    }
    stmt = (
        select(TeacherDailyAttendance, SchoolMembership, User)
        .join(
            SchoolMembership,
            TeacherDailyAttendance.teacher_membership_id == SchoolMembership.id,
        )
        .join(User, SchoolMembership.user_id == User.id)
        .where(
            TeacherDailyAttendance.school_id == ctx.school.id,
            TeacherDailyAttendance.attendance_date == attendance_date,
        )
        .order_by(User.full_name.asc())
    )
    if not is_admin:
        if ctx.membership is None:
            return []
        stmt = stmt.where(TeacherDailyAttendance.teacher_membership_id == ctx.membership.id)

    rows = (await db.execute(stmt)).all()
    return [
        TeacherDailyAttendanceOut(
            id=att.id,
            teacher_membership_id=mem.id,
            teacher_name=user.full_name,
            teacher_email=user.email,
            teacher_staff_number=mem.staff_number,
            attendance_date=att.attendance_date,
            status=TeacherAttendanceStatus(att.status),
            check_in_time=att.check_in_time,
            check_out_time=att.check_out_time,
            remarks=att.remarks,
        )
        for att, mem, user in rows
    ]


# --- Per-Lesson Check-Ins (Missed Lessons Monitor) ---


async def list_daily_lesson_checkins(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    lesson_date: date,
    term_id: UUID | None = None,
) -> list[DailyLessonStatusOut]:
    """
    Returns every timetable slot scheduled for `lesson_date`'s weekday merged with its
    check-in status (null if not yet checked in), giving Principals instant visibility
    into taught vs missed lessons.
    """
    term = await _resolve_term(db, ctx.school.id, term_id)
    weekday = lesson_date.isoweekday()
    member_info = await _load_member_info(db, ctx.school.id)

    is_admin = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
    }

    slot_stmt = (
        select(TimetableSlot, StreamSubject, Stream, GradeLevel, Subject)
        .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
        .join(Stream, StreamSubject.stream_id == Stream.id)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .join(Subject, StreamSubject.subject_id == Subject.id)
        .where(
            TimetableSlot.school_id == ctx.school.id,
            TimetableSlot.term_id == term.id,
            TimetableSlot.day_of_week == weekday,
        )
        .order_by(TimetableSlot.start_time.asc(), GradeLevel.level_order.asc(), Stream.name.asc())
    )
    if not is_admin and ctx.membership is not None:
        slot_stmt = slot_stmt.where(StreamSubject.teacher_membership_id == ctx.membership.id)

    slot_rows = (await db.execute(slot_stmt)).all()
    if not slot_rows:
        return []

    slot_ids = [r[0].id for r in slot_rows]
    checkins = {
        c.timetable_slot_id: c
        for c in (
            await db.execute(
                select(TeacherLessonCheckin).where(
                    TeacherLessonCheckin.school_id == ctx.school.id,
                    TeacherLessonCheckin.lesson_date == lesson_date,
                    TeacherLessonCheckin.timetable_slot_id.in_(slot_ids),
                )
            )
        ).scalars()
    }

    results: list[DailyLessonStatusOut] = []
    for slot, ss, stream, grade, subject in slot_rows:
        checkin = checkins.get(slot.id)
        t_name, t_staff_no = _format_teacher_with_number(ss.teacher_membership_id, member_info)
        sub_name, _sub_no = _format_teacher_with_number(
            checkin.substitute_teacher_membership_id if checkin else None, member_info
        )
        results.append(
            DailyLessonStatusOut(
                timetable_slot_id=slot.id,
                lesson_date=lesson_date,
                day_of_week=slot.day_of_week,
                start_time=slot.start_time,
                end_time=slot.end_time,
                room=slot.room,
                stream_label=f"{grade.name} {stream.name}",
                subject_name=subject.name,
                subject_code=subject.code,
                teacher_membership_id=ss.teacher_membership_id,
                teacher_name=t_name,
                teacher_staff_number=t_staff_no,
                checkin_id=checkin.id if checkin else None,
                checkin_status=LessonCheckinStatus(checkin.status) if checkin else None,
                checked_in_at=checkin.checked_in_at if checkin else None,
                substitute_teacher_name=sub_name,
                notes=checkin.notes if checkin else None,
            )
        )
    return results


async def upsert_lesson_checkin(
    db: AsyncSession,
    ctx: TenantContext,
    payload: LessonCheckinUpsert,
) -> DailyLessonStatusOut:
    row = (
        await db.execute(
            select(TimetableSlot, StreamSubject, Stream, GradeLevel, Subject)
            .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
            .join(Subject, StreamSubject.subject_id == Subject.id)
            .where(
                TimetableSlot.id == payload.timetable_slot_id,
                TimetableSlot.school_id == ctx.school.id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Timetable slot not found"
        )
    slot, ss, stream, grade, subject = row

    is_admin = ctx.is_platform_override or ctx.role in {
        SchoolRole.SCHOOL_ADMIN,
        SchoolRole.PRINCIPAL,
    }
    if not is_admin:
        if ctx.membership is None or ss.teacher_membership_id != ctx.membership.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teachers can only check in for their own scheduled lessons",
            )

    existing = (
        await db.execute(
            select(TeacherLessonCheckin).where(
                TeacherLessonCheckin.school_id == ctx.school.id,
                TeacherLessonCheckin.timetable_slot_id == slot.id,
                TeacherLessonCheckin.lesson_date == payload.lesson_date,
            )
        )
    ).scalar_one_or_none()

    now_utc = datetime.now(UTC)
    if existing is None:
        existing = TeacherLessonCheckin(
            school_id=ctx.school.id,
            timetable_slot_id=slot.id,
            lesson_date=payload.lesson_date,
            status=payload.status.value,
            checked_in_at=now_utc if payload.status == LessonCheckinStatus.TAUGHT else None,
            substitute_teacher_membership_id=payload.substitute_teacher_membership_id,
            notes=payload.notes.strip() if payload.notes else None,
            recorded_by_user_id=ctx.user.id,
        )
        db.add(existing)
    else:
        existing.status = payload.status.value
        existing.checked_in_at = (
            now_utc if payload.status == LessonCheckinStatus.TAUGHT else existing.checked_in_at
        )
        existing.substitute_teacher_membership_id = payload.substitute_teacher_membership_id
        existing.notes = payload.notes.strip() if payload.notes else None
        existing.recorded_by_user_id = ctx.user.id

    await db.flush()
    member_info = await _load_member_info(db, ctx.school.id)
    t_name, t_staff_no = _format_teacher_with_number(ss.teacher_membership_id, member_info)
    sub_name, _sub_no = _format_teacher_with_number(
        existing.substitute_teacher_membership_id, member_info
    )
    return DailyLessonStatusOut(
        timetable_slot_id=slot.id,
        lesson_date=payload.lesson_date,
        day_of_week=slot.day_of_week,
        start_time=slot.start_time,
        end_time=slot.end_time,
        room=slot.room,
        stream_label=f"{grade.name} {stream.name}",
        subject_name=subject.name,
        subject_code=subject.code,
        teacher_membership_id=ss.teacher_membership_id,
        teacher_name=t_name,
        teacher_staff_number=t_staff_no,
        checkin_id=existing.id,
        checkin_status=LessonCheckinStatus(existing.status),
        checked_in_at=existing.checked_in_at,
        substitute_teacher_name=sub_name,
        notes=existing.notes,
    )
