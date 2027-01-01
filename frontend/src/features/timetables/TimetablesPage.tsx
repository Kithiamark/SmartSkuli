import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BellRing,
  Check,
  Download,
  LogOut,
  Pencil,
  Plus,
  Printer,
  Shuffle,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'

import { useAuth } from '../../app/AuthContext'
import { ApiError, apiRequest } from '../../lib/api'
import type {
  CurrentSchoolContextOut,
  DailyLessonStatusOut,
  GradeLevelOut,
  LessonCheckinStatus,
  PeriodBlockOut,
  ReminderDispatchSummary,
  StreamSubjectOut,
  SubjectOut,
  TeacherAttendanceStatus,
  TeacherDailyAttendanceOut,
  TeachingStaffOut,
  TimetableGenerateResult,
  TimetableSlotOut,
} from '../../lib/types'
import { getSubjectColor } from './subjectColors'

type TabId = 'timetable' | 'daily_attendance' | 'lesson_checkins'

const ALL_DAYS: { day: number; label: string; short: string }[] = [
  { day: 1, label: 'Monday', short: 'Mon' },
  { day: 2, label: 'Tuesday', short: 'Tue' },
  { day: 3, label: 'Wednesday', short: 'Wed' },
  { day: 4, label: 'Thursday', short: 'Thu' },
  { day: 5, label: 'Friday', short: 'Fri' },
  { day: 6, label: 'Saturday', short: 'Sat' },
]

function minutesBetween(start: string, end: string): number {
  const [sh, sm] = start.split(':').map(Number)
  const [eh, em] = end.split(':').map(Number)
  return eh * 60 + em - (sh * 60 + sm)
}

export function TimetablesPage() {
  const { user, activeSchoolId, activeMembership } = useAuth()
  const queryClient = useQueryClient()

  const [tab, setTab] = useState<TabId>('timetable')
  const [streamFilter, setStreamFilter] = useState('')
  const [teacherFilter, setTeacherFilter] = useState('')
  const [includeSaturdayView, setIncludeSaturdayView] = useState(false)
  const [showGenerator, setShowGenerator] = useState(false)
  const [showAddForm, setShowAddForm] = useState(false)
  const [selectedDate, setSelectedDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lastGeneration, setLastGeneration] = useState<{
    id: string
    blocks: PeriodBlockOut[]
  } | null>(null)

  const canAdmin =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    Boolean(user?.is_platform_admin)
  const isTeachingStaff = canAdmin || activeMembership?.role === 'teacher'

  const schoolCtxQuery = useQuery({
    queryKey: ['school-current', activeSchoolId],
    queryFn: () => apiRequest<CurrentSchoolContextOut>('/api/v1/schools/current', { requireSchool: true }),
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

  const streamSubjectsQuery = useQuery({
    queryKey: ['academics-assignments', activeSchoolId],
    queryFn: () =>
      apiRequest<StreamSubjectOut[]>('/api/v1/academics/stream-subjects', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const teachersQuery = useQuery({
    queryKey: ['academics-teachers', activeSchoolId],
    queryFn: () =>
      apiRequest<TeachingStaffOut[]>('/api/v1/academics/teachers', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const slotsQuery = useQuery({
    queryKey: ['timetable-slots', activeSchoolId, streamFilter, teacherFilter],
    queryFn: () => {
      const params = new URLSearchParams()
      if (streamFilter) params.set('stream_id', streamFilter)
      if (teacherFilter) params.set('teacher_membership_id', teacherFilter)
      const qs = params.toString() ? `?${params.toString()}` : ''
      return apiRequest<TimetableSlotOut[]>(`/api/v1/timetables/slots${qs}`, {
        requireSchool: true,
      })
    },
    enabled: Boolean(activeSchoolId),
  })

  const dailyAttQuery = useQuery({
    queryKey: ['teacher-daily-att', activeSchoolId, selectedDate],
    queryFn: () =>
      apiRequest<TeacherDailyAttendanceOut[]>(
        `/api/v1/timetables/teacher-attendance/daily?attendance_date=${selectedDate}`,
        { requireSchool: true },
      ),
    enabled: Boolean(activeSchoolId) && isTeachingStaff && tab === 'daily_attendance',
  })

  const lessonCheckinsQuery = useQuery({
    queryKey: ['lesson-checkins', activeSchoolId, selectedDate],
    queryFn: () =>
      apiRequest<DailyLessonStatusOut[]>(
        `/api/v1/timetables/lesson-checkins?lesson_date=${selectedDate}`,
        { requireSchool: true },
      ),
    enabled: Boolean(activeSchoolId) && isTeachingStaff && tab === 'lesson_checkins',
  })

  // Manual Slot Creation state
  const [slotStreamSubjectId, setSlotStreamSubjectId] = useState('')
  const [slotDay, setSlotDay] = useState('1')
  const [slotStart, setSlotStart] = useState('08:00')
  const [slotEnd, setSlotEnd] = useState('08:40')
  const [slotRoom, setSlotRoom] = useState('')

  // Inline Slot Edit state
  const [editingSlot, setEditingSlot] = useState<TimetableSlotOut | null>(null)
  const [editSsId, setEditSsId] = useState('')
  const [editDay, setEditDay] = useState('1')
  const [editStart, setEditStart] = useState('08:00')
  const [editEnd, setEditEnd] = useState('08:40')
  const [editRoom, setEditRoom] = useState('')

  // Random Timetable Generator Preferences state (MOE / KICD defaults)
  const [genStreamId, setGenStreamId] = useState('')
  const [genDayStart, setGenDayStart] = useState('08:20')
  const [genDuration, setGenDuration] = useState('40')
  const [genPeriods, setGenPeriods] = useState('8')
  const [genBreakAfter, setGenBreakAfter] = useState('2')
  const [genBreakMins, setGenBreakMins] = useState('10')
  const [genSecondBreakAfter, setGenSecondBreakAfter] = useState('4')
  const [genSecondBreakMins, setGenSecondBreakMins] = useState('30')
  const [genLunchAfter, setGenLunchAfter] = useState('6')
  const [genLunchMins, setGenLunchMins] = useState('60')
  const [genDefaultLessons, setGenDefaultLessons] = useState('4')
  const [genMaxPerDay, setGenMaxPerDay] = useState('1')
  const [genMaxTeacherConsec, setGenMaxTeacherConsec] = useState('3')
  const [genIncludeAssembly, setGenIncludeAssembly] = useState(true)
  const [genIncludeSat, setGenIncludeSat] = useState(false)
  const [genAvoidBackToBack, setGenAvoidBackToBack] = useState(true)
  const [genAvoidSimilarAdj, setGenAvoidSimilarAdj] = useState(true)
  const [genAvoidRepDays, setGenAvoidRepDays] = useState(true)
  const [genMorningSubjectIds, setGenMorningSubjectIds] = useState<string[]>([])
  const [genPracticalDoubleIds, setGenPracticalDoubleIds] = useState<string[]>([])
  const [genUnavailTeacher, setGenUnavailTeacher] = useState('')
  const [genUnavailDay, setGenUnavailDay] = useState('5')
  const [genTeacherUnavailMap, setGenTeacherUnavailMap] = useState<Record<string, number[]>>({})

  // Per-School Reminder Lead-Time state
  const configuredLead = Number(
    (schoolCtxQuery.data?.school.settings as Record<string, unknown> | undefined)
      ?.lesson_reminder_lead_minutes ?? 15,
  )
  const [leadMinutesDraft, setLeadMinutesDraft] = useState<string>('')

  // Attendance remarks & Substitute picker state
  const [attRemarks, setAttRemarks] = useState<Record<string, string>>({})
  const [subPickerBySlot, setSubPickerBySlot] = useState<Record<string, string>>({})
  const [checkinNotesBySlot, setCheckinNotesBySlot] = useState<Record<string, string>>({})

  const createSlotMutation = useMutation({
    mutationFn: () =>
      apiRequest<TimetableSlotOut>('/api/v1/timetables/slots', {
        method: 'POST',
        requireSchool: true,
        body: {
          stream_subject_id: slotStreamSubjectId,
          day_of_week: Number(slotDay),
          start_time: `${slotStart}:00`,
          end_time: `${slotEnd}:00`,
          room: slotRoom.trim() || null,
        },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Lesson scheduled.')
      setShowAddForm(false)
      queryClient.invalidateQueries({ queryKey: ['timetable-slots', activeSchoolId] })
    },
    onError: (err) => {
      setNotice(null)
      setError(err instanceof ApiError ? err.detail : 'Failed to schedule slot.')
    },
  })

  const updateSlotMutation = useMutation({
    mutationFn: () => {
      if (!editingSlot) throw new Error('No slot selected')
      return apiRequest<TimetableSlotOut>(`/api/v1/timetables/slots/${editingSlot.id}`, {
        method: 'PATCH',
        requireSchool: true,
        body: {
          stream_subject_id: editSsId,
          day_of_week: Number(editDay),
          start_time: `${editStart}:00`,
          end_time: `${editEnd}:00`,
          room: editRoom.trim() || null,
        },
      })
    },
    onSuccess: () => {
      setError(null)
      setNotice('Timetable slot updated.')
      setEditingSlot(null)
      queryClient.invalidateQueries({ queryKey: ['timetable-slots', activeSchoolId] })
    },
    onError: (err) => {
      setNotice(null)
      setError(err instanceof ApiError ? err.detail : 'Failed to update slot.')
    },
  })

  const deleteSlotMutation = useMutation({
    mutationFn: (slotId: string) =>
      apiRequest<void>(`/api/v1/timetables/slots/${slotId}`, {
        method: 'DELETE',
        requireSchool: true,
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Lesson removed.')
      queryClient.invalidateQueries({ queryKey: ['timetable-slots', activeSchoolId] })
    },
  })

  const generateMutation = useMutation({
    mutationFn: () =>
      apiRequest<TimetableGenerateResult>('/api/v1/timetables/generate', {
        method: 'POST',
        requireSchool: true,
        body: {
          stream_ids: genStreamId ? [genStreamId] : [],
          include_saturday: genIncludeSat,
          include_assembly: genIncludeAssembly,
          day_start: `${genDayStart}:00`,
          lesson_duration_minutes: Number(genDuration) || 40,
          periods_per_day: Number(genPeriods) || 8,
          short_break_after_period: genBreakAfter ? Number(genBreakAfter) : null,
          short_break_minutes: Number(genBreakMins) || 0,
          second_break_after_period: genSecondBreakAfter ? Number(genSecondBreakAfter) : null,
          second_break_minutes: Number(genSecondBreakMins) || 0,
          lunch_after_period: genLunchAfter ? Number(genLunchAfter) : null,
          lunch_minutes: Number(genLunchMins) || 0,
          default_lessons_per_subject: Number(genDefaultLessons) || 4,
          max_lessons_per_subject_per_day: Number(genMaxPerDay) || 1,
          avoid_back_to_back_same_subject: genAvoidBackToBack,
          avoid_similar_subjects_adjacent: genAvoidSimilarAdj,
          avoid_repetitive_days: genAvoidRepDays,
          morning_priority_subject_ids: genMorningSubjectIds,
          practical_double_subject_ids: genPracticalDoubleIds,
          max_teacher_consecutive_lessons: Number(genMaxTeacherConsec) || 3,
          teacher_unavailable_days: genTeacherUnavailMap,
          replace_existing: true,
        },
      }),
    onSuccess: (res) => {
      setError(null)
      setLastGeneration({ id: res.generation_id, blocks: res.schedule_blocks })
      if (genIncludeSat) setIncludeSaturdayView(true)
      if (genStreamId) setStreamFilter(genStreamId)
      setNotice(
        `Generated fresh layout #${res.generation_id}: ${res.slots_created} lesson(s) · ` +
          `0 teacher clashes · ${res.repetitive_day_pairs} repetitive day(s) · ` +
          `${res.same_slot_consecutive_days} consecutive same-slot repeat(s)` +
          (res.unplaced_lessons > 0 ? ` (${res.unplaced_lessons} could not fit)` : '.'),
      )
      queryClient.invalidateQueries({ queryKey: ['timetable-slots', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
    onError: (err) => {
      setNotice(null)
      setError(err instanceof ApiError ? err.detail : 'Timetable generation failed.')
    },
  })

  const saveReminderLeadMutation = useMutation({
    mutationFn: (mins: number) =>
      apiRequest('/api/v1/schools/settings', {
        method: 'PATCH',
        requireSchool: true,
        body: { lesson_reminder_lead_minutes: mins },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Lesson reminder lead time updated.')
      queryClient.invalidateQueries({ queryKey: ['school-current', activeSchoolId] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to save setting.'),
  })

  const runRemindersMutation = useMutation({
    mutationFn: () =>
      apiRequest<ReminderDispatchSummary>(
        `/api/v1/timetables/reminders/run-now?lead_minutes=${Number(leadMinutesDraft || configuredLead)}`,
        {
          method: 'POST',
          requireSchool: true,
        },
      ),
    onSuccess: (res) => {
      setError(null)
      setNotice(
        `Checked ${res.slots_checked} slot(s) (${res.lead_minutes} min window) · sent ${res.reminders_sent} reminder(s).`,
      )
      queryClient.invalidateQueries({ queryKey: ['notifications', activeSchoolId] })
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.detail : 'Reminder run failed.')
    },
  })

  const markTeacherDailyMutation = useMutation({
    mutationFn: (vars: {
      teacher_membership_id?: string
      status: TeacherAttendanceStatus
      isCheckOut?: boolean
      remarks?: string
    }) => {
      const nowTime = new Date().toTimeString().slice(0, 8)
      return apiRequest('/api/v1/timetables/teacher-attendance/daily', {
        method: 'PUT',
        requireSchool: true,
        body: {
          teacher_membership_id: vars.teacher_membership_id ?? null,
          attendance_date: selectedDate,
          status: vars.status,
          check_in_time:
            !vars.isCheckOut && (vars.status === 'present' || vars.status === 'late')
              ? nowTime
              : null,
          check_out_time: vars.isCheckOut ? nowTime : null,
          remarks: vars.remarks?.trim() || null,
        },
      })
    },
    onSuccess: (_data, vars) => {
      setError(null)
      setNotice(vars.isCheckOut ? 'Teacher checked out.' : 'Teacher attendance saved.')
      queryClient.invalidateQueries({
        queryKey: ['teacher-daily-att', activeSchoolId, selectedDate],
      })
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to save attendance.'),
  })

  const markLessonCheckinMutation = useMutation({
    mutationFn: (vars: {
      timetable_slot_id: string
      status: LessonCheckinStatus
      substitute_teacher_membership_id?: string | null
      notes?: string | null
    }) =>
      apiRequest('/api/v1/timetables/lesson-checkins', {
        method: 'PUT',
        requireSchool: true,
        body: {
          timetable_slot_id: vars.timetable_slot_id,
          lesson_date: selectedDate,
          status: vars.status,
          substitute_teacher_membership_id: vars.substitute_teacher_membership_id || null,
          notes: vars.notes?.trim() || null,
        },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Lesson check-in saved.')
      queryClient.invalidateQueries({
        queryKey: ['lesson-checkins', activeSchoolId, selectedDate],
      })
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Check-in failed.'),
  })

  const slots = slotsQuery.data ?? []

  // Show Saturday automatically if any slot is on Saturday or user toggled it
  const hasSaturdaySlots = slots.some((s) => s.day_of_week === 6)
  const visibleDays = useMemo(
    () => (includeSaturdayView || hasSaturdaySlots ? ALL_DAYS : ALL_DAYS.slice(0, 5)),
    [includeSaturdayView, hasSaturdaySlots],
  )

  // Build ordered timeline rows (lesson time slots + inferred break/lunch gaps!)
  const timelineRows = useMemo(() => {
    const rowMap = new Map<
      string,
      { key: string; start: string; end: string; kind: 'lesson' | 'break' | 'lunch'; label: string }
    >()

    if (lastGeneration) {
      for (const blk of lastGeneration.blocks) {
        const s = blk.start_time.slice(0, 5)
        const e = blk.end_time.slice(0, 5)
        rowMap.set(`${s}-${e}`, {
          key: `${s}-${e}`,
          start: s,
          end: e,
          kind: blk.kind === 'break' || blk.kind === 'lunch' ? blk.kind : 'lesson',
          label: blk.label,
        })
      }
    }

    for (const slot of slots) {
      const s = slot.start_time.slice(0, 5)
      const e = slot.end_time.slice(0, 5)
      const key = `${s}-${e}`
      if (!rowMap.has(key)) {
        rowMap.set(key, { key, start: s, end: e, kind: 'lesson', label: `${s}–${e}` })
      }
    }

    const sorted = Array.from(rowMap.values()).sort((a, b) => a.start.localeCompare(b.start))

    // Automatically insert clean Assembly / Health Break / Mid-Morning Break / Lunch strips
    const withBreaks: typeof sorted = []
    if (sorted.length > 0 && sorted[0].kind === 'lesson' && sorted[0].start === '08:20') {
      withBreaks.push({
        key: 'assembly-08:00-08:20',
        start: '08:00',
        end: '08:20',
        kind: 'break',
        label: 'Assembly & Roll Call',
      })
    }
    for (let i = 0; i < sorted.length; i += 1) {
      const cur = sorted[i]
      if (i > 0 && cur.kind === 'lesson' && sorted[i - 1].kind === 'lesson') {
        const prevEnd = sorted[i - 1].end
        const gap = minutesBetween(prevEnd, cur.start)
        if (gap >= 10) {
          withBreaks.push({
            key: `gap-${prevEnd}-${cur.start}`,
            start: prevEnd,
            end: cur.start,
            kind: gap >= 45 ? 'lunch' : 'break',
            label:
              gap >= 45
                ? 'Lunch Break'
                : gap >= 25
                  ? 'Mid-Morning Break'
                  : 'Health Break',
          })
        }
      }
      withBreaks.push(cur)
    }
    return withBreaks
  }, [slots, lastGeneration])

  // Distinct subject color legend from visible slots
  const subjectLegend = useMemo(() => {
    const map = new Map<string, { code: string; name: string }>()
    for (const s of slots) {
      if (!map.has(s.subject_code)) {
        map.set(s.subject_code, { code: s.subject_code, name: s.subject_name })
      }
    }
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name))
  }, [slots])

  if (!activeSchoolId) {
    return (
      <div className="sk-card p-8 text-center text-sm text-[#706760]">
        Select a school from the sidebar to manage timetables.
      </div>
    )
  }

  const allStreams =
    gradesQuery.data?.flatMap((g) =>
      g.streams.map((s) => ({ id: s.id, label: `${g.name} ${s.name}` })),
    ) ?? []

  const teacherById = new Map(
    (teachersQuery.data ?? []).map((t) => [t.membership_id, t]),
  )

  function openEditSlot(slot: TimetableSlotOut) {
    setEditingSlot(slot)
    setEditSsId(slot.stream_subject_id)
    setEditDay(String(slot.day_of_week))
    setEditStart(slot.start_time.slice(0, 5))
    setEditEnd(slot.end_time.slice(0, 5))
    setEditRoom(slot.room ?? '')
    setError(null)
  }

  function handleCreateSlot(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    createSlotMutation.mutate()
  }

  function handleUpdateSlot(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    updateSlotMutation.mutate()
  }

  function toggleMorningSubject(subjectId: string) {
    setGenMorningSubjectIds((prev) =>
      prev.includes(subjectId) ? prev.filter((id) => id !== subjectId) : [...prev, subjectId],
    )
  }

  function togglePracticalDouble(subjectId: string) {
    setGenPracticalDoubleIds((prev) =>
      prev.includes(subjectId) ? prev.filter((id) => id !== subjectId) : [...prev, subjectId],
    )
  }

  function addUnavailableRule() {
    if (!genUnavailTeacher) return
    const dayNum = Number(genUnavailDay)
    setGenTeacherUnavailMap((prev) => {
      const existing = prev[genUnavailTeacher] ?? []
      if (existing.includes(dayNum)) return prev
      return { ...prev, [genUnavailTeacher]: [...existing, dayNum] }
    })
  }

  function removeUnavailableRule(teacherKey: string, dayNum: number) {
    setGenTeacherUnavailMap((prev) => {
      const nextDays = (prev[teacherKey] ?? []).filter((d) => d !== dayNum)
      const next = { ...prev }
      if (nextDays.length === 0) delete next[teacherKey]
      else next[teacherKey] = nextDays
      return next
    })
  }

  function handleExportCsv() {
    const dayName = (d: number) => ALL_DAYS.find((x) => x.day === d)?.label ?? String(d)
    const header = [
      'Day',
      'Start Time',
      'End Time',
      'Stream',
      'Subject',
      'Subject Code',
      'Teacher',
      'Teacher No.',
      'Room',
    ]
    const csvEscape = (v: string) => `"${v.replace(/"/g, '""')}"`
    const rows = slots.map((s) =>
      [
        dayName(s.day_of_week),
        s.start_time.slice(0, 5),
        s.end_time.slice(0, 5),
        s.stream_label,
        s.subject_name,
        s.subject_code,
        s.teacher_name ?? 'Unassigned',
        s.teacher_staff_number ?? '',
        s.room ?? '',
      ]
        .map(csvEscape)
        .join(','),
    )
    const csv = [header.join(','), ...rows].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    const slug = activeMembership?.school_slug ?? 'smartskuli'
    a.href = url
    a.download = `${slug}-timetable.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const activeStreamLabel = streamFilter
    ? allStreams.find((st) => st.id === streamFilter)?.label
    : null
  const activeTeacher = teacherFilter ? teacherById.get(teacherFilter) : null

  return (
    <div className="space-y-7">
      {/* Print-Only Formal School Timetable Header */}
      <div className="print-only hidden border-b-2 border-[#1A1614] pb-3">
        <div className="flex items-end justify-between">
          <div>
            <h1 className="text-xl font-bold text-[#1A1614]">
              {activeMembership?.school_name ?? 'SmartSkuli'} — Master Timetable
            </h1>
            <p className="text-xs text-[#5C534C]">
              {activeStreamLabel ? `Class: ${activeStreamLabel}` : 'All Classes'}
              {activeTeacher
                ? ` · Teacher: ${activeTeacher.full_name} (${activeTeacher.staff_number ?? 'Staff'})`
                : ''}
              {slots[0]?.term_name ? ` · ${slots[0].term_name}` : ''}
            </p>
          </div>
          <p className="font-mono text-[11px] text-[#706760]">
            Printed {new Date().toISOString().slice(0, 10)}
          </p>
        </div>
      </div>

      {/* Screen Header */}
      <header className="no-print flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#1A1614]">Timetables</h1>
          <p className="mt-1 text-sm text-[#706760]">
            Teacher-number clash protection, randomized generator with preferences, colored matrix,
            and printable exports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isTeachingStaff && tab === 'timetable' && (
            <>
              <button
                type="button"
                onClick={() => {
                  setShowGenerator((prev) => !prev)
                  setShowAddForm(false)
                }}
                className="sk-btn-primary"
              >
                <Shuffle className="size-3.5" aria-hidden="true" />
                {showGenerator ? 'Close Generator' : 'Random Generator'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowAddForm((prev) => !prev)
                  setShowGenerator(false)
                }}
                className="sk-btn-secondary"
              >
                <Plus className="size-3.5" aria-hidden="true" />
                Add Slot
              </button>
            </>
          )}
          {tab === 'timetable' && slots.length > 0 && (
            <>
              <button type="button" onClick={handleExportCsv} className="sk-btn-secondary">
                <Download className="size-3.5" aria-hidden="true" />
                CSV
              </button>
              <button type="button" onClick={() => window.print()} className="sk-btn-secondary">
                <Printer className="size-3.5 text-[#EA580C]" aria-hidden="true" />
                Print / PDF
              </button>
            </>
          )}
        </div>
      </header>

      {notice && (
        <div
          role="status"
          className="no-print rounded-lg border border-[#FED7AA] bg-[#FFF4EC] px-4 py-2.5 text-sm text-[#9A3412]"
        >
          {notice}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="no-print rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {/* Editorial Underline Tabs */}
      <div role="tablist" className="no-print flex flex-wrap gap-6 border-b border-[#EBE5DD]">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'timetable'}
          onClick={() => setTab('timetable')}
          className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
            tab === 'timetable'
              ? 'border-[#EA580C] text-[#1A1614]'
              : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
          }`}
        >
          Weekly Schedule
        </button>

        {isTeachingStaff && (
          <>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'daily_attendance'}
              onClick={() => setTab('daily_attendance')}
              className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
                tab === 'daily_attendance'
                  ? 'border-[#EA580C] text-[#1A1614]'
                  : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
              }`}
            >
              Teacher Attendance
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'lesson_checkins'}
              onClick={() => setTab('lesson_checkins')}
              className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
                tab === 'lesson_checkins'
                  ? 'border-[#EA580C] text-[#1A1614]'
                  : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
              }`}
            >
              Lesson Check-Ins
            </button>
          </>
        )}
      </div>

      {/* TAB 1: Weekly Visual Schedule + Generator + Manual Edit */}
      {tab === 'timetable' && (
        <div className="space-y-6">
          {/* Randomized Timetable Generator Panel */}
          {showGenerator && isTeachingStaff && (
            <section className="no-print rounded-xl border border-[#FDBA74] bg-[#FCFBF9] p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 text-sm font-bold text-[#1A1614]">
                    <SlidersHorizontal className="size-4 text-[#EA580C]" aria-hidden="true" />
                    Randomized Timetable Generator
                  </h2>
                  <p className="mt-0.5 text-xs text-[#706760]">
                    Uses each teacher&apos;s unique Teacher Number (e.g.{' '}
                    <span className="font-mono font-semibold text-[#C2410C]">T-002</span>) to block
                    double-bookings. Every generation shuffles fresh and never repeats the previous
                    layout — and you can edit any lesson afterward.
                  </p>
                </div>
                {lastGeneration && (
                  <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#C2410C]">
                    Last Layout #{lastGeneration.id}
                  </span>
                )}
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Target Stream
                  </label>
                  <select
                    value={genStreamId}
                    onChange={(e) => setGenStreamId(e.target.value)}
                    className="sk-input w-full"
                  >
                    <option value="">All Streams with Subjects</option>
                    {allStreams.map((st) => (
                      <option key={st.id} value={st.id}>
                        {st.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    First Lesson Start
                  </label>
                  <input
                    type="time"
                    value={genDayStart}
                    onChange={(e) => setGenDayStart(e.target.value)}
                    className="sk-input w-full"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Lesson Duration (mins)
                  </label>
                  <select
                    value={genDuration}
                    onChange={(e) => setGenDuration(e.target.value)}
                    className="sk-input w-full"
                  >
                    <option value="35">35 mins</option>
                    <option value="40">40 mins (Standard)</option>
                    <option value="45">45 mins</option>
                    <option value="60">60 mins</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Periods per Day
                  </label>
                  <input
                    type="number"
                    min={4}
                    max={10}
                    value={genPeriods}
                    onChange={(e) => setGenPeriods(e.target.value)}
                    className="sk-input w-full font-mono"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    1st Health Break (after / mins)
                  </label>
                  <div className="grid grid-cols-2 gap-1.5">
                    <input
                      type="number"
                      min={1}
                      max={6}
                      value={genBreakAfter}
                      onChange={(e) => setGenBreakAfter(e.target.value)}
                      aria-label="First break after period"
                      className="sk-input w-full font-mono"
                    />
                    <input
                      type="number"
                      min={0}
                      max={60}
                      value={genBreakMins}
                      onChange={(e) => setGenBreakMins(e.target.value)}
                      aria-label="First break minutes"
                      className="sk-input w-full font-mono"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    2nd Break (after / mins)
                  </label>
                  <div className="grid grid-cols-2 gap-1.5">
                    <input
                      type="number"
                      min={2}
                      max={7}
                      value={genSecondBreakAfter}
                      onChange={(e) => setGenSecondBreakAfter(e.target.value)}
                      aria-label="Second break after period"
                      className="sk-input w-full font-mono"
                    />
                    <input
                      type="number"
                      min={0}
                      max={60}
                      value={genSecondBreakMins}
                      onChange={(e) => setGenSecondBreakMins(e.target.value)}
                      aria-label="Second break minutes"
                      className="sk-input w-full font-mono"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Lunch Break (after / mins)
                  </label>
                  <div className="grid grid-cols-2 gap-1.5">
                    <input
                      type="number"
                      min={3}
                      max={8}
                      value={genLunchAfter}
                      onChange={(e) => setGenLunchAfter(e.target.value)}
                      aria-label="Lunch after period"
                      className="sk-input w-full font-mono"
                    />
                    <input
                      type="number"
                      min={0}
                      max={90}
                      value={genLunchMins}
                      onChange={(e) => setGenLunchMins(e.target.value)}
                      aria-label="Lunch minutes"
                      className="sk-input w-full font-mono"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Lessons / Subject / Week
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={genDefaultLessons}
                    onChange={(e) => setGenDefaultLessons(e.target.value)}
                    className="sk-input w-full font-mono"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Max Same Subject / Day
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={3}
                    value={genMaxPerDay}
                    onChange={(e) => setGenMaxPerDay(e.target.value)}
                    className="sk-input w-full font-mono"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-[#5C534C]">
                    Max Consecutive / Teacher
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={5}
                    value={genMaxTeacherConsec}
                    onChange={(e) => setGenMaxTeacherConsec(e.target.value)}
                    className="sk-input w-full font-mono"
                  />
                </div>
              </div>

              {/* Morning Priority & Practical Double-Lesson Subjects */}
              {(subjectsQuery.data?.length ?? 0) > 0 && (
                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <div>
                    <p className="mb-1.5 text-[11px] font-semibold text-[#5C534C]">
                      Prefer Morning Periods (click to toggle):
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {subjectsQuery.data?.map((subj) => {
                        const active = genMorningSubjectIds.includes(subj.id)
                        const c = getSubjectColor(subj.code)
                        return (
                          <button
                            key={subj.id}
                            type="button"
                            onClick={() => toggleMorningSubject(subj.id)}
                            style={
                              active
                                ? { backgroundColor: c.bg, borderColor: c.accent, color: c.text }
                                : undefined
                            }
                            className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold transition ${
                              active
                                ? ''
                                : 'border-[#E6DFD6] bg-white text-[#5C534C] hover:border-[#EA580C]'
                            }`}
                          >
                            {subj.code} · {subj.name}
                          </button>
                        )
                      })}
                    </div>
                  </div>

                  <div>
                    <p className="mb-1.5 text-[11px] font-semibold text-[#5C534C]">
                      Practical Double Lessons (1 double/week, never split across break):
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {subjectsQuery.data?.map((subj) => {
                        const active = genPracticalDoubleIds.includes(subj.id)
                        const c = getSubjectColor(subj.code)
                        return (
                          <button
                            key={subj.id}
                            type="button"
                            onClick={() => togglePracticalDouble(subj.id)}
                            style={
                              active
                                ? { backgroundColor: c.bg, borderColor: c.accent, color: c.text }
                                : undefined
                            }
                            className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold transition ${
                              active
                                ? ''
                                : 'border-[#E6DFD6] bg-white text-[#5C534C] hover:border-[#EA580C]'
                            }`}
                          >
                            {subj.code} · {subj.name}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                </div>
              )}

              {/* Teacher Unavailable Days (by Teacher Number) */}
              <div className="mt-4 rounded-lg border border-[#EBE5DD] bg-white p-3">
                <p className="mb-2 text-[11px] font-semibold text-[#5C534C]">
                  Teacher Unavailable Day Rules (Optional — keyed by Teacher Number)
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={genUnavailTeacher}
                    onChange={(e) => setGenUnavailTeacher(e.target.value)}
                    aria-label="Teacher"
                    className="sk-input text-xs"
                  >
                    <option value="">Select Teacher...</option>
                    {teachersQuery.data?.map((t) => (
                      <option key={t.membership_id} value={t.staff_number ?? t.membership_id}>
                        {t.staff_number ? `${t.staff_number} · ` : ''}
                        {t.full_name}
                      </option>
                    ))}
                  </select>
                  <select
                    value={genUnavailDay}
                    onChange={(e) => setGenUnavailDay(e.target.value)}
                    aria-label="Unavailable day"
                    className="sk-input text-xs"
                  >
                    {ALL_DAYS.map((d) => (
                      <option key={d.day} value={d.day}>
                        Not available on {d.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={addUnavailableRule}
                    className="sk-btn-secondary py-1.5 text-xs"
                  >
                    Add Rule
                  </button>
                </div>
                {Object.keys(genTeacherUnavailMap).length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {Object.entries(genTeacherUnavailMap).flatMap(([tKey, daysList]) =>
                      daysList.map((d) => (
                        <span
                          key={`${tKey}-${d}`}
                          className="inline-flex items-center gap-1 rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#C2410C]"
                        >
                          {tKey} off {ALL_DAYS.find((x) => x.day === d)?.short}
                          <button
                            type="button"
                            onClick={() => removeUnavailableRule(tKey, d)}
                            aria-label="Remove rule"
                            className="hover:text-red-700"
                          >
                            <X className="size-3" />
                          </button>
                        </span>
                      )),
                    )}
                  </div>
                )}
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap gap-4 text-xs text-[#3D3631]">
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={genAvoidRepDays}
                      onChange={(e) => setGenAvoidRepDays(e.target.checked)}
                      className="size-3.5"
                    />
                    No repetitive days &amp; rotate time slots
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={genAvoidSimilarAdj}
                      onChange={(e) => setGenAvoidSimilarAdj(e.target.checked)}
                      className="size-3.5"
                    />
                    Avoid similar subjects back-to-back
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={genAvoidBackToBack}
                      onChange={(e) => setGenAvoidBackToBack(e.target.checked)}
                      className="size-3.5"
                    />
                    No same subject back-to-back
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={genIncludeAssembly}
                      onChange={(e) => setGenIncludeAssembly(e.target.checked)}
                      className="size-3.5"
                    />
                    Assembly (08:00)
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={genIncludeSat}
                      onChange={(e) => setGenIncludeSat(e.target.checked)}
                      className="size-3.5"
                    />
                    Saturday
                  </label>
                </div>

                <button
                  type="button"
                  onClick={() => generateMutation.mutate()}
                  disabled={generateMutation.isPending}
                  className="sk-btn-primary"
                >
                  <Shuffle className="size-3.5" aria-hidden="true" />
                  {generateMutation.isPending ? 'Generating...' : 'Generate Fresh Timetable'}
                </button>
              </div>
            </section>
          )}

          {/* Manual Add Slot Form */}
          {showAddForm && isTeachingStaff && (
            <form
              onSubmit={handleCreateSlot}
              className="no-print rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                Add single lesson slot (Stream, Teacher No. &amp; Room conflict checked)
              </h2>
              <div className="grid gap-3 sm:grid-cols-6">
                <select
                  required
                  value={slotStreamSubjectId}
                  onChange={(e) => setSlotStreamSubjectId(e.target.value)}
                  aria-label="Stream and subject"
                  className="sk-input sm:col-span-2"
                >
                  <option value="">Select Stream &amp; Subject...</option>
                  {streamSubjectsQuery.data?.map((ss) => {
                    const t = ss.teacher_membership_id
                      ? teacherById.get(ss.teacher_membership_id)
                      : null
                    return (
                      <option key={ss.id} value={ss.id}>
                        {ss.stream_label} — {ss.subject_name}
                        {ss.teacher_name
                          ? ` (${t?.staff_number ? `${t.staff_number} ` : ''}${ss.teacher_name})`
                          : ''}
                      </option>
                    )
                  })}
                </select>
                <select
                  value={slotDay}
                  onChange={(e) => setSlotDay(e.target.value)}
                  aria-label="Day of week"
                  className="sk-input"
                >
                  {ALL_DAYS.map((w) => (
                    <option key={w.day} value={w.day}>
                      {w.label}
                    </option>
                  ))}
                </select>
                <input
                  type="time"
                  required
                  aria-label="Start time"
                  value={slotStart}
                  onChange={(e) => setSlotStart(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="time"
                  required
                  aria-label="End time"
                  value={slotEnd}
                  onChange={(e) => setSlotEnd(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="text"
                  placeholder="Room / Lab"
                  value={slotRoom}
                  onChange={(e) => setSlotRoom(e.target.value)}
                  className="sk-input"
                />
              </div>
              <button
                type="submit"
                disabled={createSlotMutation.isPending}
                className="sk-btn-primary mt-3"
              >
                <Plus className="size-3.5" aria-hidden="true" />
                Save Lesson
              </button>
            </form>
          )}

          {/* Inline Edit Slot Bar */}
          {editingSlot && isTeachingStaff && (
            <form
              onSubmit={handleUpdateSlot}
              className="no-print rounded-xl border border-[#EA580C] bg-[#FFF4EC]/60 p-4"
            >
              <div className="mb-2.5 flex items-center justify-between">
                <p className="text-xs font-bold uppercase tracking-wider text-[#9A3412]">
                  Editing: {editingSlot.subject_name} · {editingSlot.stream_label} (
                  {editingSlot.start_time.slice(0, 5)}–{editingSlot.end_time.slice(0, 5)})
                </p>
                <button
                  type="button"
                  onClick={() => setEditingSlot(null)}
                  className="text-xs font-semibold text-[#706760] hover:text-[#1A1614]"
                >
                  Cancel
                </button>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-6">
                <select
                  required
                  value={editSsId}
                  onChange={(e) => setEditSsId(e.target.value)}
                  aria-label="Edit stream and subject"
                  className="sk-input sm:col-span-2"
                >
                  {streamSubjectsQuery.data?.map((ss) => {
                    const t = ss.teacher_membership_id
                      ? teacherById.get(ss.teacher_membership_id)
                      : null
                    return (
                      <option key={ss.id} value={ss.id}>
                        {ss.stream_label} — {ss.subject_name}
                        {ss.teacher_name
                          ? ` (${t?.staff_number ? `${t.staff_number} ` : ''}${ss.teacher_name})`
                          : ''}
                      </option>
                    )
                  })}
                </select>
                <select
                  value={editDay}
                  onChange={(e) => setEditDay(e.target.value)}
                  aria-label="Edit day"
                  className="sk-input"
                >
                  {ALL_DAYS.map((w) => (
                    <option key={w.day} value={w.day}>
                      {w.label}
                    </option>
                  ))}
                </select>
                <input
                  type="time"
                  required
                  value={editStart}
                  onChange={(e) => setEditStart(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="time"
                  required
                  value={editEnd}
                  onChange={(e) => setEditEnd(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="text"
                  placeholder="Room"
                  value={editRoom}
                  onChange={(e) => setEditRoom(e.target.value)}
                  className="sk-input"
                />
              </div>
              <div className="mt-3 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setEditingSlot(null)}
                  className="sk-btn-secondary"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updateSlotMutation.isPending}
                  className="sk-btn-primary"
                >
                  Save Edit
                </button>
              </div>
            </form>
          )}

          {/* Filter Bar + Reminder Controls */}
          <div className="no-print flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <select
                value={streamFilter}
                onChange={(e) => setStreamFilter(e.target.value)}
                aria-label="Filter timetable by stream"
                className="sk-input text-xs"
              >
                <option value="">All Streams</option>
                {allStreams.map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.label}
                  </option>
                ))}
              </select>

              <select
                value={teacherFilter}
                onChange={(e) => setTeacherFilter(e.target.value)}
                aria-label="Filter timetable by teacher"
                className="sk-input text-xs"
              >
                <option value="">All Teachers</option>
                {teachersQuery.data?.map((t) => (
                  <option key={t.membership_id} value={t.membership_id}>
                    {t.staff_number ? `${t.staff_number} · ` : ''}
                    {t.full_name}
                  </option>
                ))}
              </select>

              <label className="flex items-center gap-1.5 text-xs text-[#5C534C]">
                <input
                  type="checkbox"
                  checked={includeSaturdayView || hasSaturdaySlots}
                  onChange={(e) => setIncludeSaturdayView(e.target.checked)}
                  className="size-3.5"
                />
                Saturday
              </label>
            </div>

            {canAdmin && (
              <div className="flex flex-wrap items-center gap-2">
                <label className="flex items-center gap-1.5 text-xs text-[#5C534C]">
                  <span>Reminder lead:</span>
                  <select
                    value={leadMinutesDraft || String(configuredLead)}
                    onChange={(e) => {
                      setLeadMinutesDraft(e.target.value)
                      saveReminderLeadMutation.mutate(Number(e.target.value))
                    }}
                    aria-label="Reminder lead minutes"
                    className="sk-input py-1 text-xs font-mono"
                  >
                    <option value="5">5 min</option>
                    <option value="10">10 min</option>
                    <option value="15">15 min</option>
                    <option value="20">20 min</option>
                    <option value="30">30 min</option>
                  </select>
                </label>
                <button
                  type="button"
                  onClick={() => runRemindersMutation.mutate()}
                  disabled={runRemindersMutation.isPending}
                  className="sk-btn-secondary py-1.5 text-xs"
                >
                  <BellRing className="size-3.5 text-[#EA580C]" aria-hidden="true" />
                  {runRemindersMutation.isPending ? 'Sending...' : 'Send Due Reminders'}
                </button>
              </div>
            )}
          </div>

          {/* Distinct Subject Color Legend */}
          {subjectLegend.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                Subjects:
              </span>
              {subjectLegend.map((item) => {
                const c = getSubjectColor(item.code)
                return (
                  <span
                    key={item.code}
                    style={{ backgroundColor: c.bg, borderColor: c.border, color: c.text }}
                    className="inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold"
                  >
                    <span
                      style={{ backgroundColor: c.accent }}
                      className="size-2 rounded-full"
                      aria-hidden="true"
                    />
                    {item.name}
                  </span>
                )
              })}
            </div>
          )}

          {/* Visual Period-by-Day Colored Timetable Matrix */}
          {timelineRows.length === 0 ? (
            <div className="sk-card p-10 text-center">
              <p className="text-sm font-semibold text-[#1A1614]">No timetable slots scheduled yet</p>
              <p className="mt-1 text-xs text-[#706760]">
                Click <strong>Random Generator</strong> above to automatically create a
                conflict-free weekly timetable with your preferences, or add slots manually.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[#EBE5DD] bg-white">
              <table className="w-full min-w-[780px] border-collapse text-left">
                <thead>
                  <tr className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] font-bold uppercase tracking-wider text-[#706760]">
                    <th className="w-28 border-r border-[#EBE5DD] px-3 py-3">Time</th>
                    {visibleDays.map((d) => (
                      <th
                        key={d.day}
                        className="border-r border-[#EBE5DD] px-3 py-3 last:border-r-0"
                      >
                        {d.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EBE5DD]">
                  {timelineRows.map((row) => {
                    if (row.kind === 'break' || row.kind === 'lunch') {
                      return (
                        <tr key={row.key} className="bg-[#FAF8F5]">
                          <td className="border-r border-[#EBE5DD] px-3 py-2 font-mono text-[11px] font-semibold text-[#8A7F76]">
                            {row.start}–{row.end}
                          </td>
                          <td
                            colSpan={visibleDays.length}
                            className="px-3 py-2 text-center text-[11px] font-semibold uppercase tracking-[0.14em] text-[#9A3412]"
                          >
                            {row.label}
                          </td>
                        </tr>
                      )
                    }

                    return (
                      <tr key={row.key} className="align-top">
                        <td className="border-r border-[#EBE5DD] bg-[#FCFBF9] px-3 py-2.5 font-mono text-[11px] font-semibold text-[#5C534C]">
                          <div>{row.start}</div>
                          <div className="text-[10px] font-normal text-[#9A9087]">{row.end}</div>
                        </td>
                        {visibleDays.map((d) => {
                          const cellSlots = slots.filter(
                            (s) =>
                              s.day_of_week === d.day &&
                              s.start_time.slice(0, 5) === row.start &&
                              s.end_time.slice(0, 5) === row.end,
                          )
                          return (
                            <td
                              key={d.day}
                              className="border-r border-[#EFEAE3] p-1.5 last:border-r-0"
                            >
                              <div className="space-y-1.5">
                                {cellSlots.map((slot) => {
                                  const c = getSubjectColor(slot.subject_code)
                                  return (
                                    <div
                                      key={slot.id}
                                      style={{
                                        backgroundColor: c.bg,
                                        borderColor: c.border,
                                        borderLeftColor: c.accent,
                                      }}
                                      className="group relative rounded-lg border border-l-[3px] p-2 text-xs transition"
                                    >
                                      <div className="flex items-start justify-between gap-1">
                                        <span
                                          style={{ color: c.text }}
                                          className="font-bold leading-snug"
                                        >
                                          {slot.subject_name}
                                        </span>
                                        {isTeachingStaff && (
                                          <div className="no-print flex shrink-0 items-center gap-1 opacity-75 group-hover:opacity-100">
                                            <button
                                              type="button"
                                              aria-label={`Edit ${slot.subject_name}`}
                                              onClick={() => openEditSlot(slot)}
                                              className="rounded p-0.5 text-[#5C534C] hover:bg-white/80 hover:text-[#1A1614]"
                                            >
                                              <Pencil className="size-3" />
                                            </button>
                                            <button
                                              type="button"
                                              aria-label={`Delete ${slot.subject_name}`}
                                              onClick={() => deleteSlotMutation.mutate(slot.id)}
                                              className="rounded p-0.5 text-[#5C534C] hover:bg-white/80 hover:text-red-700"
                                            >
                                              <Trash2 className="size-3" />
                                            </button>
                                          </div>
                                        )}
                                      </div>

                                      <p className="mt-0.5 text-[11px] font-medium text-[#3D3631]">
                                        {slot.stream_label}
                                        {slot.room ? ` · ${slot.room}` : ''}
                                      </p>

                                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10.5px] text-[#5C534C]">
                                        {slot.teacher_staff_number && (
                                          <span
                                            style={{ backgroundColor: c.badgeBg, color: c.text }}
                                            className="rounded px-1.5 py-0.5 font-mono text-[10px] font-bold"
                                          >
                                            {slot.teacher_staff_number}
                                          </span>
                                        )}
                                        <span className="truncate">
                                          {slot.teacher_name ?? 'Unassigned'}
                                        </span>
                                      </div>
                                    </div>
                                  )
                                })}
                              </div>
                            </td>
                          )
                        })}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Print-only signature line */}
          <div className="print-only hidden pt-6 text-xs text-[#5C534C]">
            <div className="flex justify-between">
              <span>Director of Studies: __________________________</span>
              <span>Principal Approval: __________________________</span>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Teacher Daily Attendance (with Check-In, Check-Out & Remarks) */}
      {tab === 'daily_attendance' && isTeachingStaff && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              aria-label="Attendance date"
              className="sk-input"
            />
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => markTeacherDailyMutation.mutate({ status: 'present' })}
                className="sk-btn-primary"
              >
                <Check className="size-3.5" aria-hidden="true" />
                Check In Today
              </button>
              <button
                type="button"
                onClick={() =>
                  markTeacherDailyMutation.mutate({ status: 'present', isCheckOut: true })
                }
                className="sk-btn-secondary"
              >
                <LogOut className="size-3.5 text-[#EA580C]" aria-hidden="true" />
                Check Out
              </button>
            </div>
          </div>

          {canAdmin ? (
            <div className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD]">
              {teachersQuery.data?.map((t) => {
                const record = dailyAttQuery.data?.find(
                  (r) => r.teacher_membership_id === t.membership_id,
                )
                return (
                  <div
                    key={t.membership_id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3.5"
                  >
                    <div>
                      <p className="flex items-center gap-2 text-sm font-semibold text-[#1A1614]">
                        {t.staff_number && (
                          <span className="rounded bg-[#FFF4EC] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#C2410C]">
                            {t.staff_number}
                          </span>
                        )}
                        {t.full_name}
                      </p>
                      <p className="mt-0.5 text-xs text-[#706760]">
                        {t.email}
                        {record?.check_in_time ? ` · In ${record.check_in_time.slice(0, 5)}` : ''}
                        {record?.check_out_time
                          ? ` · Out ${record.check_out_time.slice(0, 5)}`
                          : ''}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="text"
                        placeholder="Remarks..."
                        value={attRemarks[t.membership_id] ?? record?.remarks ?? ''}
                        onChange={(e) =>
                          setAttRemarks((prev) => ({ ...prev, [t.membership_id]: e.target.value }))
                        }
                        className="sk-input w-40 py-1 text-xs"
                      />
                      <div className="flex gap-1">
                        {(
                          ['present', 'late', 'absent', 'on_leave'] as TeacherAttendanceStatus[]
                        ).map((st) => (
                          <button
                            key={st}
                            type="button"
                            onClick={() =>
                              markTeacherDailyMutation.mutate({
                                teacher_membership_id: t.membership_id,
                                status: st,
                                remarks: attRemarks[t.membership_id] ?? record?.remarks ?? undefined,
                              })
                            }
                            className={`rounded-md px-2.5 py-1 text-xs font-semibold capitalize ${
                              record?.status === st
                                ? st === 'present'
                                  ? 'bg-[#EA580C] text-white'
                                  : st === 'absent'
                                    ? 'bg-[#DC2626] text-white'
                                    : 'bg-[#D97706] text-white'
                                : 'bg-[#F7F4F0] text-[#5C534C] hover:bg-[#ECE6DF]'
                            }`}
                          >
                            {st.replace('_', ' ')}
                          </button>
                        ))}
                        {record && !record.check_out_time && (
                          <button
                            type="button"
                            onClick={() =>
                              markTeacherDailyMutation.mutate({
                                teacher_membership_id: t.membership_id,
                                status: record.status,
                                isCheckOut: true,
                                remarks: attRemarks[t.membership_id] ?? record.remarks ?? undefined,
                              })
                            }
                            className="rounded-md border border-[#DED6CC] bg-white px-2.5 py-1 text-xs font-semibold text-[#5C534C] hover:border-[#EA580C] hover:text-[#C2410C]"
                          >
                            Out
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="space-y-2 border-t border-[#EBE5DD] pt-3 text-sm">
              {dailyAttQuery.data?.map((rec) => (
                <div
                  key={rec.id}
                  className="flex items-center justify-between rounded-lg border border-[#EBE5DD] bg-[#FCFBF9] px-4 py-3"
                >
                  <div>
                    <span className="font-mono text-xs font-semibold text-[#1A1614]">
                      {rec.attendance_date}
                    </span>
                    <span className="ml-2 text-xs text-[#706760]">
                      {rec.check_in_time ? `In ${rec.check_in_time.slice(0, 5)}` : ''}
                      {rec.check_out_time ? ` · Out ${rec.check_out_time.slice(0, 5)}` : ''}
                    </span>
                  </div>
                  <span className="rounded bg-[#FFF4EC] px-2.5 py-0.5 text-xs font-semibold capitalize text-[#C2410C]">
                    {rec.status.replace('_', ' ')}
                  </span>
                </div>
              ))}
              {dailyAttQuery.data?.length === 0 && (
                <p className="text-[#706760]">Not checked in yet for {selectedDate}.</p>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Lesson Check-Ins (Missed Lessons Monitor + Substitute Teacher Picker) */}
      {tab === 'lesson_checkins' && isTeachingStaff && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              aria-label="Lesson date"
              className="sk-input"
            />
            <p className="text-xs text-[#706760]">
              Confirm whether scheduled lessons were taught, missed, covered by a substitute, or
              cancelled.
            </p>
          </div>

          <div className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD]">
            {lessonCheckinsQuery.data?.length === 0 ? (
              <p className="py-8 text-center text-sm text-[#706760]">
                No lessons scheduled for {selectedDate}.
              </p>
            ) : (
              lessonCheckinsQuery.data?.map((row) => {
                const c = getSubjectColor(row.subject_code)
                return (
                  <div
                    key={row.timetable_slot_id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3.5"
                  >
                    <div>
                      <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-[#1A1614]">
                        <span className="font-mono text-xs text-[#C2410C]">
                          {row.start_time.slice(0, 5)}–{row.end_time.slice(0, 5)}
                        </span>
                        <span
                          style={{ backgroundColor: c.bg, color: c.text }}
                          className="rounded px-1.5 py-0.5 text-xs font-bold"
                        >
                          {row.subject_name}
                        </span>
                        <span>({row.stream_label})</span>
                      </p>
                      <p className="mt-0.5 text-xs text-[#706760]">
                        {row.teacher_staff_number ? `${row.teacher_staff_number} · ` : ''}
                        {row.teacher_name ?? 'Unassigned'}
                        {row.room ? ` · ${row.room}` : ''}
                        {row.substitute_teacher_name
                          ? ` · Covered by ${row.substitute_teacher_name}`
                          : ''}
                        {row.notes ? ` · “${row.notes}”` : ''}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {canAdmin && (
                        <select
                          value={subPickerBySlot[row.timetable_slot_id] ?? ''}
                          onChange={(e) =>
                            setSubPickerBySlot((prev) => ({
                              ...prev,
                              [row.timetable_slot_id]: e.target.value,
                            }))
                          }
                          aria-label="Substitute teacher"
                          className="sk-input py-1 text-xs"
                        >
                          <option value="">Substitute (optional)...</option>
                          {teachersQuery.data?.map((t) => (
                            <option key={t.membership_id} value={t.membership_id}>
                              {t.staff_number ? `${t.staff_number} · ` : ''}
                              {t.full_name}
                            </option>
                          ))}
                        </select>
                      )}
                      <input
                        type="text"
                        placeholder="Note (reason)..."
                        value={checkinNotesBySlot[row.timetable_slot_id] ?? row.notes ?? ''}
                        onChange={(e) =>
                          setCheckinNotesBySlot((prev) => ({
                            ...prev,
                            [row.timetable_slot_id]: e.target.value,
                          }))
                        }
                        className="sk-input w-36 py-1 text-xs"
                      />
                      <div className="flex gap-1">
                        {(
                          ['taught', 'missed', 'substituted', 'cancelled'] as LessonCheckinStatus[]
                        ).map((st) => (
                          <button
                            key={st}
                            type="button"
                            onClick={() =>
                              markLessonCheckinMutation.mutate({
                                timetable_slot_id: row.timetable_slot_id,
                                status: st,
                                substitute_teacher_membership_id:
                                  st === 'substituted'
                                    ? subPickerBySlot[row.timetable_slot_id] || null
                                    : null,
                                notes:
                                  checkinNotesBySlot[row.timetable_slot_id] ?? row.notes ?? null,
                              })
                            }
                            className={`rounded-md px-2.5 py-1 text-xs font-semibold capitalize ${
                              row.checkin_status === st
                                ? st === 'taught'
                                  ? 'bg-[#EA580C] text-white'
                                  : st === 'missed'
                                    ? 'bg-[#DC2626] text-white'
                                    : 'bg-[#D97706] text-white'
                                : 'bg-[#F7F4F0] text-[#5C534C] hover:bg-[#ECE6DF]'
                            }`}
                          >
                            {st}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </div>
      )}
    </div>
  )
}
