# System Architecture Overview

> High-level engineering blueprint for our Multi-School SaaS Management & Learning Platform.

---

## 1. Tech Stack & Why Each Tool Was Chosen

| Layer | Technology | Why We Chose It |
| :--- | :--- | :--- |
| **Backend API** | **FastAPI** (Python 3.14) | Fast, async-native, strict request/response validation via Pydantic v2, and auto-generated interactive Swagger docs (`/docs`) that make building and learning transparent. |
| **ORM & Migrations** | **SQLAlchemy 2.0 (async)** + **Alembic** | Explicit, typed relational modeling with version-controlled database migrations—essential for complex school relations (students, streams, grades, fee ledgers). |
| **Database** | **PostgreSQL 16** | Industry-standard relational database with **Row-Level Security (RLS)** for airtight multi-school isolation, strong ACID transactions for fee payments, and JSONB for flexible per-school grading rubrics. |
| **Background Jobs & Cache** | **Redis** + **ARQ** (async Python worker) | Runs scheduled jobs (like scanning timetables every minute to fire lesson reminders 15 minutes early) and async tasks (sending emails/SMS, generating report card PDFs) without blocking API requests. |
| **Frontend** | **React 19 + TypeScript (`.tsx`) + Vite + Tailwind CSS v4** | Type-safe SPA with instant dev feedback and clean separation from the Python API. Shared central portal with an in-app school switcher. |
| **State & Data Fetching** | **TanStack Query (React Query)** + lightweight Zustand/Context | Handles server caching, loading/error states, and automatic refetching when switching active schools—far cleaner than boilerplate Redux for CRUD-heavy apps. |
| **File Storage** | Pluggable (`LocalDisk` in dev → **S3 / Cloudflare R2** in prod) | Stores student photos, study note PDFs/slides, discipline attachments, and generated report cards safely outside the database. |
| **Dev Infrastructure** | **Docker Compose** | Spins up PostgreSQL and Redis locally with one command so the host machine stays clean. |

---

## 2. Repository Structure (Modular Monolith + SPA)

We use a **Modular Monolith** on the backend instead of premature microservices. Each business domain lives inside `backend/app/modules/<domain>/` with clear boundaries (`models.py`, `schemas.py`, `service.py`, `router.py`), making every feature easy to find, test, and document.

```text
school-system/
├── AGENTS.md                        # Workspace collaboration & engineering rules
├── docker-compose.yml               # Local PostgreSQL + Redis services
├── docs/
│   ├── PROGRESS.md                  # Living milestone & ADR tracker
│   ├── architecture/
│   │   ├── system-overview.md       # This document
│   │   └── data-model.md            # Core ERD & table explanations
│   ├── modules/                     # Per-module walkthroughs (added as we build)
│   └── reference/                   # Setup guides, env vars, M-Pesa Daraja guide
├── backend/
│   ├── alembic/                     # Database migrations
│   ├── pyproject.toml               # Dependencies, ruff & pytest config
│   ├── tests/                       # Automated pytest suite (unit + integration)
│   └── app/
│       ├── main.py                  # FastAPI entrypoint & router registration
│       ├── core/                    # Config, DB engine, security, encryption, tenancy, RBAC
│       └── modules/
│           ├── platform/            # Platform SuperAdmin, school onboarding & subscriptions
│           ├── auth/                # Global users, JWT + refresh tokens, school switcher
│           ├── schools/             # School settings, academic years, terms, branding
│           ├── academics/           # Classes, streams, subjects, class-subject assignments
│           ├── students/            # Full student profiles, guardians, medical, discipline, transfers
│           ├── staff/               # Teachers, staff profiles, teacher attendance
│           ├── timetables/          # Weekly timetables, periods, lesson reminder scheduler
│           ├── grading/             # Configurable scales (CBC & 8-4-4), exams, marks, report cards
│           ├── learning/            # Study notes, shared SaaS bank, online CATs & auto-grading
│           ├── finance/             # Fee structures, student ledgers, per-school M-Pesa Daraja
│           ├── library/             # Book catalog, copies/barcodes, borrowing & fines
│           └── notifications/       # Pluggable engine (In-App, Email, Web Push, SMS/WhatsApp)
└── frontend/
    ├── package.json
    └── src/
        ├── app/                     # Router, providers, layouts, school-switcher context
        ├── lib/                     # Typed API client (attaches Bearer token + X-School-Id)
        ├── components/              # Shared UI primitives (tables, modals, forms, badges)
        └── features/                # Feature folders mirroring backend modules
```

---

## 3. Multi-Tenancy & Security Architecture

### Why Shared Database + `school_id` + PostgreSQL RLS?
There are three ways to isolate tenants in SaaS:
1. *Database-per-school*: Too expensive and slow to manage migrations for 500 schools.
2. *Schema-per-school*: Better, but still runs 500 Alembic migrations per deploy and complicates connection pooling.
3. **Shared Tables with `school_id` + PostgreSQL Row-Level Security (RLS)** *(Our Choice)*: Every tenant-owned table has a non-null indexed `school_id` column. When a request enters FastAPI:
   1. The auth dependency verifies the JWT (`user_id`).
   2. The tenant dependency reads the `X-School-Id` header (set by the frontend's active school switcher) and verifies that `(user_id, school_id)` exists and is active in `school_memberships`.
   3. Before running queries on that DB session, we execute:
      ```sql
      SET LOCAL app.current_school_id = '<school_uuid>';
      ```
   4. PostgreSQL **RLS policies** enforce `school_id = current_setting('app.current_school_id')::uuid` directly inside the database engine. Even if application code forgets a `.where(Model.school_id == school_id)` filter, **PostgreSQL refuses to return rows from another school**.

### Global Identity + Per-School Roles (`school_memberships`)
Because users enter through a **single central portal (`app.com`)**:
- `users` stores global login identity (`email` / `phone`, `password_hash`, `full_name`, `is_platform_admin`).
- `school_memberships` links a user to one or more schools with a specific role (`school_admin`, `principal`, `bursar`, `librarian`, `teacher`, `student`, `guardian`).
- A parent with children in two schools—or a teacher working at two schools—logs in once and switches schools in the top navbar. Switching schools updates `X-School-Id` and clears/refetches TanStack Query caches.

### Authentication Flow
- **Short-lived Access Token (JWT, e.g., 15 min)** in memory / Bearer header.
- **HttpOnly, Secure, SameSite Refresh Token Cookie (e.g., 7–30 days)** backed by a revocable `refresh_tokens` table so compromised sessions or banned users can be logged out immediately.

---

## 4. Key Subsystem Designs

### A. Configurable Grading Engine (CBC + 8-4-4 Presets)
Instead of hardcoding letter grades, each school chooses (or customizes) a `grading_scheme`:
- **8-4-4 Preset**: Percentage bands → Letter Grade (`A` to `E`) → Points (`12` down to `1`) → Mean Grade & Stream/Class Rank.
- **CBC Preset**: Performance levels (`EE` Exceeding Expectations, `ME` Meeting, `AE` Approaching, `BE` Below) + strand/sub-strand competency remarks.
- Each Term defines **Assessment Weights** (e.g. `CAT 1: 15%`, `CAT 2: 15%`, `End Term Exam: 70%`). Online CATs from the Learning module can bind directly to one of those assessment slots so graded scores flow into the gradebook automatically.

### B. Per-School Custom M-Pesa (Daraja) Integration
Each school manages its own `school_mpesa_configs` record:
- Stores `environment` (`sandbox` | `production`), `shortcode_type` (`paybill` | `till`), `shortcode`, `account_reference_format` (e.g., admission number), and **encrypted credentials** (`consumer_key`, `consumer_secret`, `passkey`) using authenticated symmetric encryption (**Fernet / AES-256-GCM**) with a server master key stored in environment/KMS.
- Each school receives a unique random `webhook_secret` so Safaricom callbacks hit:
  - `POST /api/v1/webhooks/mpesa/{school_id}/{webhook_secret}/stk`
  - `POST /api/v1/webhooks/mpesa/{school_id}/{webhook_secret}/c2b/validation`
  - `POST /api/v1/webhooks/mpesa/{school_id}/{webhook_secret}/c2b/confirmation`
- **Idempotency & Ledger Safety**: Every M-Pesa transaction is recorded by unique `mpesa_receipt_number` (or `checkout_request_id`) in `mpesa_transactions` first, then posted atomically as a credit entry in the student's **double-entry-style `fee_ledger_entries`** table so retries from Safaricom can never double-credit a student.

### C. Timetables, Teacher Attendance & Lesson Reminders
- **Timetables**: `timetable_slots` link `(school_id, term_id, stream_id, subject_id, teacher_id, day_of_week, start_time, end_time, room)` with conflict checks preventing a teacher or room from being double-booked.
- **Lesson Reminders**: An ARQ cron worker runs every minute, finds slots starting in `N` minutes (configurable per school, e.g. 15 min) for the current weekday & active term, writes a deduplicated `lesson_reminder_logs` record, and dispatches through the **Notification Engine**.
- **Teacher Attendance**: Tracks daily check-in/check-out (`present`, `late`, `absent`, `on_leave`) AND optional per-lesson confirmation ("Did the teacher attend Period 3?"), giving principals clear visibility into missed lessons.

### D. Study Notes & CATs Platform (Per-School + Shared SaaS Bank)
- `study_notes` and `cats` have a **nullable `school_id`** plus a `visibility` flag (`school_private`, `saas_shared`):
  - School-owned content has `school_id = <school>` and is strictly private to that school.
  - Platform-curated or shared content has `visibility = 'saas_shared'` (opt-in per school), allowing schools to browse shared notes and clone/assign shared CATs to their own classes without leaking any student attempt data across schools.
- **CATs**: Support MCQ (auto-graded immediately), Short Answer, and Essay/Structured questions (teacher-graded), with timers, attempt limits, and optional link (`assessment_component_id`) into the Gradebook.

### E. Pluggable Notification Engine
```mermaid
flowchart LR
    Event["Domain Event (Lesson Reminder, Fee Receipt, Discipline Notice)"] --> Router["Notification Service"]
    Router --> InApp["In-App Provider (DB + SSE/Polling)"]
    Router --> Email["Email Provider (SMTP / Resend)"]
    Router --> Push["Web Push Provider (VAPID)"]
    Router --> SMS["Future: Per-School SMS (Africa's Talking)"]
    Router --> WA["Future: WhatsApp Cloud API"]
```
Every notification goes through a single `NotificationService.send(...)` contract. Adding SMS or WhatsApp later only requires adding a provider class and per-school toggle/credentials—zero changes to Timetables, Finance, or Discipline modules.
