# Module Walkthrough: Timetables, Randomized Generator, Teacher Attendance & Reminders

> Plain-English guide to SmartSkuli's teacher-number clash protection, randomized timetable generator with preferences, colored printable timetables, dual-layer teacher attendance, and ARQ Redis lesson reminders.

---

## 1. Purpose
Schools lose teaching hours when timetables double-book teachers/rooms, when schedules take days to draft manually, or when missed periods go unnoticed. This subsystem solves all of them across two tenant-isolated modules:
- **`notifications`**: Reusable multi-channel notification engine (`InAppNotificationProvider` + `DevEmailNotificationProvider`, structured via `NotificationProvider` so SMS/WhatsApp plug right in).
- **`timetables`**: Teacher-Number conflict-checked weekly timetables, randomized preference-driven timetable generation, inline slot editing, colored print/CSV exports, automated timezone-aware lesson reminders, teacher daily check-in/out, and per-lesson attendance check-ins.

---

## 2. Data Model (5 Timetable/Notification Tables + Teacher `staff_number`)
- Migration `0004_timetables_notifications.py` creates `notifications`, `timetable_slots`, `lesson_reminder_logs`, `teacher_daily_attendance`, and `teacher_lesson_checkins` (all with PostgreSQL `FORCE ROW LEVEL SECURITY`).
- Migration `0007_teacher_staff_numbers.py` adds `staff_number` (unique per `(school_id, staff_number)`, auto-assigned as `T-001`, `T-002`, ...) to `school_memberships`.

---

## 3. How Key Mechanisms Work

### A. Teacher-Number 3-Way Conflict Detection (`timetables/service.py`)
Before inserting or updating (`PATCH /timetables/slots/{id}`) a `TimetableSlot`, SmartSkuli checks all overlapping slots in the same `(school_id, term_id, day_of_week)` (`existing.start_time < new_end AND existing.end_time > new_start`) and rejects with `409 Conflict` if:
1. **Stream Conflict**: The stream already has another lesson during that window.
2. **Teacher Number Conflict**: The teacher (matched by `staff_number` e.g. `T-002` and `teacher_membership_id`) is already scheduled in another class during that window.
3. **Room/Lab Conflict**: The room (case-insensitive) is already booked.

### B. MOE / KICD-Aligned Randomized Timetable Generator (`timetables/generator.py`)
- Accessible to **Teachers, Principals, and School Admins** via `POST /api/v1/timetables/generate`.
- Follows official Kenyan MOE / KICD school-day and pedagogical rules:
  - **Kenyan School Day Skeleton**: Optional `08:00–08:20` Assembly & Roll Call, lessons from `08:20`, 10-min Health Break after Period 2, 30-min Mid-Morning Break after Period 4, and 60-min Lunch Break after Period 6.
  - **Zero Repetitive Days & Period Rotation**: Scores placements across 14 randomized trials so no two days share the same sequence (`repetitive_day_pairs = 0`), subjects rotate to different periods across consecutive days (`same_slot_consecutive_days = 0`), Period 1 openers vary daily, and <=3/week subjects spread across alternate days (e.g. Mon/Wed/Fri).
  - **MOE Anti-Monotony Subject Families**: Avoids scheduling similar cognitive subjects back-to-back (Languages `ENG`/`KISW`, Heavy STEM `MATH`/`PHYS`/`CHEM`, Humanities `HIST`/`GEO`/`CRE`/`SST`).
  - **Practical Double Lessons**: Optional double periods restricted to practical subjects (never split across break/lunch, biased to end before a break).
  - **Teacher Welfare**: Caps max consecutive lessons per teacher (default `3`) and max daily lessons (default `6`), plus honors off-days keyed by Teacher Number (`T-002`).
- **Never looks the same twice**: Uses `secrets.SystemRandom()` + signature comparison against the previous layout so consecutive generations always produce genuinely distinct, clash-free schedules that teachers can edit afterward.

### C. Subject Colors, Print/PDF & CSV Export (`frontend/src/features/timetables/`)
- `subjectColors.ts` maps each subject code consistently to an editorial, high-contrast tint + accent bar so classes are immediately scannable on screen and on paper.
- `@media print` rules in `frontend/src/index.css` hide app chrome and output a clean A4 landscape timetable sheet with school/term header, colored cells, break/lunch bands, and signature footer.
- 1-click **CSV** export downloads the filtered timetable for Excel/Sheets.

### D. Automated Lesson Reminders & Dual-Layer Teacher Attendance
- ARQ Redis worker (`backend/app/worker.py`) scans schools every minute in each school's timezone, respecting per-school `lesson_reminder_lead_minutes` (configurable via `PATCH /api/v1/schools/settings`) and deduplicating via `lesson_reminder_logs`.
- Teachers can **Check In** and **Check Out** daily (with remarks), and Principals/Teachers can record per-lesson status (`taught`, `missed`, `substituted` with a Substitute Teacher picker, or `cancelled` with notes).

---

## 4. Key Files
- Generator & Service: `backend/app/modules/timetables/{models,schemas,service,generator,reminders,router}.py`
- School Settings & Staff Numbers: `backend/app/modules/schools/router.py`, `backend/alembic/versions/0007_teacher_staff_numbers.py`
- Tests: `backend/tests/test_timetables_and_reminders.py`
- Frontend: `frontend/src/features/timetables/{TimetablesPage.tsx,subjectColors.ts}`
