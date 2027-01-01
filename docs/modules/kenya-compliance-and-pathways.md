# Kenya Curriculum, Senior School Pathways, KEMIS & ODPC Compliance

## Purpose
Aligns SmartSkuli with Kenya's active education and data-protection framework (2026–2027 transition):
1. **8-4-4 / KCSE Legacy Treatment:** Kenya's final KCSE cohort sits in **2027**. Existing 8-4-4 schools remain supported, clearly labelled as **Legacy (final cohort 2027)** so new cohorts onboard under **CBC / CBE**.
2. **Grades 10–12 CBC Senior School Pathways (KICD 7-Subject Model):** Unlike PP1–Grade 9 (which default to all subjects with teacher exemptions), Grades 10–12 learners select one of Kenya's three official Senior School pathways and pick their own electives alongside the four compulsory core subjects.
3. **KEMIS Migration:** Replaces legacy **NEMIS** labels and bulk exports with the current Ministry of Education **KEMIS** learner template while keeping `/nemis` API aliases intact for backward compatibility.
4. **ODPC Children's Data Compliance:** Implements explicit, revocable guardian consents, configurable school data retention schedules + DPO metadata, and immutable medical access audit logs.

---

## Data Models (`0019_kenya_pathways_kemis_odpc`)
All tenant tables enforce PostgreSQL `FORCE ROW LEVEL SECURITY`:

| Table / Columns | Purpose |
|---|---|
| `subjects.pathway_code` | Tags subjects with `core`, `stem`, `social_sciences`, or `arts_sports` (nullable for Grades 1–9 / 8-4-4). |
| `students` KEMIS columns | Adds `nationality` (default `"Kenyan"`), `county_of_birth`, `sub_county_of_birth`, `orphan_status`, `religion` alongside existing `nemis_upi` (exposed as `kemis_upi` and `nemis_upi`). |
| `student_pathway_selections` | Stores each Senior School learner's chosen pathway (`stem`, `social_sciences`, `arts_sports`) per academic year. |
| `student_subject_selections` | Stores explicit per-learner subjects (`is_core=True` for the 4 KICD compulsory cores + `is_core=False` for chosen electives). |
| `student_guardian_consents` | Per-learner, per-purpose consent records (`data_processing`, `medical_care`, `photography_media`, `whatsapp_notifications`, `third_party_assessments`) with `granted`, `consented_at`, and `withdrawn_at`. |
| `medical_access_logs` | Append-only audit log written automatically on every medical read or write (`view_medical_profile`, `update_medical_profile`, `record_clinic_visit`, `view_immunizations`, `record_immunization`). |
| `school_data_retention_policies` | Per-school retention periods in years across Academic, Medical, Discipline, Finance, Admissions, and Inactive Guardians plus DPO contact & ODPC registration number. |

---

## KICD Senior School Subject Structure (Grades 10–12)
- **4 Compulsory Core Subjects (`CBC_SENIOR_CORE_CODES`):** English (`ENG`), Kiswahili (`KIS`), Mathematics (`MATH`), Community Service Learning (`CSL`).
- **3 Official Pathways (3 recommended electives each → 7 subjects total):**
  - **STEM (`stem`):** Biology, Chemistry, Physics, Computer Studies, Agriculture & Nutrition, Home Science, Pre-Technical Studies.
  - **Social Sciences (`social_sciences`):** History & Citizenship, Geography, Business Studies, Religious Education, Literature in English.
  - **Arts & Sports Science (`arts_sports`):** Sports & Recreation, Music & Dance, Theatre & Film, Fine Arts, Creative Arts & Sports.

### How Dossier Subject Resolution Works
- **PP1–Grade 9 & 8-4-4 Forms 1–4:** `subject_selection_mode = "all_with_exemptions"` — learner defaults to all school subjects, and teachers check out exemptions (`student_subject_exemptions`).
- **Grades 10–12 (`EducationStage.SENIOR_SECONDARY`):** `subject_selection_mode = "pathway_electives"` — compulsory core subjects are always enabled, and electives default to **unchecked** until explicitly chosen via `PUT /api/v1/students/{student_id}/pathway`.

---

## Key API Endpoints
| Method & Path | Access | Purpose |
|---|---|---|
| `GET /api/v1/academics/pathways` | Any school member | Returns legacy 8-4-4 status/notice, KICD core subjects, and the 3 pathways with school subjects. |
| `PUT /api/v1/students/{id}/pathway` | Admin, Principal, Senior Teacher, Teacher, Secretary | Assigns a Grade 10–12 learner's pathway and elective subjects. |
| `GET /api/v1/students/exports/kemis` | Admin, Principal, Senior Teacher, Secretary | Downloads KEMIS learner CSV / Excel (`.xlsx`) aligned to the current KEMIS template (`/exports/nemis` alias preserved). |
| `GET /api/v1/reports/export/kemis` | Leadership / Reports users | Exports KEMIS CSV / Excel / Landscape A4 PDF (`/export/nemis` alias preserved). |
| `GET /api/v1/students/{id}/consents` | Authorized viewer of learner | Lists all 5 ODPC guardian consent categories and timestamps. |
| `PUT /api/v1/students/{id}/consents/{purpose}` | Linked Guardian, Secretary, Admin, Principal | Grants or withdraws consent for a specific purpose. |
| `GET /api/v1/students/{id}/medical/access-logs` | Principal, Admin, School Nurse, Linked Guardian | Returns immutable medical access audit entries (blocked `403` for teachers/other staff). |
| `GET /api/v1/schools/compliance/retention` | Any school member | Views the school's ODPC retention schedule and DPO contact. |
| `PUT /api/v1/schools/compliance/retention` | School Admin, Principal | Updates retention years, DPO contact, and ODPC registration number. |

---

## Key Files
- **Migration:** [`0019_kenya_pathways_kemis_odpc.py`](../../backend/alembic/versions/0019_kenya_pathways_kemis_odpc.py)
- **Backend:** [`presets.py`](../../backend/app/modules/academics/presets.py), [`compliance_service.py`](../../backend/app/modules/students/compliance_service.py), [`lifecycle_service.py`](../../backend/app/modules/students/lifecycle_service.py), [`students/service.py`](../../backend/app/modules/students/service.py), [`students/router.py`](../../backend/app/modules/students/router.py), [`schools/router.py`](../../backend/app/modules/schools/router.py)
- **Frontend:** [`StudentPhase4Panels.tsx`](../../frontend/src/features/students/StudentPhase4Panels.tsx), [`StudentProfilePage.tsx`](../../frontend/src/features/students/StudentProfilePage.tsx), [`SiteSettingsPage.tsx`](../../frontend/src/features/public_site/SiteSettingsPage.tsx), [`ReportsPage.tsx`](../../frontend/src/features/reports/ReportsPage.tsx)
- **Tests:** [`test_phase10_kenya_compliance.py`](../../backend/tests/test_phase10_kenya_compliance.py)
