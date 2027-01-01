from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.rbac import SchoolRole
from app.modules.academics.models import EducationStage, SubjectCategory


class TermCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    term_number: int = Field(ge=1, le=6)
    start_date: date
    end_date: date
    is_current: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "TermCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class TermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    academic_year_id: UUID
    name: str
    term_number: int
    start_date: date
    end_date: date
    is_current: bool


class AcademicYearCreate(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    start_date: date
    end_date: date
    is_current: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "AcademicYearCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class AcademicYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    start_date: date
    end_date: date
    is_current: bool
    is_active: bool
    terms: list[TermOut] = Field(default_factory=list)


class StreamCreate(BaseModel):
    grade_level_id: UUID
    name: str = Field(min_length=1, max_length=60)
    capacity: int | None = Field(default=None, ge=1, le=500)
    class_teacher_membership_id: UUID | None = None


class StreamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    capacity: int | None = Field(default=None, ge=1, le=500)
    class_teacher_membership_id: UUID | None = None
    is_active: bool | None = None


class StreamOut(BaseModel):
    id: UUID
    grade_level_id: UUID
    name: str
    capacity: int | None
    class_teacher_membership_id: UUID | None
    class_teacher_name: str | None = None
    is_active: bool


class GradeLevelCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    code: str = Field(min_length=1, max_length=20)
    level_order: int = Field(ge=1, le=100)
    education_stage: EducationStage = EducationStage.OTHER


class GradeLevelOut(BaseModel):
    id: UUID
    name: str
    code: str
    level_order: int
    education_stage: EducationStage
    is_active: bool
    streams: list[StreamOut] = Field(default_factory=list)


class SubjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=1, max_length=24)
    category: SubjectCategory = SubjectCategory.CORE
    pathway_code: str | None = Field(default=None, max_length=32)


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str
    category: SubjectCategory
    pathway_code: str | None = None
    is_active: bool


class StreamSubjectCreate(BaseModel):
    academic_year_id: UUID
    stream_id: UUID
    subject_id: UUID
    teacher_membership_id: UUID | None = None


class StreamSubjectUpdate(BaseModel):
    teacher_membership_id: UUID | None = None


class StreamSubjectOut(BaseModel):
    id: UUID
    academic_year_id: UUID
    academic_year_name: str
    stream_id: UUID
    stream_label: str
    subject_id: UUID
    subject_name: str
    subject_code: str
    teacher_membership_id: UUID | None
    teacher_name: str | None


class TeachingStaffOut(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str
    role: SchoolRole
    staff_number: str | None = None


class BootstrapPresetRequest(BaseModel):
    year_number: int = Field(default=2026, ge=2020, le=2100)
    default_stream_name: str = Field(default="East", min_length=1, max_length=60)


class BootstrapPresetResult(BaseModel):
    preset_applied: str
    academic_years_created: int
    terms_created: int
    grade_levels_created: int
    streams_created: int
    subjects_created: int
    topics_created: int = 0


class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    code: str | None = Field(default=None, min_length=1, max_length=24)
    category: SubjectCategory | None = None
    pathway_code: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


class SeniorPathwayTrackOut(BaseModel):
    code: str
    name: str
    description: str
    recommended_electives: int
    subjects: list[SubjectOut] = Field(default_factory=list)


class SeniorPathwaysCatalogOut(BaseModel):
    curriculum_preset: str
    curriculum_label: str
    is_legacy_844: bool
    final_cohort_year: int | None = None
    curriculum_notice: str
    core_subjects: list[SubjectOut] = Field(default_factory=list)
    pathways: list[SeniorPathwayTrackOut] = Field(default_factory=list)


class BulkAssignCoreRequest(BaseModel):
    academic_year_id: UUID
    stream_id: UUID | None = None  # Omit to assign core subjects across ALL active streams


class BulkAssignCoreResult(BaseModel):
    assignments_created: int
    streams_affected: int


class SyllabusTopicCreate(BaseModel):
    grade_level_id: UUID
    subject_id: UUID
    title: str = Field(min_length=2, max_length=160)
    term_number: int | None = Field(default=None, ge=1, le=6)
    topic_order: int = Field(default=1, ge=1, le=200)
    strand_code: str | None = Field(default=None, max_length=32)
    description: str | None = None


class SyllabusTopicUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    term_number: int | None = Field(default=None, ge=1, le=6)
    topic_order: int | None = Field(default=None, ge=1, le=200)
    strand_code: str | None = Field(default=None, max_length=32)
    description: str | None = None


class SyllabusTopicOut(BaseModel):
    id: UUID
    grade_level_id: UUID
    grade_label: str
    grade_code: str
    subject_id: UUID
    subject_name: str
    subject_code: str
    term_number: int | None
    topic_order: int
    strand_code: str | None
    title: str
    description: str | None
