import {
  Award,
  BarChart3,
  CheckCircle2,
  ClipboardEdit,
  Download,
  FileSpreadsheet,
  Plus,
  Printer,
  Save,
  Settings2,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest, getAccessToken } from '../../lib/api'
import type {
  AcademicYearOut,
  ExamCycleOut,
  ExamCycleType,
  GradeBand,
  GradeLevelOut,
  GradingSchemeOut,
  MarksheetOut,
  MeritListOut,
  StudentListItem,
  StudentReportCardOut,
  SubjectAnalysisOut,
  SubjectOut,
} from '../../lib/types'
import { ReportCardView } from './ReportCardView'

type TabKey = 'marksheet' | 'merit_list' | 'subject_analysis' | 'report_cards'

function evaluateLocalScore(pct: number, bands: GradeBand[]): { grade: string; points: number } {
  const ordered = [...bands].sort((a, b) => b.min_score - a.min_score)
  for (const b of ordered) {
    if (pct >= b.min_score) return { grade: b.grade, points: b.points }
  }
  const last = ordered[ordered.length - 1]
  return last ? { grade: last.grade, points: last.points } : { grade: '—', points: 0 }
}

function meanPointsToLocalGrade(meanPts: number, bands: GradeBand[]): string {
  const ordered = [...bands].sort((a, b) => b.points - a.points)
  for (const b of ordered) {
    if (meanPts >= b.points - 0.5) return b.grade
  }
  return ordered[ordered.length - 1]?.grade ?? '—'
}

export function GradingPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const isStaff = activeMembership?.role !== 'guardian'
  const isAdmin =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal'
  const canExportKnec = isAdmin || activeMembership?.role === 'senior_teacher'
  const [exportingKnec, setExportingKnec] = useState<'csv' | 'xlsx' | null>(null)

  const [tab, setTab] = useState<TabKey>(isStaff ? 'marksheet' : 'report_cards')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // Shared Academic Reference Data
  const [years, setYears] = useState<AcademicYearOut[]>([])
  const [grades, setGrades] = useState<GradeLevelOut[]>([])
  const [subjects, setSubjects] = useState<SubjectOut[]>([])
  const [students, setStudents] = useState<StudentListItem[]>([])
  const [schemes, setSchemes] = useState<GradingSchemeOut[]>([])
  const [exams, setExams] = useState<ExamCycleOut[]>([])

  // Active Term & Selection Controls
  const [selectedTermId, setSelectedTermId] = useState('')
  const [selectedExamId, setSelectedExamId] = useState('')
  const [selectedStreamId, setSelectedStreamId] = useState('')
  const [selectedSubjectId, setSelectedSubjectId] = useState('')

  // New Exam Cycle Form
  const [showNewExam, setShowNewExam] = useState(false)
  const [newExamName, setNewExamName] = useState('')
  const [newExamType, setNewExamType] = useState<ExamCycleType>('cat')
  const [newExamWeight, setNewExamWeight] = useState(30)
  const [newExamMax, setNewExamMax] = useState(50)
  const [creatingExam, setCreatingExam] = useState(false)

  // Tab 1: Class Marksheet
  const [marksheet, setMarksheet] = useState<MarksheetOut | null>(null)
  const [loadingMarksheet, setLoadingMarksheet] = useState(false)
  const [draftMarks, setDraftMarks] = useState<
    Record<string, { raw: string; is_absent: boolean; remarks: string }>
  >({})
  const [savingMarks, setSavingMarks] = useState(false)

  // Tab 2: Merit List
  const [meritExamId, setMeritExamId] = useState('') // '' = weighted term
  const [meritCompareId, setMeritCompareId] = useState('')
  const [meritGradeId, setMeritGradeId] = useState('')
  const [meritStreamId, setMeritStreamId] = useState('')
  const [meritGender, setMeritGender] = useState('')
  const [meritBoarding, setMeritBoarding] = useState('')
  const [meritList, setMeritList] = useState<MeritListOut | null>(null)
  const [loadingMerit, setLoadingMerit] = useState(false)

  // Tab 3: Subject Analysis
  const [subjectAnalysis, setSubjectAnalysis] = useState<SubjectAnalysisOut | null>(null)
  const [loadingAnalysis, setLoadingAnalysis] = useState(false)

  // Tab 4: Official Report Cards & Grading Scale Settings
  const [reportStudentId, setReportStudentId] = useState('')
  const [reportCard, setReportCard] = useState<StudentReportCardOut | null>(null)
  const [loadingReport, setLoadingReport] = useState(false)
  const [showScaleEditor, setShowScaleEditor] = useState(false)
  const [editingBands, setEditingBands] = useState<GradeBand[]>([])
  const [savingScale, setSavingScale] = useState(false)

  const allTerms = useMemo(
    () => years.flatMap((y) => y.terms.map((t) => ({ ...t, year_name: y.name }))),
    [years],
  )
  const allStreams = useMemo(
    () =>
      grades.flatMap((g) =>
        g.streams.map((s) => ({
          id: s.id,
          grade_id: g.id,
          label: `${g.name} ${s.name}`,
        })),
      ),
    [grades],
  )

  const loadBootstrap = useCallback(async () => {
    if (!activeSchoolId) return
    setError(null)
    try {
      const [yearData, gradeData, subjData, studentData, schemeData] = await Promise.all([
        apiRequest<AcademicYearOut[]>('/api/v1/academics/years', { requireSchool: true }),
        apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', { requireSchool: true }),
        apiRequest<SubjectOut[]>('/api/v1/academics/subjects', { requireSchool: true }),
        apiRequest<StudentListItem[]>('/api/v1/students', { requireSchool: true }),
        apiRequest<GradingSchemeOut[]>('/api/v1/grading/schemes', { requireSchool: true }),
      ])
      setYears(yearData)
      setGrades(gradeData)
      setSubjects(subjData)
      setStudents(studentData)
      setSchemes(schemeData)
      if (schemeData[0]) {
        setEditingBands(schemeData[0].bands)
      }

      const terms = yearData.flatMap((y) => y.terms)
      const currentTerm = terms.find((t) => t.is_current) ?? terms[0]
      if (currentTerm) {
        setSelectedTermId((prev) => prev || currentTerm.id)
      }

      const streams = gradeData.flatMap((g) => g.streams)
      // Prefer a stream that actually has students enrolled (e.g. Grade 7 East)
      const streamWithStudents =
        streams.find((s) => studentData.some((st) => st.current_stream_id === s.id)) ?? streams[0]
      if (streamWithStudents) {
        setSelectedStreamId((prev) => prev || streamWithStudents.id)
      }
      if (subjData[0]) {
        setSelectedSubjectId((prev) => prev || subjData[0].id)
      }
      if (studentData[0]) {
        setReportStudentId((prev) => prev || studentData[0].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load grading workspace')
    }
  }, [activeSchoolId])

  useEffect(() => {
    void loadBootstrap()
  }, [loadBootstrap])

  // Load Exam Cycles whenever selectedTermId changes
  const loadExams = useCallback(async () => {
    if (!selectedTermId) return
    try {
      const data = await apiRequest<ExamCycleOut[]>(
        `/api/v1/grading/exams?term_id=${selectedTermId}`,
        { requireSchool: true },
      )
      setExams(data)
      setSelectedExamId((prev) =>
        data.some((e) => e.id === prev) ? prev : data[data.length - 1]?.id ?? '',
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load exam cycles')
    }
  }, [selectedTermId])

  useEffect(() => {
    void loadExams()
  }, [loadExams])

  // Load Tab 1: Class Marksheet
  const loadMarksheet = useCallback(async () => {
    if (!isStaff || !selectedExamId || !selectedStreamId || !selectedSubjectId) return
    setLoadingMarksheet(true)
    setError(null)
    try {
      const qs = new URLSearchParams({
        exam_cycle_id: selectedExamId,
        stream_id: selectedStreamId,
        subject_id: selectedSubjectId,
      })
      const data = await apiRequest<MarksheetOut>(`/api/v1/grading/marksheet?${qs}`, {
        requireSchool: true,
      })
      setMarksheet(data)
      const initDraft: Record<string, { raw: string; is_absent: boolean; remarks: string }> = {}
      data.rows.forEach((r) => {
        initDraft[r.student_id] = {
          raw: r.raw_score !== null ? String(r.raw_score) : '',
          is_absent: r.is_absent,
          remarks: r.remarks ?? '',
        }
      })
      setDraftMarks(initDraft)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load class marksheet')
    } finally {
      setLoadingMarksheet(false)
    }
  }, [isStaff, selectedExamId, selectedStreamId, selectedSubjectId])

  useEffect(() => {
    if (tab === 'marksheet') void loadMarksheet()
  }, [tab, loadMarksheet])

  // Load Tab 2: Merit List
  const loadMeritList = useCallback(async () => {
    if (!isStaff || !selectedTermId) return
    setLoadingMerit(true)
    setError(null)
    try {
      const qs = new URLSearchParams({ term_id: selectedTermId })
      if (meritExamId) qs.set('exam_cycle_id', meritExamId)
      if (meritCompareId) qs.set('compare_exam_id', meritCompareId)
      if (meritGradeId) qs.set('grade_level_id', meritGradeId)
      if (meritStreamId) qs.set('stream_id', meritStreamId)
      if (meritGender) qs.set('gender', meritGender)
      if (meritBoarding) qs.set('boarding_status', meritBoarding)
      const data = await apiRequest<MeritListOut>(`/api/v1/grading/merit-list?${qs}`, {
        requireSchool: true,
      })
      setMeritList(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load merit list')
    } finally {
      setLoadingMerit(false)
    }
  }, [
    isStaff,
    selectedTermId,
    meritExamId,
    meritCompareId,
    meritGradeId,
    meritStreamId,
    meritGender,
    meritBoarding,
  ])

  useEffect(() => {
    if (tab === 'merit_list') void loadMeritList()
  }, [tab, loadMeritList])

  // Load Tab 3: Subject Analysis
  const loadSubjectAnalysis = useCallback(async () => {
    if (!isStaff || !selectedTermId) return
    setLoadingAnalysis(true)
    setError(null)
    try {
      const qs = new URLSearchParams({ term_id: selectedTermId })
      if (meritExamId) qs.set('exam_cycle_id', meritExamId)
      if (meritCompareId) qs.set('compare_exam_id', meritCompareId)
      if (meritGradeId) qs.set('grade_level_id', meritGradeId)
      if (meritStreamId) qs.set('stream_id', meritStreamId)
      const data = await apiRequest<SubjectAnalysisOut>(
        `/api/v1/grading/subject-analysis?${qs}`,
        { requireSchool: true },
      )
      setSubjectAnalysis(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load subject analysis')
    } finally {
      setLoadingAnalysis(false)
    }
  }, [isStaff, selectedTermId, meritExamId, meritCompareId, meritGradeId, meritStreamId])

  useEffect(() => {
    if (tab === 'subject_analysis') void loadSubjectAnalysis()
  }, [tab, loadSubjectAnalysis])

  // Load Tab 4: Official Report Card
  const loadReportCard = useCallback(async () => {
    if (!reportStudentId || !selectedTermId) return
    setLoadingReport(true)
    setError(null)
    try {
      const data = await apiRequest<StudentReportCardOut>(
        `/api/v1/grading/report-card/${reportStudentId}?term_id=${selectedTermId}`,
        { requireSchool: true },
      )
      setReportCard(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load report card')
    } finally {
      setLoadingReport(false)
    }
  }, [reportStudentId, selectedTermId])

  useEffect(() => {
    if (tab === 'report_cards') void loadReportCard()
  }, [tab, loadReportCard])

  // Live Auto-Calculation for Class Marks Entry (updates on every keystroke!)
  const liveCalc = useMemo(() => {
    if (!marksheet) return null
    const maxScore = marksheet.exam_cycle.max_score || 100
    const bands = marksheet.grading_scheme.bands
    const pcts: number[] = []
    const pts: number[] = []
    let absentCount = 0
    const dist: Record<string, number> = {}
    bands.forEach((b) => {
      dist[b.grade] = 0
    })

    const perRow: Record<
      string,
      { pct: number | null; grade: string | null; points: number | null; invalid: boolean }
    > = {}

    marksheet.rows.forEach((r) => {
      const d = draftMarks[r.student_id]
      if (!d) {
        perRow[r.student_id] = { pct: null, grade: null, points: null, invalid: false }
        return
      }
      if (d.is_absent) {
        absentCount += 1
        perRow[r.student_id] = { pct: null, grade: 'ABS', points: null, invalid: false }
        return
      }
      const trimmed = d.raw.trim()
      if (!trimmed) {
        perRow[r.student_id] = { pct: null, grade: null, points: null, invalid: false }
        return
      }
      const num = Number(trimmed)
      if (Number.isNaN(num) || num < 0 || num > maxScore) {
        perRow[r.student_id] = { pct: null, grade: null, points: null, invalid: true }
        return
      }
      const pct = Math.round((num / maxScore) * 10000) / 100
      const ev = evaluateLocalScore(pct, bands)
      pcts.push(pct)
      pts.push(ev.points)
      dist[ev.grade] = (dist[ev.grade] ?? 0) + 1
      perRow[r.student_id] = { pct, grade: ev.grade, points: ev.points, invalid: false }
    })

    const meanPct = pcts.length ? Math.round((pcts.reduce((a, b) => a + b, 0) / pcts.length) * 100) / 100 : null
    const meanPts = pts.length ? Math.round((pts.reduce((a, b) => a + b, 0) / pts.length) * 100) / 100 : null
    const meanGrade = meanPts !== null ? meanPointsToLocalGrade(meanPts, bands) : null
    return {
      perRow,
      enteredCount: pcts.length,
      absentCount,
      meanPct,
      meanPts,
      meanGrade,
      highest: pcts.length ? Math.max(...pcts) : null,
      lowest: pcts.length ? Math.min(...pcts) : null,
      dist,
    }
  }, [marksheet, draftMarks])

  async function handleSaveClassMarks() {
    if (!marksheet) return
    const entries = marksheet.rows
      .map((r) => {
        const d = draftMarks[r.student_id]
        if (!d) return null
        if (d.is_absent) {
          return { student_id: r.student_id, raw_score: null, is_absent: true, remarks: d.remarks || null }
        }
        const trimmed = d.raw.trim()
        if (!trimmed) return null
        return {
          student_id: r.student_id,
          raw_score: Number(trimmed),
          is_absent: false,
          remarks: d.remarks || null,
        }
      })
      .filter((x): x is NonNullable<typeof x> => x !== null)

    if (!entries.length) {
      setError('Enter at least one student mark before saving.')
      return
    }
    setSavingMarks(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await apiRequest<MarksheetOut>('/api/v1/grading/marksheet/bulk', {
        method: 'PUT',
        requireSchool: true,
        body: {
          exam_cycle_id: marksheet.exam_cycle.id,
          stream_id: marksheet.stream_id,
          subject_id: marksheet.subject_id,
          entries,
        },
      })
      setMarksheet(updated)
      setNotice(
        `Saved ${entries.length} marks for ${updated.stream_label} (${updated.subject_name}). Class mean: ${updated.summary.mean_percentage ?? '—'}% (${updated.summary.mean_grade ?? '—'}) · synced to Student Profiles.`,
      )
      void loadExams()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save class marks')
    } finally {
      setSavingMarks(false)
    }
  }

  async function handleCreateExam(e: React.FormEvent) {
    e.preventDefault()
    if (!selectedTermId) return
    setCreatingExam(true)
    setError(null)
    try {
      const created = await apiRequest<ExamCycleOut>('/api/v1/grading/exams', {
        method: 'POST',
        requireSchool: true,
        body: {
          term_id: selectedTermId,
          name: newExamName.trim(),
          exam_type: newExamType,
          weight_percent: newExamWeight,
          max_score: newExamMax,
        },
      })
      setShowNewExam(false)
      setNewExamName('')
      setNotice(`Exam cycle "${created.name}" created (max ${created.max_score}, weight ${created.weight_percent}%).`)
      await loadExams()
      setSelectedExamId(created.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create exam cycle')
    } finally {
      setCreatingExam(false)
    }
  }

  async function handleSaveScale() {
    if (!schemes[0]) return
    setSavingScale(true)
    setError(null)
    try {
      const updated = await apiRequest<GradingSchemeOut>(
        `/api/v1/grading/schemes/${schemes[0].id}`,
        {
          method: 'PUT',
          requireSchool: true,
          body: { bands: editingBands },
        },
      )
      setSchemes([updated])
      setShowScaleEditor(false)
      setNotice('School grading scale updated.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save grading scale')
    } finally {
      setSavingScale(false)
    }
  }

  async function handleKnecExport(format: 'csv' | 'xlsx') {
    if (!selectedTermId || !activeSchoolId) return
    setExportingKnec(format)
    setError(null)
    try {
      const qs = new URLSearchParams({ term_id: selectedTermId, format })
      if (meritGradeId) qs.set('grade_level_id', meritGradeId)
      if (meritStreamId) qs.set('stream_id', meritStreamId)
      const token = getAccessToken()
      const apiBase = import.meta.env.VITE_API_BASE_URL ?? ''
      const res = await fetch(`${apiBase}/api/v1/grading/exports/knec-sba?${qs}`, {
        credentials: 'include',
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          'X-School-Id': activeSchoolId,
        },
      })
      if (!res.ok) {
        const msg = await res.text()
        throw new Error(msg || `KNEC SBA export failed (${res.status})`)
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `knec-sba-export.${format}`
      a.click()
      URL.revokeObjectURL(url)
      setNotice(`KNEC CBA / SBA compliance report downloaded (${format.toUpperCase()}).`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'KNEC SBA export failed')
    } finally {
      setExportingKnec(null)
    }
  }

  function exportMeritCsv() {
    if (!meritList) return
    const header = [
      'Overall Rank',
      'Stream Rank',
      'Adm No',
      'Student Name',
      'Stream',
      'Gender',
      'Boarding',
      'Subjects',
      'Total Marks',
      'Mean %',
      'Mean Points',
      'Mean Grade',
      'Deviation',
    ]
    const rows = meritList.rows.map((r) => [
      r.overall_rank,
      r.stream_rank,
      r.admission_number,
      `"${r.full_name}"`,
      `"${r.stream_label}"`,
      r.gender,
      r.boarding_status,
      r.subjects_done,
      r.total_marks,
      r.mean_percentage,
      r.mean_points,
      r.mean_grade,
      r.deviation ?? '',
    ])
    const csv = [header.join(','), ...rows.map((r) => r.join(','))].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `merit-list-${meritList.term_name.toLowerCase().replace(/\s+/g, '-')}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const primaryScheme = schemes[0]

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="no-print flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            {isStaff ? 'Zeraki-Standard Academic Analytics' : 'Official Parent Portal'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            {isStaff ? 'Grading, Merit Lists & Report Cards' : 'Termly Report Cards'}
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            {isStaff
              ? `Record class marks with live mean-score & ${primaryScheme?.name ?? 'CBC / KNEC'} grading calculations, merit rankings, deviations, and printable report forms.`
              : 'View and print your children’s official termly report cards, subject performance, and teacher remarks.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedTermId}
            onChange={(e) => setSelectedTermId(e.target.value)}
            className="sk-input !py-1.5 text-xs font-medium"
            aria-label="Select Term"
          >
            {allTerms.map((t) => (
              <option key={t.id} value={t.id}>
                {t.year_name} · {t.name}
              </option>
            ))}
          </select>

          {canExportKnec && selectedTermId && (
            <>
              <button
                type="button"
                disabled={exportingKnec !== null}
                onClick={() => void handleKnecExport('csv')}
                className="sk-btn-secondary !py-1.5 !text-xs"
              >
                <Download className="size-3.5 text-[#EA580C]" />
                {exportingKnec === 'csv' ? 'Exporting...' : 'KNEC SBA CSV'}
              </button>
              <button
                type="button"
                disabled={exportingKnec !== null}
                onClick={() => void handleKnecExport('xlsx')}
                className="sk-btn-secondary !py-1.5 !text-xs"
              >
                <FileSpreadsheet className="size-3.5 text-emerald-700" />
                {exportingKnec === 'xlsx' ? 'Exporting...' : 'KNEC SBA Excel'}
              </button>
            </>
          )}

          {isAdmin && (
            <button
              type="button"
              onClick={() => setShowScaleEditor((v) => !v)}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <Settings2 className="size-3.5 text-[#EA580C]" />
              Grading Scale
            </button>
          )}
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="no-print rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="no-print flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0" />
            {notice}
          </span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="text-xs font-semibold underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Collapsible Admin Grading Scale Editor */}
      {isAdmin && showScaleEditor && primaryScheme && (
        <div className="no-print sk-card space-y-3 p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-[#1A1614]">{primaryScheme.name}</h2>
              <p className="text-xs text-[#706760]">
                Customize percentage boundaries and grade points used across class marksheets, merit
                lists, and report cards.
              </p>
            </div>
            <button
              type="button"
              disabled={savingScale}
              onClick={() => void handleSaveScale()}
              className="sk-btn-primary !py-1.5 !text-xs"
            >
              <Save className="size-3.5" />
              {savingScale ? 'Saving...' : 'Save Scale'}
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#EBE5DD] text-[11px] text-[#706760]">
                  <th className="py-1.5 pr-3">Grade</th>
                  <th className="py-1.5 pr-3">Min %</th>
                  <th className="py-1.5 pr-3">Max %</th>
                  <th className="py-1.5 pr-3">Points</th>
                  <th className="py-1.5">Default Remark</th>
                </tr>
              </thead>
              <tbody>
                {editingBands.map((b, idx) => (
                  <tr key={b.grade} className="border-b border-[#F2ECE5]">
                    <td className="py-1.5 pr-3 font-mono font-bold text-[#C2410C]">{b.grade}</td>
                    <td className="py-1.5 pr-3">
                      <input
                        type="number"
                        step="0.5"
                        value={b.min_score}
                        onChange={(e) => {
                          const next = [...editingBands]
                          next[idx] = { ...next[idx], min_score: Number(e.target.value) }
                          setEditingBands(next)
                        }}
                        className="sk-input w-20 !py-1 font-mono text-xs"
                      />
                    </td>
                    <td className="py-1.5 pr-3">
                      <input
                        type="number"
                        step="0.5"
                        value={b.max_score}
                        onChange={(e) => {
                          const next = [...editingBands]
                          next[idx] = { ...next[idx], max_score: Number(e.target.value) }
                          setEditingBands(next)
                        }}
                        className="sk-input w-20 !py-1 font-mono text-xs"
                      />
                    </td>
                    <td className="py-1.5 pr-3">
                      <input
                        type="number"
                        step="0.5"
                        value={b.points}
                        onChange={(e) => {
                          const next = [...editingBands]
                          next[idx] = { ...next[idx], points: Number(e.target.value) }
                          setEditingBands(next)
                        }}
                        className="sk-input w-16 !py-1 font-mono text-xs"
                      />
                    </td>
                    <td className="py-1.5">
                      <input
                        value={b.remark ?? ''}
                        onChange={(e) => {
                          const next = [...editingBands]
                          next[idx] = { ...next[idx], remark: e.target.value }
                          setEditingBands(next)
                        }}
                        className="sk-input w-full !py-1 text-xs"
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Staff Tab Bar */}
      {isStaff && (
        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex flex-wrap rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
            {[
              { key: 'marksheet', label: 'Class Marks Entry', icon: ClipboardEdit },
              { key: 'merit_list', label: 'Merit List & Deviations', icon: FileSpreadsheet },
              { key: 'subject_analysis', label: 'Subject Analysis', icon: BarChart3 },
              { key: 'report_cards', label: 'Official Report Cards', icon: Award },
            ].map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key as TabKey)}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  tab === key
                    ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                    : 'text-[#706760] hover:text-[#1A1614]'
                }`}
              >
                <Icon className={`size-3.5 ${tab === key ? 'text-[#EA580C]' : ''}`} />
                {label}
              </button>
            ))}
          </div>

          {tab === 'marksheet' && (
            <button
              type="button"
              onClick={() => setShowNewExam((v) => !v)}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <Plus className="size-3.5 text-[#EA580C]" />
              {showNewExam ? 'Close Exam Form' : 'New Exam Cycle'}
            </button>
          )}
        </div>
      )}

      {/* Create New Exam Cycle Form */}
      {isStaff && showNewExam && (
        <form onSubmit={handleCreateExam} className="no-print sk-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-5">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-[#5C534C]">Exam Name *</label>
            <input
              required
              value={newExamName}
              onChange={(e) => setNewExamName(e.target.value)}
              placeholder="e.g. CAT 2 or Term 1 Mock"
              className="sk-input w-full text-xs"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#5C534C]">Type</label>
            <select
              value={newExamType}
              onChange={(e) => setNewExamType(e.target.value as ExamCycleType)}
              className="sk-input w-full text-xs"
            >
              <option value="opener">Opener</option>
              <option value="cat">CAT</option>
              <option value="midterm">Mid-Term</option>
              <option value="endterm">End-Term</option>
              <option value="mock">Mock</option>
            </select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">Weight %</label>
              <input
                type="number"
                min={1}
                max={100}
                value={newExamWeight}
                onChange={(e) => setNewExamWeight(Number(e.target.value))}
                className="sk-input w-full text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#5C534C]">Out Of</label>
              <input
                type="number"
                min={5}
                max={500}
                value={newExamMax}
                onChange={(e) => setNewExamMax(Number(e.target.value))}
                className="sk-input w-full text-xs"
              />
            </div>
          </div>
          <div className="flex items-end">
            <button type="submit" disabled={creatingExam} className="sk-btn-primary w-full !py-2 !text-xs">
              {creatingExam ? 'Creating...' : 'Create Exam'}
            </button>
          </div>
        </form>
      )}

      {/* ================================================================= */}
      {/* TAB 1: CLASS MARKS ENTRY WITH LIVE MEAN SCORE & AUTO CALCULATIONS */}
      {/* ================================================================= */}
      {isStaff && tab === 'marksheet' && (
        <div className="space-y-4">
          {/* Selector Bar */}
          <div className="sk-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-[11px] font-semibold uppercase text-[#706760]">
                Exam Cycle
              </label>
              <select
                value={selectedExamId}
                onChange={(e) => setSelectedExamId(e.target.value)}
                className="sk-input w-full text-xs font-medium"
              >
                {exams.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.name} (/{ex.max_score} · {ex.weight_percent}%)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold uppercase text-[#706760]">
                Class / Stream
              </label>
              <select
                value={selectedStreamId}
                onChange={(e) => setSelectedStreamId(e.target.value)}
                className="sk-input w-full text-xs font-medium"
              >
                {allStreams.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold uppercase text-[#706760]">
                Subject
              </label>
              <select
                value={selectedSubjectId}
                onChange={(e) => setSelectedSubjectId(e.target.value)}
                className="sk-input w-full text-xs font-medium"
              >
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.code})
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <button
                type="button"
                disabled={savingMarks || !marksheet}
                onClick={() => void handleSaveClassMarks()}
                className="sk-btn-primary w-full !py-2"
              >
                <Save className="size-4" />
                {savingMarks ? 'Saving Class Marks...' : 'Save Class Marks'}
              </button>
            </div>
          </div>

          {loadingMarksheet ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Loading class marksheet...
            </div>
          ) : marksheet && liveCalc ? (
            <>
              {/* Live Class Auto-Calculation Summary Strip */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                <div className="sk-card p-3.5">
                  <p className="text-[11px] font-medium text-[#706760]">Class Mean Score</p>
                  <p className="mt-1 font-mono text-xl font-bold tabular-nums text-[#1A1614]">
                    {liveCalc.meanPct !== null ? `${liveCalc.meanPct.toFixed(1)}%` : '—'}
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] font-medium text-[#706760]">Mean Points &amp; Grade</p>
                  <p className="mt-1 font-mono text-xl font-bold tabular-nums text-[#C2410C]">
                    {liveCalc.meanPts !== null ? liveCalc.meanPts.toFixed(2) : '—'}{' '}
                    <span className="text-sm">({liveCalc.meanGrade ?? '—'})</span>
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] font-medium text-[#706760]">Highest / Lowest</p>
                  <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#1A1614]">
                    {liveCalc.highest !== null ? `${liveCalc.highest.toFixed(0)}%` : '—'} /{' '}
                    {liveCalc.lowest !== null ? `${liveCalc.lowest.toFixed(0)}%` : '—'}
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] font-medium text-[#706760]">Marks Recorded</p>
                  <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#1A1614]">
                    {liveCalc.enteredCount} / {marksheet.rows.length}
                    {liveCalc.absentCount > 0 && (
                      <span className="ml-1 text-xs font-normal text-[#8A7F76]">
                        ({liveCalc.absentCount} abs)
                      </span>
                    )}
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] font-medium text-[#706760]">Subject Teacher</p>
                  <p className="mt-1 truncate text-sm font-semibold text-[#1A1614]">
                    {marksheet.teacher_name ?? 'Unassigned'}
                  </p>
                  {marksheet.teacher_staff_number && (
                    <p className="font-mono text-[11px] text-[#C2410C]">
                      {marksheet.teacher_staff_number}
                    </p>
                  )}
                </div>
              </div>

              {marksheet.excluded_exempt_count > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900">
                  <strong>{marksheet.excluded_exempt_count} student(s)</strong> opted out of{' '}
                  {marksheet.subject_name} on their profile and are automatically excluded from this
                  marksheet.
                </div>
              )}

              {/* Spreadsheet Marksheet Grid */}
              <div className="sk-card overflow-x-auto">
                {marksheet.rows.length === 0 ? (
                  <p className="p-8 text-center text-sm text-[#706760]">
                    No active students enrolled in {marksheet.stream_label} for this subject.
                  </p>
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] font-semibold uppercase tracking-wide text-[#706760]">
                        <th className="px-4 py-2.5">Adm No</th>
                        <th className="px-4 py-2.5">Student</th>
                        <th className="w-32 px-3 py-2.5">
                          Score (/{marksheet.exam_cycle.max_score})
                        </th>
                        <th className="w-16 px-2 py-2.5 text-center">Abs</th>
                        <th className="w-20 px-3 py-2.5 text-right">%</th>
                        <th className="w-20 px-3 py-2.5 text-center">Grade</th>
                        <th className="w-16 px-2 py-2.5 text-center">Pts</th>
                        <th className="px-4 py-2.5">Teacher Remark</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F2ECE5]">
                      {marksheet.rows.map((row) => {
                        const d = draftMarks[row.student_id] ?? {
                          raw: '',
                          is_absent: false,
                          remarks: '',
                        }
                        const calc = liveCalc.perRow[row.student_id]
                        return (
                          <tr key={row.student_id} className="hover:bg-[#FCFBF9]">
                            <td className="px-4 py-2.5 font-mono font-semibold text-[#5C534C]">
                              {row.admission_number}
                            </td>
                            <td className="px-4 py-2.5">
                              <div className="flex items-center gap-2.5">
                                {row.photo_url ? (
                                  <img
                                    src={row.photo_url}
                                    alt={row.full_name}
                                    className="size-7 rounded-full object-cover ring-1 ring-[#E6DFD6]"
                                  />
                                ) : (
                                  <span className="flex size-7 items-center justify-center rounded-full bg-[#FFF4EC] text-[10px] font-bold text-[#C2410C]">
                                    {row.full_name[0]}
                                  </span>
                                )}
                                <span className="font-semibold text-[#1A1614]">
                                  {row.full_name}
                                </span>
                              </div>
                            </td>
                            <td className="px-3 py-2">
                              <input
                                type="number"
                                step="0.5"
                                min={0}
                                max={marksheet.exam_cycle.max_score}
                                disabled={d.is_absent}
                                value={d.is_absent ? '' : d.raw}
                                onChange={(e) =>
                                  setDraftMarks((prev) => ({
                                    ...prev,
                                    [row.student_id]: { ...d, raw: e.target.value },
                                  }))
                                }
                                placeholder={`0–${marksheet.exam_cycle.max_score}`}
                                className={`sk-input w-24 !py-1.5 font-mono text-xs tabular-nums ${
                                  calc?.invalid ? 'border-red-500 bg-red-50' : ''
                                }`}
                              />
                            </td>
                            <td className="px-2 py-2 text-center">
                              <input
                                type="checkbox"
                                checked={d.is_absent}
                                onChange={(e) =>
                                  setDraftMarks((prev) => ({
                                    ...prev,
                                    [row.student_id]: {
                                      ...d,
                                      is_absent: e.target.checked,
                                    },
                                  }))
                                }
                                className="size-4 accent-[#EA580C]"
                              />
                            </td>
                            <td className="px-3 py-2 text-right font-mono font-semibold tabular-nums text-[#1A1614]">
                              {calc?.pct !== null && calc?.pct !== undefined
                                ? `${calc.pct.toFixed(1)}%`
                                : '—'}
                            </td>
                            <td className="px-3 py-2 text-center">
                              {calc?.grade ? (
                                <span
                                  className={`inline-block rounded px-2 py-0.5 font-mono text-[11px] font-bold ${
                                    calc.grade === 'ABS'
                                      ? 'bg-stone-100 text-stone-500'
                                      : 'bg-[#FFF4EC] text-[#C2410C]'
                                  }`}
                                >
                                  {calc.grade}
                                </span>
                              ) : (
                                '—'
                              )}
                            </td>
                            <td className="px-2 py-2 text-center font-mono tabular-nums text-[#5C534C]">
                              {calc?.points !== null && calc?.points !== undefined
                                ? calc.points
                                : '—'}
                            </td>
                            <td className="px-4 py-2">
                              <input
                                value={d.remarks}
                                onChange={(e) =>
                                  setDraftMarks((prev) => ({
                                    ...prev,
                                    [row.student_id]: { ...d, remarks: e.target.value },
                                  }))
                                }
                                placeholder="Auto-filled from grading scale if left blank"
                                className="sk-input w-full !py-1 text-xs"
                              />
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          ) : null}
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 2: MERIT LIST & DEVIATION ANALYSIS (ZERAKI ANALYTICS STYLE)   */}
      {/* ================================================================= */}
      {isStaff && tab === 'merit_list' && (
        <div className="space-y-4">
          <div className="no-print sk-card grid grid-cols-2 gap-3 p-4 sm:grid-cols-6">
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[#706760]">
                Exam Scope
              </label>
              <select
                value={meritExamId}
                onChange={(e) => setMeritExamId(e.target.value)}
                className="sk-input w-full !py-1.5 text-xs"
              >
                <option value="">Weighted Term Aggregate</option>
                {exams.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[#706760]">
                Deviation vs
              </label>
              <select
                value={meritCompareId}
                onChange={(e) => setMeritCompareId(e.target.value)}
                className="sk-input w-full !py-1.5 text-xs"
              >
                <option value="">Auto (Previous Exam)</option>
                {exams.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[#706760]">
                Grade / Form
              </label>
              <select
                value={meritGradeId}
                onChange={(e) => {
                  setMeritGradeId(e.target.value)
                  setMeritStreamId('')
                }}
                className="sk-input w-full !py-1.5 text-xs"
              >
                <option value="">All Grades</option>
                {grades.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[#706760]">
                Stream
              </label>
              <select
                value={meritStreamId}
                onChange={(e) => setMeritStreamId(e.target.value)}
                className="sk-input w-full !py-1.5 text-xs"
              >
                <option value="">All Streams</option>
                {allStreams
                  .filter((s) => !meritGradeId || s.grade_id === meritGradeId)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.label}
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[#706760]">
                Gender
              </label>
              <select
                value={meritGender}
                onChange={(e) => setMeritGender(e.target.value)}
                className="sk-input w-full !py-1.5 text-xs"
              >
                <option value="">All</option>
                <option value="male">Boys</option>
                <option value="female">Girls</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[#706760]">
                Boarding
              </label>
              <select
                value={meritBoarding}
                onChange={(e) => setMeritBoarding(e.target.value)}
                className="sk-input w-full !py-1.5 text-xs"
              >
                <option value="">All</option>
                <option value="day">Day</option>
                <option value="boarding">Boarding</option>
              </select>
            </div>
          </div>

          {loadingMerit ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Computing merit rankings and deviations...
            </div>
          ) : meritList ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-[#5C534C]">
                  <strong>{meritList.exam_title}</strong> · {meritList.weights_summary}
                  {meritList.compare_exam_title && (
                    <span> · Deviation vs {meritList.compare_exam_title}</span>
                  )}
                </p>
                <div className="no-print flex items-center gap-2">
                  <button
                    type="button"
                    onClick={exportMeritCsv}
                    className="sk-btn-secondary !py-1.5 !text-xs"
                  >
                    <Download className="size-3.5" />
                    Export CSV
                  </button>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="sk-btn-secondary !py-1.5 !text-xs"
                  >
                    <Printer className="size-3.5" />
                    Print Merit List
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="sk-card p-3.5">
                  <p className="text-[11px] text-[#706760]">Cohort Mean %</p>
                  <p className="mt-1 font-mono text-xl font-bold tabular-nums text-[#1A1614]">
                    {meritList.class_mean_percentage !== null
                      ? `${meritList.class_mean_percentage.toFixed(1)}%`
                      : '—'}
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] text-[#706760]">Mean Points &amp; Grade</p>
                  <p className="mt-1 font-mono text-xl font-bold tabular-nums text-[#C2410C]">
                    {meritList.class_mean_points !== null
                      ? meritList.class_mean_points.toFixed(2)
                      : '—'}{' '}
                    <span className="text-sm">({meritList.class_mean_grade ?? '—'})</span>
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] text-[#706760]">Average Deviation</p>
                  <p
                    className={`mt-1 flex items-center gap-1 font-mono text-xl font-bold tabular-nums ${
                      meritList.class_deviation === null
                        ? 'text-[#706760]'
                        : meritList.class_deviation >= 0
                          ? 'text-emerald-700'
                          : 'text-rose-700'
                    }`}
                  >
                    {meritList.class_deviation !== null ? (
                      <>
                        {meritList.class_deviation >= 0 ? (
                          <TrendingUp className="size-4" />
                        ) : (
                          <TrendingDown className="size-4" />
                        )}
                        {meritList.class_deviation >= 0 ? '+' : ''}
                        {meritList.class_deviation.toFixed(2)} pts
                      </>
                    ) : (
                      '—'
                    )}
                  </p>
                </div>
                <div className="sk-card p-3.5">
                  <p className="text-[11px] text-[#706760]">Ranked Students</p>
                  <p className="mt-1 font-mono text-xl font-bold tabular-nums text-[#1A1614]">
                    {meritList.total_students}
                  </p>
                </div>
              </div>

              <div className="sk-card overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] font-semibold uppercase tracking-wide text-[#706760]">
                      <th className="px-3 py-2.5 text-center">Overall</th>
                      <th className="px-3 py-2.5 text-center">Stream</th>
                      <th className="px-3 py-2.5">Adm No</th>
                      <th className="px-3 py-2.5">Student</th>
                      <th className="px-3 py-2.5">Class</th>
                      <th className="px-3 py-2.5 text-center">Subj</th>
                      <th className="px-3 py-2.5 text-right">Mean %</th>
                      <th className="px-3 py-2.5 text-right">Mean Pts</th>
                      <th className="px-3 py-2.5 text-center">Grade</th>
                      <th className="px-3 py-2.5 text-right">Deviation</th>
                      <th className="no-print px-3 py-2.5 text-right">Report</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F2ECE5]">
                    {meritList.rows.map((r) => (
                      <tr key={r.student_id} className="hover:bg-[#FCFBF9]">
                        <td className="px-3 py-2.5 text-center font-mono font-bold text-[#1A1614]">
                          #{r.overall_rank}
                        </td>
                        <td className="px-3 py-2.5 text-center font-mono text-[#5C534C]">
                          #{r.stream_rank}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[#5C534C]">
                          {r.admission_number}
                        </td>
                        <td className="px-3 py-2.5 font-semibold text-[#1A1614]">{r.full_name}</td>
                        <td className="px-3 py-2.5 text-[#5C534C]">{r.stream_label}</td>
                        <td className="px-3 py-2.5 text-center font-mono text-[#5C534C]">
                          {r.subjects_done}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono font-semibold tabular-nums">
                          {r.mean_percentage.toFixed(1)}%
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                          {r.mean_points.toFixed(2)}
                        </td>
                        <td className="px-3 py-2.5 text-center">
                          <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono font-bold text-[#C2410C]">
                            {r.mean_grade}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono font-semibold tabular-nums">
                          {r.deviation !== null ? (
                            <span
                              className={
                                r.deviation >= 0 ? 'text-emerald-700' : 'text-rose-700'
                              }
                            >
                              {r.deviation >= 0 ? '+' : ''}
                              {r.deviation.toFixed(2)}
                            </span>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td className="no-print px-3 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => {
                              setReportStudentId(r.student_id)
                              setTab('report_cards')
                            }}
                            className="text-xs font-semibold text-[#EA580C] hover:underline"
                          >
                            Report Card
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 3: SUBJECT ANALYSIS (ZERAKI GRADE DISTRIBUTIONS & TEACHERS)   */}
      {/* ================================================================= */}
      {isStaff && tab === 'subject_analysis' && (
        <div className="space-y-4">
          <div className="no-print sk-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-4">
            <select
              value={meritExamId}
              onChange={(e) => setMeritExamId(e.target.value)}
              className="sk-input text-xs"
            >
              <option value="">Weighted Term Aggregate</option>
              {exams.map((ex) => (
                <option key={ex.id} value={ex.id}>
                  {ex.name}
                </option>
              ))}
            </select>
            <select
              value={meritGradeId}
              onChange={(e) => {
                setMeritGradeId(e.target.value)
                setMeritStreamId('')
              }}
              className="sk-input text-xs"
            >
              <option value="">All Grades</option>
              {grades.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
            <select
              value={meritStreamId}
              onChange={(e) => setMeritStreamId(e.target.value)}
              className="sk-input text-xs"
            >
              <option value="">All Streams</option>
              {allStreams
                .filter((s) => !meritGradeId || s.grade_id === meritGradeId)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
            </select>
            <button
              type="button"
              onClick={() => window.print()}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <Printer className="size-3.5" />
              Print Subject Analysis
            </button>
          </div>

          {loadingAnalysis ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Analyzing subject performance...
            </div>
          ) : subjectAnalysis ? (
            <>
              {/* Visual Mean % Bar Comparison */}
              <div className="sk-card space-y-3 p-5">
                <h2 className="text-sm font-bold text-[#1A1614]">
                  Subject Mean Comparison — {subjectAnalysis.exam_title}
                </h2>
                <div className="space-y-2.5">
                  {subjectAnalysis.subjects.map((s) => (
                    <div key={s.subject_id} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-[#1A1614]">
                          {s.subject_name}{' '}
                          <span className="font-mono text-[11px] font-normal text-[#8A7F76]">
                            ({s.subject_code})
                            {s.teacher_name
                              ? ` · ${s.teacher_name}${s.teacher_staff_number ? ` [${s.teacher_staff_number}]` : ''}`
                              : ''}
                          </span>
                        </span>
                        <span className="font-mono font-bold tabular-nums text-[#C2410C]">
                          {s.mean_percentage.toFixed(1)}% · {s.mean_points.toFixed(2)} pts (
                          {s.mean_grade})
                        </span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#F2ECE5]">
                        <div
                          className="h-full rounded-full bg-[#EA580C]"
                          style={{ width: `${Math.min(100, Math.max(4, s.mean_percentage))}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Detailed Grade Distribution Matrix */}
              <div className="sk-card overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] font-semibold text-[#706760]">
                      <th className="px-3 py-2.5">Subject</th>
                      <th className="px-2 py-2.5 text-center">Entry</th>
                      <th className="px-2 py-2.5 text-right">Mean %</th>
                      <th className="px-2 py-2.5 text-right">Pts</th>
                      <th className="px-2 py-2.5 text-center">Grade</th>
                      <th className="px-2 py-2.5 text-right">Dev</th>
                      {subjectAnalysis.grading_scheme.bands.map((b) => (
                        <th key={b.grade} className="px-2 py-2.5 text-center font-mono">
                          {b.grade}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F2ECE5]">
                    {subjectAnalysis.subjects.map((s) => (
                      <tr key={s.subject_id} className="hover:bg-[#FCFBF9]">
                        <td className="px-3 py-2.5">
                          <p className="font-semibold text-[#1A1614]">{s.subject_name}</p>
                          {s.teacher_name && (
                            <p className="text-[11px] text-[#8A7F76]">
                              {s.teacher_name}{' '}
                              {s.teacher_staff_number ? `(${s.teacher_staff_number})` : ''}
                            </p>
                          )}
                        </td>
                        <td className="px-2 py-2.5 text-center font-mono">{s.entry_count}</td>
                        <td className="px-2 py-2.5 text-right font-mono font-semibold tabular-nums">
                          {s.mean_percentage.toFixed(1)}%
                        </td>
                        <td className="px-2 py-2.5 text-right font-mono tabular-nums">
                          {s.mean_points.toFixed(2)}
                        </td>
                        <td className="px-2 py-2.5 text-center">
                          <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono font-bold text-[#C2410C]">
                            {s.mean_grade}
                          </span>
                        </td>
                        <td className="px-2 py-2.5 text-right font-mono tabular-nums">
                          {s.deviation !== null ? (
                            <span
                              className={
                                s.deviation >= 0 ? 'text-emerald-700' : 'text-rose-700'
                              }
                            >
                              {s.deviation >= 0 ? '+' : ''}
                              {s.deviation.toFixed(2)}
                            </span>
                          ) : (
                            '—'
                          )}
                        </td>
                        {subjectAnalysis.grading_scheme.bands.map((b) => {
                          const cnt = s.grade_distribution[b.grade] ?? 0
                          return (
                            <td
                              key={b.grade}
                              className={`px-2 py-2.5 text-center font-mono tabular-nums ${
                                cnt > 0 ? 'font-bold text-[#1A1614]' : 'text-[#C4BBB2]'
                              }`}
                            >
                              {cnt}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 4: OFFICIAL PRINTABLE TERMLY REPORT CARDS (STAFF & PARENTS)   */}
      {/* ================================================================= */}
      {tab === 'report_cards' && (
        <div className="space-y-4">
          <div className="no-print sk-card flex flex-wrap items-center gap-3 p-4">
            <label className="text-xs font-semibold text-[#5C534C]">
              {isStaff ? 'Select Student:' : 'Select Child:'}
            </label>
            <select
              value={reportStudentId}
              onChange={(e) => setReportStudentId(e.target.value)}
              className="sk-input min-w-[260px] text-xs font-medium"
            >
              {students.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.admission_number} — {st.full_name}
                  {st.current_stream_label ? ` (${st.current_stream_label})` : ''}
                </option>
              ))}
            </select>
          </div>

          {loadingReport ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Generating official termly report card...
            </div>
          ) : reportCard ? (
            <ReportCardView
              report={reportCard}
              canEditRemarks={isStaff}
              onUpdated={(updated) => setReportCard(updated)}
            />
          ) : (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Select a student to preview their official report card.
            </div>
          )}
        </div>
      )}
    </div>
  )
}
