# Module: Reports & Compliance Export Center + School Marketing Front Page

> Covers **Upgrade Phase 7**: Centralized CSV, Excel (`.xlsx`), and Landscape A4 PDF compliance exports across all 7 school domains with audit logging, plus selectable multi-template school marketing websites with dynamic custom routes and prospective parent admissions inquiries.

---

## 1. Centralized Reports & Compliance Center (`/api/v1/reports/export/{domain}`)
Supports `format=csv | xlsx | pdf` across 7 live domains:
1. `nemis` — Kenyan NEMIS / KEMIS Learner Registry (UPI, Birth Certificate #, KNEC Assessment #, Boarding/Day, Guardians).
2. `knec` — KNEC CBA / SBA Compliance Report (`EE1`–`BE2` Performance Levels, Points, CBC Core Competencies).
3. `attendance` — Daily roll-call register & remarks.
4. `finance` — Unified Fee Balances & Arrears (Tuition, Boarding, Transport, Paid, Balance, Status).
5. `catering` — Whole-school Food Budgets vs. Spend & Store Stock Inventory.
6. `staff` — Staff HR, Teaching TSC & Non-Teaching Insurance Registry.
7. `discipline` — Discipline, Suspensions & Expulsions Register.

- **Role Scoping**:
  - `school_admin` and `principal` can export all 7 domains.
  - `bursar` can export `finance` and `catering` only (`403` on academic/discipline exports).
  - `senior_teacher` can export all domains except `finance`.
- **Audit Trail**: Every export automatically appends a record to `system_audit_logs` (`action = "export.<domain>"`) visible in `/site-settings` (Audit Logs tab).

---

## 2. Selectable School Marketing Front Page & Custom Public Routes
- **3 Selectable React Templates** (`school_public_sites.template_key`):
  1. `modern_orange` (*Editorial Warmth*) — Warm stone + burnt orange editorial layout.
  2. `classic_academy` (*Heritage Crest*) — Deep slate/navy & gold prospectus layout.
  3. `cbc_vibrant` (*CBC Discovery*) — Emerald & terracotta competency showcase.
- **Dynamic Custom Public Routes (Collision-Guarded)**:
  - School Admins / Principals configure arbitrary custom routes (e.g. `/s/<school-slug>/admissions`, `/s/<school-slug>/events`, `/s/<school-slug>/academics`, `/s/<school-slug>/boarding-life`) and toggle live backend embeds (`show_live_academics`, `show_live_events`, `show_inquiry_form`).
  - Root-level public aliases `/admissions` and `/events` also resolve cleanly to the default published school.
  - `RESERVED_PUBLIC_SLUGS` in [schemas.py](../../backend/app/modules/public_site/schemas.py) rejects any custom route colliding with internal app paths (`dashboard`, `app`, `api`, `login`, `students`, `finance`, `staff`, `reports`, `site-settings`, etc.).
- **Unauthenticated RLS Safety**:
  - Public endpoints (`/api/v1/public/{school_slug}` and `/api/v1/public/{school_slug}/inquiries`) look up the active school by slug and bind PostgreSQL Row-Level Security via `set_postgres_rls_context(db, school_id=school.id)` before querying tenant tables or saving an `AdmissionsInquiry`.

---

## 3. Database Schema & PostgreSQL RLS (`0016_public_site_and_audit_logs.py`)
All 3 tables enforce `FORCE ROW LEVEL SECURITY`:
- `school_public_sites`, `admissions_inquiries`, `system_audit_logs`

## 4. Key Files
- Backend Reports: [exporters.py](../../backend/app/modules/reports/exporters.py), [service.py](../../backend/app/modules/reports/service.py), [router.py](../../backend/app/modules/reports/router.py)
- Backend Public Site: [models.py](../../backend/app/modules/public_site/models.py), [schemas.py](../../backend/app/modules/public_site/schemas.py), [service.py](../../backend/app/modules/public_site/service.py), [router.py](../../backend/app/modules/public_site/router.py)
- Migration & Tests: [0016_public_site_and_audit_logs.py](../../backend/alembic/versions/0016_public_site_and_audit_logs.py), [test_phase7_reports_and_public_site.py](../../backend/tests/test_phase7_reports_and_public_site.py)
- Frontend UI: [ReportsPage.tsx](../../frontend/src/features/reports/ReportsPage.tsx), [SiteSettingsPage.tsx](../../frontend/src/features/public_site/SiteSettingsPage.tsx), [PublicSitePage.tsx](../../frontend/src/features/public_site/PublicSitePage.tsx)
