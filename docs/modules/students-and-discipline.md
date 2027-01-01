# Module Walkthrough: Comprehensive Student Profiles, Parent Access & Offline Hub (`students`)

> Plain-English guide to SmartSkuli's shared student dossiers, passport photo updates, direct admission-number lookup, default-to-all subject opt-outs, parent phone/email login, class-teacher messaging, and offline-first caching/sync.

---

## 1. Purpose
A student record in SmartSkuli is a **longitudinal dossier** shared across all teachers in a school and accessible to linked parents/guardians—never wiped when learners move to a new grade each January. Anything that happens to a student (posted subject grades, attendance roll calls, approved discipline records, sickbay visits, or parent-teacher messages) surfaces automatically in one unified Student Profile and Activity Timeline.

---

## 2. Data Model (10 Tenant-Scoped Tables + PostgreSQL RLS)
Migrations `0003_students_and_records.py` and `0006_student_hub_enhancements` enable `FORCE ROW LEVEL SECURITY` on:

| Table | Purpose |
| :--- | :--- |
| `students` | Permanent identity (`admission_number` unique per school, optional `nemis_upi`, `photo_url` passport portrait, `boarding_status`: `day`/`boarding`, `status`). |
| `student_enrollments` | Maps `(student_id, academic_year_id) -> stream_id` preserving multi-year class history. |
| `student_guardians` | Links students to `guardian` school memberships (`relationship_type`, `is_primary`, `can_pickup`, `receives_notifications`). |
| `student_subject_exemptions` | **Opt-out model**: every student takes all school subjects by default; rows here record subjects a teacher checked out (`is_taking = false`). |
| `student_subject_scores` | Termly subject grades/assessments (`CAT 1`, `Mid-Term`, etc.) with auto-computed CBC (`EE/ME/AE/BE`) or 8-4-4 (`A–E`) labels. |
| `student_teacher_messages` | Direct Parent ↔ Class Teacher conversation thread attached to each student profile. |
| `student_medical_profiles` | One-to-one baseline medical safety profile (blood group, allergies, chronic conditions, emergency contacts). |
| `student_clinic_visits` | Chronological sickbay/clinic visit log. |
| `discipline_records` | Commendations and behavioral incidents with two-tier Principal approval and `visible_to_guardian` controls. |
| `student_attendance` | Daily roll-call record unique per `(school_id, student_id, attendance_date)` for idempotent bulk marking. |

---

## 3. Key Business Rules & Architecture Decisions

1. **No Direct Student Login — Parent Phone/Email Access Instead**:
   - Students are strictly blocked from signing in (`authenticate_user` returns `403` for student-only accounts, and student login creation endpoints are disabled).
   - Parents/Guardians sign in using either their **email OR phone number** (with automatic Kenyan `07xx`/`01xx` ↔ `+2547xx`/`+2541xx` normalization) to view their child's full dashboard and message the Class Teacher directly.
2. **Admission Number Lookup & Passport Photos**:
   - `GET /api/v1/students/by-admission/{admission_number}` resolves a student's complete profile and passport photo directly.
   - Passport photos uploaded via `PUT /api/v1/students/{id}/photo` are auto-resized in the browser to crisp `280×280` JPEG (~25 KB) so they upload quickly on mobile connections and stay visible offline inside IndexedDB.
3. **Default-to-All Subjects with Teacher Opt-Out**:
   - Every student starts taking all school subjects by default. Instead of duplicating 10+ enrollment rows per student, teachers simply uncheck subjects a student is *not* taking (`PUT /api/v1/students/{id}/subjects/{subject_id}`), inserting a lightweight row in `student_subject_exemptions`.
4. **Fast Offline Search & Offline Upload Outbox (`frontend/src/lib/offlineStore.ts`)**:
   - The school's student roster (with passport thumbnails, admission numbers, streams, and parent phones) and opened student dossiers are cached in **IndexedDB** (`smartskuli_offline_v1`).
   - Top-bar and directory search bars filter locally in <5ms even without internet.
   - Photo updates, subject opt-outs, posted grades, discipline logs, clinic visits, and messages created while offline are applied immediately to the local cached dossier and queued in IndexedDB, then auto-synced in FIFO order by `useOfflineSync` once connectivity returns.
5. **Two-Tier Discipline Approval & Parent Visibility**:
   - Major incidents/suspensions/expulsions logged by teachers stay in `pending_approval` (hidden from parents) until a Principal/Admin approves them, which automatically dispatches In-App + Email alerts to linked guardians.

---

## 4. Key API Endpoints (`/api/v1/students`)

| Method & Path | Roles | Description |
| :--- | :--- | :--- |
| `GET /students` | All (scoped) | List/search students with passport thumbnails & parent summary (guardians see linked children only) |
| `GET /students/by-admission/{adm_no}` | Staff / linked Guardian | Direct lookup of complete profile & passport photo by admission number |
| `POST /students` | `school_admin`, `principal` | Admit student (auto/manual adm no., optional stream & passport photo) |
| `GET /students/{id}` | Staff / linked Guardian | Complete unified Student Profile (photo, class teacher, activity timeline, subjects, grades, messages, medical, discipline, attendance) |
| `PUT /students/{id}/photo` | Staff (`teacher`+) | Upload or update student passport photo |
| `PUT /students/{id}/subjects/{subject_id}` | Staff (`teacher`+) | Check out (`is_taking=false`) or re-enable (`is_taking=true`) a subject |
| `POST /students/{id}/scores` | Staff (`teacher`+) | Post or update a subject grade (updates profile, activity timeline & notifies parents) |
| `GET` & `POST /students/{id}/messages` | Staff / linked Guardian | Read or send messages between Parent and Class Teacher (auto-notifies recipient) |
| `PATCH /students/{id}` | `school_admin`, `principal` | Edit core student fields |
| `POST /students/{id}/enrollments` & `POST /students/promote-stream` | `school_admin`, `principal` | Single stream transfer or bulk year-end stream promotion |
| `POST /students/{id}/guardians` & `DELETE /students/{id}/guardians/{link_id}` | `school_admin`, `principal` | Link or unlink a parent/guardian |
| `PUT /students/{id}/medical` & `POST /students/{id}/clinic-visits` | Staff (`teacher`+) | Update medical profile & log sickbay visits |
| `POST /students/{id}/discipline`, `PATCH /discipline/{id}/review`, `PATCH /discipline/{id}/resolve` | Staff / Admin | Log, approve/notify, and resolve discipline records |
| `GET /students/attendance` & `PUT /students/attendance/bulk` | Staff (`teacher`+) | Bulk daily roll call |

---

## 5. Phase 2 Extensions (`0011_learners_boarding_disc_med.py`)
- **Kenyan NEMIS / KEMIS Bulk Export (`GET /api/v1/students/exports/nemis?format=csv|xlsx`)**: Exports Admission Number, NEMIS UPI, Birth Certificate No, KNEC Assessment No, Grade/Stream, Boarding/Graduation status, Special Needs, and Primary Guardian details — formatted as text cells in `.xlsx` via `openpyxl` so leading zeros never strip.
- **Enrollment Lifecycle (`POST /students/{id}/lifecycle`)**: Structured audit trail (`student_lifecycle_events`) for `transfer_in`, `transfer_out`, `class_repeat`, `graduation` (recording `graduation_year` + `graduation_status`), and `reinstatement`.
- **Boarding Houses & Checklists**: Dormitories (`boarding_houses`) with gender & capacity enforcement (`student_boarding_assignments`) plus Boarding/Day requirement checklists (`student_requirement_checklists`) with 1-click standard Kenyan Boarding/Day preset loader.
- **Suspension/Expulsion Auto-Status & Clinic-Protected Immunizations**: Approved suspensions/expulsions record `effective_start_date` / `effective_end_date`, automatically transition `Student.status` (`suspended` / `withdrawn`), and alert linked guardians via In-App + Email + WhatsApp. Immunizations (`student_immunizations`) and medical endpoints enforce strict clinic privacy (`require_departments(StaffDepartment.CLINIC, allow_roles=TEACHING_STAFF_ROLES)`).

---

## 6. Key Files
- Backend: `backend/app/modules/students/{models,schemas,service,lifecycle_service,router}.py`
- Auth Phone Login & No-Student-Login Policy: `backend/app/modules/auth/{schemas,service,router}.py`
- Migrations + RLS: `backend/alembic/versions/0003_students_and_records.py`, `0006_student_hub_photos_subjects_messages.py`, `0011_learners_boarding_disc_med.py`
- Demo Seeder: `backend/app/scripts/seed.py`
- Tests: `backend/tests/test_students.py`, `backend/tests/test_phase2_lifecycle_nemis_boarding_medical.py`
- Frontend: `frontend/src/lib/{offlineStore,useOfflineSync}.ts`, `frontend/src/components/StudentQuickSearch.tsx`, `frontend/src/features/students/{StudentsPage,StudentProfilePage,StudentPhase2Panels}.tsx`
