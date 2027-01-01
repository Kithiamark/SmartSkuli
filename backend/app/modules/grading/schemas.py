from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.grading.models import ExamCycleType


class GradeBandSchema(BaseModel):
    grade: str = Field(min_length=1, max_length=12)
    min_score: float = Field(ge=0, le=100)
    max_score: float = Field(ge=0, le=100)
    points: float = Field(ge=0, le=20)
    descriptor: str | None = Field(default=None, max_length=80)
    remark: str | None = Field(default=None, max_length=200)


class GradingSchemeOut(BaseModel):
    id: UUID
    name: str
    curriculum_preset: str
    is_default: bool
    bands: list[GradeBandSchema]


class GradingSchemeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    bands: list[GradeBandSchema] = Field(min_length=2)


class ExamCycleCreate(BaseModel):
    academic_year_id: UUID | None = None
    term_id: UUID
    name: str = Field(min_length=2, max_length=120)
    exam_type: ExamCycleType = ExamCycleType.CAT
    weight_percent: float = Field(default=100.0, gt=0, le=100)
    max_score: float = Field(default=100.0, gt=0, le=500)
    exam_date: date | None = None
    is_published: bool = True


class ExamCycleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    exam_type: ExamCycleType | None = None
    weight_percent: float | None = Field(default=None, gt=0, le=100)
    max_score: float | None = Field(default=None, gt=0, le=500)
    exam_date: date | None = None
    is_published: bool | None = None


class ExamCycleOut(BaseModel):
    id: UUID
    academic_year_id: UUID
    term_id: UUID
    term_name: str
    name: str
    exam_type: ExamCycleType
    weight_percent: float
    max_score: float
    exam_date: date | None
    is_published: bool
    marks_count: int = 0
    created_at: datetime


class MarksheetRowOut(BaseModel):
    student_id: UUID
    admission_number: str
    full_name: str
    photo_url: str | None = None
    gender: str
    boarding_status: str
    raw_score: float | None = None
    max_score: float
    percentage: float | None = None
    grade_label: str | None = None
    points: float | None = None
    is_absent: bool = False
    remarks: str | None = None


class MarksheetSummaryOut(BaseModel):
    total_eligible: int
    entered_count: int
    absent_count: int
    mean_percentage: float | None = None
    mean_points: float | None = None
    mean_grade: str | None = None
    highest_percentage: float | None = None
    lowest_percentage: float | None = None
    grade_distribution: dict[str, int]


class MarksheetOut(BaseModel):
    exam_cycle: ExamCycleOut
    stream_id: UUID
    stream_label: str
    subject_id: UUID
    subject_code: str
    subject_name: str
    teacher_name: str | None = None
    teacher_staff_number: str | None = None
    excluded_exempt_count: int = 0
    grading_scheme: GradingSchemeOut
    rows: list[MarksheetRowOut]
    summary: MarksheetSummaryOut


class BulkMarkItemInput(BaseModel):
    student_id: UUID
    raw_score: float | None = Field(default=None, ge=0, le=500)
    is_absent: bool = False
    remarks: str | None = Field(default=None, max_length=255)


class BulkMarksUpsertRequest(BaseModel):
    exam_cycle_id: UUID
    stream_id: UUID
    subject_id: UUID
    entries: list[BulkMarkItemInput] = Field(min_length=1)


class MeritListRowOut(BaseModel):
    student_id: UUID
    admission_number: str
    full_name: str
    photo_url: str | None = None
    gender: str
    boarding_status: str
    stream_id: UUID
    stream_label: str
    subjects_done: int
    total_marks: float
    mean_percentage: float
    mean_points: float
    mean_grade: str
    stream_rank: int
    overall_rank: int
    previous_mean_points: float | None = None
    deviation: float | None = None


class MeritListOut(BaseModel):
    term_id: UUID
    term_name: str
    academic_year_name: str
    mode: str  # "single_exam" | "weighted_term"
    exam_title: str
    compare_exam_title: str | None = None
    weights_summary: str
    total_students: int
    class_mean_percentage: float | None = None
    class_mean_points: float | None = None
    class_mean_grade: str | None = None
    class_deviation: float | None = None
    grading_scheme: GradingSchemeOut
    rows: list[MeritListRowOut]


class SubjectAnalysisItemOut(BaseModel):
    subject_id: UUID
    subject_code: str
    subject_name: str
    teacher_name: str | None = None
    teacher_staff_number: str | None = None
    entry_count: int
    absent_count: int
    mean_percentage: float
    mean_points: float
    mean_grade: str
    highest_percentage: float
    lowest_percentage: float
    previous_mean_points: float | None = None
    deviation: float | None = None
    grade_distribution: dict[str, int]


class SubjectAnalysisOut(BaseModel):
    term_id: UUID
    term_name: str
    exam_title: str
    compare_exam_title: str | None = None
    grading_scheme: GradingSchemeOut
    subjects: list[SubjectAnalysisItemOut]


class ReportCardExamColumn(BaseModel):
    exam_cycle_id: UUID
    name: str
    weight_percent: float
    max_score: float


class ReportCardSubjectRow(BaseModel):
    subject_id: UUID
    subject_code: str
    subject_name: str
    teacher_name: str | None = None
    exam_percentages: dict[str, float | None]
    weighted_percentage: float | None = None
    grade_label: str | None = None
    points: float | None = None
    remark: str | None = None


class ReportAttendanceSummary(BaseModel):
    days_recorded: int
    present_days: int
    late_days: int
    absent_days: int
    excused_days: int


class ReportDisciplineSummary(BaseModel):
    commendations: int
    incidents: int


class StudentReportCardOut(BaseModel):
    school_name: str
    school_motto_or_county: str | None = None
    curriculum_preset: str
    academic_year_name: str
    term_id: UUID
    term_name: str
    student_id: UUID
    admission_number: str
    nemis_upi: str | None = None
    full_name: str
    photo_url: str | None = None
    gender: str
    boarding_status: str
    stream_label: str | None = None
    class_teacher_name: str | None = None
    exam_columns: list[ReportCardExamColumn]
    subjects: list[ReportCardSubjectRow]
    subjects_done: int
    total_marks: float
    mean_percentage: float | None = None
    mean_points: float | None = None
    mean_grade: str | None = None
    previous_mean_points: float | None = None
    deviation: float | None = None
    stream_rank: int | None = None
    stream_size: int = 0
    overall_rank: int | None = None
    overall_size: int = 0
    attendance: ReportAttendanceSummary
    discipline: ReportDisciplineSummary
    class_teacher_remark: str | None = None
    principal_remark: str | None = None
    competencies: dict[str, str]
    grading_scheme: GradingSchemeOut
    generated_at: datetime


class TermReportRemarksUpsert(BaseModel):
    term_id: UUID
    class_teacher_remark: str | None = Field(default=None, max_length=1000)
    principal_remark: str | None = Field(default=None, max_length=1000)
    competencies: dict[str, str] | None = None
