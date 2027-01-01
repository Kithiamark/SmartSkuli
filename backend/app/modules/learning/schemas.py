from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.learning.models import (
    CatAssessmentType,
    ContentVisibility,
    QuestionType,
    ResourceType,
    SubmissionStatus,
)


class LearningResourceCreate(BaseModel):
    subject_id: UUID | None = None
    subject_code: str | None = Field(default=None, max_length=24)
    subject_name: str | None = Field(default=None, max_length=120)
    grade_level_id: UUID | None = None
    grade_code: str | None = Field(default=None, max_length=20)
    syllabus_topic_id: UUID | None = None
    topic_title: str | None = Field(default=None, max_length=160)
    resource_type: ResourceType = ResourceType.STUDY_NOTE
    visibility: ContentVisibility = ContentVisibility.SCHOOL_PRIVATE
    title: str = Field(min_length=2, max_length=200)
    summary: str | None = Field(default=None, max_length=400)
    content_markdown: str | None = None
    external_url: str | None = None
    exam_year: int | None = Field(default=None, ge=1990, le=2100)
    is_published: bool = True


class LearningResourceOut(BaseModel):
    id: UUID
    school_id: UUID | None
    visibility: ContentVisibility
    curriculum_preset: str
    grade_level_id: UUID | None
    grade_code: str | None
    subject_id: UUID | None
    subject_code: str
    subject_name: str
    syllabus_topic_id: UUID | None
    topic_title: str | None
    resource_type: ResourceType
    title: str
    summary: str | None
    content_markdown: str | None
    external_url: str | None
    exam_year: int | None
    is_published: bool
    created_by_name: str | None = None
    created_at: datetime


class QuestionOptionInput(BaseModel):
    key: str = Field(min_length=1, max_length=8)
    text: str = Field(min_length=1, max_length=400)


class CoveredTopicTag(BaseModel):
    id: str | None = None
    title: str = Field(min_length=1, max_length=160)
    strand_code: str | None = Field(default=None, max_length=32)


class CatQuestionCreate(BaseModel):
    question_type: QuestionType = QuestionType.MCQ
    prompt: str = Field(min_length=3)
    options: list[QuestionOptionInput] = Field(default_factory=list)
    correct_option: str | None = Field(default=None, max_length=8)
    explanation: str | None = None
    marks: float = Field(default=1.0, gt=0, le=100)
    difficulty_level: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    bloom_level: str | None = Field(default=None, max_length=24)
    topic_tag: str | None = Field(default=None, max_length=120)


class CatQuestionOut(BaseModel):
    id: UUID
    question_order: int
    question_type: QuestionType
    prompt: str
    options: list[QuestionOptionInput]
    correct_option: str | None = None
    explanation: str | None = None
    marks: float
    difficulty_level: str = "medium"
    bloom_level: str | None = None
    topic_tag: str | None = None


class CatAssessmentCreate(BaseModel):
    subject_id: UUID | None = None
    subject_code: str | None = Field(default=None, max_length=24)
    subject_name: str | None = Field(default=None, max_length=120)
    grade_level_id: UUID | None = None
    grade_code: str | None = Field(default=None, max_length=20)
    syllabus_topic_id: UUID | None = None
    topic_title: str | None = Field(default=None, max_length=160)
    term_id: UUID | None = None
    visibility: ContentVisibility = ContentVisibility.SCHOOL_PRIVATE
    title: str = Field(min_length=2, max_length=200)
    paper_code: str | None = Field(default=None, max_length=32)
    department_name: str | None = Field(default=None, max_length=120)
    exam_date: date | None = None
    instructions: str | None = None
    google_doc_url: str | None = None
    attachment_name: str | None = Field(default=None, max_length=200)
    attachment_data_url: str | None = None
    marking_scheme_markdown: str | None = None
    assessment_type: CatAssessmentType = CatAssessmentType.TOPICAL_QUIZ
    difficulty_level: str = Field(default="medium", pattern="^(easy|medium|hard|mixed)$")
    covered_topic_ids: list[UUID] = Field(default_factory=list)
    covered_topics: list[CoveredTopicTag] = Field(default_factory=list)
    duration_minutes: int = Field(default=60, ge=5, le=240)
    total_marks: float | None = Field(default=None, ge=0, le=500)
    sync_to_gradebook: bool = True
    is_published: bool = True
    questions: list[CatQuestionCreate] = Field(default_factory=list)


class CatAssessmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    paper_code: str | None = Field(default=None, max_length=32)
    department_name: str | None = Field(default=None, max_length=120)
    exam_date: date | None = None
    instructions: str | None = None
    google_doc_url: str | None = None
    attachment_name: str | None = Field(default=None, max_length=200)
    attachment_data_url: str | None = None
    marking_scheme_markdown: str | None = None
    difficulty_level: str | None = Field(default=None, pattern="^(easy|medium|hard|mixed)$")
    covered_topic_ids: list[UUID] | None = None
    covered_topics: list[CoveredTopicTag] | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=240)
    total_marks: float | None = Field(default=None, ge=0, le=500)
    is_published: bool | None = None


class CatAssessmentSummaryOut(BaseModel):
    id: UUID
    school_id: UUID | None
    visibility: ContentVisibility
    curriculum_preset: str
    grade_code: str | None
    subject_id: UUID | None
    subject_code: str
    subject_name: str
    topic_title: str | None
    title: str
    paper_code: str | None = None
    department_name: str | None = None
    exam_date: date | None = None
    instructions: str | None
    google_doc_url: str | None = None
    attachment_name: str | None = None
    has_attachment: bool = False
    has_marking_scheme: bool = False
    assessment_type: CatAssessmentType
    difficulty_level: str = "medium"
    covered_topics: list[CoveredTopicTag] = Field(default_factory=list)
    duration_minutes: int
    total_marks: float
    question_count: int
    sync_to_gradebook: bool
    is_published: bool
    created_by_name: str | None = None
    created_at: datetime


class CatAssessmentDetailOut(CatAssessmentSummaryOut):
    attachment_data_url: str | None = None
    marking_scheme_markdown: str | None = None
    questions: list[CatQuestionOut]


class CatAnswerInput(BaseModel):
    question_id: UUID
    selected_option: str | None = Field(default=None, max_length=8)
    text_answer: str | None = None


class CatSubmissionCreate(BaseModel):
    student_id: UUID
    answers: list[CatAnswerInput] = Field(min_length=1)


class ManualGradeItemInput(BaseModel):
    question_id: UUID
    marks_awarded: float = Field(ge=0, le=100)
    feedback: str | None = Field(default=None, max_length=400)


class CatManualGradeRequest(BaseModel):
    grades: list[ManualGradeItemInput] = Field(min_length=1)


class CatSubmissionOut(BaseModel):
    id: UUID
    assessment_id: UUID
    assessment_title: str
    subject_code: str
    subject_name: str
    topic_title: str | None
    student_id: UUID
    student_name: str
    student_admission_number: str
    submitted_by_name: str | None = None
    answers_json: dict[str, Any]
    auto_score: float
    manual_score: float
    total_score: float
    max_score: float
    percentage: float
    grade_label: str
    status: SubmissionStatus
    synced_to_gradebook: bool
    submitted_at: datetime


class TopicMasteryItem(BaseModel):
    subject_code: str
    subject_name: str
    topic_label: str
    attempts_count: int
    average_percentage: float
    mastery_band: str  # "strong" | "developing" | "needs_revision"


class MasteryAnalyticsOut(BaseModel):
    student_id: UUID | None
    student_name: str | None
    total_submissions: int
    overall_average_percentage: float
    strong_topics: list[TopicMasteryItem]
    developing_topics: list[TopicMasteryItem]
    weak_topics: list[TopicMasteryItem]
