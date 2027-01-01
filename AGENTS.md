# School SaaS — Workspace Collaboration & Engineering Rules

## 1. Project Context
- **Product**: Multi-tenant (multi-school) SaaS School Management & Learning Platform, built from scratch.
- **Core Modules**:
  - Multi-school tenant isolation, roles, and permissions
  - Grading, exams, and report cards
  - Timetables and lesson reminders
  - Comprehensive student profiles (academic, attendance, medical, and discipline records)
  - Teacher attendance
  - Library management
  - Per-school custom M-Pesa (Daraja) payment configuration and fee ledgers
  - Study notes and CATs (Continuous Assessment Tests) platform
- **Preferred Stack**: Python backend + TypeScript React (`tsx`) frontend (with relational database suited for multi-tenant school records).

## 2. Collaborative & Teaching Workflow
- **Teach as we build**: When introducing a new pattern, schema design, library, or non-trivial code block, explain *why* it is structured that way, the trade-offs considered, and how the pieces connect—keep explanations clear, practical, and digestible.
- **Clarify blurry requirements first**: Never silently guess business rules (e.g., Kenyan/CBC vs 8-4-4 grading scales, M-Pesa Paybill vs Till per school, CAT scoring weights, discipline workflow approvals). Pause and ask concise, focused questions whenever a domain detail is ambiguous.
- **Work iteratively**: Break large features into small, reviewable milestones so we can verify understanding and design decisions together at each step.

## 3. Progress Tracking & Documentation Discipline
- **Progress Log**: Maintain `docs/PROGRESS.md` as a living record of completed milestones, current work in progress, architectural decisions made, and upcoming next steps. Update it at the end of every meaningful milestone.
- **Code Explanations & Reference Docs**: Whenever a new module, core subsystem, or significant architectural layer is implemented, add or update clear Markdown documentation under `docs/`:
  - `docs/architecture/` — system design, multi-tenancy model, auth, and data flow
  - `docs/modules/<module-name>.md` — purpose, data models, API endpoints, key files, and plain-English code walkthroughs
  - `docs/reference/` — setup guides, environment variables, M-Pesa sandbox/live integration notes, and conventions
- Keep documentation concise, accurate to the actual code, and written so the user can return weeks later and immediately understand how every part works.
