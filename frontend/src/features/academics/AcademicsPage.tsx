import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Layers, Plus, RotateCw, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'

import { useAuth } from '../../app/AuthContext'
import { ApiError, apiRequest } from '../../lib/api'
import type {
  AcademicYearOut,
  BootstrapPresetResult,
  BulkAssignCoreResult,
  EducationStage,
  GradeLevelOut,
  StreamSubjectOut,
  SubjectCategory,
  SubjectOut,
  SyllabusTopicOut,
  TeachingStaffOut,
} from '../../lib/types'

type TabId = 'years' | 'grades' | 'subjects' | 'assignments' | 'topics'

const EDUCATION_STAGES: { value: EducationStage; label: string }[] = [
  { value: 'pre_primary', label: 'Pre-Primary (PP1–PP2)' },
  { value: 'lower_primary', label: 'Lower Primary (G1–G3)' },
  { value: 'upper_primary', label: 'Upper Primary (G4–G6)' },
  { value: 'junior_secondary', label: 'Junior Secondary (G7–G9)' },
  { value: 'senior_secondary', label: 'Senior School (G10–G12 Pathways)' },
  { value: 'secondary', label: 'Secondary (Form 1–4 · Legacy 8-4-4)' },
  { value: 'other', label: 'Other' },
]

export function AcademicsPage() {
  const { user, activeSchoolId, activeMembership } = useAuth()
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState<TabId>('years')
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const canManage =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    Boolean(user?.is_platform_admin)

  const yearsQuery = useQuery({
    queryKey: ['academics-years', activeSchoolId],
    queryFn: () => apiRequest<AcademicYearOut[]>('/api/v1/academics/years', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const gradesQuery = useQuery({
    queryKey: ['academics-grades', activeSchoolId],
    queryFn: () =>
      apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const subjectsQuery = useQuery({
    queryKey: ['academics-subjects', activeSchoolId],
    queryFn: () => apiRequest<SubjectOut[]>('/api/v1/academics/subjects', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const teachersQuery = useQuery({
    queryKey: ['academics-teachers', activeSchoolId],
    queryFn: () =>
      apiRequest<TeachingStaffOut[]>('/api/v1/academics/teachers', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const assignmentsQuery = useQuery({
    queryKey: ['academics-assignments', activeSchoolId],
    queryFn: () =>
      apiRequest<StreamSubjectOut[]>('/api/v1/academics/stream-subjects', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const [topicFilterGrade, setTopicFilterGrade] = useState('')
  const [topicFilterSubject, setTopicFilterSubject] = useState('')

  const topicsQuery = useQuery({
    queryKey: ['academics-topics', activeSchoolId, topicFilterGrade, topicFilterSubject],
    queryFn: () => {
      const params = new URLSearchParams()
      if (topicFilterGrade) params.set('grade_level_id', topicFilterGrade)
      if (topicFilterSubject) params.set('subject_id', topicFilterSubject)
      const qs = params.toString() ? `?${params.toString()}` : ''
      return apiRequest<SyllabusTopicOut[]>(`/api/v1/academics/topics${qs}`, {
        requireSchool: true,
      })
    },
    enabled: Boolean(activeSchoolId) && activeTab === 'topics',
  })

  const invalidateAcademics = () => {
    queryClient.invalidateQueries({ queryKey: ['academics-years', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['academics-grades', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['academics-subjects', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['academics-assignments', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['academics-topics', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
  }

  const showError = (err: unknown) => {
    setNotice(null)
    setError(err instanceof ApiError ? err.detail : 'Action failed. Please try again.')
  }

  const bootstrapMutation = useMutation({
    mutationFn: () =>
      apiRequest<BootstrapPresetResult>('/api/v1/academics/bootstrap-preset', {
        method: 'POST',
        requireSchool: true,
        body: { year_number: 2026, default_stream_name: 'East' },
      }),
    onSuccess: (res) => {
      setError(null)
      setNotice(
        `Applied ${res.preset_applied.toUpperCase()} defaults: +${res.grade_levels_created} grades, +${res.streams_created} streams, +${res.subjects_created} subjects, +${res.topics_created} syllabus topics.`,
      )
      invalidateAcademics()
    },
    onError: showError,
  })

  // Calendar & Terms state
  const [yearName, setYearName] = useState('2027')
  const [yearStart, setYearStart] = useState('2027-01-04')
  const [yearEnd, setYearEnd] = useState('2027-11-19')
  const [yearCurrent, setYearCurrent] = useState(false)

  const [addingTermYearId, setAddingTermYearId] = useState<string | null>(null)
  const [termName, setTermName] = useState('Term 1')
  const [termNumber, setTermNumber] = useState('1')
  const [termStart, setTermStart] = useState('2027-01-04')
  const [termEnd, setTermEnd] = useState('2027-04-02')

  const createYearMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/academics/years', {
        method: 'POST',
        requireSchool: true,
        body: {
          name: yearName.trim(),
          start_date: yearStart,
          end_date: yearEnd,
          is_current: yearCurrent,
        },
      }),
    onSuccess: () => {
      setError(null)
      setNotice(`Academic year ${yearName} created.`)
      invalidateAcademics()
    },
    onError: showError,
  })

  const createTermMutation = useMutation({
    mutationFn: (yearId: string) =>
      apiRequest(`/api/v1/academics/years/${yearId}/terms`, {
        method: 'POST',
        requireSchool: true,
        body: {
          name: termName.trim(),
          term_number: Number(termNumber),
          start_date: termStart,
          end_date: termEnd,
          is_current: false,
        },
      }),
    onSuccess: () => {
      setAddingTermYearId(null)
      setError(null)
      setNotice(`Added ${termName}.`)
      invalidateAcademics()
    },
    onError: showError,
  })

  const setCurrentYearMutation = useMutation({
    mutationFn: (yearId: string) =>
      apiRequest(`/api/v1/academics/years/${yearId}/set-current`, {
        method: 'PATCH',
        requireSchool: true,
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Active academic year updated.')
      invalidateAcademics()
    },
    onError: showError,
  })

  const setCurrentTermMutation = useMutation({
    mutationFn: (termId: string) =>
      apiRequest(`/api/v1/academics/terms/${termId}/set-current`, {
        method: 'PATCH',
        requireSchool: true,
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Active term updated.')
      invalidateAcademics()
    },
    onError: showError,
  })

  // Grades & Streams state
  const [gradeName, setGradeName] = useState('')
  const [gradeCode, setGradeCode] = useState('')
  const [gradeOrder, setGradeOrder] = useState('12')
  const [gradeStage, setGradeStage] = useState<EducationStage>('junior_secondary')

  const createGradeMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/academics/grade-levels', {
        method: 'POST',
        requireSchool: true,
        body: {
          name: gradeName.trim(),
          code: gradeCode.trim(),
          level_order: Number(gradeOrder),
          education_stage: gradeStage,
        },
      }),
    onSuccess: () => {
      setGradeName('')
      setGradeCode('')
      setError(null)
      setNotice('Grade level created.')
      invalidateAcademics()
    },
    onError: showError,
  })

  const [streamGradeId, setStreamGradeId] = useState('')
  const [streamName, setStreamName] = useState('')
  const [streamCapacity, setStreamCapacity] = useState('40')
  const [streamTeacherId, setStreamTeacherId] = useState('')

  const createStreamMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/academics/streams', {
        method: 'POST',
        requireSchool: true,
        body: {
          grade_level_id: streamGradeId,
          name: streamName.trim(),
          capacity: streamCapacity ? Number(streamCapacity) : null,
          class_teacher_membership_id: streamTeacherId || null,
        },
      }),
    onSuccess: () => {
      setStreamName('')
      setStreamTeacherId('')
      setError(null)
      setNotice('Stream added.')
      invalidateAcademics()
    },
    onError: showError,
  })

  const updateStreamTeacherMutation = useMutation({
    mutationFn: ({ streamId, teacherId }: { streamId: string; teacherId: string | null }) =>
      apiRequest(`/api/v1/academics/streams/${streamId}`, {
        method: 'PATCH',
        requireSchool: true,
        body: { class_teacher_membership_id: teacherId },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Class teacher updated.')
      invalidateAcademics()
    },
    onError: showError,
  })

  // Subjects state
  const [subjectName, setSubjectName] = useState('')
  const [subjectCode, setSubjectCode] = useState('')
  const [subjectCategory, setSubjectCategory] = useState<SubjectCategory>('core')

  const createSubjectMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/academics/subjects', {
        method: 'POST',
        requireSchool: true,
        body: {
          name: subjectName.trim(),
          code: subjectCode.trim(),
          category: subjectCategory,
        },
      }),
    onSuccess: () => {
      setSubjectName('')
      setSubjectCode('')
      setError(null)
      setNotice('Subject created.')
      invalidateAcademics()
    },
    onError: showError,
  })

  // Allocations state
  const [assignYearId, setAssignYearId] = useState('')
  const [assignStreamId, setAssignStreamId] = useState('')
  const [assignSubjectId, setAssignSubjectId] = useState('')
  const [assignTeacherId, setAssignTeacherId] = useState('')

  const createAssignmentMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/academics/stream-subjects', {
        method: 'POST',
        requireSchool: true,
        body: {
          academic_year_id: assignYearId || yearsQuery.data?.[0]?.id,
          stream_id: assignStreamId,
          subject_id: assignSubjectId,
          teacher_membership_id: assignTeacherId || null,
        },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Subject allocated to stream.')
      invalidateAcademics()
    },
    onError: showError,
  })

  const bulkAssignCoreMutation = useMutation({
    mutationFn: () =>
      apiRequest<BulkAssignCoreResult>('/api/v1/academics/stream-subjects/bulk-assign-core', {
        method: 'POST',
        requireSchool: true,
        body: {
          academic_year_id: assignYearId || yearsQuery.data?.[0]?.id,
          stream_id: assignStreamId || null,
        },
      }),
    onSuccess: (res) => {
      setError(null)
      setNotice(
        `Assigned ${res.assignments_created} new core subject allocation(s) across ${res.streams_affected} stream(s).`,
      )
      invalidateAcademics()
    },
    onError: showError,
  })

  const reassignTeacherMutation = useMutation({
    mutationFn: ({ id, teacherId }: { id: string; teacherId: string | null }) =>
      apiRequest(`/api/v1/academics/stream-subjects/${id}`, {
        method: 'PATCH',
        requireSchool: true,
        body: { teacher_membership_id: teacherId },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Subject teacher updated.')
      invalidateAcademics()
    },
    onError: showError,
  })

  const deleteAllocationMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<void>(`/api/v1/academics/stream-subjects/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Allocation removed.')
      invalidateAcademics()
    },
    onError: showError,
  })

  // Syllabus Topics state
  const [topicGradeId, setTopicGradeId] = useState('')
  const [topicSubjectId, setTopicSubjectId] = useState('')
  const [topicTitle, setTopicTitle] = useState('')
  const [topicStrandCode, setTopicStrandCode] = useState('')
  const [topicTermNum, setTopicTermNum] = useState('1')

  const createTopicMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/academics/topics', {
        method: 'POST',
        requireSchool: true,
        body: {
          grade_level_id: topicGradeId,
          subject_id: topicSubjectId,
          title: topicTitle.trim(),
          strand_code: topicStrandCode.trim() || null,
          term_number: topicTermNum ? Number(topicTermNum) : null,
          topic_order: (topicsQuery.data?.length ?? 0) + 1,
        },
      }),
    onSuccess: () => {
      setTopicTitle('')
      setTopicStrandCode('')
      setError(null)
      setNotice('Syllabus topic added.')
      invalidateAcademics()
    },
    onError: showError,
  })

  const deleteTopicMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<void>(`/api/v1/academics/topics/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Topic removed.')
      invalidateAcademics()
    },
    onError: showError,
  })

  if (!activeSchoolId) {
    return (
      <div className="sk-card p-8 text-center text-sm text-[#706760]">
        Select a school from the sidebar to manage academics.
      </div>
    )
  }

  const allStreams =
    gradesQuery.data?.flatMap((g) =>
      g.streams.map((s) => ({ id: s.id, label: `${g.name} ${s.name}` })),
    ) ?? []

  const tabs: { id: TabId; label: string }[] = [
    { id: 'years', label: 'Calendar & Terms' },
    { id: 'grades', label: 'Grades & Streams' },
    { id: 'subjects', label: 'Subjects' },
    { id: 'assignments', label: 'Teacher Allocations' },
    { id: 'topics', label: 'Syllabus Topics' },
  ]

  function onSubmit(e: FormEvent, fn: () => void) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    fn()
  }

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#1A1614]">Academics</h1>
          <p className="mt-1 text-sm text-[#706760]">
            Calendar years, streams, subjects, teacher allocations, and syllabus topics.
          </p>
        </div>

        {canManage && (
          <button
            type="button"
            onClick={() => bootstrapMutation.mutate()}
            disabled={bootstrapMutation.isPending}
            className="sk-btn-secondary"
          >
            <RotateCw className="size-3.5" aria-hidden="true" />
            {bootstrapMutation.isPending
              ? 'Loading...'
              : `Sync ${activeMembership?.curriculum_preset.toUpperCase() ?? ''} Defaults`}
          </button>
        )}
      </header>

      {activeMembership?.curriculum_preset === '844' && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
          <strong>Legacy 8-4-4 / KCSE mode:</strong> Kenya&apos;s final KCSE examination under the
          8-4-4 system is in 2027. Existing Form 1–4 records remain fully supported; new cohorts
          should use CBC / CBE (including Grades 10–12 Senior School pathways).
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="rounded-lg border border-[#FED7AA] bg-[#FFF4EC] px-4 py-2.5 text-sm text-[#9A3412]"
        >
          {notice}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {/* Editorial Underline Tabs */}
      <div role="tablist" className="flex flex-wrap gap-6 border-b border-[#EBE5DD]">
        {tabs.map(({ id, label }) => {
          const selected = activeTab === id
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setActiveTab(id)}
              className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
                selected
                  ? 'border-[#EA580C] text-[#1A1614]'
                  : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
              }`}
            >
              {label}
            </button>
          )
        })}
      </div>

      {/* TAB 1: Calendar & Terms */}
      {activeTab === 'years' && (
        <div className="space-y-6">
          {canManage && (
            <form
              onSubmit={(e) => onSubmit(e, () => createYearMutation.mutate())}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                New academic year
              </h2>
              <div className="grid gap-3 sm:grid-cols-5">
                <input
                  type="text"
                  required
                  placeholder="Year (e.g. 2027)"
                  value={yearName}
                  onChange={(e) => setYearName(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="date"
                  required
                  aria-label="Start date"
                  value={yearStart}
                  onChange={(e) => setYearStart(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="date"
                  required
                  aria-label="End date"
                  value={yearEnd}
                  onChange={(e) => setYearEnd(e.target.value)}
                  className="sk-input"
                />
                <label className="flex items-center gap-2 text-sm text-[#3D3631]">
                  <input
                    type="checkbox"
                    checked={yearCurrent}
                    onChange={(e) => setYearCurrent(e.target.checked)}
                    className="size-4"
                  />
                  Set active
                </label>
                <button
                  type="submit"
                  disabled={createYearMutation.isPending}
                  className="sk-btn-primary"
                >
                  <Plus className="size-3.5" aria-hidden="true" />
                  Add Year
                </button>
              </div>
            </form>
          )}

          <div className="space-y-5">
            {yearsQuery.data?.map((year) => (
              <section key={year.id} className="sk-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2.5">
                      <h3 className="text-base font-bold text-[#1A1614]">{year.name}</h3>
                      {year.is_current && (
                        <span className="rounded bg-[#FFF4EC] px-2 py-0.5 text-[11px] font-semibold text-[#C2410C]">
                          Active
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 font-mono text-xs text-[#8A7F76]">
                      {year.start_date} — {year.end_date}
                    </p>
                  </div>
                  {canManage && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          if (addingTermYearId === year.id) {
                            setAddingTermYearId(null)
                          } else {
                            setAddingTermYearId(year.id)
                            const nextNum = year.terms.length + 1
                            setTermName(`Term ${nextNum}`)
                            setTermNumber(String(nextNum))
                            setTermStart(year.start_date)
                            setTermEnd(year.end_date)
                          }
                        }}
                        className="sk-btn-secondary"
                      >
                        <Plus className="size-3.5" /> Add Term
                      </button>
                      {!year.is_current && (
                        <button
                          type="button"
                          onClick={() => setCurrentYearMutation.mutate(year.id)}
                          className="sk-btn-secondary"
                        >
                          Set Active Year
                        </button>
                      )}
                    </div>
                  )}
                </div>

                {addingTermYearId === year.id && (
                  <form
                    onSubmit={(e) => onSubmit(e, () => createTermMutation.mutate(year.id))}
                    className="mt-4 grid gap-2.5 rounded-lg border border-[#FED7AA] bg-[#FFFBF7] p-3.5 sm:grid-cols-5"
                  >
                    <input
                      type="text"
                      required
                      placeholder="Term name"
                      value={termName}
                      onChange={(e) => setTermName(e.target.value)}
                      className="sk-input"
                    />
                    <input
                      type="number"
                      min={1}
                      max={6}
                      required
                      placeholder="Term #"
                      value={termNumber}
                      onChange={(e) => setTermNumber(e.target.value)}
                      className="sk-input"
                    />
                    <input
                      type="date"
                      required
                      aria-label="Term start date"
                      value={termStart}
                      onChange={(e) => setTermStart(e.target.value)}
                      className="sk-input"
                    />
                    <input
                      type="date"
                      required
                      aria-label="Term end date"
                      value={termEnd}
                      onChange={(e) => setTermEnd(e.target.value)}
                      className="sk-input"
                    />
                    <button type="submit" className="sk-btn-primary">
                      Save Term
                    </button>
                  </form>
                )}

                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  {year.terms.length === 0 ? (
                    <p className="col-span-3 py-2 text-xs text-[#8A7F76]">
                      No terms added yet. Click &ldquo;Add Term&rdquo; above.
                    </p>
                  ) : (
                    year.terms.map((term) => (
                      <div
                        key={term.id}
                        className={`rounded-lg border p-3.5 ${
                          term.is_current
                            ? 'border-[#FDBA74] bg-[#FFF9F4]'
                            : 'border-[#EBE5DD] bg-[#FCFBF9]'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <p className="text-sm font-semibold text-[#1A1614]">{term.name}</p>
                          {term.is_current ? (
                            <span className="rounded bg-[#EA580C] px-2 py-0.5 text-[10px] font-semibold text-white">
                              Current
                            </span>
                          ) : (
                            canManage && (
                              <button
                                type="button"
                                onClick={() => setCurrentTermMutation.mutate(term.id)}
                                className="text-xs font-medium text-[#EA580C] hover:underline"
                              >
                                Set active
                              </button>
                            )
                          )}
                        </div>
                        <p className="mt-1.5 font-mono text-[11px] text-[#706760]">
                          {term.start_date} → {term.end_date}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </section>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: Grades & Streams */}
      {activeTab === 'grades' && (
        <div className="space-y-6">
          {canManage && (
            <div className="grid gap-4 lg:grid-cols-2">
              <form
                onSubmit={(e) => onSubmit(e, () => createGradeMutation.mutate())}
                className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
              >
                <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                  Add grade level
                </h2>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <input
                    type="text"
                    required
                    placeholder="Name (e.g. Grade 10)"
                    value={gradeName}
                    onChange={(e) => setGradeName(e.target.value)}
                    className="sk-input"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Code (e.g. G10)"
                    value={gradeCode}
                    onChange={(e) => setGradeCode(e.target.value)}
                    className="sk-input font-mono text-xs"
                  />
                  <input
                    type="number"
                    min={1}
                    max={100}
                    required
                    placeholder="Order"
                    value={gradeOrder}
                    onChange={(e) => setGradeOrder(e.target.value)}
                    className="sk-input"
                  />
                  <select
                    value={gradeStage}
                    onChange={(e) => setGradeStage(e.target.value as EducationStage)}
                    aria-label="Education stage"
                    className="sk-input"
                  >
                    {EDUCATION_STAGES.map((st) => (
                      <option key={st.value} value={st.value}>
                        {st.label}
                      </option>
                    ))}
                  </select>
                </div>
                <button type="submit" className="sk-btn-primary mt-3">
                  <Plus className="size-3.5" aria-hidden="true" />
                  Add Grade
                </button>
              </form>

              <form
                onSubmit={(e) => onSubmit(e, () => createStreamMutation.mutate())}
                className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
              >
                <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                  Add stream
                </h2>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <select
                    required
                    value={streamGradeId}
                    onChange={(e) => setStreamGradeId(e.target.value)}
                    aria-label="Grade level"
                    className="sk-input"
                  >
                    <option value="">Select Grade Level...</option>
                    {gradesQuery.data?.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name} ({g.code})
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    required
                    placeholder="Stream Name (e.g. West)"
                    value={streamName}
                    onChange={(e) => setStreamName(e.target.value)}
                    className="sk-input"
                  />
                  <input
                    type="number"
                    min={1}
                    placeholder="Capacity (e.g. 40)"
                    value={streamCapacity}
                    onChange={(e) => setStreamCapacity(e.target.value)}
                    className="sk-input"
                  />
                  <select
                    value={streamTeacherId}
                    onChange={(e) => setStreamTeacherId(e.target.value)}
                    aria-label="Class teacher"
                    className="sk-input"
                  >
                    <option value="">Class Teacher (optional)</option>
                    {teachersQuery.data?.map((t) => (
                      <option key={t.membership_id} value={t.membership_id}>
                        {t.full_name}
                      </option>
                    ))}
                  </select>
                </div>
                <button type="submit" className="sk-btn-primary mt-3">
                  <Plus className="size-3.5" aria-hidden="true" />
                  Add Stream
                </button>
              </form>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {gradesQuery.data?.map((grade) => (
              <div key={grade.id} className="sk-card p-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-[#1A1614]">{grade.name}</h3>
                  <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#C2410C]">
                    {grade.code}
                  </span>
                </div>
                <p className="mt-0.5 text-[11px] capitalize text-[#8A7F76]">
                  {grade.education_stage.replace('_', ' ')}
                </p>
                <div className="mt-3 space-y-2">
                  {grade.streams.length === 0 ? (
                    <p className="text-xs italic text-[#A39A92]">No streams added</p>
                  ) : (
                    grade.streams.map((stream) => (
                      <div
                        key={stream.id}
                        className="flex items-center justify-between gap-2 rounded-lg bg-[#FAF8F5] px-2.5 py-2 text-xs"
                      >
                        <span className="font-semibold text-[#1A1614]">{stream.name}</span>
                        {canManage ? (
                          <select
                            aria-label={`Class teacher for ${grade.name} ${stream.name}`}
                            value={stream.class_teacher_membership_id ?? ''}
                            onChange={(e) =>
                              updateStreamTeacherMutation.mutate({
                                streamId: stream.id,
                                teacherId: e.target.value || null,
                              })
                            }
                            className="max-w-36 truncate rounded border border-[#E6DFD6] bg-white px-2 py-1 text-[11px] text-[#3D3631] focus:border-[#EA580C] focus:outline-none"
                          >
                            <option value="">No class teacher</option>
                            {teachersQuery.data?.map((t) => (
                              <option key={t.membership_id} value={t.membership_id}>
                                {t.full_name}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <span className="text-[#706760]">
                            {stream.class_teacher_name ?? 'Unassigned'}
                          </span>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: Subjects */}
      {activeTab === 'subjects' && (
        <div className="space-y-5">
          {canManage && (
            <form
              onSubmit={(e) => onSubmit(e, () => createSubjectMutation.mutate())}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                Add subject
              </h2>
              <div className="grid gap-3 sm:grid-cols-4">
                <input
                  type="text"
                  required
                  placeholder="Subject name (e.g. French)"
                  value={subjectName}
                  onChange={(e) => setSubjectName(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="text"
                  required
                  placeholder="Code (e.g. FRE)"
                  value={subjectCode}
                  onChange={(e) => setSubjectCode(e.target.value)}
                  className="sk-input font-mono text-xs uppercase"
                />
                <select
                  value={subjectCategory}
                  onChange={(e) => setSubjectCategory(e.target.value as SubjectCategory)}
                  aria-label="Subject category"
                  className="sk-input capitalize"
                >
                  <option value="core">Core</option>
                  <option value="elective">Elective</option>
                  <option value="co_curricular">Co-Curricular</option>
                </select>
                <button type="submit" className="sk-btn-primary">
                  <Plus className="size-3.5" aria-hidden="true" />
                  Add Subject
                </button>
              </div>
            </form>
          )}

          <div className="overflow-x-auto border-t border-[#EBE5DD]">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                <tr>
                  <th className="py-3 pr-4">Code</th>
                  <th className="py-3 pr-4">Subject / Learning Area</th>
                  <th className="py-3">Category</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFEAE3]">
                {subjectsQuery.data?.map((sub) => (
                  <tr key={sub.id} className="hover:bg-[#FCFBF9]">
                    <td className="py-3 pr-4 font-mono text-xs font-semibold text-[#C2410C]">
                      {sub.code}
                    </td>
                    <td className="py-3 pr-4 font-medium text-[#1A1614]">{sub.name}</td>
                    <td className="py-3 capitalize text-[#706760]">
                      {sub.category.replace('_', ' ')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4: Teacher Allocations */}
      {activeTab === 'assignments' && (
        <div className="space-y-5">
          {canManage && (
            <form
              onSubmit={(e) => onSubmit(e, () => createAssignmentMutation.mutate())}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[#706760]">
                  Allocate subject &amp; teacher
                </h2>
                <button
                  type="button"
                  onClick={() => bulkAssignCoreMutation.mutate()}
                  disabled={bulkAssignCoreMutation.isPending || !yearsQuery.data?.length}
                  className="sk-btn-secondary py-1 text-xs"
                >
                  <Layers className="size-3.5 text-[#EA580C]" aria-hidden="true" />
                  {assignStreamId
                    ? 'Assign All Core Subjects to Selected Stream'
                    : 'Assign All Core Subjects to Every Stream'}
                </button>
              </div>
              <div className="grid gap-3 sm:grid-cols-5">
                <select
                  required
                  value={assignYearId || yearsQuery.data?.[0]?.id || ''}
                  onChange={(e) => setAssignYearId(e.target.value)}
                  aria-label="Academic year"
                  className="sk-input"
                >
                  {yearsQuery.data?.map((y) => (
                    <option key={y.id} value={y.id}>
                      {y.name} {y.is_current ? '(Active)' : ''}
                    </option>
                  ))}
                </select>
                <select
                  required
                  value={assignStreamId}
                  onChange={(e) => setAssignStreamId(e.target.value)}
                  aria-label="Stream"
                  className="sk-input"
                >
                  <option value="">Select Stream...</option>
                  {allStreams.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.label}
                    </option>
                  ))}
                </select>
                <select
                  required
                  value={assignSubjectId}
                  onChange={(e) => setAssignSubjectId(e.target.value)}
                  aria-label="Subject"
                  className="sk-input"
                >
                  <option value="">Select Subject...</option>
                  {subjectsQuery.data?.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.code})
                    </option>
                  ))}
                </select>
                <select
                  value={assignTeacherId}
                  onChange={(e) => setAssignTeacherId(e.target.value)}
                  aria-label="Teacher"
                  className="sk-input"
                >
                  <option value="">Unassigned Teacher</option>
                  {teachersQuery.data?.map((t) => (
                    <option key={t.membership_id} value={t.membership_id}>
                      {t.full_name}
                    </option>
                  ))}
                </select>
                <button type="submit" className="sk-btn-primary">
                  <Plus className="size-3.5" aria-hidden="true" />
                  Allocate
                </button>
              </div>
            </form>
          )}

          <div className="overflow-x-auto border-t border-[#EBE5DD]">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                <tr>
                  <th className="py-3 pr-4">Year</th>
                  <th className="py-3 pr-4">Stream</th>
                  <th className="py-3 pr-4">Subject</th>
                  <th className="py-3 pr-4">Teacher</th>
                  {canManage && <th className="py-3 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFEAE3]">
                {assignmentsQuery.data?.length === 0 ? (
                  <tr>
                    <td colSpan={canManage ? 5 : 4} className="py-8 text-center text-[#706760]">
                      No allocations yet. Use &ldquo;Assign All Core Subjects&rdquo; above to get
                      started in one click.
                    </td>
                  </tr>
                ) : (
                  assignmentsQuery.data?.map((row) => (
                    <tr key={row.id} className="hover:bg-[#FCFBF9]">
                      <td className="py-2.5 pr-4 font-mono text-xs text-[#8A7F76]">
                        {row.academic_year_name}
                      </td>
                      <td className="py-2.5 pr-4 font-semibold text-[#1A1614]">
                        {row.stream_label}
                      </td>
                      <td className="py-2.5 pr-4 text-[#3D3631]">
                        {row.subject_name}{' '}
                        <span className="font-mono text-xs text-[#9A9087]">
                          ({row.subject_code})
                        </span>
                      </td>
                      <td className="py-2.5 pr-4">
                        {canManage ? (
                          <select
                            aria-label={`Teacher for ${row.stream_label} ${row.subject_name}`}
                            value={row.teacher_membership_id ?? ''}
                            onChange={(e) =>
                              reassignTeacherMutation.mutate({
                                id: row.id,
                                teacherId: e.target.value || null,
                              })
                            }
                            className="rounded border border-[#E2D9CE] bg-white px-2.5 py-1 text-xs text-[#1A1614] focus:border-[#EA580C] focus:outline-none"
                          >
                            <option value="">Unassigned</option>
                            {teachersQuery.data?.map((t) => (
                              <option key={t.membership_id} value={t.membership_id}>
                                {t.full_name}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <span className="text-[#3D3631]">{row.teacher_name ?? 'Unassigned'}</span>
                        )}
                      </td>
                      {canManage && (
                        <td className="py-2.5 text-right">
                          <button
                            type="button"
                            aria-label={`Remove ${row.subject_name} from ${row.stream_label}`}
                            onClick={() => deleteAllocationMutation.mutate(row.id)}
                            className="rounded p-1 text-[#9A9087] hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 5: Syllabus Topics / CBC Strands */}
      {activeTab === 'topics' && (
        <div className="space-y-5">
          {canManage && (
            <form
              onSubmit={(e) => onSubmit(e, () => createTopicMutation.mutate())}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                Add syllabus topic / CBC strand
              </h2>
              <div className="grid gap-3 sm:grid-cols-6">
                <select
                  required
                  value={topicGradeId}
                  onChange={(e) => setTopicGradeId(e.target.value)}
                  aria-label="Grade level"
                  className="sk-input"
                >
                  <option value="">Grade...</option>
                  {gradesQuery.data?.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}
                    </option>
                  ))}
                </select>
                <select
                  required
                  value={topicSubjectId}
                  onChange={(e) => setTopicSubjectId(e.target.value)}
                  aria-label="Subject"
                  className="sk-input"
                >
                  <option value="">Subject...</option>
                  {subjectsQuery.data?.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  required
                  placeholder="Topic / Strand title"
                  value={topicTitle}
                  onChange={(e) => setTopicTitle(e.target.value)}
                  className="sk-input sm:col-span-2"
                />
                <input
                  type="text"
                  placeholder="Code (e.g. STR-1.1)"
                  value={topicStrandCode}
                  onChange={(e) => setTopicStrandCode(e.target.value)}
                  className="sk-input font-mono text-xs"
                />
                <select
                  value={topicTermNum}
                  onChange={(e) => setTopicTermNum(e.target.value)}
                  aria-label="Term"
                  className="sk-input"
                >
                  <option value="1">Term 1</option>
                  <option value="2">Term 2</option>
                  <option value="3">Term 3</option>
                  <option value="">Any term</option>
                </select>
              </div>
              <button type="submit" className="sk-btn-primary mt-3">
                <Plus className="size-3.5" aria-hidden="true" />
                Add Topic
              </button>
            </form>
          )}

          <div className="flex flex-wrap gap-3">
            <select
              value={topicFilterGrade}
              onChange={(e) => setTopicFilterGrade(e.target.value)}
              aria-label="Filter topics by grade"
              className="sk-input"
            >
              <option value="">All Grades</option>
              {gradesQuery.data?.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
            <select
              value={topicFilterSubject}
              onChange={(e) => setTopicFilterSubject(e.target.value)}
              aria-label="Filter topics by subject"
              className="sk-input"
            >
              <option value="">All Subjects</option>
              {subjectsQuery.data?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="overflow-x-auto border-t border-[#EBE5DD]">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                <tr>
                  <th className="py-3 pr-4">Grade</th>
                  <th className="py-3 pr-4">Subject</th>
                  <th className="py-3 pr-4">Code</th>
                  <th className="py-3 pr-4">Topic / Strand</th>
                  <th className="py-3 pr-4">Term</th>
                  {canManage && <th className="py-3 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFEAE3]">
                {topicsQuery.data?.length === 0 ? (
                  <tr>
                    <td colSpan={canManage ? 6 : 5} className="py-8 text-center text-[#706760]">
                      No syllabus topics match this filter. Click &ldquo;Sync Defaults&rdquo; above
                      to populate starter topics.
                    </td>
                  </tr>
                ) : (
                  topicsQuery.data?.map((t) => (
                    <tr key={t.id} className="hover:bg-[#FCFBF9]">
                      <td className="py-2.5 pr-4 font-mono text-xs font-semibold text-[#C2410C]">
                        {t.grade_code}
                      </td>
                      <td className="py-2.5 pr-4 text-[#3D3631]">{t.subject_name}</td>
                      <td className="py-2.5 pr-4 font-mono text-xs text-[#8A7F76]">
                        {t.strand_code ?? '—'}
                      </td>
                      <td className="py-2.5 pr-4 font-medium text-[#1A1614]">{t.title}</td>
                      <td className="py-2.5 pr-4 text-xs text-[#706760]">
                        {t.term_number ? `Term ${t.term_number}` : '—'}
                      </td>
                      {canManage && (
                        <td className="py-2.5 text-right">
                          <button
                            type="button"
                            aria-label={`Delete ${t.title}`}
                            onClick={() => deleteTopicMutation.mutate(t.id)}
                            className="rounded p-1 text-[#9A9087] hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
