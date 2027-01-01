# Module: Confidential Staff Complaints, Customer Support Tickets & WhatsApp Notices

> Covers **Upgrade Phase 6**: Headmaster-exclusive confidential staff complaint escalation with FastAPI evidence uploads, Parent/Staff customer support ticketing, and audience-targeted WhatsApp notice broadcasting.

---

## 1. Confidential Staff Complaints Security Architecture (`/api/v1/complaints/*`)
- **Strict Headmaster-Only Access Control**:
  - Any Teaching or Non-Teaching Staff member (`ALL_STAFF_ROLES`) can submit a confidential complaint capturing `category`, `subject`, `incident_date`, `details`, `people_involved`, `witnesses`, and uploaded evidence files.
  - `_is_headmaster(ctx)` strictly evaluates `ctx.role == SchoolRole.PRINCIPAL and not ctx.is_platform_override`.
  - **Every read & download endpoint** (`GET /complaints`, `GET /complaints/{id}`, `GET /complaints/{id}/evidence/{eid}`) strictly restricts access to **ONLY the School Headmaster (Principal)** and **the submitting staff member** (for their own submission only). Even `school_admin`, `senior_teacher`, `bursar`, and other staff receive empty lists / `403 Forbidden`.
  - `PATCH /complaints/{id}/review` enforces `require_headmaster_only()` so exclusively the Headmaster can update complaint status (`under_review`, `resolved`, `dismissed`) and confidential resolution notes.
- **Hardened FastAPI File Upload Pipeline (`POST /complaints/{id}/evidence`)**:
  - Streams uploaded files in 64KB chunks with a strict **10 MB** anti-DoS cap (`413`).
  - Enforces extension allowlist (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.docx`, `.txt`) **AND** binary **magic-byte header inspection** (`415` on spoofed headers).
  - Discards user filenames on disk, generating cryptographic random filenames (`secrets.token_hex(16) + ext`) stored outside the web root under `backend/uploads/complaints/<school_id>/` with `Path.resolve().is_relative_to()` path-traversal verification.

## 2. Customer Support Tickets (`/api/v1/support/tickets*`)
- Parents (`guardian`) and Staff open categorized, prioritized tickets (`fees_billing`, `transport`, `academics`, `boarding_catering`, `portal_access`, `general`) with threaded replies.
- Leadership & Bursar see all school tickets and update status (`open` → `in_progress` → `resolved` → `closed`); parents and regular staff only see their own tickets.

## 3. WhatsApp Notices Broadcaster (`/api/v1/communications/whatsapp/broadcasts`)
- Leadership & Bursar can broadcast official WhatsApp + In-App notices to `all_parents`, `stream_parents`, `all_staff`, `teaching_staff`, or `non_teaching_staff`, recording campaign delivery metrics in `whatsapp_broadcasts` and individual dispatches in `whatsapp_logs`.

---

## 4. Database Schema & PostgreSQL RLS (`0015_complaints_support_comms.py`)
All 5 tables enforce `FORCE ROW LEVEL SECURITY`:
- `staff_complaints`, `complaint_evidence`, `support_tickets`, `support_ticket_messages`, `whatsapp_broadcasts`

## 5. Key Files
- Backend: [models.py](../../backend/app/modules/communications/models.py), [schemas.py](../../backend/app/modules/communications/schemas.py), [service.py](../../backend/app/modules/communications/service.py), [router.py](../../backend/app/modules/communications/router.py)
- Migration & Tests: [0015_complaints_support_comms.py](../../backend/alembic/versions/0015_complaints_support_comms.py), [test_phase6_complaints_support_whatsapp.py](../../backend/tests/test_phase6_complaints_support_whatsapp.py)
- Frontend: [CommunicationsPage.tsx](../../frontend/src/features/communications/CommunicationsPage.tsx)
