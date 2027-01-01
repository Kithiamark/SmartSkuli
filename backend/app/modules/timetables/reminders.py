"""
Automated Lesson Reminder Scanner.

Designed as a pure async function so it can be triggered by:
1. The ARQ Redis cron worker (`backend/app/worker.py`) every minute in production
2. `POST /api/v1/timetables/reminders/run-now` for manual admin testing
3. Automated `pytest` tests with deterministic injected timestamps (`now_utc`)
"""

from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import set_postgres_rls_context
from app.modules.academics.models import GradeLevel, Stream, StreamSubject, Subject, Term
from app.modules.auth.models import SchoolMembership, User
from app.modules.notifications.models import NotificationCategory, NotificationChannel
from app.modules.notifications.providers import NotificationMessage, notification_dispatcher
from app.modules.schools.models import School
from app.modules.students.models import Student, StudentEnrollment
from app.modules.timetables.models import LessonReminderLog, TimetableSlot
from app.modules.timetables.schemas import ReminderDispatchSummary


async def dispatch_upcoming_lesson_reminders(
    db: AsyncSession,
    *,
    now_utc: datetime | None = None,
    default_lead_minutes: int = 15,
    school_id: UUID | None = None,
    notify_students: bool = True,
) -> ReminderDispatchSummary:
    """
    Scan active schools for timetable slots starting within `[now_local, now_local + lead_minutes]`
    in each school's own timezone, deduplicate via `lesson_reminder_logs`, and dispatch via
    the pluggable Notification Engine.
    """
    current_utc = now_utc or datetime.now(UTC)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=UTC)

    school_stmt = select(School).where(School.is_active.is_(True))
    if school_id is not None:
        school_stmt = school_stmt.where(School.id == school_id)
    schools = list((await db.execute(school_stmt)).scalars().all())

    slots_checked = 0
    reminders_sent = 0
    notifications_created = 0
    effective_lead = default_lead_minutes

    for school in schools:
        await set_postgres_rls_context(db, school_id=school.id, bypass_for_platform_admin=False)

        try:
            tz = ZoneInfo(school.timezone or "Africa/Nairobi")
        except Exception:
            tz = ZoneInfo("Africa/Nairobi")

        lead_minutes = int(
            (school.settings or {}).get("lesson_reminder_lead_minutes", default_lead_minutes)
        )
        effective_lead = lead_minutes
        local_now = current_utc.astimezone(tz)
        lesson_date = local_now.date()
        iso_weekday = lesson_date.isoweekday()  # 1=Mon .. 7=Sun

        # Active term(s) for this school
        active_term_ids = list(
            (
                await db.execute(
                    select(Term.id).where(Term.school_id == school.id, Term.is_current.is_(True))
                )
            )
            .scalars()
            .all()
        )
        if not active_term_ids:
            continue

        slot_rows = (
            await db.execute(
                select(TimetableSlot, StreamSubject, Stream, GradeLevel, Subject)
                .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
                .join(Stream, StreamSubject.stream_id == Stream.id)
                .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
                .join(Subject, StreamSubject.subject_id == Subject.id)
                .where(
                    TimetableSlot.school_id == school.id,
                    TimetableSlot.term_id.in_(active_term_ids),
                    TimetableSlot.day_of_week == iso_weekday,
                )
            )
        ).all()

        for slot, ss, stream, grade, subject in slot_rows:
            slots_checked += 1
            slot_start_local = datetime.combine(lesson_date, slot.start_time, tzinfo=tz)
            minutes_until = (slot_start_local - local_now).total_seconds() / 60.0

            # Only fire if lesson starts within [0, lead_minutes] from now
            if not (0 <= minutes_until <= lead_minutes):
                continue

            # Deduplication check: never fire twice for the same slot & date
            already_sent = (
                await db.execute(
                    select(LessonReminderLog.id).where(
                        LessonReminderLog.school_id == school.id,
                        LessonReminderLog.timetable_slot_id == slot.id,
                        LessonReminderLog.lesson_date == lesson_date,
                    )
                )
            ).first()
            if already_sent is not None:
                continue

            recipient_users: dict[UUID, User] = {}

            # 1. Assigned teacher
            if ss.teacher_membership_id is not None:
                teacher_user = (
                    await db.execute(
                        select(User)
                        .join(SchoolMembership, SchoolMembership.user_id == User.id)
                        .where(
                            SchoolMembership.id == ss.teacher_membership_id,
                            SchoolMembership.school_id == school.id,
                            SchoolMembership.is_active.is_(True),
                            User.is_active.is_(True),
                        )
                    )
                ).scalar_one_or_none()
                if teacher_user is not None:
                    recipient_users[teacher_user.id] = teacher_user

            # 2. Optionally notify enrolled students in that stream who have portal accounts
            if notify_students:
                student_users = (
                    (
                        await db.execute(
                            select(User)
                            .join(Student, Student.user_id == User.id)
                            .join(StudentEnrollment, StudentEnrollment.student_id == Student.id)
                            .where(
                                StudentEnrollment.school_id == school.id,
                                StudentEnrollment.academic_year_id == ss.academic_year_id,
                                StudentEnrollment.stream_id == stream.id,
                                User.is_active.is_(True),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for stu in student_users:
                    recipient_users[stu.id] = stu

            room_text = f" in {slot.room}" if slot.room else ""
            mins_rounded = max(1, round(minutes_until)) if minutes_until > 0 else 0
            starts_phrase = f"in {mins_rounded} min" if mins_rounded > 0 else "now"
            title = f"Upcoming Lesson: {subject.name} ({grade.name} {stream.name})"
            body = (
                f"{subject.name} for {grade.name} {stream.name} starts {starts_phrase} "
                f"at {slot.start_time.strftime('%H:%M')}{room_text}."
            )

            for recipient in recipient_users.values():
                await notification_dispatcher.send(
                    db,
                    NotificationMessage(
                        school_id=school.id,
                        recipient_user_id=recipient.id,
                        category=NotificationCategory.LESSON_REMINDER,
                        title=title,
                        body=body,
                        metadata={
                            "timetable_slot_id": str(slot.id),
                            "lesson_date": lesson_date.isoformat(),
                            "stream_label": f"{grade.name} {stream.name}",
                            "subject_code": subject.code,
                            "room": slot.room,
                        },
                        recipient_email=recipient.email,
                        recipient_phone=recipient.phone,
                    ),
                    channels=(NotificationChannel.IN_APP, NotificationChannel.EMAIL),
                )
                notifications_created += 1

            db.add(
                LessonReminderLog(
                    school_id=school.id,
                    timetable_slot_id=slot.id,
                    lesson_date=lesson_date,
                    recipient_count=len(recipient_users),
                    sent_at=current_utc,
                )
            )
            await db.flush()
            reminders_sent += 1

    return ReminderDispatchSummary(
        slots_checked=slots_checked,
        reminders_sent=reminders_sent,
        notifications_created=notifications_created,
        lead_minutes=effective_lead,
    )
