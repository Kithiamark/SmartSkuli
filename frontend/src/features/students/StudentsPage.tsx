import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Camera,
  Check,
  CloudOff,
  Download,
  Plus,
  Search,
  UserPlus,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useState, type ChangeEvent, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useAuth } from '../../app/AuthContext'
import { ApiError, apiRequest, getAccessToken } from '../../lib/api'
import {
  getCachedRoster,
  resizePassportPhoto,
  saveCachedRoster,
} from '../../lib/offlineStore'
import type {
  AcademicYearOut,
  AttendanceRecordOut,
  AttendanceStatus,
  BoardingStatus,
  DisciplineRecordOut,
  Gender,
  GradeLevelOut,
  PromoteStreamResult,
  StudentListItem,
} from '../../lib/types'
import { useOfflineSync } from '../../lib/useOfflineSync'
import { BoardingHousesTab } from './StudentPhase2Panels'

type SubView = 'directory' | 'attendance' | 'approvals' | 'promote' | 'boarding'

export function StudentsPage() {
  const { user, activeSchoolId, activeMembership } = useAuth()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { isOnline, pendingCount: offlinePendingCount } = useOfflineSync(activeSchoolId)

  const [view, setView] = useState<SubView>('directory')
  const [search, setSearch] = useState('')
  const [streamFilter, setStreamFilter] = useState('')
  const [showAdmitForm, setShowAdmitForm] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cachedRoster, setCachedRoster] = useState<StudentListItem[]>([])

  const isGuardian = activeMembership?.role === 'guardian' && !user?.is_platform_admin
  const isSecretary =
    activeMembership?.role === 'non_teaching_staff' &&
    activeMembership?.department === 'administration'
  const isMatron =
    activeMembership?.role === 'non_teaching_staff' && activeMembership?.department === 'boarding'
  const canAdmit =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    isSecretary ||
    Boolean(user?.is_platform_admin)
  const canManageBoarding = canAdmit || isMatron || activeMembership?.role === 'senior_teacher'
  const canExportNemis = canAdmit || activeMembership?.role === 'senior_teacher'
  const canTakeAttendance =
    canExportNemis || isMatron || activeMembership?.role === 'teacher'

  async function handleNemisExport(format: 'csv' | 'xlsx') {
    if (!activeSchoolId) return
    setError(null)
    try {
      const token = getAccessToken()
      const res = await fetch(`/api/v1/students/exports/kemis?format=${format}`, {
        credentials: 'include',
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          'X-School-Id': activeSchoolId,
        },
      })
      if (!res.ok) {
        throw new Error('Failed to export KEMIS learner file')
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `kemis-learners.${format}`
      a.click()
      URL.revokeObjectURL(url)
      setNotice(`Exported KEMIS learners (${format.toUpperCase()}).`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'KEMIS export failed')
    }
  }

  // Hydrate offline roster immediately from IndexedDB so search is instant (<5ms)
  useEffect(() => {
    if (!activeSchoolId) {
      setCachedRoster([])
      return
    }
    let mounted = true
    void getCachedRoster(activeSchoolId).then((items) => {
      if (mounted) setCachedRoster(items)
    })
    return () => {
      mounted = false
    }
  }, [activeSchoolId])

  const yearsQuery = useQuery({
    queryKey: ['academics-years', activeSchoolId],
    queryFn: () => apiRequest<AcademicYearOut[]>('/api/v1/academics/years', { requireSchool: true }),
    enabled: Boolean(activeSchoolId) && !isGuardian,
  })

  const gradesQuery = useQuery({
    queryKey: ['academics-grades', activeSchoolId],
    queryFn: () =>
      apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', { requireSchool: true }),
    enabled: Boolean(activeSchoolId) && !isGuardian,
  })

  const studentsQuery = useQuery({
    queryKey: ['students', activeSchoolId],
    queryFn: async () => {
      if (!activeSchoolId) return []
      try {
        const fresh = await apiRequest<StudentListItem[]>('/api/v1/students', {
          requireSchool: true,
        })
        await saveCachedRoster(activeSchoolId, fresh)
        setCachedRoster(fresh)
        return fresh
      } catch (err) {
        const cached = await getCachedRoster(activeSchoolId)
        if (cached.length > 0) return cached
        throw err
      }
    },
    enabled: Boolean(activeSchoolId),
  })

  const pendingDisciplineQuery = useQuery({
    queryKey: ['discipline-pending', activeSchoolId],
    queryFn: () =>
      apiRequest<DisciplineRecordOut[]>('/api/v1/students/discipline/pending', {
        requireSchool: true,
      }),
    enabled: Boolean(activeSchoolId) && canAdmit,
  })

  const allStudents =
    studentsQuery.data && studentsQuery.data.length > 0 ? studentsQuery.data : cachedRoster

  const filteredStudents = useMemo(() => {
    const q = search.trim().toLowerCase()
    return allStudents.filter((st) => {
      if (streamFilter && st.current_stream_id !== streamFilter) return false
      if (!q) return true
      const haystack = [
        st.admission_number,
        st.full_name,
        st.nemis_upi ?? '',
        st.current_stream_label ?? '',
        st.guardian_summary ?? '',
      ]
        .join(' ')
        .toLowerCase()
      return haystack.includes(q)
    })
  }, [allStudents, search, streamFilter])

  const allStreams =
    gradesQuery.data?.flatMap((g) =>
      g.streams.map((s) => ({ id: s.id, label: `${g.name} ${s.name}` })),
    ) ?? []

  // Admit Student state (no student login — parents sign in via phone/email)
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [admNo, setAdmNo] = useState('')
  const [nemisUpi, setNemisUpi] = useState('')
  const [gender, setGender] = useState<Gender>('female')
  const [boarding, setBoarding] = useState<BoardingStatus>('day')
  const [admitStreamId, setAdmitStreamId] = useState('')
  const [admitPhoto, setAdmitPhoto] = useState<string | null>(null)

  async function handleAdmitPhotoPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    try {
      const dataUrl = await resizePassportPhoto(file)
      setAdmitPhoto(dataUrl)
    } catch {
      setError('Could not process the selected passport photo.')
    }
  }

  const admitMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/students', {
        method: 'POST',
        requireSchool: true,
        body: {
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          admission_number: admNo.trim() || null,
          nemis_upi: nemisUpi.trim() || null,
          gender,
          boarding_status: boarding,
          stream_id: admitStreamId || null,
          photo_url: admitPhoto,
        },
      }),
    onSuccess: () => {
      setFirstName('')
      setLastName('')
      setAdmNo('')
      setNemisUpi('')
      setAdmitPhoto(null)
      setShowAdmitForm(false)
      setError(null)
      setNotice('Student admitted with all default subjects enabled.')
      queryClient.invalidateQueries({ queryKey: ['students', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['students-roster-cache', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
    onError: (err) => {
      setNotice(null)
      setError(err instanceof ApiError ? err.detail : 'Failed to admit student.')
    },
  })

  const reviewMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'approved' | 'rejected' }) =>
      apiRequest(`/api/v1/students/discipline/${id}/review`, {
        method: 'PATCH',
        requireSchool: true,
        body: { decision, visible_to_guardian: decision === 'approved' },
      }),
    onSuccess: (_data, vars) => {
      setError(null)
      setNotice(
        vars.decision === 'approved'
          ? 'Discipline record approved and guardian notified.'
          : 'Discipline record rejected.',
      )
      queryClient.invalidateQueries({ queryKey: ['discipline-pending', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Review failed.'),
  })

  // Bulk Daily Roll Call state
  const [attStreamId, setAttStreamId] = useState('')
  const [attDate, setAttDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [attDraft, setAttDraft] = useState<Record<string, AttendanceStatus>>({})

  const streamStudents = useMemo(
    () => (attStreamId ? allStudents.filter((s) => s.current_stream_id === attStreamId) : []),
    [allStudents, attStreamId],
  )

  const attCalendarQuery = useQuery({
    queryKey: ['attendance-calendar-check', activeSchoolId, attDate],
    queryFn: () =>
      apiRequest<{
        attendance_date: string
        is_school_day: boolean
        status_label: string
        term_name: string | null
      }>(`/api/v1/students/attendance/calendar-check?attendance_date=${attDate}`, {
        requireSchool: true,
      }),
    enabled: Boolean(activeSchoolId) && view === 'attendance',
  })

  const existingAttQuery = useQuery({
    queryKey: ['stream-attendance', activeSchoolId, attStreamId, attDate],
    queryFn: () =>
      apiRequest<AttendanceRecordOut[]>(
        `/api/v1/students/attendance?stream_id=${attStreamId}&attendance_date=${attDate}`,
        { requireSchool: true },
      ),
    enabled: Boolean(activeSchoolId) && Boolean(attStreamId) && view === 'attendance',
  })

  const saveBulkAttMutation = useMutation({
    mutationFn: () => {
      const existingByStudent = new Map(
        (existingAttQuery.data ?? []).map((r) => [r.student_id, r.status]),
      )
      const records = streamStudents.map((s) => ({
        student_id: s.id,
        status: attDraft[s.id] ?? existingByStudent.get(s.id) ?? 'present',
      }))
      return apiRequest('/api/v1/students/attendance/bulk', {
        method: 'PUT',
        requireSchool: true,
        body: { stream_id: attStreamId, attendance_date: attDate, records },
      })
    },
    onSuccess: () => {
      setError(null)
      setNotice(`Roll call saved for ${attDate}.`)
      queryClient.invalidateQueries({
        queryKey: ['stream-attendance', activeSchoolId, attStreamId, attDate],
      })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to save roll call.'),
  })

  // Stream Promotion state
  const [fromYearId, setFromYearId] = useState('')
  const [fromStreamId, setFromStreamId] = useState('')
  const [toYearId, setToYearId] = useState('')
  const [toStreamId, setToStreamId] = useState('')

  const promoteMutation = useMutation({
    mutationFn: () =>
      apiRequest<PromoteStreamResult>('/api/v1/students/promote-stream', {
        method: 'POST',
        requireSchool: true,
        body: {
          from_academic_year_id: fromYearId || yearsQuery.data?.[0]?.id,
          from_stream_id: fromStreamId,
          to_academic_year_id: toYearId || yearsQuery.data?.[0]?.id,
          to_stream_id: toStreamId,
        },
      }),
    onSuccess: (res) => {
      setError(null)
      setNotice(
        `Promoted/moved ${res.promoted_count} student(s) (${res.skipped_count} already enrolled in target year).`,
      )
      queryClient.invalidateQueries({ queryKey: ['students', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Promotion failed.'),
  })

  if (!activeSchoolId) {
    return (
      <div className="sk-card p-8 text-center text-sm text-[#706760]">
        Select a school from the sidebar to view students.
      </div>
    )
  }

  const pendingCount = pendingDisciplineQuery.data?.length ?? 0

  function handleAdmitSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    admitMutation.mutate()
  }

  function handlePromoteSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    promoteMutation.mutate()
  }

  function handleSearchKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' && search.trim()) {
      const exact = allStudents.find(
        (s) => s.admission_number.toLowerCase() === search.trim().toLowerCase(),
      )
      const target = exact ?? (filteredStudents.length === 1 ? filteredStudents[0] : null)
      if (target) {
        navigate(`/students/${target.id}`)
      }
    }
  }

  // Dedicated Parent View: clean child dashboard cards with passport photos
  if (isGuardian) {
    return (
      <div className="space-y-7">
        <header>
          <h1 className="text-2xl font-bold text-[#1A1614]">My Children</h1>
          <p className="mt-1 text-sm text-[#706760]">
            Open your child&apos;s profile to see posted subject grades, daily activity, attendance,
            and message their class teacher.
          </p>
        </header>

        {allStudents.length === 0 ? (
          <div className="sk-card p-8 text-center text-sm text-[#706760]">
            No students are linked to your parent account yet. Contact the school office to link
            your phone number or email.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {allStudents.map((st) => (
              <Link
                key={st.id}
                to={`/students/${st.id}`}
                className="sk-card group flex items-center gap-4 p-5 transition hover:border-[#FDBA74]"
              >
                {st.photo_url && !st.photo_url.startsWith('data:image/svg+xml') ? (
                  <img
                    src={st.photo_url}
                    alt={st.full_name}
                    className="h-20 w-18 shrink-0 rounded-xl border border-[#E6DFD6] object-cover"
                  />
                ) : (
                  <div className="flex h-20 w-18 shrink-0 items-center justify-center rounded-xl bg-[#F2ECE5] text-lg font-bold text-[#4A423C]">
                    {st.first_name[0]}
                    {st.last_name[0]}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <p className="tabular-nums text-xs font-medium text-[#5C534C]">
                    {st.admission_number}
                  </p>
                  <h2 className="mt-0.5 truncate text-base font-bold text-[#1A1614] group-hover:text-[#EA580C]">
                    {st.full_name}
                  </h2>
                  <p className="mt-1 text-xs text-[#706760]">
                    {st.current_stream_label ?? 'Unplaced'} ·{' '}
                    <span className="capitalize">{st.boarding_status}</span>
                  </p>
                  <p className="mt-2.5 text-xs font-semibold text-[#EA580C]">
                    Open Dashboard &amp; Contact Class Teacher →
                  </p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-2xl font-bold text-[#1A1614]">Students</h1>

        <div className="flex flex-wrap items-center gap-2">
          {canExportNemis && (
            <>
              <button
                type="button"
                onClick={() => void handleNemisExport('csv')}
                className="sk-btn-secondary !py-1.5 !text-xs"
              >
                <Download className="size-3.5" aria-hidden="true" />
                KEMIS CSV
              </button>
              <button
                type="button"
                onClick={() => void handleNemisExport('xlsx')}
                className="sk-btn-secondary !py-1.5 !text-xs"
              >
                <Download className="size-3.5" aria-hidden="true" />
                KEMIS Excel
              </button>
            </>
          )}
          {canAdmit && (
            <button
              type="button"
              onClick={() => setShowAdmitForm((prev) => !prev)}
              className="sk-btn-primary"
            >
              <UserPlus className="size-3.5" aria-hidden="true" />
              {showAdmitForm ? 'Close' : 'Admit student'}
            </button>
          )}
        </div>
      </header>

      {(!isOnline || offlinePendingCount > 0) && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900">
          <CloudOff className="size-4 shrink-0" aria-hidden="true" />
          {!isOnline
            ? `Offline mode active — searching ${allStudents.length} cached student(s) locally. Any photo or record updates will show right away and sync automatically once back online.`
            : `${offlinePendingCount} offline update(s) queued — syncing with SmartSkuli server.`}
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

      {showAdmitForm && canAdmit && (
        <form
          onSubmit={handleAdmitSubmit}
          className="rounded-xl border border-[#FDBA74] bg-[#FCFBF9] p-5"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[#9A3412]">
              New student admission
            </h2>
            <span className="text-[11px] text-[#706760]">
              Students default to all subjects · Parents log in via phone or email
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              placeholder="First name *"
              value={firstName}
              onChange={(e) => setFirstName(e.target.value)}
              className="sk-input"
            />
            <input
              type="text"
              required
              placeholder="Last name *"
              value={lastName}
              onChange={(e) => setLastName(e.target.value)}
              className="sk-input"
            />
            <input
              type="text"
              placeholder="Adm No. (blank = auto)"
              value={admNo}
              onChange={(e) => setAdmNo(e.target.value)}
              className="sk-input font-mono text-xs"
            />
            <input
              type="text"
              placeholder="KEMIS UPI (optional)"
              value={nemisUpi}
              onChange={(e) => setNemisUpi(e.target.value)}
              className="sk-input font-mono text-xs"
            />
            <select
              value={gender}
              onChange={(e) => setGender(e.target.value as Gender)}
              aria-label="Gender"
              className="sk-input capitalize"
            >
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
            <select
              value={boarding}
              onChange={(e) => setBoarding(e.target.value as BoardingStatus)}
              aria-label="Boarding status"
              className="sk-input"
            >
              <option value="day">Day Scholar</option>
              <option value="boarding">Boarder</option>
            </select>
            <select
              value={admitStreamId}
              onChange={(e) => setAdmitStreamId(e.target.value)}
              aria-label="Initial stream"
              className="sk-input sm:col-span-2"
            >
              <option value="">Enroll in Stream (optional)...</option>
              {allStreams.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.label}
                </option>
              ))}
            </select>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-[#D6CEC5] bg-white px-3 py-2 text-xs font-medium text-[#5C534C] hover:border-[#EA580C]">
              <Camera className="size-4 text-[#EA580C]" aria-hidden="true" />
              <span className="truncate">
                {admitPhoto ? 'Passport photo ready ✓' : 'Add passport photo'}
              </span>
              <input
                type="file"
                accept="image/*"
                onChange={handleAdmitPhotoPick}
                className="sr-only"
              />
            </label>
          </div>

          <div className="mt-4 flex justify-end">
            <button type="submit" disabled={admitMutation.isPending} className="sk-btn-primary">
              <Plus className="size-3.5" aria-hidden="true" />
              {admitMutation.isPending ? 'Saving...' : 'Complete Admission'}
            </button>
          </div>
        </form>
      )}

      {/* Editorial Underline Tabs */}
      <div role="tablist" className="flex flex-wrap gap-6 border-b border-[#EBE5DD]">
        <button
          type="button"
          role="tab"
          aria-selected={view === 'directory'}
          onClick={() => setView('directory')}
          className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
            view === 'directory'
              ? 'border-[#EA580C] text-[#1A1614]'
              : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
          }`}
        >
          Directory ({allStudents.length})
        </button>

        {canTakeAttendance && (
          <button
            type="button"
            role="tab"
            aria-selected={view === 'attendance'}
            onClick={() => setView('attendance')}
            className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
              view === 'attendance'
                ? 'border-[#EA580C] text-[#1A1614]'
                : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
            }`}
          >
            Daily Roll Call
          </button>
        )}

        {canAdmit && (
          <>
            <button
              type="button"
              role="tab"
              aria-selected={view === 'approvals'}
              onClick={() => setView('approvals')}
              className={`-mb-px inline-flex items-center gap-2 border-b-2 pb-3 text-[13.5px] font-semibold transition ${
                view === 'approvals'
                  ? 'border-[#EA580C] text-[#1A1614]'
                  : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
              }`}
            >
              Discipline Approvals
              {pendingCount > 0 && (
                <span className="rounded-full bg-[#EA580C] px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
                  {pendingCount}
                </span>
              )}
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={view === 'promote'}
              onClick={() => setView('promote')}
              className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
                view === 'promote'
                  ? 'border-[#EA580C] text-[#1A1614]'
                  : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
              }`}
            >
              Promotions
            </button>
          </>
        )}

        {canManageBoarding && (
          <button
            type="button"
            role="tab"
            aria-selected={view === 'boarding'}
            onClick={() => setView('boarding')}
            className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
              view === 'boarding'
                ? 'border-[#EA580C] text-[#1A1614]'
                : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
            }`}
          >
            Boarding &amp; Exeats
          </button>
        )}
      </div>

      {view === 'boarding' && (
        <BoardingHousesTab schoolId={activeSchoolId} canAdmin={canManageBoarding} />
      )}

      {/* VIEW 1: Student Directory */}
      {view === 'directory' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <div className="relative min-w-64 flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-[#9A9087]"
                aria-hidden="true"
              />
              <input
                type="search"
                placeholder="Search by admission no., name, or parent phone"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={handleSearchKeyDown}
                className="sk-input w-full pl-9"
              />
            </div>
            <select
              value={streamFilter}
              onChange={(e) => setStreamFilter(e.target.value)}
              aria-label="Filter by stream"
              className="sk-input"
            >
              <option value="">All streams</option>
              {allStreams.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.label}
                </option>
              ))}
            </select>
          </div>

          <div
            tabIndex={0}
            role="region"
            aria-label="Student directory"
            className="overflow-x-auto border-t border-[#EBE5DD]"
          >
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                <tr>
                  <th className="py-3 pr-4">Learner</th>
                  <th className="py-3 pr-4">Adm no.</th>
                  <th className="py-3 pr-4">Stream</th>
                  <th className="py-3 pr-4">Guardian / Phone</th>
                  <th className="py-3 text-right">Profile</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFEAE3]">
                {filteredStudents.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-10 text-center text-[#706760]">
                      No learners match your search.
                    </td>
                  </tr>
                ) : (
                  filteredStudents.map((st) => {
                    const hasRealPhoto =
                      Boolean(st.photo_url) && !st.photo_url?.startsWith('data:image/svg+xml')
                    const showStatusBadge = st.status !== 'active'
                    return (
                      <tr
                        key={st.id}
                        tabIndex={0}
                        onClick={() => navigate(`/students/${st.id}`)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault()
                            navigate(`/students/${st.id}`)
                          }
                        }}
                        className="cursor-pointer transition hover:bg-[#FAF8F5] focus-visible:bg-[#FAF8F5] focus-visible:outline-none"
                      >
                        <td className="py-3 pr-4">
                          <div className="flex items-center gap-3">
                            {hasRealPhoto ? (
                              <img
                                src={st.photo_url!}
                                alt={st.full_name}
                                className="size-9 shrink-0 rounded-lg border border-[#E6DFD6] object-cover"
                              />
                            ) : (
                              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-[#F2ECE5] text-xs font-semibold text-[#4A423C]">
                                {st.first_name[0]}
                                {st.last_name[0]}
                              </span>
                            )}
                            <div>
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-[#1A1614]">{st.full_name}</span>
                                {showStatusBadge && (
                                  <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium capitalize text-amber-800">
                                    {st.status}
                                  </span>
                                )}
                              </div>
                              <p className="text-[11px] capitalize text-[#8A7F76]">
                                {st.boarding_status} · {st.gender}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="py-3 pr-4 tabular-nums text-xs font-medium text-[#1A1614]">
                          {st.admission_number}
                        </td>
                        <td className="py-3 pr-4 text-[#5C534C]">
                          {st.current_stream_label ?? (
                            <span className="italic text-[#A39A92]">Unplaced</span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-xs text-[#5C534C]">
                          {st.guardian_summary ?? (
                            <span className="italic text-[#A39A92]">No guardian linked</span>
                          )}
                        </td>
                        <td className="py-3 text-right">
                          <Link
                            to={`/students/${st.id}`}
                            onClick={(e) => e.stopPropagation()}
                            className="text-xs font-medium text-[#2E2824] hover:underline"
                          >
                            Open
                          </Link>
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* VIEW 2: Bulk Daily Roll Call */}
      {view === 'attendance' && canTakeAttendance && (
        <div className="space-y-4">
          {attCalendarQuery.data && !attCalendarQuery.data.is_school_day && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              <strong>{attCalendarQuery.data.status_label}:</strong>{' '}
              <span className="tabular-nums">{attCalendarQuery.data.attendance_date}</span> is
              outside regular school days. Select an in-term weekday for routine roll call.
            </div>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={attStreamId}
              onChange={(e) => {
                setAttStreamId(e.target.value)
                setAttDraft({})
              }}
              aria-label="Select stream for roll call"
              className="sk-input"
            >
              <option value="">Select Stream...</option>
              {allStreams.map((st) => (
                <option key={st.id} value={st.id}>
                  {st.label}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={attDate}
              onChange={(e) => {
                setAttDate(e.target.value)
                setAttDraft({})
              }}
              aria-label="Attendance date"
              className="sk-input"
            />
            {attStreamId && streamStudents.length > 0 && (
              <button
                type="button"
                onClick={() => saveBulkAttMutation.mutate()}
                disabled={saveBulkAttMutation.isPending}
                className="sk-btn-primary ml-auto"
              >
                {saveBulkAttMutation.isPending ? 'Saving...' : 'Save Roll Call'}
              </button>
            )}
          </div>

          {attStreamId && (
            <div className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD]">
              {streamStudents.map((st) => {
                const savedStatus = existingAttQuery.data?.find(
                  (r) => r.student_id === st.id,
                )?.status
                const currentVal: AttendanceStatus = attDraft[st.id] ?? savedStatus ?? 'present'
                return (
                  <div
                    key={st.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-3"
                  >
                    <div className="flex items-center gap-3">
                      {st.photo_url && !st.photo_url.startsWith('data:image/svg+xml') ? (
                        <img
                          src={st.photo_url}
                          alt={st.full_name}
                          className="size-8 rounded-md border border-[#E6DFD6] object-cover"
                        />
                      ) : (
                        <span className="flex size-8 items-center justify-center rounded-md bg-[#F2ECE5] text-xs font-semibold text-[#4A423C]">
                          {st.first_name[0]}
                          {st.last_name[0]}
                        </span>
                      )}
                      <div>
                        <p className="text-sm font-semibold text-[#1A1614]">{st.full_name}</p>
                        <p className="tabular-nums text-xs text-[#706760]">
                          {st.admission_number}
                        </p>
                      </div>
                    </div>
                    <div className="flex gap-1.5">
                      {(['present', 'absent', 'late', 'excused'] as AttendanceStatus[]).map(
                        (statusOpt) => (
                          <button
                            key={statusOpt}
                            type="button"
                            onClick={() =>
                              setAttDraft((prev) => ({ ...prev, [st.id]: statusOpt }))
                            }
                            className={`rounded-md px-2.5 py-1 text-xs font-semibold capitalize transition ${
                              currentVal === statusOpt
                                ? statusOpt === 'present'
                                  ? 'bg-[#EA580C] text-white'
                                  : statusOpt === 'absent'
                                    ? 'bg-[#DC2626] text-white'
                                    : 'bg-[#D97706] text-white'
                                : 'bg-[#F7F4F0] text-[#5C534C] hover:bg-[#ECE6DF]'
                            }`}
                          >
                            {statusOpt}
                          </button>
                        ),
                      )}
                    </div>
                  </div>
                )
              })}
              {streamStudents.length === 0 && (
                <p className="py-8 text-center text-sm text-[#706760]">
                  No students enrolled in this stream yet.
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {/* VIEW 3: Discipline Approval Queue */}
      {view === 'approvals' && canAdmit && (
        <div className="space-y-3">
          {pendingDisciplineQuery.data?.length === 0 ? (
            <p className="border-t border-[#EBE5DD] py-8 text-center text-sm text-[#706760]">
              No discipline incidents awaiting approval.
            </p>
          ) : (
            pendingDisciplineQuery.data?.map((rec) => (
              <div key={rec.id} className="sk-card border-[#FDBA74] p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <span className="rounded bg-[#FFF4EC] px-2 py-0.5 text-[11px] font-semibold uppercase text-[#C2410C]">
                      {rec.category} · {rec.severity}
                    </span>
                    <h3 className="mt-1.5 text-base font-bold text-[#1A1614]">{rec.title}</h3>
                    <p className="text-xs text-[#706760]">
                      {rec.student_name} ({rec.student_admission_number}) · Logged by{' '}
                      {rec.reported_by_name ?? 'Staff'} on {rec.incident_date}
                    </p>
                    <p className="mt-2 text-sm text-[#3D3631]">{rec.description}</p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => reviewMutation.mutate({ id: rec.id, decision: 'approved' })}
                      className="sk-btn-primary"
                    >
                      <Check className="size-3.5" aria-hidden="true" />
                      Approve &amp; Notify Parent
                    </button>
                    <button
                      type="button"
                      onClick={() => reviewMutation.mutate({ id: rec.id, decision: 'rejected' })}
                      className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100"
                    >
                      <X className="size-3.5" aria-hidden="true" />
                      Reject
                    </button>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* VIEW 4: Year-End Stream Promotions */}
      {view === 'promote' && canAdmit && (
        <form
          onSubmit={handlePromoteSubmit}
          className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-6"
        >
          <h2 className="text-base font-bold text-[#1A1614]">Promote or Transfer a Stream</h2>
          <p className="mt-1 text-xs text-[#706760]">
            Move all active learners from one class stream to the next academic year&apos;s stream
            while preserving their full historical dossier.
          </p>

          <div className="mt-5 grid items-end gap-4 sm:grid-cols-9">
            <div className="space-y-2 sm:col-span-4">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                From (Current)
              </p>
              <select
                required
                value={fromYearId || yearsQuery.data?.[0]?.id || ''}
                onChange={(e) => setFromYearId(e.target.value)}
                aria-label="Source academic year"
                className="sk-input w-full"
              >
                {yearsQuery.data?.map((y) => (
                  <option key={y.id} value={y.id}>
                    Year {y.name}
                  </option>
                ))}
              </select>
              <select
                required
                value={fromStreamId}
                onChange={(e) => setFromStreamId(e.target.value)}
                aria-label="Source stream"
                className="sk-input w-full"
              >
                <option value="">Select source stream...</option>
                {allStreams.map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="hidden items-center justify-center pb-2 text-[#EA580C] sm:col-span-1 sm:flex">
              <ArrowRight className="size-5" aria-hidden="true" />
            </div>

            <div className="space-y-2 sm:col-span-4">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                To (Target)
              </p>
              <select
                required
                value={toYearId || yearsQuery.data?.[0]?.id || ''}
                onChange={(e) => setToYearId(e.target.value)}
                aria-label="Target academic year"
                className="sk-input w-full"
              >
                {yearsQuery.data?.map((y) => (
                  <option key={y.id} value={y.id}>
                    Year {y.name}
                  </option>
                ))}
              </select>
              <select
                required
                value={toStreamId}
                onChange={(e) => setToStreamId(e.target.value)}
                aria-label="Target stream"
                className="sk-input w-full"
              >
                <option value="">Select target stream...</option>
                {allStreams.map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="mt-5">
            <button type="submit" disabled={promoteMutation.isPending} className="sk-btn-primary">
              {promoteMutation.isPending ? 'Promoting...' : 'Run Stream Promotion'}
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
