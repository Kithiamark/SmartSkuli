# Module Walkthrough: Core Academic Structure (`academics`)

> Plain-English guide to how SmartSkuli models academic calendars, grade levels, streams, subjects, CBC / 8-4-4 curriculum presets, and teacher assignments.

---

## 1. Purpose
Every downstream school feature—Student Enrollments (Phase 3), Timetables & Lesson Reminders (Phase 4), Grading, Report Cards, Study Notes & CATs (Phase 5), and Term Fee Structures (Phase 6)—attaches to a school's **academic backbone**:

```text
AcademicYear (e.g. 2026) ──► Terms (Term 1, Term 2, Term 3)
GradeLevel (e.g. Grade 7) ──► Streams (East, West) [+ optional Class Teacher]
Subject (e.g. Mathematics)
      │
      └──► StreamSubject (Year + Stream + Subject ──► Assigned Subject Teacher)
```

---

## 2. Why It Is Modeled This Way
- **Separating `GradeLevel` from `Stream`**: A Kenyan school may have *Grade 7* (`level_order = 9`, `education_stage = junior_secondary`) split into *Grade 7 East*, *Grade 7 West*, and *Grade 7 North*. Storing `level_order` on `grade_levels` powers deterministic sorting and future year-end student promotions (`Grade 7 -> Grade 8`).
- **Scoping `StreamSubject` by `academic_year_id`**: Teacher assignments change every year. Linking `(academic_year_id, stream_id, subject_id) -> teacher_membership_id` preserves past years' timetables, gradebooks, and audit trails without overwriting them.
- **Single Active Calendar Guard**: Service logic guarantees only **one** `AcademicYear` and **one** `Term` can be `is_current = true` per school at a time; setting a term as current automatically activates its parent academic year.
- **Role-Validated Teacher Links**: Whenever a `class_teacher_membership_id` or `teacher_membership_id` is assigned, the backend verifies the membership belongs to the **same school** and holds a teaching-capable role (`teacher`, `principal`, or `school_admin`)—students or members from other schools are rejected.
- **PostgreSQL Row-Level Security (RLS)**: Migration `0002_academics_structure.py` enables `FORCE ROW LEVEL SECURITY` on all 6 tables so School A can never read or write School B's academic structure.

---

## 3. Built-in Curriculum Presets (`presets.py`)
When a school is onboarded via `POST /api/v1/platform/schools` (with `auto_bootstrap_academics: true`, the default) or when an admin clicks **Bootstrap Defaults** (`POST /api/v1/academics/bootstrap-preset`), SmartSkuli idempotently seeds:
- **CBC (`cbc`)**: Academic Year + 3 Kenyan Terms, 11 Grade Levels (`PP1`, `PP2`, `Grade 1`–`Grade 9`), a default `East` stream per grade, and 9 core/elective CBC learning areas.
- **8-4-4 (`844`)**: Academic Year + 3 Kenyan Terms, 4 Grade Levels (`Form 1`–`Form 4`), a default `East` stream per form, and 11 standard KCSE subjects.
- Everything created by the preset is normal tenant data that school admins can edit, rename, or expand freely.

---

## 4. Key API Endpoints (`/api/v1/academics`)
All endpoints require a valid Bearer JWT and `X-School-Id`. Read endpoints are open to any active school member; write endpoints require `school_admin` or `principal`.

| Method & Path | Description |
| :--- | :--- |
| `POST /academics/bootstrap-preset` | Idempotently seed CBC or 8-4-4 defaults (years, terms, grades, streams, subjects, starter syllabus topics) |
| `GET /academics/years` / `POST /academics/years` | List or create academic years |
| `PATCH /academics/years/{year_id}/set-current` | Switch the school's active academic year |
| `POST /academics/years/{year_id}/terms` | Add a term under an academic year |
| `PATCH /academics/terms/{term_id}/set-current` | Switch the school's active term |
| `GET /academics/grade-levels` / `POST /academics/grade-levels` | List or create grade levels ordered by `level_order` |
| `POST /academics/streams` / `PATCH /academics/streams/{stream_id}` | Create stream or update capacity / Class Teacher inline |
| `GET /academics/subjects` / `POST /academics/subjects` / `PATCH /academics/subjects/{id}` | List, create, or edit school subjects |
| `GET /academics/teachers` | List teaching-capable staff in the active school for assignment dropdowns |
| `GET/POST /academics/stream-subjects`, `PATCH/DELETE /academics/stream-subjects/{id}` | Manage stream-subject teacher allocations |
| `POST /academics/stream-subjects/bulk-assign-core` | 1-click idempotent bulk allocation of all active core subjects to one or all streams |
| `GET/POST /academics/topics`, `PATCH/DELETE /academics/topics/{id}` | Manage syllabus topics / CBC strands powering Notes, Videos, Past Papers & CATs |

---

## 5. Key Files
- Backend models: `backend/app/modules/academics/models.py`
- Curriculum presets: `backend/app/modules/academics/presets.py`
- Business logic & guards: `backend/app/modules/academics/service.py`
- FastAPI router: `backend/app/modules/academics/router.py`
- Migration + RLS policies: `backend/alembic/versions/0002_academics_structure.py`
- Tests: `backend/tests/test_academics.py`
- Frontend UI: `frontend/src/features/academics/AcademicsPage.tsx`
