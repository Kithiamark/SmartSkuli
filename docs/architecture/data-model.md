# Core Data Model & Entity Relationship Diagram (ERD)

> High-level relational schema for PostgreSQL. Every tenant-scoped table carries `school_id` (indexed + protected by PostgreSQL Row-Level Security), plus `created_at` and `updated_at` timestamps.

---

## 1. Identity, Multi-Tenancy & Academic Structure

```mermaid
erDiagram
    SCHOOLS ||--o{ SCHOOL_MEMBERSHIPS : has
    USERS ||--o{ SCHOOL_MEMBERSHIPS : holds
    SCHOOLS ||--o{ ACADEMIC_YEARS : defines
    ACADEMIC_YEARS ||--o{ TERMS : contains
    SCHOOLS ||--o{ GRADE_LEVELS : defines
    GRADE_LEVELS ||--o{ STREAMS : splits_into
    SCHOOLS ||--o{ SUBJECTS : offers
    STREAMS ||--o{ STREAM_SUBJECTS : assigns
    SUBJECTS ||--o{ STREAM_SUBJECTS : taught_in
    SCHOOL_MEMBERSHIPS ||--o{ STREAM_SUBJECTS : taught_by

    SCHOOLS {
        uuid id PK
        string name
        string slug UK
        string curriculum_preset "cbc | 844 | custom"
        string timezone "Africa/Nairobi"
        jsonb settings
        boolean is_active
    }
    USERS {
        uuid id PK
        string email UK
        string phone UK
        string password_hash
        string full_name
        boolean is_platform_admin
        boolean is_active
    }
    SCHOOL_MEMBERSHIPS {
        uuid id PK
        uuid school_id FK
        uuid user_id FK
        string role "school_admin | principal | bursar | librarian | teacher | student | guardian"
        string staff_number "unique per school e.g. T-001"
        boolean is_active
    }
```

---

## 2. Comprehensive Student Profiles & Records

A student is more than a user login—their profile acts as a permanent longitudinal dossier across years and streams:

```mermaid
erDiagram
    STUDENTS ||--o{ STUDENT_GUARDIANS : linked_to
    SCHOOL_MEMBERSHIPS ||--o{ STUDENT_GUARDIANS : guardian_member
    STUDENTS ||--o{ STUDENT_ENROLLMENTS : enrolled_in
    STREAMS ||--o{ STUDENT_ENROLLMENTS : holds
    STUDENTS ||--o{ DISCIPLINE_RECORDS : has
    STUDENTS ||--o{ STUDENT_MEDICAL_RECORDS : has
    STUDENTS ||--o{ STUDENT_DOCUMENTS : stores
    STUDENTS ||--o{ STUDENT_ATTENDANCE : marked

    STUDENTS {
        uuid id PK
        uuid school_id FK
        uuid user_id FK "disabled by policy; parent phone/email login"
        string admission_number "unique per school"
        string nemis_upi "optional Kenya NEMIS UPI"
        text photo_url "passport portrait"
        date date_of_birth
        string gender
        string status "active | graduated | transferred | suspended"
        date admission_date
    }
    DISCIPLINE_RECORDS {
        uuid id PK
        uuid school_id FK
        uuid student_id FK
        uuid reported_by_user_id FK
        date incident_date
        string category "minor | major | suspension | commendation"
        string severity "low | medium | high | critical"
        text description
        text action_taken
        boolean parent_notified
        string status "open | resolved | appealed"
    }
    STUDENT_MEDICAL_RECORDS {
        uuid id PK
        uuid school_id FK
        uuid student_id FK
        string blood_group
        text allergies
        text chronic_conditions
        jsonb emergency_contacts
        text clinic_visit_notes
    }
```

---

## 3. Timetables, Teacher Attendance & Lesson Reminders

```mermaid
erDiagram
    TERMS ||--o{ TIMETABLE_SLOTS : schedules
    STREAM_SUBJECTS ||--o{ TIMETABLE_SLOTS : uses
    TIMETABLE_SLOTS ||--o{ LESSON_REMINDER_LOGS : triggers
    TIMETABLE_SLOTS ||--o{ TEACHER_LESSON_CHECKINS : tracks
    SCHOOL_MEMBERSHIPS ||--o{ TEACHER_DAILY_ATTENDANCE : logs

    TIMETABLE_SLOTS {
        uuid id PK
        uuid school_id FK
        uuid term_id FK
        uuid stream_subject_id FK
        smallint day_of_week "1=Mon .. 7=Sun"
        time start_time
        time end_time
        string room
    }
    TEACHER_DAILY_ATTENDANCE {
        uuid id PK
        uuid school_id FK
        uuid teacher_membership_id FK
        date attendance_date
        time check_in_time
        time check_out_time
        string status "present | late | absent | on_leave"
        text remarks
    }
```

---

## 4. Grading, Report Cards, Study Notes & CATs

```mermaid
erDiagram
    SCHOOLS ||--o{ GRADING_SCHEMES : configures
    TERMS ||--o{ ASSESSMENTS : contains
    ASSESSMENTS ||--o{ STUDENT_SCORES : records
    STUDENTS ||--o{ STUDENT_SCORES : earns
    SUBJECTS ||--o{ STUDY_NOTES : organizes
    ASSESSMENTS ||--o| CATS : optionally_linked
    CATS ||--o{ CAT_QUESTIONS : contains
    CATS ||--o{ CAT_ATTEMPTS : taken_by
    STUDENTS ||--o{ CAT_ATTEMPTS : submits

    GRADING_SCHEMES {
        uuid id PK
        uuid school_id FK
        string name "KCSE 8-4-4 | CBC Rubric | Custom"
        string scheme_type "points | rubric | percentage"
        jsonb bands "ranges, labels, points, remarks"
        boolean is_default
    }
    STUDY_NOTES {
        uuid id PK
        uuid school_id FK "nullable when saas_shared"
        uuid subject_id FK
        uuid author_user_id FK
        string title
        string visibility "school_private | saas_shared"
        string content_type "markdown | pdf | video_link"
        text body_markdown
        string file_url
    }
    CATS {
        uuid id PK
        uuid school_id FK "nullable when saas_shared template"
        uuid subject_id FK
        uuid assessment_id FK "nullable - syncs score to gradebook"
        string title
        string visibility "school_private | saas_shared"
        int duration_minutes
        decimal total_marks
        timestamp opens_at
        timestamp closes_at
    }
```

---

## 5. Fees & Per-School M-Pesa (Daraja)

```mermaid
erDiagram
    SCHOOLS ||--o| SCHOOL_MPESA_CONFIGS : configures
    STUDENTS ||--o{ FEE_INVOICES : billed
    STUDENTS ||--o{ FEE_LEDGER_ENTRIES : balance_history
    FEE_INVOICES ||--o{ MPESA_TRANSACTIONS : paid_via

    SCHOOL_MPESA_CONFIGS {
        uuid id PK
        uuid school_id FK UK
        string environment "sandbox | production"
        string shortcode_type "paybill | till"
        string shortcode
        text encrypted_consumer_key
        text encrypted_consumer_secret
        text encrypted_passkey
        string webhook_secret UK
        boolean is_enabled
    }
    MPESA_TRANSACTIONS {
        uuid id PK
        uuid school_id FK
        uuid student_id FK "nullable until matched"
        uuid invoice_id FK "nullable"
        string flow "stk_push | c2b"
        string checkout_request_id
        string mpesa_receipt_number UK
        string phone_number
        string account_reference
        decimal amount
        string status "pending | completed | failed | unmatched"
        jsonb raw_callback_payload
    }
```

---

## 6. Library Management

```mermaid
erDiagram
    SCHOOLS ||--o{ LIBRARY_BOOKS : catalogs
    LIBRARY_BOOKS ||--o{ BOOK_COPIES : has_physical_copies
    BOOK_COPIES ||--o{ BOOK_LOANS : lent_in
    SCHOOL_MEMBERSHIPS ||--o{ BOOK_LOANS : borrowed_by

    LIBRARY_BOOKS {
        uuid id PK
        uuid school_id FK
        string isbn
        string title
        string author
        string category
        string shelf_location
    }
    BOOK_COPIES {
        uuid id PK
        uuid school_id FK
        uuid book_id FK
        string barcode UK
        string condition "new | good | worn | lost"
        string status "available | borrowed | damaged | lost"
    }
    BOOK_LOANS {
        uuid id PK
        uuid school_id FK
        uuid copy_id FK
        uuid borrower_membership_id FK
        date borrowed_at
        date due_at
        date returned_at
        decimal fine_amount
        boolean fine_paid
    }
```

---

## Why This Schema Holds Up Long-Term
1. **Unmatched M-Pesa safety**: Sometimes a parent typos an admission number when paying via C2B Paybill. Because `mpesa_transactions.student_id` is nullable and `status = 'unmatched'` is supported, the school bursar can inspect and manually reconcile typos without ever losing money or crashing a webhook.
2. **Longitudinal Student History**: Separating `students` from `student_enrollments` means a student moving from Grade 4 East (2025) to Grade 5 East (2026) keeps their historical attendance, discipline records, fee ledger, and old report cards intact.
3. **Clean Shared Notes/CATs Boundary**: Keeping `cats` templates separate from `cat_attempts` lets schools share or browse SaaS-wide study resources while guaranteeing student attempts and grades remain 100% tenant-isolated.
