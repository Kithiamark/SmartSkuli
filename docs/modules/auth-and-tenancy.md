# Module Walkthrough: Auth, Multi-Tenancy & RBAC

> Plain-English guide to how SmartSkuli authenticates users, isolates school tenants, and enforces per-school permissions.

---

## 1. Purpose
SmartSkuli uses a **single central portal** (`app.smartskuli.com`) where one person (e.g., a parent with children at two schools, or a teacher teaching at two schools) logs in once and switches schools in the top navigation bar—while strictly isolating every school's data at both the **application layer** and the **PostgreSQL database layer**.

---

## 2. Core Data Models

| Table | File | Purpose |
| :--- | :--- | :--- |
| `schools` | `backend/app/modules/schools/models.py` | Top-level SaaS tenant (`name`, `slug`, `curriculum_preset`: `cbc`/`844`/`custom`, `timezone`, `settings` JSONB). |
| `users` | `backend/app/modules/auth/models.py` | Global login identity (`email`, `phone`, `full_name`, Argon2id `password_hash`, `is_platform_admin`). |
| `school_memberships` | `backend/app/modules/auth/models.py` | Join table linking `(school_id, user_id)` with a school-specific `role` (`school_admin`, `principal`, `bursar`, `librarian`, `teacher`, `student`, `guardian`). |
| `refresh_tokens` | `backend/app/modules/auth/models.py` | Stores **only the SHA-256 hash** of opaque refresh tokens, expiry, and revocation timestamp. |

---

## 3. How Authentication Works (End-to-End)

1. **Email OR Phone Number Login & No Direct Student Login** (`backend/app/modules/auth/service.py`):
   - `POST /api/v1/auth/login` accepts either `identifier` (email or phone) or `email`. Kenyan phone formats (`07xx`/`01xx` ↔ `+2547xx`/`+2541xx`) are normalized automatically so parents can sign in comfortably using their registered mobile number or email.
   - Users whose only school membership is `student` are strictly blocked (`403 Forbidden`) from signing in—parents access their child's dashboard via their own linked account.
2. **Argon2id Passwords** (`backend/app/core/security.py`): Uses `pwdlib[argon2]`, OWASP's top recommendation (replacing deprecated `passlib`).
3. **Short-lived Access JWT (15 min)**: Returned in the JSON response of `/api/v1/auth/login` and `/api/v1/auth/refresh`. The React frontend stores it **only in JavaScript memory** (`frontend/src/lib/api.ts`)—never in `localStorage`—reducing XSS token theft risk.
4. **Rotating HttpOnly Refresh Cookie (14 days)**:
   - Set by FastAPI as `HttpOnly`, `SameSite=Lax`, scoped to `path=/api/v1/auth`.
   - When the user reloads the page or an access token expires (401), `frontend/src/lib/api.ts` automatically calls `POST /api/v1/auth/refresh`.
   - The backend verifies the SHA-256 hash in `refresh_tokens`, **revokes the used token immediately**, and issues a brand-new refresh cookie + access token (**token rotation**). Replaying a stolen old cookie fails with `401`.

---

## 4. How Multi-Tenancy & PostgreSQL RLS Work Together

Every school-scoped endpoint depends on `get_tenant_context` (`backend/app/core/dependencies.py`):

```text
Browser Request
  ├── Authorization: Bearer <jwt>
  └── X-School-Id: <active_school_uuid>
        │
        ▼
1. get_current_user()   ──► Decodes JWT, loads active User, sets app.current_user_id
        │
        ▼
2. get_tenant_context() ──► Validates X-School-Id UUID & active School
                        ──► Sets transaction-local PostgreSQL RLS variables:
                              SELECT set_config('app.current_school_id', '<uuid>', true);
                        ──► Verifies active SchoolMembership for (school_id, user_id)
        │
        ▼
3. require_school_roles(...) ──► Confirms membership.role is allowed (e.g. school_admin)
        │
        ▼
4. PostgreSQL Engine    ──► RLS Policy enforces school_id = app.current_school_id
                            (because runtime role `smartskuli_app` has NOBYPASSRLS)
```

### Why `set_config(..., is_local=true)` matters
FastAPI shares a pool of PostgreSQL connections across concurrent requests. A plain `SET` would leak `app.current_school_id` into the next request reusing that pooled connection! Passing `is_local=true` (equivalent to `SET LOCAL`) automatically resets the variable when the transaction commits or rolls back.

---

## 5. Key API Endpoints

| Method & Path | Guard | Description |
| :--- | :--- | :--- |
| `GET /api/v1/health` | Public | Health check |
| `POST /api/v1/auth/login` | Public | Authenticate, return JWT + memberships, set refresh cookie |
| `POST /api/v1/auth/refresh` | Refresh Cookie | Rotate refresh token and issue fresh JWT |
| `POST /api/v1/auth/logout` | Refresh Cookie | Revoke active refresh token and clear cookie |
| `GET /api/v1/auth/me` | Bearer JWT | Current user profile + all school memberships (for School Switcher) |
| `GET /api/v1/platform/schools` | Platform SuperAdmin | List all schools on SmartSkuli |
| `POST /api/v1/platform/schools` | Platform SuperAdmin | Onboard a new school (+ optional initial School Admin) |
| `GET /api/v1/schools/current` | Bearer + `X-School-Id` | Active school details & caller's role inside that school |
| `GET /api/v1/schools/members` | `school_admin` / `principal` | List members of the active school |
| `POST /api/v1/schools/members` | `school_admin` / `principal` | Create or link an existing SmartSkuli user into the active school |

---

## 6. Frontend Key Files
- `frontend/src/lib/api.ts` — Typed `fetch` wrapper attaching `Authorization` and `X-School-Id` headers with transparent single-retry 401 refresh.
- `frontend/src/app/AuthContext.tsx` — Manages session bootstrap (silent refresh), active school selection, and invalidates TanStack Query caches immediately when switching schools so data from School A never flashes inside School B.
- `frontend/src/components/AppShell.tsx` — Renders the top-bar **School Switcher** and curriculum badge.
- `frontend/src/features/dashboard/DashboardPage.tsx` — Live tenant overview, School Members manager, and Platform SuperAdmin school onboarding console.
