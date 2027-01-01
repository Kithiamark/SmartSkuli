# Module: Staff HR (Teaching TSC & Non-Teaching), Leave Management & Duty Rotas

> Covers **Upgrade Phase 3 (Staff HR)**: Kenyan TSC teacher records, non-teaching department HR profiles, staff medical insurance tracking, leave applications & approvals, and weekly Teacher-on-Duty (TOD) / shift rotas.

---

## 1. Kenyan School HR Standards Modeled
- **Teaching Staff (TSC & BOM)**:
  - Stores **TSC Number**, **Employment Terms** (`pnp` Permanent & Pensionable, `internship` TSC Intern, `bom` BOM Employed, `contract`), **TSC Job Group** (`B5`, `C1`–`C5`, `D1`–`D5`), academic qualification, **TPAD** appraisal status, KRA PIN, National ID, and Medical Insurance cover (e.g. Minet TSC / SHA).
  - Dynamically computes each teacher's active `assigned_subjects_count` from `stream_subjects`.
- **Non-Teaching Staff HR**:
  - Parallel HR registry scoped by `staff_category = 'non_teaching'` and `department` (`catering`, `clinic`, `transport`, `inventory`, `administration`, `general`), tracking designation (Head Chef, School Nurse, Bus Driver, Storekeeper), date hired, insurance policy, and next of kin.
- **Leave Management & Privacy**:
  - Supports standard Kenyan school leave types: `annual`, `sick`, `maternity`, `paternity`, `compassionate`, `study`, `special`, and `other`.
  - **Privacy Scoping**: Regular teachers and non-teaching staff viewing `GET /api/v1/staff/leave` see **only their own leave applications**; Senior Teachers, Headmasters/Principals, and School Admins see the full school leave queue and can approve/reject with review notes (automatically notifying the applicant).
- **Weekly Duty Rotas**:
  - Supports 4 rota categories: `teacher_on_duty` (TOD), `non_teaching_shift`, `boarding_duty`, and `gate_duty` with week start/end dates, shift label, station/area, and automatic staff notification upon assignment.

---

## 2. Database Schema & PostgreSQL RLS (`0012_cbc_knec_and_staff_hr.py`)
All 3 tables carry `school_id NOT NULL` and enforce `FORCE ROW LEVEL SECURITY` using `app.is_platform_admin` and `app.current_school_id`:

| Table | Purpose | Key Constraints |
| :--- | :--- | :--- |
| `staff_profiles` | Extended HR & TSC metadata 1:1 with `school_memberships`. | `UNIQUE(school_id, membership_id)` |
| `staff_leave_requests` | Leave applications (`leave_type`, date range, `days_requested`, `status`, reviewer & notes). | Indexed by `(school_id, status)` |
| `duty_rotas` | Weekly Teacher-on-Duty and non-teaching shift schedules (`rota_type`, dates, `shift_label`, `area_or_station`). | Indexed by `(school_id, week_start_date)` |

---

## 3. API Reference (`/api/v1/staff/*`)
| Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- |
| `GET /staff/profiles?category=teaching\|non_teaching` | All Staff | List teaching (TSC) and non-teaching staff HR profiles with active subject counts. |
| `PUT /staff/profiles/{membership_id}` | Senior Teacher, Principal, School Admin | Create or update a staff member's TSC details, designation, department, insurance, and next of kin. |
| `GET /staff/leave?status=` | All Staff (scoped) | Leadership sees all school leave requests; other staff see only their own applications. |
| `POST /staff/leave` | All Staff | Submit a new leave application (auto-computes `days_requested` and notifies leadership). |
| `PATCH /staff/leave/{leave_id}/review` | Senior Teacher, Principal, School Admin | Approve or reject a leave request with review notes (notifies applicant). |
| `GET /staff/duty-rotas?rota_type=` | All Staff | View weekly Teacher-on-Duty and non-teaching shift schedules. |
| `POST /staff/duty-rotas` | Senior Teacher, Principal, School Admin | Assign a staff member to a weekly duty rota (notifies assignee). |
| `DELETE /staff/duty-rotas/{rota_id}` | Senior Teacher, Principal, School Admin | Remove a scheduled duty rota. |

---

## 4. Key Files
- Backend Staff HR: [models.py](../../backend/app/modules/staff/models.py), [schemas.py](../../backend/app/modules/staff/schemas.py), [service.py](../../backend/app/modules/staff/service.py), [router.py](../../backend/app/modules/staff/router.py)
- Migration & Tests: [0012_cbc_knec_and_staff_hr.py](../../backend/alembic/versions/0012_cbc_knec_and_staff_hr.py), [test_phase3_staff_hr_cbc_knec.py](../../backend/tests/test_phase3_staff_hr_cbc_knec.py)
- Frontend UI: [StaffPage.tsx](../../frontend/src/features/staff/StaffPage.tsx)
