import {
  BookOpen,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Plus,
  Printer,
  Search,
  Trash2,
  Video,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  CatAssessmentDetailOut,
  CatAssessmentSummaryOut,
  CatAssessmentType,
  ContentVisibility,
  GradeLevelOut,
  LearningResourceOut,
  QuestionType,
  ResourceType,
  SubjectOut,
  SyllabusTopicOut,
} from '../../lib/types'
import { GoogleDocsStudioModal } from './GoogleDocsStudioModal'
import { KnecPrintablePaperModal } from './KnecPrintablePaperModal'

type TabKey = 'exams_cats' | 'notes_papers'
type DifficultyLevel = 'easy' | 'medium' | 'hard' | 'mixed'

interface DraftQuestion {
  question_type: QuestionType
  prompt: string
  optA: string
  optB: string
  optC: string
  optD: string
  correct_option: string
  explanation: string
  marks: number
  difficulty_level: 'easy' | 'medium' | 'hard'
  bloom_level: string
}

const EMPTY_QUESTION: DraftQuestion = {
  question_type: 'short_answer',
  prompt: '',
  optA: '',
  optB: '',
  optC: '',
  optD: '',
  correct_option: 'A',
  explanation: '',
  marks: 2,
  difficulty_level: 'medium',
  bloom_level: 'apply',
}

const DIFFICULTY_BADGE: Record<string, { label: string; className: string }> = {
  easy: { label: 'Easy', className: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  medium: { label: 'Medium', className: 'bg-amber-50 text-amber-800 border-amber-200' },
  hard: { label: 'Hard', className: 'bg-rose-50 text-rose-700 border-rose-200' },
  mixed: { label: 'Mixed Level', className: 'bg-violet-50 text-violet-700 border-violet-200' },
}

const RESOURCE_META: Record<ResourceType, { label: string; color: string }> = {
  study_note: { label: 'Study Note', color: 'bg-orange-50 text-orange-800 border-orange-200' },
  video_lesson: { label: 'Video Lesson', color: 'bg-sky-50 text-sky-800 border-sky-200' },
  past_paper: { label: 'Past Paper', color: 'bg-violet-50 text-violet-800 border-violet-200' },
  marking_scheme: {
    label: 'Marking Scheme',
    color: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  },
  assignment: { label: 'Assignment', color: 'bg-amber-50 text-amber-800 border-amber-200' },
}

export function LearningPage() {
  const { activeMembership, activeSchoolId } = useAuth()
  const isStaff = activeMembership?.role !== 'guardian'
  const schoolName = activeMembership?.school_name ?? 'SmartSkuli School'

  const [tab, setTab] = useState<TabKey>(isStaff ? 'exams_cats' : 'notes_papers')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [subjects, setSubjects] = useState<SubjectOut[]>([])
  const [grades, setGrades] = useState<GradeLevelOut[]>([])
  const [syllabusTopics, setSyllabusTopics] = useState<SyllabusTopicOut[]>([])
  const [assessments, setAssessments] = useState<CatAssessmentSummaryOut[]>([])
  const [resources, setResources] = useState<LearningResourceOut[]>([])

  // Filters
  const [searchQ, setSearchQ] = useState('')
  const [subjectFilter, setSubjectFilter] = useState('')
  const [visibilityFilter, setVisibilityFilter] = useState<'' | ContentVisibility>('')
  const [resourceTypeFilter, setResourceTypeFilter] = useState<'' | ResourceType>('')

  // Modals: Google Docs Exam Studio & KNEC Printable Paper
  const [studioAssessment, setStudioAssessment] = useState<CatAssessmentDetailOut | null>(null)
  const [studioOpen, setStudioOpen] = useState(false)
  const [printablePaper, setPrintablePaper] = useState<{
    detail: CatAssessmentDetailOut
    mode: 'paper' | 'marking_scheme'
  } | null>(null)
  const [activeNote, setActiveNote] = useState<LearningResourceOut | null>(null)

  // Create CAT / Exam Form
  const [showCreateCat, setShowCreateCat] = useState(false)
  const [catTitle, setCatTitle] = useState('')
  const [catSubjectId, setCatSubjectId] = useState('')
  const [catGradeId, setCatGradeId] = useState('')
  const [catType, setCatType] = useState<CatAssessmentType>('cat')
  const [catPaperCode, setCatPaperCode] = useState('')
  const [catDepartment, setCatDepartment] = useState('')
  const [catExamDate, setCatExamDate] = useState('')
  const [catDuration, setCatDuration] = useState(60)
  const [catTotalMarks, setCatTotalMarks] = useState(50)
  const [catDifficulty, setCatDifficulty] = useState<DifficultyLevel>('medium')
  const [catSelectedTopicIds, setCatSelectedTopicIds] = useState<string[]>([])
  const [catCustomTopics, setCatCustomTopics] = useState('')
  const [catInstructions, setCatInstructions] = useState('')
  const [catGoogleDocUrl, setCatGoogleDocUrl] = useState('')
  const [catAttachmentName, setCatAttachmentName] = useState<string | null>(null)
  const [catAttachmentDataUrl, setCatAttachmentDataUrl] = useState<string | null>(null)
  const [catMarkingScheme, setCatMarkingScheme] = useState('')
  const [catQuestions, setCatQuestions] = useState<DraftQuestion[]>([])
  const [creatingCat, setCreatingCat] = useState(false)

  // Create Resource Form
  const [showCreateRes, setShowCreateRes] = useState(false)
  const [resTitle, setResTitle] = useState('')
  const [resSubjectId, setResSubjectId] = useState('')
  const [resGradeId, setResGradeId] = useState('')
  const [resType, setResType] = useState<ResourceType>('study_note')
  const [resSummary, setResSummary] = useState('')
  const [resContent, setResContent] = useState('')
  const [resUrl, setResUrl] = useState('')
  const [resExamYear, setResExamYear] = useState<string>('')
  const [creatingRes, setCreatingRes] = useState(false)

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const [assData, resData, subjData, gradeData, topicData] = await Promise.all([
        apiRequest<CatAssessmentSummaryOut[]>('/api/v1/learning/assessments', { requireSchool: true }),
        apiRequest<LearningResourceOut[]>('/api/v1/learning/resources', { requireSchool: true }),
        apiRequest<SubjectOut[]>('/api/v1/academics/subjects', { requireSchool: true }).catch(
          () => [],
        ),
        apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', {
          requireSchool: true,
        }).catch(() => []),
        apiRequest<SyllabusTopicOut[]>('/api/v1/academics/topics', {
          requireSchool: true,
        }).catch(() => []),
      ])
      setAssessments(assData)
      setResources(resData)
      setSubjects(subjData)
      setGrades(gradeData)
      setSyllabusTopics(topicData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load exams and study materials')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const filteredAssessments = useMemo(() => {
    return assessments.filter((a) => {
      if (subjectFilter && a.subject_code !== subjectFilter) return false
      if (visibilityFilter && a.visibility !== visibilityFilter) return false
      if (searchQ.trim()) {
        const q = searchQ.toLowerCase()
        const hay = `${a.title} ${a.subject_name} ${a.paper_code ?? ''} ${a.department_name ?? ''} ${a.topic_title ?? ''}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [assessments, subjectFilter, visibilityFilter, searchQ])

  const filteredResources = useMemo(() => {
    return resources.filter((r) => {
      if (subjectFilter && r.subject_code !== subjectFilter) return false
      if (visibilityFilter && r.visibility !== visibilityFilter) return false
      if (resourceTypeFilter && r.resource_type !== resourceTypeFilter) return false
      if (searchQ.trim()) {
        const q = searchQ.toLowerCase()
        const hay = `${r.title} ${r.summary ?? ''} ${r.subject_name} ${r.topic_title ?? ''}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [resources, subjectFilter, visibilityFilter, resourceTypeFilter, searchQ])

  const subjectOptions = useMemo(() => {
    const map = new Map<string, string>()
    subjects.forEach((s) => map.set(s.code, s.name))
    assessments.forEach((a) => map.set(a.subject_code, a.subject_name))
    resources.forEach((r) => map.set(r.subject_code, r.subject_name))
    return Array.from(map.entries()).sort((a, b) => a[1].localeCompare(b[1]))
  }, [subjects, assessments, resources])

  const matchingTopics = useMemo(() => {
    if (!catSubjectId) return []
    return syllabusTopics.filter(
      (t) => t.subject_id === catSubjectId && (!catGradeId || t.grade_level_id === catGradeId),
    )
  }, [syllabusTopics, catSubjectId, catGradeId])

  function toggleCoveredTopic(topicId: string) {
    setCatSelectedTopicIds((prev) =>
      prev.includes(topicId) ? prev.filter((id) => id !== topicId) : [...prev, topicId],
    )
  }

  function handleFileSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    if (file.size > 4 * 1024 * 1024) {
      setError('Uploaded exam paper must be 4MB or smaller.')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setCatAttachmentName(file.name)
        setCatAttachmentDataUrl(reader.result)
        setError(null)
      }
    }
    reader.readAsDataURL(file)
  }

  async function openAssessmentModal(
    assessmentId: string,
    target: 'studio' | 'paper' | 'marking_scheme',
  ) {
    setError(null)
    try {
      const detail = await apiRequest<CatAssessmentDetailOut>(
        `/api/v1/learning/assessments/${assessmentId}`,
        { requireSchool: true },
      )
      if (target === 'studio') {
        setStudioAssessment(detail)
        setStudioOpen(true)
      } else {
        setPrintablePaper({ detail, mode: target })
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open exam paper')
    }
  }

  async function handleDownloadUploadedPaper(assessmentId: string) {
    try {
      const detail = await apiRequest<CatAssessmentDetailOut>(
        `/api/v1/learning/assessments/${assessmentId}`,
        { requireSchool: true },
      )
      if (!detail.attachment_data_url) {
        setError('No uploaded file found on this paper.')
        return
      }
      const a = document.createElement('a')
      a.href = detail.attachment_data_url
      a.download = detail.attachment_name || `${detail.title}.pdf`
      a.click()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not download file')
    }
  }

  async function handleCreateCat(e: React.FormEvent) {
    e.preventDefault()
    if (!catSubjectId) {
      setError('Please select a subject.')
      return
    }
    const validQuestions = catQuestions
      .filter((q) => q.prompt.trim().length >= 3)
      .map((q) => ({
        question_type: q.question_type,
        prompt: q.prompt.trim(),
        options:
          q.question_type === 'mcq'
            ? [
                { key: 'A', text: q.optA.trim() },
                { key: 'B', text: q.optB.trim() },
                { key: 'C', text: q.optC.trim() },
                { key: 'D', text: q.optD.trim() },
              ].filter((o) => o.text.length > 0)
            : [],
        correct_option: q.question_type === 'mcq' ? q.correct_option : null,
        explanation: q.explanation.trim() || null,
        marks: q.marks,
        difficulty_level: q.difficulty_level,
        bloom_level: q.bloom_level || null,
      }))

    const customTopicTags = catCustomTopics
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .map((title) => ({ title }))

    if (!validQuestions.length && !catGoogleDocUrl.trim() && !catAttachmentDataUrl) {
      setError(
        'Provide at least one printable question, upload a PDF/DOCX/Image paper, or link a Google Doc.',
      )
      return
    }

    setCreatingCat(true)
    setError(null)
    try {
      await apiRequest('/api/v1/learning/assessments', {
        method: 'POST',
        requireSchool: true,
        body: {
          subject_id: catSubjectId,
          grade_level_id: catGradeId || null,
          title: catTitle.trim(),
          paper_code: catPaperCode.trim() || null,
          department_name: catDepartment.trim() || null,
          exam_date: catExamDate || null,
          instructions: catInstructions.trim() || null,
          google_doc_url: catGoogleDocUrl.trim() || null,
          attachment_name: catAttachmentName,
          attachment_data_url: catAttachmentDataUrl,
          marking_scheme_markdown: catMarkingScheme.trim() || null,
          assessment_type: catType,
          difficulty_level: catDifficulty,
          covered_topic_ids: catSelectedTopicIds,
          covered_topics: customTopicTags,
          duration_minutes: catDuration,
          total_marks: catTotalMarks,
          questions: validQuestions,
        },
      })
      setShowCreateCat(false)
      setCatTitle('')
      setCatPaperCode('')
      setCatDepartment('')
      setCatExamDate('')
      setCatDifficulty('medium')
      setCatSelectedTopicIds([])
      setCatCustomTopics('')
      setCatInstructions('')
      setCatGoogleDocUrl('')
      setCatAttachmentName(null)
      setCatAttachmentDataUrl(null)
      setCatMarkingScheme('')
      setCatQuestions([])
      setNotice('CAT / Exam paper saved and ready for printing or Google Docs editing.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create CAT/Exam paper')
    } finally {
      setCreatingCat(false)
    }
  }

  async function handleDeleteCat(id: string) {
    if (!window.confirm('Delete this school CAT/Exam paper?')) return
    try {
      await apiRequest(`/api/v1/learning/assessments/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      })
      setNotice('Exam paper deleted.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete exam paper')
    }
  }

  async function handleCreateResource(e: React.FormEvent) {
    e.preventDefault()
    if (!resSubjectId) {
      setError('Select a subject first.')
      return
    }
    setCreatingRes(true)
    setError(null)
    try {
      await apiRequest('/api/v1/learning/resources', {
        method: 'POST',
        requireSchool: true,
        body: {
          subject_id: resSubjectId,
          grade_level_id: resGradeId || null,
          resource_type: resType,
          title: resTitle.trim(),
          summary: resSummary.trim() || null,
          content_markdown: resContent.trim() || null,
          external_url: resUrl.trim() || null,
          exam_year: resExamYear ? Number(resExamYear) : null,
        },
      })
      setShowCreateRes(false)
      setResTitle('')
      setResSummary('')
      setResContent('')
      setResUrl('')
      setResExamYear('')
      setNotice('Study material published.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to publish study material')
    } finally {
      setCreatingRes(false)
    }
  }

  async function handleDeleteResource(id: string) {
    if (!window.confirm('Delete this study resource?')) return
    try {
      await apiRequest(`/api/v1/learning/resources/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      })
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete resource')
    }
  }

  return (
    <div className="space-y-6">
      {/* Header — No All-Caps Orange Eyebrow, No Sales Subtitle */}
      <div className="no-print flex flex-wrap items-center justify-between gap-4 border-b border-[#EBE5DD] pb-4">
        <h1 className="text-2xl font-bold tracking-tight text-[#1A1614]">
          {isStaff ? 'Exams & notes' : 'Notes & papers'}
        </h1>

        {isStaff && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setStudioAssessment(null)
                setStudioOpen(true)
              }}
              className="sk-btn-secondary"
            >
              <FileText className="size-4 text-[#5C534C]" />
              Google Docs
            </button>
            {tab === 'exams_cats' ? (
              <button
                type="button"
                onClick={() => setShowCreateCat((v) => !v)}
                className="sk-btn-primary"
              >
                <Plus className="size-4" />
                {showCreateCat ? 'Close form' : 'New paper'}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setShowCreateRes((v) => !v)}
                className="sk-btn-primary"
              >
                <Plus className="size-4" />
                {showCreateRes ? 'Close form' : 'Add study note'}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Alerts */}
      {error && (
        <div className="no-print rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="no-print flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="text-xs font-semibold underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs + Search/Filter Bar */}
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
          <button
            type="button"
            onClick={() => setTab('exams_cats')}
            className={`rounded-md px-3.5 py-1.5 text-xs font-semibold transition ${
              tab === 'exams_cats'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760] hover:text-[#1A1614]'
            }`}
          >
            Printable &amp; Uploadable CATs ({assessments.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('notes_papers')}
            className={`rounded-md px-3.5 py-1.5 text-xs font-semibold transition ${
              tab === 'notes_papers'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760] hover:text-[#1A1614]'
            }`}
          >
            Study Notes &amp; Past Papers ({resources.length})
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-[#9A9087]" />
            <input
              type="search"
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              placeholder="Search papers or topics"
              className="sk-input w-64 py-1.5 pl-8 text-xs sm:w-72"
            />
          </div>
          <select
            value={subjectFilter}
            onChange={(e) => setSubjectFilter(e.target.value)}
            className="sk-input !py-1.5 text-xs"
          >
            <option value="">All Subjects</option>
            {subjectOptions.map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>
          <select
            value={visibilityFilter}
            onChange={(e) => setVisibilityFilter(e.target.value as '' | ContentVisibility)}
            className="sk-input !py-1.5 text-xs"
          >
            <option value="">All Sources</option>
            <option value="school_private">My School Only</option>
            <option value="saas_shared">SmartSkuli Shared</option>
          </select>
          {tab === 'notes_papers' && (
            <select
              value={resourceTypeFilter}
              onChange={(e) => setResourceTypeFilter(e.target.value as '' | ResourceType)}
              className="sk-input !py-1.5 text-xs"
            >
              <option value="">All Types</option>
              <option value="study_note">Study Notes</option>
              <option value="video_lesson">Video Lessons</option>
              <option value="past_paper">Past Papers</option>
              <option value="marking_scheme">Marking Schemes</option>
            </select>
          )}
        </div>
      </div>

      {/* CREATE / UPLOAD CAT & EXAM PAPER FORM (Staff Only) */}
      {isStaff && tab === 'exams_cats' && showCreateCat && (
        <form onSubmit={handleCreateCat} className="no-print sk-card space-y-4 p-5">
          <div className="flex items-center justify-between border-b border-[#EBE5DD] pb-3">
            <div>
              <h2 className="text-sm font-bold text-[#1A1614]">
                Create Printable CAT / Upload Exam Paper / Link Google Doc
              </h2>
              <p className="text-xs text-[#706760]">
                Choose any combination: upload a ready PDF/DOCX/image, link a Google Doc to edit
                in-app, or add KNEC-formatted questions below.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Exam / CAT Title *
              </label>
              <input
                required
                value={catTitle}
                onChange={(e) => setCatTitle(e.target.value)}
                placeholder="e.g. Term 1 Mathematics CAT 2 — Algebra & Linear Equations"
                className="sk-input w-full"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Assessment Type
              </label>
              <select
                value={catType}
                onChange={(e) => setCatType(e.target.value as CatAssessmentType)}
                className="sk-input w-full"
              >
                <option value="cat">CAT / Continuous Assessment</option>
                <option value="topical_quiz">Topical Test</option>
                <option value="assignment">Holiday / Take-Home Paper</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">Subject *</label>
              <select
                required
                value={catSubjectId}
                onChange={(e) => setCatSubjectId(e.target.value)}
                className="sk-input w-full"
              >
                <option value="">Select subject...</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Grade / Form Level
              </label>
              <select
                value={catGradeId}
                onChange={(e) => setCatGradeId(e.target.value)}
                className="sk-input w-full"
              >
                <option value="">All / General</option>
                {grades.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} ({g.code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Paper code (optional)
              </label>
              <input
                value={catPaperCode}
                onChange={(e) => setCatPaperCode(e.target.value)}
                placeholder="e.g. G7-MATH-CAT1"
                className="sk-input w-full tabular-nums"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">Department</label>
              <input
                value={catDepartment}
                onChange={(e) => setCatDepartment(e.target.value)}
                placeholder="e.g. Department of Mathematics"
                className="sk-input w-full"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Duration (mins)
                </label>
                <input
                  type="number"
                  min={5}
                  max={240}
                  value={catDuration}
                  onChange={(e) => setCatDuration(Number(e.target.value))}
                  className="sk-input w-full"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Total Marks
                </label>
                <input
                  type="number"
                  min={1}
                  max={500}
                  value={catTotalMarks}
                  onChange={(e) => setCatTotalMarks(Number(e.target.value))}
                  className="sk-input w-full"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">Exam Date</label>
              <input
                type="date"
                value={catExamDate}
                onChange={(e) => setCatExamDate(e.target.value)}
                className="sk-input w-full"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Difficulty Level
              </label>
              <select
                value={catDifficulty}
                onChange={(e) => setCatDifficulty(e.target.value as DifficultyLevel)}
                className="sk-input w-full"
              >
                <option value="easy">Easy / Foundational</option>
                <option value="medium">Medium / Standard</option>
                <option value="hard">Hard / Challenge</option>
                <option value="mixed">Mixed Difficulty</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Additional Strands / Topics Covered (comma-separated)
              </label>
              <input
                value={catCustomTopics}
                onChange={(e) => setCatCustomTopics(e.target.value)}
                placeholder="e.g. Algebra & Linear Equations, Measurements, Geometry"
                className="sk-input w-full text-xs"
              />
            </div>
          </div>

          {/* CBC Syllabus Strands / Topics Multi-Select */}
          {matchingTopics.length > 0 && (
            <div className="rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-3">
              <p className="mb-2 text-xs font-semibold text-[#1A1614]">
                Select CBC Strands / Syllabus Topics Covered ({catSelectedTopicIds.length} selected)
              </p>
              <div className="flex flex-wrap gap-1.5">
                {matchingTopics.map((topic) => {
                  const selected = catSelectedTopicIds.includes(topic.id)
                  return (
                    <button
                      key={topic.id}
                      type="button"
                      onClick={() => toggleCoveredTopic(topic.id)}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        selected
                          ? 'border-[#EA580C] bg-[#FFF4EC] text-[#C2410C]'
                          : 'border-[#DFD8CE] bg-white text-[#5C534C] hover:border-[#C2410C]'
                      }`}
                    >
                      {topic.strand_code ? `${topic.strand_code} · ` : ''}
                      {topic.title}
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          {/* Google Docs + File Upload Row */}
          <div className="grid grid-cols-1 gap-3 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-3.5 sm:grid-cols-2">
            <div>
              <label className="mb-1 flex items-center justify-between text-xs font-semibold text-[#1A1614]">
                <span>Linked Google Doc URL</span>
                <a
                  href="https://docs.google.com/document/create"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-[#EA580C] hover:underline"
                >
                  <ExternalLink className="size-3" />
                  Create blank Google Doc
                </a>
              </label>
              <input
                type="url"
                value={catGoogleDocUrl}
                onChange={(e) => setCatGoogleDocUrl(e.target.value)}
                placeholder="https://docs.google.com/document/d/.../edit"
                className="sk-input w-full bg-white text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-[#1A1614]">
                Upload Exam Paper File (PDF, DOCX, PNG, JPG · max 4MB)
              </label>
              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-dashed border-[#CFC5B9] bg-white px-3 py-2 text-xs text-[#5C534C] hover:border-[#EA580C]">
                <span className="flex items-center gap-2 truncate">
                  <FileUp className="size-4 shrink-0 text-[#EA580C]" />
                  {catAttachmentName ? catAttachmentName : 'Choose exam file to upload...'}
                </span>
                <input
                  type="file"
                  accept=".pdf,.doc,.docx,image/*"
                  onChange={handleFileSelected}
                  className="hidden"
                />
              </label>
            </div>
          </div>

          {/* Instructions + Confidential Marking Scheme */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Candidate Instructions (printed on header)
              </label>
              <textarea
                rows={2}
                value={catInstructions}
                onChange={(e) => setCatInstructions(e.target.value)}
                placeholder="e.g. Non-programmable scientific calculators may be used. Take π = 22/7."
                className="sk-input w-full text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                Confidential Marking Scheme (Staff only — hidden from parents)
              </label>
              <textarea
                rows={2}
                value={catMarkingScheme}
                onChange={(e) => setCatMarkingScheme(e.target.value)}
                placeholder="Write marking notes, method marks (M1/A1), or answer key..."
                className="sk-input w-full text-xs"
              />
            </div>
          </div>

          {/* Optional Printable Question Builder */}
          <div className="space-y-3 border-t border-[#EBE5DD] pt-3">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-[#1A1614]">
                Printable Paper Questions ({catQuestions.length}) — optional if using Google Docs or
                uploaded PDF
              </p>
              <button
                type="button"
                onClick={() => setCatQuestions((prev) => [...prev, { ...EMPTY_QUESTION }])}
                className="sk-btn-secondary !py-1 !text-xs"
              >
                <Plus className="size-3.5" />
                Add Question
              </button>
            </div>

            {catQuestions.map((q, idx) => (
              <div
                key={idx}
                className="space-y-2 rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-[#C2410C]">
                    Question {idx + 1}
                  </span>
                  <div className="flex items-center gap-2">
                    <select
                      value={q.question_type}
                      onChange={(e) => {
                        const next = [...catQuestions]
                        next[idx] = { ...next[idx], question_type: e.target.value as QuestionType }
                        setCatQuestions(next)
                      }}
                      className="sk-input !py-1 text-xs"
                    >
                      <option value="short_answer">Structured / Written</option>
                      <option value="mcq">Multiple Choice (A–D)</option>
                    </select>
                    <select
                      value={q.difficulty_level}
                      onChange={(e) => {
                        const next = [...catQuestions]
                        next[idx] = {
                          ...next[idx],
                          difficulty_level: e.target.value as 'easy' | 'medium' | 'hard',
                        }
                        setCatQuestions(next)
                      }}
                      className="sk-input !py-1 text-xs"
                      aria-label="Question difficulty"
                    >
                      <option value="easy">Easy</option>
                      <option value="medium">Medium</option>
                      <option value="hard">Hard</option>
                    </select>
                    <select
                      value={q.bloom_level}
                      onChange={(e) => {
                        const next = [...catQuestions]
                        next[idx] = { ...next[idx], bloom_level: e.target.value }
                        setCatQuestions(next)
                      }}
                      className="sk-input !py-1 text-xs"
                      aria-label="Bloom taxonomy level"
                    >
                      <option value="remember">Remember</option>
                      <option value="understand">Understand</option>
                      <option value="apply">Apply</option>
                      <option value="analyze">Analyze</option>
                      <option value="evaluate">Evaluate</option>
                    </select>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={q.marks}
                      onChange={(e) => {
                        const next = [...catQuestions]
                        next[idx] = { ...next[idx], marks: Number(e.target.value) }
                        setCatQuestions(next)
                      }}
                      className="sk-input w-20 !py-1 text-xs"
                      aria-label="Marks"
                    />
                    <span className="text-xs text-[#706760]">mks</span>
                    <button
                      type="button"
                      onClick={() =>
                        setCatQuestions((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="rounded p-1 text-[#8A7F76] hover:text-red-600"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                </div>
                <textarea
                  rows={2}
                  value={q.prompt}
                  onChange={(e) => {
                    const next = [...catQuestions]
                    next[idx] = { ...next[idx], prompt: e.target.value }
                    setCatQuestions(next)
                  }}
                  placeholder="Type question prompt..."
                  className="sk-input w-full bg-white text-xs"
                />
                {q.question_type === 'mcq' && (
                  <div className="grid grid-cols-2 gap-2">
                    {(['A', 'B', 'C', 'D'] as const).map((letter) => {
                      const field = `opt${letter}` as 'optA' | 'optB' | 'optC' | 'optD'
                      return (
                        <input
                          key={letter}
                          value={q[field]}
                          onChange={(e) => {
                            const next = [...catQuestions]
                            next[idx] = { ...next[idx], [field]: e.target.value }
                            setCatQuestions(next)
                          }}
                          placeholder={`Option ${letter}`}
                          className="sk-input bg-white !py-1 text-xs"
                        />
                      )
                    })}
                    <div className="col-span-2 flex items-center gap-2 text-xs">
                      <span className="font-medium text-[#5C534C]">Correct Answer:</span>
                      <select
                        value={q.correct_option}
                        onChange={(e) => {
                          const next = [...catQuestions]
                          next[idx] = { ...next[idx], correct_option: e.target.value }
                          setCatQuestions(next)
                        }}
                        className="sk-input !py-1 text-xs"
                      >
                        <option value="A">A</option>
                        <option value="B">B</option>
                        <option value="C">C</option>
                        <option value="D">D</option>
                      </select>
                    </div>
                  </div>
                )}
                <input
                  value={q.explanation}
                  onChange={(e) => {
                    const next = [...catQuestions]
                    next[idx] = { ...next[idx], explanation: e.target.value }
                    setCatQuestions(next)
                  }}
                  placeholder="Marking guide / expected answer for this question (shown on Marking Scheme)"
                  className="sk-input w-full bg-white !py-1 text-xs"
                />
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setShowCreateCat(false)}
              className="sk-btn-secondary"
            >
              Cancel
            </button>
            <button type="submit" disabled={creatingCat} className="sk-btn-primary">
              {creatingCat ? 'Saving Paper...' : 'Save Exam / CAT Paper'}
            </button>
          </div>
        </form>
      )}

      {/* CREATE STUDY RESOURCE FORM (Staff Only) */}
      {isStaff && tab === 'notes_papers' && showCreateRes && (
        <form onSubmit={handleCreateResource} className="no-print sk-card space-y-3 p-5">
          <h2 className="text-sm font-bold text-[#1A1614]">Publish Study Note / Past Paper</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              required
              value={resTitle}
              onChange={(e) => setResTitle(e.target.value)}
              placeholder="Resource title"
              className="sk-input sm:col-span-2"
            />
            <select
              value={resType}
              onChange={(e) => setResType(e.target.value as ResourceType)}
              className="sk-input"
            >
              <option value="study_note">Study Note</option>
              <option value="past_paper">Past Paper</option>
              <option value="video_lesson">Video Lesson</option>
              <option value="marking_scheme">Marking Scheme</option>
            </select>
            <select
              required
              value={resSubjectId}
              onChange={(e) => setResSubjectId(e.target.value)}
              className="sk-input"
            >
              <option value="">Select subject...</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <select
              value={resGradeId}
              onChange={(e) => setResGradeId(e.target.value)}
              className="sk-input"
            >
              <option value="">All Grades / Forms</option>
              {grades.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
            <input
              type="number"
              value={resExamYear}
              onChange={(e) => setResExamYear(e.target.value)}
              placeholder="Exam Year (optional)"
              className="sk-input"
            />
          </div>
          <input
            value={resSummary}
            onChange={(e) => setResSummary(e.target.value)}
            placeholder="Short summary for teachers and parents"
            className="sk-input w-full"
          />
          <input
            type="url"
            value={resUrl}
            onChange={(e) => setResUrl(e.target.value)}
            placeholder="External link (Google Drive / YouTube video URL, optional)"
            className="sk-input w-full"
          />
          <textarea
            rows={4}
            value={resContent}
            onChange={(e) => setResContent(e.target.value)}
            placeholder="Write study notes, key formulas, or revision instructions..."
            className="sk-input w-full"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreateRes(false)}
              className="sk-btn-secondary"
            >
              Cancel
            </button>
            <button type="submit" disabled={creatingRes} className="sk-btn-primary">
              {creatingRes ? 'Publishing...' : 'Publish Material'}
            </button>
          </div>
        </form>
      )}

      {/* TAB 1: EXAMS & CATS TABLE (Scannable Table Instead of Badge-Heavy Cards) */}
      {tab === 'exams_cats' && (
        <div className="no-print">
          {loading ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Loading exam papers...
            </div>
          ) : filteredAssessments.length === 0 ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              No exam papers or CATs match your filter.
            </div>
          ) : (
            <div
              tabIndex={0}
              role="region"
              aria-label="Exams and CATs"
              className="overflow-x-auto border-t border-[#EBE5DD]"
            >
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                  <tr>
                    <th className="py-3 pr-4">Title</th>
                    <th className="py-3 pr-4">Subject</th>
                    <th className="py-3 pr-4">Grade</th>
                    <th className="py-3 pr-4 text-right">Marks</th>
                    <th className="py-3 pr-4 text-right">Duration</th>
                    <th className="py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFEAE3]">
                  {filteredAssessments.map((item) => (
                    <tr key={item.id} className="transition hover:bg-[#FAF8F5]">
                      <td className="py-3 pr-4">
                        <div className="font-semibold text-[#1A1614]">{item.title}</div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-[#706760]">
                          {item.paper_code && (
                            <span className="tabular-nums">{item.paper_code}</span>
                          )}
                          {item.topic_title && <span>· {item.topic_title}</span>}
                          {item.visibility === 'saas_shared' && <span>· Shared bank</span>}
                          {item.difficulty_level && DIFFICULTY_BADGE[item.difficulty_level] && (
                            <span>· {DIFFICULTY_BADGE[item.difficulty_level].label}</span>
                          )}
                        </div>
                      </td>
                      <td className="py-3 pr-4 text-xs text-[#2E2824]">{item.subject_name}</td>
                      <td className="py-3 pr-4 tabular-nums text-xs text-[#5C534C]">
                        {item.grade_code ?? 'All'}
                      </td>
                      <td className="py-3 pr-4 text-right tabular-nums text-xs font-medium text-[#1A1614]">
                        {item.total_marks}
                      </td>
                      <td className="py-3 pr-4 text-right tabular-nums text-xs text-[#5C534C]">
                        {item.duration_minutes} min
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => void openAssessmentModal(item.id, 'paper')}
                            className="sk-btn-primary !px-2.5 !py-1 !text-xs"
                          >
                            <Printer className="size-3.5" />
                            Print paper
                          </button>
                          {isStaff && (
                            <button
                              type="button"
                              onClick={() => void openAssessmentModal(item.id, 'marking_scheme')}
                              className="sk-btn-secondary !px-2.5 !py-1 !text-xs"
                            >
                              Marking scheme
                            </button>
                          )}
                          {isStaff && (
                            <button
                              type="button"
                              onClick={() => void openAssessmentModal(item.id, 'studio')}
                              className="sk-btn-secondary !px-2.5 !py-1 !text-xs"
                            >
                              {item.google_doc_url ? 'Google Doc' : 'Link Doc'}
                            </button>
                          )}
                          {item.has_attachment && (
                            <button
                              type="button"
                              onClick={() => void handleDownloadUploadedPaper(item.id)}
                              className="sk-btn-secondary !px-2.5 !py-1 !text-xs"
                            >
                              <Download className="size-3.5" />
                              File
                            </button>
                          )}
                          {isStaff && item.visibility === 'school_private' && (
                            <button
                              type="button"
                              onClick={() => void handleDeleteCat(item.id)}
                              aria-label="Delete paper"
                              className="rounded p-1.5 text-[#9A9087] hover:bg-red-50 hover:text-red-600"
                            >
                              <Trash2 className="size-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: STUDY NOTES, VIDEOS & PAST PAPERS */}
      {tab === 'notes_papers' && (
        <div className="no-print space-y-3">
          {loading ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Loading study notes and past papers...
            </div>
          ) : filteredResources.length === 0 ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              No study materials found for the selected filter.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {filteredResources.map((r) => {
                const badge = RESOURCE_META[r.resource_type] ?? RESOURCE_META.study_note
                return (
                  <article
                    key={r.id}
                    className="sk-card flex flex-col justify-between p-4 transition hover:border-[#D9CFC3]"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${badge.color}`}
                          >
                            {badge.label}
                          </span>
                          <span className="rounded bg-[#F7F4F0] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#5C534C]">
                            {r.subject_code}
                          </span>
                          {r.grade_code && (
                            <span className="text-[11px] text-[#706760]">{r.grade_code}</span>
                          )}
                          {r.exam_year && (
                            <span className="font-mono text-[11px] text-[#706760]">
                              {r.exam_year}
                            </span>
                          )}
                        </div>
                        {isStaff && r.visibility === 'school_private' && (
                          <button
                            type="button"
                            onClick={() => void handleDeleteResource(r.id)}
                            className="rounded p-1 text-[#9A9087] hover:text-red-600"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        )}
                      </div>

                      <h3 className="mt-2 text-sm font-bold text-[#1A1614]">{r.title}</h3>
                      {r.summary && (
                        <p className="mt-1 text-xs leading-relaxed text-[#5C534C]">{r.summary}</p>
                      )}
                    </div>

                    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[#F2ECE5] pt-3">
                      {r.content_markdown && (
                        <button
                          type="button"
                          onClick={() => setActiveNote(r)}
                          className="sk-btn-secondary !px-3 !py-1.5 !text-xs"
                        >
                          <BookOpen className="size-3.5 text-[#EA580C]" />
                          Read Notes
                        </button>
                      )}
                      {r.external_url && (
                        <a
                          href={r.external_url}
                          target="_blank"
                          rel="noreferrer"
                          className="sk-btn-secondary !px-3 !py-1.5 !text-xs"
                        >
                          {r.resource_type === 'video_lesson' ? (
                            <Video className="size-3.5 text-sky-600" />
                          ) : (
                            <ExternalLink className="size-3.5" />
                          )}
                          Open Link
                        </a>
                      )}
                      <span className="ml-auto text-[11px] text-[#8A7F76]">
                        {r.created_by_name ?? 'SmartSkuli'}
                      </span>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* Study Note Reader Modal */}
      {activeNote && (
        <div
          className="no-print fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/45 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
        >
          <div className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-[#DFD8CE] bg-white p-6 shadow-2xl">
            <div className="flex items-start justify-between gap-4 border-b border-[#EBE5DD] pb-3">
              <div>
                <p className="font-mono text-[11px] font-semibold uppercase text-[#C2410C]">
                  {activeNote.subject_name} {activeNote.grade_code ? `· ${activeNote.grade_code}` : ''}
                </p>
                <h2 className="mt-1 text-lg font-bold text-[#1A1614]">{activeNote.title}</h2>
              </div>
              <button
                type="button"
                onClick={() => setActiveNote(null)}
                className="rounded-lg px-2 py-1 text-xs font-semibold text-[#706760] hover:bg-[#F7F4F0]"
              >
                Close
              </button>
            </div>
            <pre className="mt-4 whitespace-pre-wrap font-sans text-sm leading-relaxed text-[#2E2824]">
              {activeNote.content_markdown}
            </pre>
          </div>
        </div>
      )}

      {/* Google Docs Exam Studio Modal */}
      {studioOpen && (
        <GoogleDocsStudioModal
          schoolName={schoolName}
          assessment={studioAssessment}
          onClose={() => setStudioOpen(false)}
          onSaved={(updated) => {
            setStudioAssessment(updated)
            void loadAll()
          }}
        />
      )}

      {/* KNEC Printable Exam Paper & Marking Scheme Modal */}
      {printablePaper && (
        <KnecPrintablePaperModal
          schoolName={schoolName}
          assessment={printablePaper.detail}
          isStaff={isStaff}
          initialMode={printablePaper.mode}
          onClose={() => setPrintablePaper(null)}
        />
      )}
    </div>
  )
}
