# Module: Granular RBAC, Attendance Escalations & WhatsApp Adapter (Phase 1)

> Plain-English reference for SmartSkuli's upgraded Role-Based Access Control (`senior_teacher`, `non_teaching_staff`, Headmaster-exclusive guard, department scoping), Automated Attendance Escalation Flags, and Modular Meta WhatsApp Cloud API / Sandbox Provider.

## 1. Granular Role-Based Access Control (`backend/app/core/rbac.py`, `dependencies.py`)

| Role | Code | Auto Staff # | Key Permissions |
| :--- | :--- | :--- | :--- |
| **Headmaster / Principal** | `principal` | `T-xxx` | Full school oversight, compliance exports, suspension/expulsion approval, **exclusive** `require_headmaster_only()` access for confidential staff complaints. |
| **School Admin** | `school_admin` | `T-xxx` | School configuration, member management, operational administration. |
| **Senior Teacher** | `senior_teacher` | `T-xxx` | Academic oversight (`academics`, `timetables`, `grading`, `learning`), teacher assignments, attendance escalation triage (`Acknowledge`/`Resolve`). |
| **Bursar / Finance Officer** | `bursar` | `NT-xxx` | Financial operations, fee structures, payments, food budget (Phase 4–5). |
| **Teaching Staff** | `teacher` | `T-xxx` | Daily roll call, marks entry, printable/Google Docs CATs, student profiles. |
| **Non-Teaching Staff** | `non_teaching_staff` | `NT-xxx` | Department-scoped operations via `school_memberships.department` (`catering`, `transport`, `clinic`, `inventory`, `administration`, `general`) enforced with `require_departments(...)`. |
| **Parent / Guardian** | `guardian` | — | Phone/email login; strictly scoped to linked children's profiles, Report Cards, Study Notes, Timetables, and WhatsApp/In-App notices. |

Frontend route guards in [App.tsx](../../frontend/src/App.tsx) (`ProtectedRoute` with `allowedRoles`) and role-tailored navigation in [AppShell.tsx](../../frontend/src/components/AppShell.tsx) enforce the same boundaries in the browser.

---

## 2. Automated Attendance Escalations & Parent WhatsApp Alerts
When teachers submit daily roll call (`PUT /api/v1/students/attendance/bulk`):
1. **Consecutive-Absence Detection**: For every newly marked `absent` student, SmartSkuli checks up to 14 prior attendance records to calculate `consecutive_days`.
   - `1 day absent` → `unexcused_absence` (`medium` severity)
   - `>= 2 consecutive days absent` → `consecutive_absence` (`high` severity)
2. **Idempotent Escalation Flag (`attendance_flags`, `FORCE RLS`)**: Upserted on `(school_id, student_id, attendance_date)`. If roll call is later corrected to `present`, `late`, or `excused`, any open flag for that date is **auto-resolved**.
3. **Parent + Leadership Notifications**:
   - Linked guardians (`receives_notifications=True`) receive **In-App + WhatsApp** alerts immediately.
   - Active **Senior Teachers** and the **Headmaster/Principal** receive In-App escalation alerts and can **Acknowledge** or **Resolve** flags from the live Dashboard panel (`GET/PATCH /api/v1/students/attendance/escalations`).

---

## 3. Modular WhatsApp Provider (`backend/app/modules/notifications/whatsapp.py`)
- Implements `NotificationProvider` (`NotificationChannel.WHATSAPP`) and registers into `NotificationDispatcher`.
- Formats phone numbers into strict **Meta Cloud API E.164 digits-only** format (`0712 345 678` / `+254712345678` → `254712345678`).
- **Two Modes via `.env`** (`config.py`):
  - `WHATSAPP_PROVIDER_MODE=sandbox_mock` (default locally): records realistic `wamid.sandbox.*` deliveries into `whatsapp_logs` (`FORCE RLS`) so everything can be inspected via `GET /api/v1/notifications/whatsapp-logs` and the Dashboard **WhatsApp Delivery Log** without external keys.
  - `WHATSAPP_PROVIDER_MODE=meta_cloud`: dispatches live HTTPS requests to `https://graph.facebook.com/{WHATSAPP_API_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages`.

---

## 4. Key Files
- Migration + RLS: [0010_rbac_attendance_whatsapp.py](../../backend/alembic/versions/0010_rbac_attendance_whatsapp.py)
- RBAC & Config: [rbac.py](../../backend/app/core/rbac.py), [dependencies.py](../../backend/app/core/dependencies.py), [config.py](../../backend/app/core/config.py)
- WhatsApp Adapter: [whatsapp.py](../../backend/app/modules/notifications/whatsapp.py), [providers.py](../../backend/app/modules/notifications/providers.py)
- Attendance Escalations: [students/service.py](../../backend/app/modules/students/service.py), [students/router.py](../../backend/app/modules/students/router.py)
- Frontend: [App.tsx](../../frontend/src/App.tsx), [AppShell.tsx](../../frontend/src/components/AppShell.tsx), [DashboardPage.tsx](../../frontend/src/features/dashboard/DashboardPage.tsx)
- Tests: [test_phase1_rbac_attendance_whatsapp.py](../../backend/tests/test_phase1_rbac_attendance_whatsapp.py)
