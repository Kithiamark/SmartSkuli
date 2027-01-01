# Module: Exams Studio, Zeraki-Standard Grading & Official Report Cards

> Covers **Step 4B & Step 5**: Staff- and Parent-focused Printable/Uploadable CATs, In-App Google Docs Exam Studio, Class Marks Entry with live Mean Score auto-calculations, Merit Lists with Deviations, Subject Analysis, and Official Kenyan Printable Termly Report Cards.

## 1. Kenyan Curriculum & Platform Standards Benchmarked
Before implementation, we aligned SmartSkuli with official **KICD / KNEC** grading rules and **Zeraki Analytics** best practices:
- **Zero Student Login / Staff & Parent-First Workflow**: Teachers author, upload, and print exams/CATs, enter class marks, and inspect merit/subject analytics; Parents view and print their own linked children's official report cards and study notes.
- **KICD CBC 8-Point Rubric (`EE1`–`BE2`)**:
  - `EE1` (90–100%, 8 pts), `EE2` (75–89%, 7 pts), `ME1` (58–74%, 6 pts), `ME2` (41–57%, 5 pts), `AE1` (31–40%, 4 pts), `AE2` (21–30%, 3 pts), `BE1` (11–20%, 2 pts), `BE2` (0–10%, 1 pt).
  - Includes **CBC Core Competencies** ratings (Communication & Collaboration, Critical Thinking & Problem Solving, Imagination & Creativity, Citizenship & Leadership, Learning to Learn, Digital Literacy).
- **KNEC 8-4-4 12-Point Scale (`A`–`E`)**:
  - `A` (80–100%, 12 pts) down to `E` (0–29%, 1 pt), customizable per school by School Admins / Principals.
- **KNEC A4 Exam Paper Format**: School letterhead, Department, Paper Code (`121/1`), Duration, Total Marks, Candidate Particulars box (Name, Adm No, Stream, Signature), KNEC Instructions, `FOR EXAMINER'S USE ONLY` grid, numbered questions with `(X mks)` + answer lines, plus a separate **Confidential Marking Scheme** strictly hidden from parents.

---

## 2. Database Schema & PostgreSQL RLS (`0009_exams_grading_reports.py`)
All 4 new grading tables carry `school_id NOT NULL` and enforce `FORCE ROW LEVEL SECURITY`:

| Table | Purpose | Key Constraints |
| :--- | :--- | :--- |
| `grading_schemes` | Per-school configurable rubric bands (`bands_json`) auto-bootstrapped from school's `curriculum_preset`. | `UNIQUE(school_id, name)` |
| `exam_cycles` | Termly exams (`Opener`, `CAT`, `Mid-Term`, `End-Term`, `Mock`) with `weight_percent` (e.g. `15% + 15% + 70%`) and `max_score`. | `UNIQUE(school_id, term_id, name)` |
| `exam_marks` | Per-student, per-subject score inside an `exam_cycle` (`raw_score`, `max_score`, `percentage`, `grade_label`, `points`, `is_absent`, `remarks`). | `UNIQUE(school_id, exam_cycle_id, student_id, subject_id)` |
| `term_report_remarks` | Class Teacher & Principal remarks plus CBC core competency ratings (`competencies_json`) for a student's termly report form. | `UNIQUE(school_id, term_id, student_id)` |

`cat_assessments` was also extended with 7 columns for printable & uploadable exam papers:
- `paper_code`, `department_name`, `exam_date`
- `google_doc_url` (for the in-app Google Docs Exam Studio modal)
- `attachment_name`, `attachment_data_url` (uploaded PDF/DOCX/image up to 4MB)
- `marking_scheme_markdown` (teacher-only confidential rubric, stripped automatically for `guardian` role)

---

## 3. API Reference

### Grading & Reports (`/api/v1/grading/*`)
- `GET /grading/schemes` — List grading schemes (auto-bootstraps CBC 8-Point or KNEC 12-Point if missing).
- `PUT /grading/schemes/{id}` — Customize grade boundaries, points, and default remarks (`school_admin`, `principal`).
- `GET /grading/exams`, `POST /grading/exams`, `PATCH /grading/exams/{id}`, `DELETE /grading/exams/{id}` — Manage termly exam cycles & weighting.
- `GET /grading/marksheet?exam_cycle_id=&stream_id=&subject_id=` — Load class marksheet; **automatically excludes opted-out students** from `student_subject_exemptions` and reports `excluded_exempt_count`.
- `PUT /grading/marksheet/bulk` — Upsert class marks, auto-compute `%`, grade, points, default remark, and sync directly into `student_subject_scores` so every Student Profile stays current.
- `GET /grading/merit-list?term_id=&exam_cycle_id=&compare_exam_id=&grade_level_id=&stream_id=&gender=&boarding_status=` — Ranked Merit List with Overall Grade Rank, Stream Rank, Weighted Mean %, Mean Points, Mean Grade, and **Deviation (`+`/`-` pts)** vs previous exam.
- `GET /grading/subject-analysis` — Per-subject mean %, mean points, mean grade, deviation, assigned teacher + Teacher Number (`T-002`), and full grade distribution counts.
- `GET /grading/report-card/{student_id}?term_id=` — Official termly report card (accessible to Staff and strictly scoped linked Parents via `assert_can_view_student`).
- `PUT /grading/report-card/{student_id}/remarks` — Save Class Teacher remark, Principal remark, and CBC core competencies.
- `GET /grading/exports/knec-sba?term_id=&format=csv|xlsx&grade_level_id=&stream_id=&subject_id=` — **Upgrade Phase 3**: Export structured Kenyan **KNEC CBA / SBA Compliance Reports** (`CSV` or styled `Excel .xlsx` preserving leading zeros on Assessment Numbers & NEMIS UPIs) with `EE1`–`BE2` performance levels, descriptors, points, and CBC core competencies (`school_admin`, `principal`, `senior_teacher`).

### Printable/Uploadable CATs & Google Docs (`/api/v1/learning/assessments*`)
- `POST /learning/assessments` — Create a CAT/exam from any combination of typed KNEC questions, an uploaded PDF/DOCX/image file, or a linked Google Doc URL. **Upgrade Phase 3**: Supports assessment-level `difficulty_level` (`easy`, `medium`, `hard`, `mixed`), multi-select CBC strands/topics (`covered_topic_ids` + `covered_topics`), and per-question `difficulty_level` + `bloom_level` (`remember`, `understand`, `apply`, `analyze`, `evaluate`).
- `PATCH /learning/assessments/{id}` — Link/update Google Doc URL, upload a new paper file, or edit KNEC metadata, difficulty, covered topics, or marking scheme.
- `DELETE /learning/assessments/{id}` — Delete a school-owned exam paper.

---

## 4. Key Files
- Backend Grading: [models.py](../../backend/app/modules/grading/models.py), [presets.py](../../backend/app/modules/grading/presets.py), [schemas.py](../../backend/app/modules/grading/schemas.py), [service.py](../../backend/app/modules/grading/service.py), [knec_export.py](../../backend/app/modules/grading/knec_export.py), [router.py](../../backend/app/modules/grading/router.py)
- Migrations & Tests: [0009_exams_grading_reports.py](../../backend/alembic/versions/0009_exams_grading_reports.py), [0012_cbc_knec_and_staff_hr.py](../../backend/alembic/versions/0012_cbc_knec_and_staff_hr.py), [test_grading.py](../../backend/tests/test_grading.py), [test_phase3_staff_hr_cbc_knec.py](../../backend/tests/test_phase3_staff_hr_cbc_knec.py)
- Frontend Grading: [GradingPage.tsx](../../frontend/src/features/grading/GradingPage.tsx), [ReportCardView.tsx](../../frontend/src/features/grading/ReportCardView.tsx)
- Frontend Exam Studio: [LearningPage.tsx](../../frontend/src/features/learning/LearningPage.tsx), [GoogleDocsStudioModal.tsx](../../frontend/src/features/learning/GoogleDocsStudioModal.tsx), [KnecPrintablePaperModal.tsx](../../frontend/src/features/learning/KnecPrintablePaperModal.tsx)
