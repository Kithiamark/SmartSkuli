# Module Walkthrough: Learning Platform, Study Notes, Past Papers & Timed CATs (`learning`)

> Plain-English guide to SmartSkuli's Zeraki-Learning-style revision hub: school-private & shared study notes, video practicals, past papers, timed CATs with auto-grading & explanations, gradebook sync, and syllabus topic mastery analytics.

---

## 1. Purpose
Gives teachers a structured place to publish notes, videos, past papers, and timed CATs—and gives parents (logged in via phone or email, respecting our no-direct-student-login policy) a clean home-study workspace where learners revise, practice timed assessments with instant answer explanations, and track topic strengths vs weak areas.

---

## 2. Data Model (4 Tables + Hybrid Shared/Private PostgreSQL RLS)
Migration `0008_learning_notes_cats.py` creates and enables `FORCE ROW LEVEL SECURITY` on:

| Table | RLS Model | Purpose |
| :--- | :--- | :--- |
| `learning_resources` | Shared-Catalog RLS | Study notes, video lessons, past papers, marking schemes, assignments (`school_private` or `saas_shared`). |
| `cat_assessments` | Shared-Catalog RLS | Topical quizzes and timed CATs (`duration_minutes`, `total_marks`, `sync_to_gradebook`). |
| `cat_questions` | Shared-Catalog RLS | Auto-graded `mcq` (options + `correct_option` + `explanation`) and teacher-graded `short_answer` questions with `topic_tag`. |
| `cat_submissions` | Strict Tenant RLS | Student CAT attempts (`school_id NOT NULL`), storing evaluated answers, `auto_score`, `manual_score`, `grade_label`, and `synced_to_gradebook`. |

### Why Hybrid Shared-Catalog RLS?
- **Read (`SELECT`)**: Any school can view its own `school_private` items **plus** published `saas_shared` items matching its curriculum (`cbc` or `844`).
- **Write (`INSERT`/`UPDATE`/`DELETE`)**: Schools can ONLY create, edit, or delete their own `school_private` content; only Platform SuperAdmins can publish into the SmartSkuli Shared Library.

---

## 3. Key Flows (Staff & Parent-First · Zero Student Involvement)

1. **Google Docs Exam Studio & Printable/Uploadable CATs (`0009_exams_grading_reports.py`)**:
   - Teachers create CATs/exams from any combination of:
     - **In-App Google Docs Studio** (`GoogleDocsStudioModal.tsx`): links a Google Doc URL (`PATCH /learning/assessments/{id}`), offers 1-click *New Blank Google Doc* + *Copy KNEC Exam Header Template*, and embeds the live editor (`?rm=minimal`) directly inside SmartSkuli.
     - **Uploadable Exam Papers**: PDF, DOCX, PNG, or JPG files (up to 4MB) attached directly to the assessment for instant printing/downloading.
     - **KNEC A4 Printable Exam Paper & Confidential Marking Scheme** (`KnecPrintablePaperModal.tsx`): renders School Letterhead, Department, Paper Code (`121/1`), Candidate Particulars box, `FOR EXAMINER'S USE ONLY` grid, numbered questions with marks/answer lines, and a teacher-only Marking Scheme (strictly stripped when viewed by Parents).
2. **Study Notes, Video Lessons & Past Papers**:
   - Teachers publish school-private revision materials alongside the SmartSkuli Shared Library (`saas_shared`), while Parents browse and download materials for home revision.
3. **Gradebook Sync**:
   - See [grading-and-reports.md](grading-and-reports.md) for the full Zeraki-style Class Marks Entry, Merit Lists, Deviations, Subject Analysis, and Official Termly Report Cards.

---

## 4. Key Files
- Backend: `backend/app/modules/learning/{models,schemas,service,router}.py`
- Migrations + RLS: `backend/alembic/versions/0008_learning_notes_cats.py`, `backend/alembic/versions/0009_exams_grading_reports.py`
- Tests: `backend/tests/test_learning.py`, `backend/tests/test_grading.py`
- Frontend: `frontend/src/features/learning/{LearningPage,GoogleDocsStudioModal,KnecPrintablePaperModal}.tsx`
