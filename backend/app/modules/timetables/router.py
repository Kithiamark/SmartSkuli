from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, get_tenant_context, require_school_roles
from app.core.rbac import SchoolRole
from app.modules.timetables.generator import generate_random_timetable
from app.modules.timetables.reminders import dispatch_upcoming_lesson_reminders
from app.modules.timetables.schemas import (
    DailyLessonStatusOut,
    LessonCheckinUpsert,
    ReminderDispatchSummary,
    TeacherDailyAttendanceOut,
    TeacherDailyAttendanceUpsert,
    TimetableGenerateRequest,
    TimetableGenerateResult,
    TimetableSlotCreate,
    TimetableSlotOut,
    TimetableSlotUpdate,
)
from app.modules.timetables.service import (
    create_timetable_slot,
    delete_timetable_slot,
    list_daily_lesson_checkins,
    list_teacher_daily_attendance,
    list_timetable_slots,
    update_timetable_slot,
    upsert_lesson_checkin,
    upsert_teacher_daily_attendance,
)

router = APIRouter(prefix="/timetables", tags=["Timetables & Teacher Attendance (Tenant-Scoped)"])

AdminOrPrincipal = Annotated[
    TenantContext,
    Depends(
        require_school_roles(
            SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL, SchoolRole.SENIOR_TEACHER
        )
    ),
]
TeachingOrAdmin = Annotated[
    TenantContext,
    Depends(
        require_school_roles(
            SchoolRole.SCHOOL_ADMIN,
            SchoolRole.PRINCIPAL,
            SchoolRole.SENIOR_TEACHER,
            SchoolRole.TEACHER,
        )
    ),
]


@router.get("/slots", response_model=list[TimetableSlotOut])
async def get_timetable_slots(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    term_id: Annotated[UUID | None, Query()] = None,
    stream_id: Annotated[UUID | None, Query()] = None,
    teacher_membership_id: Annotated[UUID | None, Query()] = None,
    day_of_week: Annotated[int | None, Query(ge=1, le=7)] = None,
) -> list[TimetableSlotOut]:
    return await list_timetable_slots(
        db,
        ctx.school.id,
        term_id=term_id,
        stream_id=stream_id,
        teacher_membership_id=teacher_membership_id,
        day_of_week=day_of_week,
    )


@router.post("/slots", response_model=TimetableSlotOut, status_code=status.HTTP_201_CREATED)
async def add_timetable_slot(
    payload: TimetableSlotCreate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TimetableSlotOut:
    """Create a weekly slot with Stream, Teacher-Number, and Room conflict checks."""
    return await create_timetable_slot(db, ctx.school.id, payload)


@router.patch("/slots/{slot_id}", response_model=TimetableSlotOut)
async def edit_timetable_slot(
    slot_id: UUID,
    payload: TimetableSlotUpdate,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TimetableSlotOut:
    """Edit an existing timetable slot with 3-way conflict re-validation."""
    return await update_timetable_slot(db, ctx.school.id, slot_id, payload)


@router.delete("/slots/{slot_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_timetable_slot(
    slot_id: UUID,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await delete_timetable_slot(db, ctx.school.id, slot_id)


@router.post("/generate", response_model=TimetableGenerateResult)
async def generate_timetable(
    payload: TimetableGenerateRequest,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TimetableGenerateResult:
    """
    Generate a fresh, randomized, conflict-free timetable honoring Teacher Numbers
    and custom scheduling preferences. Guaranteed never to look the same twice.
    """
    return await generate_random_timetable(db, ctx.school.id, payload)


@router.post("/reminders/run-now", response_model=ReminderDispatchSummary)
async def trigger_lesson_reminders_now(
    ctx: AdminOrPrincipal,
    db: Annotated[AsyncSession, Depends(get_db)],
    lead_minutes: Annotated[int, Query(ge=1, le=120)] = 15,
    at_utc: Annotated[datetime | None, Query()] = None,
) -> ReminderDispatchSummary:
    """
    On-demand trigger for the lesson reminder scanner scoped to the active school.
    In production, the ARQ Redis cron worker runs this automatically every minute.
    """
    return await dispatch_upcoming_lesson_reminders(
        db,
        now_utc=at_utc,
        default_lead_minutes=lead_minutes,
        school_id=ctx.school.id,
    )


@router.get("/teacher-attendance/daily", response_model=list[TeacherDailyAttendanceOut])
async def get_teacher_daily_attendance(
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    attendance_date: Annotated[date, Query()],
) -> list[TeacherDailyAttendanceOut]:
    return await list_teacher_daily_attendance(db, ctx, attendance_date=attendance_date)


@router.put("/teacher-attendance/daily", response_model=TeacherDailyAttendanceOut)
async def record_teacher_daily_attendance(
    payload: TeacherDailyAttendanceUpsert,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TeacherDailyAttendanceOut:
    """Admins/Principals can mark any teacher; Teachers can self check-in/out."""
    return await upsert_teacher_daily_attendance(db, ctx, payload)


@router.get("/lesson-checkins", response_model=list[DailyLessonStatusOut])
async def get_lesson_checkins(
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
    lesson_date: Annotated[date, Query()],
    term_id: Annotated[UUID | None, Query()] = None,
) -> list[DailyLessonStatusOut]:
    return await list_daily_lesson_checkins(db, ctx, lesson_date=lesson_date, term_id=term_id)


@router.put("/lesson-checkins", response_model=DailyLessonStatusOut)
async def save_lesson_checkin(
    payload: LessonCheckinUpsert,
    ctx: TeachingOrAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DailyLessonStatusOut:
    return await upsert_lesson_checkin(db, ctx, payload)
