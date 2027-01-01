export type SchoolRole =
  | 'school_admin'
  | 'principal'
  | 'bom_chair'
  | 'senior_teacher'
  | 'bursar'
  | 'librarian'
  | 'teacher'
  | 'non_teaching_staff'
  | 'student'
  | 'guardian'

export type StaffDepartment =
  | 'academics'
  | 'boarding'
  | 'catering'
  | 'transport'
  | 'clinic'
  | 'inventory'
  | 'administration'
  | 'general'

export type StaffDuty =
  | 'class_teacher'
  | 'director_of_studies'
  | 'games_teacher'
  | 'duty_teacher'

export type CurriculumPreset = 'cbc' | '844' | 'custom'

export interface UserProfile {
  id: string
  email: string
  phone: string | null
  full_name: string
  is_platform_admin: boolean
  is_active: boolean
}

export interface MembershipSummary {
  membership_id: string
  school_id: string
  school_name: string
  school_slug: string
  curriculum_preset: CurriculumPreset
  role: SchoolRole
  extra_roles?: SchoolRole[]
  duties?: StaffDuty[]
  staff_number?: string | null
  department?: string | null
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: UserProfile
  memberships: MembershipSummary[]
}

export interface MeResponse {
  user: UserProfile
  memberships: MembershipSummary[]
}

export interface SchoolOut {
  id: string
  name: string
  slug: string
  curriculum_preset: CurriculumPreset
  timezone: string
  settings: Record<string, unknown>
  is_active: boolean
  created_at: string
}

export interface CurrentSchoolContextOut {
  school: SchoolOut
  role: SchoolRole
  is_platform_override: boolean
}

export interface SchoolMemberOut {
  membership_id: string
  user_id: string
  email: string
  phone: string | null
  full_name: string
  role: SchoolRole
  extra_roles?: SchoolRole[]
  duties?: StaffDuty[]
  staff_number: string | null
  department?: string | null
  is_active: boolean
}

export interface RoleHomeItem {
  label: string
  value: string
  sublabel?: string | null
  to?: string | null
  attention: boolean
}

export interface RoleHomeRow {
  title: string
  subtitle?: string | null
  meta?: string | null
  to?: string | null
}

export interface RoleHomeOut {
  profile_key: string
  profile_label: string
  calendar_status_label: string
  is_school_day: boolean
  priorities: RoleHomeItem[]
  primary_list_title?: string | null
  primary_list_to?: string | null
  primary_list: RoleHomeRow[]
  secondary_list_title?: string | null
  secondary_list_to?: string | null
  secondary_list: RoleHomeRow[]
}

export type EducationStage =
  | 'pre_primary'
  | 'lower_primary'
  | 'upper_primary'
  | 'junior_secondary'
  | 'senior_secondary'
  | 'secondary'
  | 'other'

export type SubjectCategory = 'core' | 'elective' | 'co_curricular'

export interface TermOut {
  id: string
  academic_year_id: string
  name: string
  term_number: number
  start_date: string
  end_date: string
  is_current: boolean
}

export interface AcademicYearOut {
  id: string
  name: string
  start_date: string
  end_date: string
  is_current: boolean
  is_active: boolean
  terms: TermOut[]
}

export interface StreamOut {
  id: string
  grade_level_id: string
  name: string
  capacity: number | null
  class_teacher_membership_id: string | null
  class_teacher_name: string | null
  is_active: boolean
}

export interface GradeLevelOut {
  id: string
  name: string
  code: string
  level_order: number
  education_stage: EducationStage
  is_active: boolean
  streams: StreamOut[]
}

export interface SubjectOut {
  id: string
  name: string
  code: string
  category: SubjectCategory
  is_active: boolean
}

export interface StreamSubjectOut {
  id: string
  academic_year_id: string
  academic_year_name: string
  stream_id: string
  stream_label: string
  subject_id: string
  subject_name: string
  subject_code: string
  teacher_membership_id: string | null
  teacher_name: string | null
}

export interface TeachingStaffOut {
  membership_id: string
  user_id: string
  full_name: string
  email: string
  role: SchoolRole
  staff_number: string | null
}

export interface BootstrapPresetResult {
  preset_applied: string
  academic_years_created: number
  terms_created: number
  grade_levels_created: number
  streams_created: number
  subjects_created: number
  topics_created: number
}

export interface BulkAssignCoreResult {
  assignments_created: number
  streams_affected: number
}

export interface SyllabusTopicOut {
  id: string
  grade_level_id: string
  grade_label: string
  grade_code: string
  subject_id: string
  subject_name: string
  subject_code: string
  term_number: number | null
  topic_order: number
  strand_code: string | null
  title: string
  description: string | null
}

export type Gender = 'male' | 'female' | 'other'
export type StudentStatus = 'active' | 'graduated' | 'transferred' | 'suspended' | 'withdrawn'
export type BoardingStatus = 'day' | 'boarding'
export type EnrollmentStatus = 'active' | 'promoted' | 'transferred' | 'withdrawn'
export type GuardianRelationship = 'mother' | 'father' | 'guardian' | 'sponsor' | 'other'
export type DisciplineCategory = 'commendation' | 'minor' | 'major' | 'suspension' | 'expulsion'
export type DisciplineSeverity = 'positive' | 'low' | 'medium' | 'high' | 'critical'
export type DisciplineApprovalStatus = 'pending_approval' | 'approved' | 'rejected'
export type DisciplineResolutionStatus = 'open' | 'resolved' | 'appealed'
export type AttendanceStatus = 'present' | 'absent' | 'late' | 'excused'

export interface StudentListItem {
  id: string
  admission_number: string
  kemis_upi?: string | null
  nemis_upi: string | null
  first_name: string
  middle_name: string | null
  last_name: string
  full_name: string
  gender: Gender
  status: StudentStatus
  boarding_status: BoardingStatus
  admission_date: string
  photo_url: string | null
  has_portal_account: boolean
  current_stream_id: string | null
  current_stream_label: string | null
  guardian_summary: string | null
}

export interface EnrollmentOut {
  id: string
  academic_year_id: string
  academic_year_name: string
  stream_id: string
  stream_label: string
  status: EnrollmentStatus
  enrolled_on: string
}

export interface GuardianLinkOut {
  id: string
  guardian_membership_id: string
  user_id: string
  full_name: string
  email: string
  phone: string | null
  relationship_type: GuardianRelationship
  is_primary: boolean
  can_pickup: boolean
  receives_notifications: boolean
}

export interface MedicalProfileOut {
  id: string
  student_id: string
  blood_group: string | null
  allergies: string | null
  chronic_conditions: string | null
  medications: string | null
  special_needs: string | null
  doctor_name: string | null
  doctor_phone: string | null
  insurance_provider: string | null
  insurance_number: string | null
  emergency_contact_name: string | null
  emergency_contact_phone: string | null
  emergency_contact_relationship: string | null
}

export interface ClinicVisitOut {
  id: string
  student_id: string
  visit_date: string
  symptoms: string
  action_taken: string
  referred_to_hospital: boolean
  parent_notified: boolean
  recorded_by_name: string | null
  created_at: string
}

export interface DisciplineRecordOut {
  id: string
  student_id: string
  student_name: string
  student_admission_number: string
  incident_date: string
  category: DisciplineCategory
  severity: DisciplineSeverity
  title: string
  description: string
  action_taken: string | null
  approval_status: DisciplineApprovalStatus
  reported_by_name: string | null
  approved_by_name: string | null
  approved_at: string | null
  review_notes: string | null
  visible_to_guardian: boolean
  parent_notified: boolean
  resolution_status: DisciplineResolutionStatus
  effective_start_date?: string | null
  effective_end_date?: string | null
  auto_updated_student_status?: boolean
  created_at: string
}

export interface AttendanceRecordOut {
  id: string
  student_id: string
  student_name: string
  admission_number: string
  stream_id: string
  attendance_date: string
  status: AttendanceStatus
  remarks: string | null
}

export interface AttendanceSummaryOut {
  total_days: number
  present: number
  absent: number
  late: number
  excused: number
}

export interface PromoteStreamResult {
  promoted_count: number
  skipped_count: number
}

export interface ClassTeacherOut {
  membership_id: string
  user_id: string
  full_name: string
  email: string
  phone: string | null
  stream_label: string
}

export interface StudentSubjectStatusOut {
  subject_id: string
  subject_name: string
  subject_code: string
  is_core: boolean
  pathway_code?: string | null
  teacher_name: string | null
  is_taking: boolean
  exemption_reason: string | null
  latest_score: number | null
  latest_max_score: number | null
  latest_grade: string | null
  latest_assessment: string | null
}

export interface StudentPathwayOut {
  academic_year_id: string
  pathway_code: 'stem' | 'social_sciences' | 'arts_sports' | string
  pathway_label: string
  core_subject_ids: string[]
  elective_subject_ids: string[]
  total_selected_subjects: number
  notes: string | null
  updated_at: string | null
}

export interface SeniorPathwayTrackOut {
  code: 'stem' | 'social_sciences' | 'arts_sports' | string
  name: string
  description: string
  recommended_electives: number
  subjects: Array<{
    id: string
    name: string
    code: string
    category: string
    pathway_code?: string | null
    is_active: boolean
  }>
}

export interface SeniorPathwaysCatalogOut {
  curriculum_preset: string
  curriculum_label: string
  is_legacy_844: boolean
  final_cohort_year: number | null
  curriculum_notice: string
  core_subjects: Array<{
    id: string
    name: string
    code: string
    category: string
    pathway_code?: string | null
    is_active: boolean
  }>
  pathways: SeniorPathwayTrackOut[]
}

export interface GuardianConsentOut {
  purpose:
    | 'data_processing'
    | 'medical_care'
    | 'photography_media'
    | 'whatsapp_notifications'
    | 'third_party_assessments'
  label: string
  description: string
  granted: boolean
  guardian_name: string | null
  consented_at: string | null
  withdrawn_at: string | null
  notes: string | null
}

export interface MedicalAccessLogOut {
  id: string
  student_id: string
  actor_name: string
  actor_role: string
  actor_department: string | null
  action: string
  resource: string
  notes: string | null
  created_at: string
}

export interface DataRetentionPolicyOut {
  academic_records_years: number
  medical_records_years: number
  discipline_records_years: number
  finance_records_years: number
  admissions_inquiries_years: number
  inactive_guardian_years: number
  dpo_name: string | null
  dpo_email: string | null
  odpc_registration_number: string | null
  child_data_safeguards_note: string | null
  last_reviewed_at: string | null
}

export interface StudentScoreOut {
  id: string
  subject_id: string
  subject_name: string
  subject_code: string
  term_id: string
  term_name: string
  assessment_name: string
  score: number
  max_score: number
  percentage: number
  grade_label: string
  remarks: string | null
  recorded_by_name: string | null
  created_at: string
}

export interface StudentMessageOut {
  id: string
  student_id: string
  sender_user_id: string
  sender_name: string
  sender_role: string
  recipient_name: string | null
  subject: string | null
  body: string
  created_at: string
}

export interface StudentActivityItemOut {
  id: string
  kind: 'grade' | 'discipline' | 'clinic' | 'attendance' | 'message' | string
  title: string
  detail: string
  badge: string | null
  occurred_at: string
}

export interface StudentDossierOut {
  id: string
  admission_number: string
  kemis_upi?: string | null
  nemis_upi: string | null
  birth_certificate_number?: string | null
  knec_assessment_number?: string | null
  first_name: string
  middle_name: string | null
  last_name: string
  full_name: string
  date_of_birth: string | null
  gender: Gender
  admission_date: string
  status: StudentStatus
  graduation_year?: number | null
  graduation_status?: string | null
  boarding_status: BoardingStatus
  nationality?: string
  county_of_birth?: string | null
  sub_county_of_birth?: string | null
  orphan_status?: string | null
  religion?: string | null
  home_address: string | null
  previous_school: string | null
  photo_url: string | null
  notes: string | null
  has_portal_account: boolean
  portal_email: string | null
  subject_selection_mode?: 'all_with_exemptions' | 'pathway_electives'
  senior_pathway?: StudentPathwayOut | null
  class_teacher: ClassTeacherOut | null
  enrollments: EnrollmentOut[]
  guardians: GuardianLinkOut[]
  subjects: StudentSubjectStatusOut[]
  scores: StudentScoreOut[]
  messages: StudentMessageOut[]
  activity_feed: StudentActivityItemOut[]
  medical_profile: MedicalProfileOut | null
  clinic_visits: ClinicVisitOut[]
  discipline_records: DisciplineRecordOut[]
  attendance_summary: AttendanceSummaryOut
  recent_attendance: AttendanceRecordOut[]
}

export interface NotificationOut {
  id: string
  recipient_user_id: string
  channel: string
  category: string
  title: string
  body: string
  metadata_json: Record<string, unknown>
  is_read: boolean
  read_at: string | null
  delivery_status: string
  created_at: string
}

export interface NotificationFeedOut {
  unread_count: number
  items: NotificationOut[]
}

export interface TimetableSlotOut {
  id: string
  term_id: string
  term_name: string
  stream_subject_id: string
  stream_id: string
  stream_label: string
  subject_id: string
  subject_name: string
  subject_code: string
  teacher_membership_id: string | null
  teacher_name: string | null
  teacher_staff_number: string | null
  day_of_week: number
  start_time: string
  end_time: string
  room: string | null
  notes: string | null
}

export interface PeriodBlockOut {
  period_number: number
  kind: 'lesson' | 'break' | 'lunch' | string
  label: string
  start_time: string
  end_time: string
}

export interface TimetableGenerateResult {
  generation_id: string
  term_id: string
  slots_created: number
  unplaced_lessons: number
  streams_scheduled: number
  distinct_from_previous: boolean
  repetitive_day_pairs: number
  same_slot_consecutive_days: number
  schedule_blocks: PeriodBlockOut[]
  slots: TimetableSlotOut[]
}

export type TeacherAttendanceStatus = 'present' | 'late' | 'absent' | 'on_leave'
export type LessonCheckinStatus = 'taught' | 'missed' | 'substituted' | 'cancelled'

export interface TeacherDailyAttendanceOut {
  id: string
  teacher_membership_id: string
  teacher_name: string
  teacher_email: string
  teacher_staff_number: string | null
  attendance_date: string
  status: TeacherAttendanceStatus
  check_in_time: string | null
  check_out_time: string | null
  remarks: string | null
}

export interface DailyLessonStatusOut {
  timetable_slot_id: string
  lesson_date: string
  day_of_week: number
  start_time: string
  end_time: string
  room: string | null
  stream_label: string
  subject_name: string
  subject_code: string
  teacher_membership_id: string | null
  teacher_name: string | null
  teacher_staff_number: string | null
  checkin_id: string | null
  checkin_status: LessonCheckinStatus | null
  checked_in_at: string | null
  substitute_teacher_name: string | null
  notes: string | null
}

export interface ReminderDispatchSummary {
  slots_checked: number
  reminders_sent: number
  notifications_created: number
  lead_minutes: number
}

export interface GradeDistributionItem {
  grade_id: string
  grade_name: string
  grade_code: string
  stream_count: number
  student_count: number
}

export interface AttendancePulse {
  present: number
  absent: number
  late: number
  excused: number
  total_marked: number
  rate_percent: number
}

export interface TeacherAttendancePulse {
  present: number
  late: number
  absent: number
  on_leave: number
  total_teachers: number
}

export interface TodayLessonPreview {
  slot_id: string
  start_time: string
  end_time: string
  subject_name: string
  subject_code: string
  stream_label: string
  teacher_name: string | null
  room: string | null
}

export interface RecentStudentPreview {
  id: string
  admission_number: string
  full_name: string
  boarding_status: string
  stream_label: string | null
}

export interface SchoolOverviewOut {
  school: SchoolOut
  role: SchoolRole
  active_year_name: string | null
  active_term_name: string | null
  is_school_day?: boolean
  calendar_status_label?: string
  missing_roll_call_streams_count?: number
  pending_leave_requests_count?: number
  pending_fee_adjustments_count?: number
  total_students: number
  day_students: number
  boarding_students: number
  total_teachers: number
  total_members: number
  total_streams: number
  total_subjects: number
  pending_discipline_count: number
  open_attendance_flags_count?: number
  unread_notifications_count: number
  grade_distribution: GradeDistributionItem[]
  student_attendance_today: AttendancePulse
  teacher_attendance_today: TeacherAttendancePulse
  today_lessons: TodayLessonPreview[]
  recent_students: RecentStudentPreview[]
}

export type ContentVisibility = 'school_private' | 'saas_shared'
export type ResourceType =
  | 'study_note'
  | 'video_lesson'
  | 'past_paper'
  | 'marking_scheme'
  | 'assignment'
export type CatAssessmentType = 'topical_quiz' | 'cat' | 'assignment'
export type QuestionType = 'mcq' | 'short_answer'
export type SubmissionStatus = 'graded' | 'pending_manual_review'

export interface LearningResourceOut {
  id: string
  school_id: string | null
  visibility: ContentVisibility
  curriculum_preset: string
  grade_level_id: string | null
  grade_code: string | null
  subject_id: string | null
  subject_code: string
  subject_name: string
  syllabus_topic_id: string | null
  topic_title: string | null
  resource_type: ResourceType
  title: string
  summary: string | null
  content_markdown: string | null
  external_url: string | null
  exam_year: number | null
  is_published: boolean
  created_by_name: string | null
  created_at: string
}

export interface QuestionOption {
  key: string
  text: string
}

export interface CoveredTopicTag {
  id?: string | null
  title: string
  strand_code?: string | null
}

export interface CatQuestionOut {
  id: string
  question_order: number
  question_type: QuestionType
  prompt: string
  options: QuestionOption[]
  correct_option: string | null
  explanation: string | null
  marks: number
  difficulty_level?: 'easy' | 'medium' | 'hard' | string
  bloom_level?: string | null
  topic_tag: string | null
}

export interface CatAssessmentSummaryOut {
  id: string
  school_id: string | null
  visibility: ContentVisibility
  curriculum_preset: string
  grade_code: string | null
  subject_id: string | null
  subject_code: string
  subject_name: string
  topic_title: string | null
  title: string
  paper_code: string | null
  department_name: string | null
  exam_date: string | null
  instructions: string | null
  google_doc_url: string | null
  attachment_name: string | null
  has_attachment: boolean
  has_marking_scheme: boolean
  assessment_type: CatAssessmentType
  difficulty_level?: 'easy' | 'medium' | 'hard' | 'mixed' | string
  covered_topics?: CoveredTopicTag[]
  duration_minutes: number
  total_marks: number
  question_count: number
  sync_to_gradebook: boolean
  is_published: boolean
  created_by_name: string | null
  created_at: string
}

export interface CatAssessmentDetailOut extends CatAssessmentSummaryOut {
  attachment_data_url: string | null
  marking_scheme_markdown: string | null
  questions: CatQuestionOut[]
}

export interface CatSubmissionAnswerEntry {
  question_type: string
  prompt: string
  selected_option?: string | null
  correct_option?: string | null
  is_correct?: boolean
  text_answer?: string
  marks_awarded: number | null
  max_marks: number
  explanation?: string | null
  feedback?: string | null
  topic_tag?: string | null
}

export interface CatSubmissionOut {
  id: string
  assessment_id: string
  assessment_title: string
  subject_code: string
  subject_name: string
  topic_title: string | null
  student_id: string
  student_name: string
  student_admission_number: string
  submitted_by_name: string | null
  answers_json: Record<string, CatSubmissionAnswerEntry>
  auto_score: number
  manual_score: number
  total_score: number
  max_score: number
  percentage: number
  grade_label: string
  status: SubmissionStatus
  synced_to_gradebook: boolean
  submitted_at: string
}

export interface TopicMasteryItem {
  subject_code: string
  subject_name: string
  topic_label: string
  attempts_count: number
  average_percentage: number
  mastery_band: 'strong' | 'developing' | 'needs_revision' | string
}

export interface MasteryAnalyticsOut {
  student_id: string | null
  student_name: string | null
  total_submissions: number
  overall_average_percentage: number
  strong_topics: TopicMasteryItem[]
  developing_topics: TopicMasteryItem[]
  weak_topics: TopicMasteryItem[]
}

export type ExamCycleType = 'opener' | 'cat' | 'midterm' | 'endterm' | 'mock'

export interface GradeBand {
  grade: string
  min_score: number
  max_score: number
  points: number
  descriptor: string | null
  remark: string | null
}

export interface GradingSchemeOut {
  id: string
  name: string
  curriculum_preset: string
  is_default: boolean
  bands: GradeBand[]
}

export interface ExamCycleOut {
  id: string
  academic_year_id: string
  term_id: string
  term_name: string
  name: string
  exam_type: ExamCycleType
  weight_percent: number
  max_score: number
  exam_date: string | null
  is_published: boolean
  marks_count: number
  created_at: string
}

export interface MarksheetRowOut {
  student_id: string
  admission_number: string
  full_name: string
  photo_url: string | null
  gender: string
  boarding_status: string
  raw_score: number | null
  max_score: number
  percentage: number | null
  grade_label: string | null
  points: number | null
  is_absent: boolean
  remarks: string | null
}

export interface MarksheetSummaryOut {
  total_eligible: number
  entered_count: number
  absent_count: number
  mean_percentage: number | null
  mean_points: number | null
  mean_grade: string | null
  highest_percentage: number | null
  lowest_percentage: number | null
  grade_distribution: Record<string, number>
}

export interface MarksheetOut {
  exam_cycle: ExamCycleOut
  stream_id: string
  stream_label: string
  subject_id: string
  subject_code: string
  subject_name: string
  teacher_name: string | null
  teacher_staff_number: string | null
  excluded_exempt_count: number
  grading_scheme: GradingSchemeOut
  rows: MarksheetRowOut[]
  summary: MarksheetSummaryOut
}

export interface MeritListRowOut {
  student_id: string
  admission_number: string
  full_name: string
  photo_url: string | null
  gender: string
  boarding_status: string
  stream_id: string
  stream_label: string
  subjects_done: number
  total_marks: number
  mean_percentage: number
  mean_points: number
  mean_grade: string
  stream_rank: number
  overall_rank: number
  previous_mean_points: number | null
  deviation: number | null
}

export interface MeritListOut {
  term_id: string
  term_name: string
  academic_year_name: string
  mode: 'single_exam' | 'weighted_term' | string
  exam_title: string
  compare_exam_title: string | null
  weights_summary: string
  total_students: number
  class_mean_percentage: number | null
  class_mean_points: number | null
  class_mean_grade: string | null
  class_deviation: number | null
  grading_scheme: GradingSchemeOut
  rows: MeritListRowOut[]
}

export interface SubjectAnalysisItemOut {
  subject_id: string
  subject_code: string
  subject_name: string
  teacher_name: string | null
  teacher_staff_number: string | null
  entry_count: number
  absent_count: number
  mean_percentage: number
  mean_points: number
  mean_grade: string
  highest_percentage: number
  lowest_percentage: number
  previous_mean_points: number | null
  deviation: number | null
  grade_distribution: Record<string, number>
}

export interface SubjectAnalysisOut {
  term_id: string
  term_name: string
  exam_title: string
  compare_exam_title: string | null
  grading_scheme: GradingSchemeOut
  subjects: SubjectAnalysisItemOut[]
}

export interface ReportCardExamColumn {
  exam_cycle_id: string
  name: string
  weight_percent: number
  max_score: number
}

export interface ReportCardSubjectRow {
  subject_id: string
  subject_code: string
  subject_name: string
  teacher_name: string | null
  exam_percentages: Record<string, number | null>
  weighted_percentage: number | null
  grade_label: string | null
  points: number | null
  remark: string | null
}

export interface StudentReportCardOut {
  school_name: string
  school_motto_or_county: string | null
  curriculum_preset: string
  academic_year_name: string
  term_id: string
  term_name: string
  student_id: string
  admission_number: string
  nemis_upi: string | null
  full_name: string
  photo_url: string | null
  gender: string
  boarding_status: string
  stream_label: string | null
  class_teacher_name: string | null
  exam_columns: ReportCardExamColumn[]
  subjects: ReportCardSubjectRow[]
  subjects_done: number
  total_marks: number
  mean_percentage: number | null
  mean_points: number | null
  mean_grade: string | null
  previous_mean_points: number | null
  deviation: number | null
  stream_rank: number | null
  stream_size: number
  overall_rank: number | null
  overall_size: number
  attendance: {
    days_recorded: number
    present_days: number
    late_days: number
    absent_days: number
    excused_days: number
  }
  discipline: {
    commendations: number
    incidents: number
  }
  class_teacher_remark: string | null
  principal_remark: string | null
  competencies: Record<string, string>
  grading_scheme: GradingSchemeOut
  generated_at: string
}

export interface AttendanceFlagOut {
  id: string
  student_id: string
  student_name: string
  admission_number: string
  stream_id: string
  stream_label: string
  attendance_date: string
  flag_type: 'unexcused_absence' | 'consecutive_absence'
  severity: 'medium' | 'high'
  consecutive_days: number
  status: 'open' | 'acknowledged' | 'resolved'
  parent_notified: boolean
  whatsapp_status: string | null
  resolved_by_name: string | null
  resolved_at: string | null
  resolution_notes: string | null
  created_at: string
}

export interface WhatsAppLogOut {
  id: string
  recipient_user_id: string | null
  recipient_phone: string
  category: string
  message_body: string
  provider_mode: string
  external_message_id: string | null
  delivery_status: 'delivered' | 'queued' | 'failed'
  error_detail: string | null
  created_at: string
}

export type LifecycleEventType =
  | 'transfer_in'
  | 'transfer_out'
  | 'class_repeat'
  | 'graduation'
  | 'reinstatement'

export interface LifecycleEventOut {
  id: string
  student_id: string
  event_type: LifecycleEventType
  event_date: string
  from_stream_label: string | null
  to_stream_label: string | null
  external_school_name: string | null
  clearance_reference: string | null
  reason: string | null
  recorded_by_name: string | null
  created_at: string
}

export interface BoardingHouseOut {
  id: string
  name: string
  gender_restriction: 'male' | 'female' | 'mixed' | string
  capacity: number
  occupied_beds: number
  patron_or_matron: string | null
  is_active: boolean
}

export interface BoardingAssignmentOut {
  id: string
  student_id: string
  house_id: string
  house_name: string
  patron_or_matron: string | null
  academic_year_id: string
  academic_year_name: string
  bed_number: string | null
  assigned_on: string
}

export interface ChecklistItemOut {
  id: string
  student_id: string
  boarding_type: string
  category: string
  item_name: string
  required_quantity: number
  status: 'pending' | 'submitted' | 'issued'
  notes: string | null
}

export interface ImmunizationOut {
  id: string
  student_id: string
  vaccine_name: string
  dose_label: string | null
  administered_date: string
  next_due_date: string | null
  provider_or_clinic: string | null
  notes: string | null
  recorded_by_name: string | null
  created_at: string
}

export type StaffCategory = 'teaching' | 'non_teaching'
export type TscEmploymentTerms = 'pnp' | 'internship' | 'bom' | 'contract'
export type LeaveType =
  | 'annual'
  | 'sick'
  | 'maternity'
  | 'paternity'
  | 'compassionate'
  | 'study'
  | 'special'
  | 'other'
export type LeaveStatus = 'pending' | 'approved' | 'rejected' | 'cancelled'
export type DutyRotaType =
  | 'teacher_on_duty'
  | 'non_teaching_shift'
  | 'boarding_duty'
  | 'gate_duty'

export interface StaffProfileOut {
  membership_id: string
  user_id: string
  full_name: string
  email: string
  phone: string | null
  role: SchoolRole
  staff_number: string | null
  department: string | null
  staff_category: StaffCategory
  designation: string | null
  tsc_number: string | null
  tsc_employment_terms: TscEmploymentTerms | string | null
  job_group: string | null
  qualification: string | null
  tpad_status: string | null
  national_id_number: string | null
  kra_pin: string | null
  date_hired: string | null
  insurance_provider: string | null
  insurance_policy_number: string | null
  next_of_kin_name: string | null
  next_of_kin_phone: string | null
  notes: string | null
  assigned_subjects_count: number
  is_active: boolean
}

export interface LeaveRequestOut {
  id: string
  membership_id: string
  staff_name: string
  staff_number: string | null
  role: string
  department: string | null
  leave_type: LeaveType
  start_date: string
  end_date: string
  days_requested: number
  reason: string
  status: LeaveStatus
  reviewed_by_name: string | null
  reviewed_at: string | null
  review_notes: string | null
  created_at: string
}

export interface DutyRotaOut {
  id: string
  membership_id: string
  staff_name: string
  staff_number: string | null
  role: string
  department: string | null
  rota_type: DutyRotaType
  week_start_date: string
  week_end_date: string
  shift_label: string
  area_or_station: string | null
  notes: string | null
  assigned_by_name: string | null
  created_at: string
}

export type TransportTripMode = 'two_way' | 'morning_only' | 'evening_only'

export interface TransportStopOut {
  id: string
  route_id: string
  name: string
  landmark: string | null
  stop_order: number
  latitude: number
  longitude: number
  pickup_time: string | null
  dropoff_time: string | null
  zone_fee_override: number | null
  assigned_students_count: number
}

export interface TransportRouteOut {
  id: string
  name: string
  code: string
  zone_label: string | null
  vehicle_reg: string | null
  driver_name: string | null
  driver_phone: string | null
  attendant_name: string | null
  capacity: number
  termly_fee_two_way: number
  termly_fee_one_way: number
  departure_time: string | null
  return_time: string | null
  color_hex: string
  is_active: boolean
  notes: string | null
  assigned_students_count: number
  stops: TransportStopOut[]
}

export interface StudentTransportOut {
  id: string
  student_id: string
  student_name: string
  admission_number: string
  academic_year_id: string
  academic_year_name: string
  route_id: string
  route_name: string
  route_code: string
  vehicle_reg: string | null
  driver_name: string | null
  driver_phone: string | null
  stop_id: string | null
  stop_name: string | null
  stop_landmark: string | null
  stop_latitude: number | null
  stop_longitude: number | null
  pickup_time: string | null
  dropoff_time: string | null
  trip_mode: TransportTripMode
  agreed_termly_fee: number
  pickup_notes: string | null
  is_active: boolean
}

export type MpesaMode = 'sandbox_mock' | 'daraja_sandbox' | 'daraja_live'
export type MpesaChannelType = 'paybill' | 'till'
export type PaymentChannel =
  | 'mpesa_paybill'
  | 'mpesa_till'
  | 'bank_transfer'
  | 'visa_card'
  | 'cash'
  | 'cheque'
export type InvoiceStatus = 'unpaid' | 'partial' | 'paid' | 'overdue' | 'extended'
export type InstallmentStatus = 'pending' | 'partial' | 'paid' | 'overdue' | 'extended'
export type PaymentStatus = 'pending' | 'completed' | 'unmatched' | 'failed' | 'reversed'

export interface PaymentConfigOut {
  mpesa_enabled: boolean
  mpesa_mode: MpesaMode
  mpesa_channel_type: MpesaChannelType
  mpesa_shortcode: string | null
  mpesa_till_number: string | null
  mpesa_account_prefix: string | null
  mpesa_callback_url: string | null
  has_mpesa_credentials: boolean
  bank_enabled: boolean
  bank_name: string | null
  bank_branch: string | null
  bank_account_name: string | null
  bank_account_number: string | null
  bank_paybill_or_swift: string | null
  visa_enabled: boolean
  visa_mode: string
  visa_merchant_id: string | null
  has_visa_credentials: boolean
}

export interface FeeVoteHeadItem {
  vote_head: string
  amount: number
  category: 'tuition' | 'boarding' | 'activity' | 'exam' | 'transport' | 'other' | string
}

export interface FeeStructureOut {
  id: string
  academic_year_id: string
  term_id: string
  term_name: string
  grade_level_id: string | null
  grade_name: string | null
  name: string
  boarding_status: 'all' | 'day' | 'boarding' | string
  items: FeeVoteHeadItem[]
  total_amount: number
  due_date: string | null
  is_active: boolean
}

export interface FeeInstallmentOut {
  id: string
  invoice_id: string
  installment_number: number
  label: string
  amount_due: number
  amount_paid: number
  due_date: string
  extended_due_date: string | null
  status: InstallmentStatus
  notes: string | null
}

export interface StudentFeeInvoiceOut {
  id: string
  student_id: string
  student_name: string
  admission_number: string
  boarding_status: string
  stream_label: string | null
  academic_year_id: string
  term_id: string
  term_name: string
  invoice_number: string
  tuition_and_core_amount: number
  boarding_amount: number
  transport_amount: number
  other_charges_amount: number
  discount_amount: number
  total_billed: number
  total_paid: number
  balance: number
  due_date: string | null
  extended_due_date: string | null
  extension_reason: string | null
  status: InvoiceStatus
  line_items: Array<{ vote_head: string; category: string; amount: number }>
  installments: FeeInstallmentOut[]
  created_at: string
}

export interface FeePaymentOut {
  id: string
  student_id: string | null
  student_name: string | null
  admission_number: string | null
  invoice_id: string | null
  invoice_number: string | null
  receipt_number: string
  channel: PaymentChannel
  amount: number
  currency: string
  external_reference: string | null
  checkout_request_id: string | null
  payer_name: string | null
  payer_phone: string | null
  account_reference: string | null
  status: PaymentStatus
  paid_at: string
  notes: string | null
}

export interface FeeLedgerEntryOut {
  id: string
  entry_type: string
  description: string
  debit_amount: number
  credit_amount: number
  running_balance: number
  occurred_at: string
}

export interface StudentFinancialStatementOut {
  student_id: string
  student_name: string
  admission_number: string
  boarding_status: string
  total_billed: number
  total_paid: number
  total_balance: number
  invoices: StudentFeeInvoiceOut[]
  payments: FeePaymentOut[]
  ledger: FeeLedgerEntryOut[]
  payment_instructions: PaymentConfigOut
}

export interface FinanceSummaryOut {
  total_billed: number
  total_collected: number
  total_arrears: number
  collection_rate_percent: number
  invoices_count: number
  overdue_count: number
  extended_count: number
  unmatched_payments_count: number
  by_channel: Record<string, number>
}

export interface GenerateTermInvoicesResult {
  invoices_created: number
  skipped_existing: number
  total_billed_amount: number
  transport_included_count: number
}

export type FoodCategory =
  | 'grains_cereals'
  | 'legumes_proteins'
  | 'vegetables_fruits'
  | 'dairy'
  | 'oils_spices'
  | 'fuel_utilities'
  | 'other'
export type StockTransactionType = 'stock_in' | 'stock_out' | 'wastage' | 'adjustment'
export type MealSlot = 'breakfast' | 'mid_morning' | 'lunch' | 'supper'

export interface FoodBudgetOut {
  id: string
  term_id: string | null
  term_name: string | null
  title: string
  allocated_amount: number
  spent_amount: number
  remaining_amount: number
  utilization_percent: number
  start_date: string | null
  end_date: string | null
  notes: string | null
  is_active: boolean
}

export interface FoodInventoryItemOut {
  id: string
  name: string
  category: FoodCategory
  unit: string
  current_stock: number
  reorder_level: number
  is_low_stock: boolean
  average_unit_cost: number
  estimated_stock_value: number
  notes: string | null
}

export interface FoodStockTransactionOut {
  id: string
  item_id: string
  item_name: string
  item_unit: string
  budget_id: string | null
  budget_title: string | null
  transaction_type: StockTransactionType
  quantity: number
  unit_cost: number
  total_cost: number
  supplier_name: string | null
  delivery_note_ref: string | null
  transaction_date: string
  notes: string | null
  recorded_by_name: string | null
  created_at: string
}

export interface MealTimetableOut {
  id: string
  day_of_week: number
  meal_slot: MealSlot
  audience: string
  menu_description: string
  serving_time: string | null
  notes: string | null
}

export type EventCategory =
  | 'sports'
  | 'music_drama'
  | 'clubs_societies'
  | 'science_congress'
  | 'scouting'
  | 'other'
export type CompetitionLevel =
  | 'school'
  | 'sub_county'
  | 'county'
  | 'regional'
  | 'national'
  | 'feasssa'
export type EventStatus = 'upcoming' | 'ongoing' | 'completed' | 'cancelled'
export type KitCategory =
  | 'jersey_uniform'
  | 'ball'
  | 'footwear'
  | 'protective_gear'
  | 'equipment'
  | 'other'
export type KitIssueStatus = 'issued' | 'partially_returned' | 'returned' | 'lost_damaged'

export interface CoCurricularParticipantOut {
  id: string
  event_id: string
  student_id: string
  student_name: string
  admission_number: string
  nemis_upi: string | null
  role_or_position: string | null
  attendance_status: string
  award_or_remark: string | null
}

export interface CoCurricularEventOut {
  id: string
  title: string
  category: EventCategory
  sport_or_club: string | null
  competition_level: CompetitionLevel
  event_date: string
  end_date: string | null
  start_time: string | null
  venue: string | null
  patron_or_coach: string | null
  status: EventStatus
  results_summary: string | null
  notes: string | null
  participants: CoCurricularParticipantOut[]
  created_at: string
}

export interface SportsKitItemOut {
  id: string
  item_code: string
  name: string
  category: KitCategory
  sport_name: string | null
  size_or_spec: string | null
  total_quantity: number
  available_quantity: number
  issued_quantity: number
  condition: string
  storage_location: string | null
  notes: string | null
}

export interface SportsKitIssueOut {
  id: string
  kit_item_id: string
  kit_item_code: string
  kit_item_name: string
  student_id: string | null
  issued_to_label: string
  quantity_issued: number
  quantity_returned: number
  issued_date: string
  expected_return_date: string | null
  returned_date: string | null
  return_condition: string | null
  status: KitIssueStatus
  issued_by_name: string | null
  notes: string | null
}

export type ComplaintCategory =
  | 'workplace_conduct'
  | 'harassment'
  | 'safety'
  | 'finance_integrity'
  | 'academic_malpractice'
  | 'other'
export type ComplaintRecipient = 'principal' | 'bom_chair'
export type ComplaintStatus = 'submitted' | 'under_review' | 'resolved' | 'dismissed'
export type SupportCategory =
  | 'fees_billing'
  | 'transport'
  | 'academics'
  | 'portal_access'
  | 'boarding_catering'
  | 'general'
export type SupportPriority = 'low' | 'normal' | 'high' | 'urgent'
export type SupportStatus = 'open' | 'in_progress' | 'resolved' | 'closed'
export type BroadcastAudience =
  | 'all_parents'
  | 'stream_parents'
  | 'all_staff'
  | 'teaching_staff'
  | 'non_teaching_staff'

export interface ComplaintEvidenceOut {
  id: string
  complaint_id: string
  original_filename: string
  content_type: string
  file_size_bytes: number
  created_at: string
}

export interface StaffComplaintOut {
  id: string
  reference_code: string
  recipient_role: ComplaintRecipient
  submitted_by_user_id: string
  submitted_by_name: string
  submitted_by_role: string | null
  category: ComplaintCategory
  subject: string
  incident_date: string | null
  details: string
  people_involved: string[]
  witnesses: string[]
  status: ComplaintStatus
  headmaster_notes: string | null
  reviewed_by_name: string | null
  reviewed_at: string | null
  evidence_files: ComplaintEvidenceOut[]
  created_at: string
}

export interface SupportTicketMessageOut {
  id: string
  sender_user_id: string
  sender_name: string
  sender_role: string
  body: string
  created_at: string
}

export interface SupportTicketOut {
  id: string
  ticket_number: string
  submitted_by_user_id: string
  submitted_by_name: string
  submitter_role: string
  category: SupportCategory
  priority: SupportPriority
  subject: string
  description: string
  status: SupportStatus
  resolved_at: string | null
  messages: SupportTicketMessageOut[]
  created_at: string
}

export interface WhatsAppBroadcastOut {
  id: string
  title: string
  category: string
  audience: BroadcastAudience
  stream_id: string | null
  message_body: string
  recipient_count: number
  delivered_count: number
  sent_by_name: string | null
  created_at: string
}

export type SiteTemplateKey = 'modern_orange' | 'classic_academy' | 'cbc_vibrant'
export type InquiryStatus = 'new' | 'contacted' | 'enrolled' | 'archived'

export interface CustomPublicRoute {
  slug: string
  title: string
  nav_label: string
  body_markdown: string
  show_live_events: boolean
  show_live_academics: boolean
  show_inquiry_form: boolean
}

export interface SiteSettingsOut {
  school_id: string
  school_name: string
  school_slug: string
  curriculum_preset: string
  template_key: SiteTemplateKey
  is_published: boolean
  tagline: string | null
  hero_headline: string | null
  hero_subheadline: string | null
  about_text: string | null
  mission_text: string | null
  vision_text: string | null
  admissions_info: string | null
  contact_email: string | null
  contact_phone: string | null
  physical_address: string | null
  accent_color: string
  custom_routes: CustomPublicRoute[]
}

export interface PublicEventPreview {
  title: string
  category: string
  event_date: string
  venue: string | null
  competition_level: string
}

export interface PublicSchoolSiteOut extends SiteSettingsOut {
  grade_levels: string[]
  subjects: string[]
  upcoming_events: PublicEventPreview[]
}

export interface AdmissionsInquiryOut {
  id: string
  parent_name: string
  parent_phone: string
  parent_email: string | null
  learner_name: string
  target_grade: string | null
  boarding_preference: string
  message: string | null
  status: InquiryStatus
  created_at: string
}

export interface SystemAuditLogOut {
  id: string
  actor_name: string | null
  action: string
  resource_type: string
  resource_id: string | null
  details_json: Record<string, unknown>
  created_at: string
}

export type FeeAdjustmentType = 'waiver' | 'reversal'
export type FeeAdjustmentStatus = 'pending' | 'approved' | 'rejected'

export interface FeeAdjustmentRequestOut {
  id: string
  request_type: FeeAdjustmentType
  student_id: string
  student_name: string
  admission_number: string
  invoice_id: string | null
  invoice_number: string | null
  payment_id: string | null
  receipt_number: string | null
  amount: number
  reason: string
  status: FeeAdjustmentStatus
  requested_by_name: string | null
  reviewed_by_name: string | null
  reviewed_at: string | null
  review_notes: string | null
  created_at: string
}

export type FoodStockRequestStatus = 'pending' | 'issued' | 'rejected'

export interface FoodStockRequestOut {
  id: string
  item_id: string
  item_name: string
  item_unit: string
  current_stock: number
  quantity_requested: number
  purpose: string
  needed_date: string
  status: FoodStockRequestStatus
  requested_by_name: string | null
  fulfilled_by_name: string | null
  fulfilled_at: string | null
  notes: string | null
  created_at: string
}

export interface BoardingExeatOut {
  id: string
  student_id: string
  student_name: string
  admission_number: string
  house_name: string | null
  reason: string
  destination: string | null
  departure_at: string
  expected_return_at: string
  actual_return_at: string | null
  escort_name: string | null
  escort_phone: string | null
  status: 'pending' | 'approved' | 'checked_out' | 'returned' | 'overdue'
  approved_by_name: string | null
  notes: string | null
  created_at: string
}
