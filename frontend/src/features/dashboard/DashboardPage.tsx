import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Check, MessageSquare, Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { useAuth } from '../../app/AuthContext'
import { ApiError, apiRequest } from '../../lib/api'
import type {
  AttendanceFlagOut,
  CurriculumPreset,
  RoleHomeOut,
  SchoolMemberOut,
  SchoolOut,
  SchoolOverviewOut,
  SchoolRole,
  StaffDepartment,
  StaffDuty,
  WhatsAppLogOut,
} from '../../lib/types'

const ROLES: SchoolRole[] = [
  'school_admin',
  'principal',
  'bom_chair',
  'senior_teacher',
  'bursar',
  'librarian',
  'teacher',
  'non_teaching_staff',
  'guardian',
]

const DEPARTMENTS: StaffDepartment[] = [
  'academics',
  'boarding',
  'catering',
  'transport',
  'clinic',
  'inventory',
  'administration',
  'general',
]

const DUTIES: Array<{ key: StaffDuty; label: string }> = [
  { key: 'class_teacher', label: 'Class teacher' },
  { key: 'director_of_studies', label: 'Director of Studies' },
  { key: 'games_teacher', label: 'Games teacher' },
  { key: 'duty_teacher', label: 'Duty teacher' },
]

function formatToday(): string {
  return new Intl.DateTimeFormat('en-KE', {
    weekday: 'long',
    day: 'numeric',
    month: 'short',
  }).format(new Date())
}

export function DashboardPage() {
  const { user, activeSchoolId, activeMembership } = useAuth()
  const queryClient = useQueryClient()

  const [peopleTab, setPeopleTab] = useState<'students' | 'staff'>('students')
  const [showAddMember, setShowAddMember] = useState(false)

  const overviewQuery = useQuery({
    queryKey: ['school-overview', activeSchoolId],
    queryFn: () =>
      apiRequest<SchoolOverviewOut>('/api/v1/schools/overview', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const roleHomeQuery = useQuery({
    queryKey: ['school-role-home', activeSchoolId, activeMembership?.role, activeMembership?.department],
    queryFn: () => apiRequest<RoleHomeOut>('/api/v1/schools/home', { requireSchool: true }),
    enabled: Boolean(activeSchoolId),
  })

  const isExecutiveHome =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'senior_teacher'

  const canManageMembers =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    Boolean(user?.is_platform_admin)

  const canReviewEscalations =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'senior_teacher' ||
    Boolean(user?.is_platform_admin)

  const [showWaLogs, setShowWaLogs] = useState(false)

  const escalationsQuery = useQuery({
    queryKey: ['attendance-escalations', activeSchoolId],
    queryFn: () =>
      apiRequest<AttendanceFlagOut[]>('/api/v1/students/attendance/escalations?limit=15', {
        requireSchool: true,
      }),
    enabled: Boolean(activeSchoolId) && canReviewEscalations,
  })

  const waLogsQuery = useQuery({
    queryKey: ['whatsapp-logs', activeSchoolId],
    queryFn: () =>
      apiRequest<WhatsAppLogOut[]>('/api/v1/notifications/whatsapp-logs?limit=15', {
        requireSchool: true,
      }),
    enabled: Boolean(activeSchoolId) && canReviewEscalations && showWaLogs,
  })

  const reviewFlagMutation = useMutation({
    mutationFn: ({
      flagId,
      status,
      notes,
    }: {
      flagId: string
      status: 'acknowledged' | 'resolved'
      notes?: string
    }) =>
      apiRequest<AttendanceFlagOut>(`/api/v1/students/attendance/escalations/${flagId}`, {
        method: 'PATCH',
        requireSchool: true,
        body: { status, resolution_notes: notes },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['attendance-escalations', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
  })

  const membersQuery = useQuery({
    queryKey: ['school-members', activeSchoolId],
    queryFn: () => apiRequest<SchoolMemberOut[]>('/api/v1/schools/members', { requireSchool: true }),
    enabled: Boolean(activeSchoolId) && canManageMembers,
  })

  const platformSchoolsQuery = useQuery({
    queryKey: ['platform-schools'],
    queryFn: () => apiRequest<SchoolOut[]>('/api/v1/platform/schools'),
    enabled: Boolean(user?.is_platform_admin),
  })

  const [memberEmail, setMemberEmail] = useState('')
  const [memberPhone, setMemberPhone] = useState('')
  const [memberName, setMemberName] = useState('')
  const [memberPassword, setMemberPassword] = useState('')
  const [memberRole, setMemberRole] = useState<SchoolRole>('teacher')
  const [memberDepartment, setMemberDepartment] = useState<StaffDepartment>('general')
  const [memberDuties, setMemberDuties] = useState<StaffDuty[]>([])
  const [memberError, setMemberError] = useState<string | null>(null)

  const addMemberMutation = useMutation({
    mutationFn: () =>
      apiRequest<SchoolMemberOut>('/api/v1/schools/members', {
        method: 'POST',
        requireSchool: true,
        body: {
          email: memberEmail.trim(),
          phone: memberPhone.trim() || null,
          full_name: memberName.trim(),
          password: memberPassword,
          role: memberRole,
          department: memberRole === 'non_teaching_staff' ? memberDepartment : null,
          duties: memberDuties,
        },
      }),
    onSuccess: () => {
      setMemberEmail('')
      setMemberPhone('')
      setMemberName('')
      setMemberPassword('')
      setMemberDuties([])
      setMemberError(null)
      setShowAddMember(false)
      queryClient.invalidateQueries({ queryKey: ['school-members', activeSchoolId] })
      queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
    },
    onError: (err) => {
      setMemberError(err instanceof ApiError ? err.detail : 'Failed to add member')
    },
  })

  const [schoolName, setSchoolName] = useState('')
  const [schoolSlug, setSchoolSlug] = useState('')
  const [schoolPreset, setSchoolPreset] = useState<CurriculumPreset>('cbc')
  const [onboardError, setOnboardError] = useState<string | null>(null)

  const onboardSchoolMutation = useMutation({
    mutationFn: () =>
      apiRequest('/api/v1/platform/schools', {
        method: 'POST',
        body: {
          name: schoolName.trim(),
          slug: schoolSlug.trim().toLowerCase(),
          curriculum_preset: schoolPreset,
        },
      }),
    onSuccess: () => {
      setSchoolName('')
      setSchoolSlug('')
      setOnboardError(null)
      queryClient.invalidateQueries({ queryKey: ['platform-schools'] })
    },
    onError: (err) => {
      setOnboardError(err instanceof ApiError ? err.detail : 'Failed to onboard school')
    },
  })

  function handleAddMember(e: FormEvent) {
    e.preventDefault()
    setMemberError(null)
    addMemberMutation.mutate()
  }

  function handleOnboardSchool(e: FormEvent) {
    e.preventDefault()
    setOnboardError(null)
    onboardSchoolMutation.mutate()
  }

  const ov = overviewQuery.data
  const roleHome = roleHomeQuery.data

  // Dedicated, uncluttered Role-Specific Home Screen for operational & teaching profiles
  if (activeSchoolId && !isExecutiveHome && roleHome) {
    return (
      <div className="space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-medium text-[#706760]">
              {formatToday()} · {roleHome.calendar_status_label}
            </p>
            <h1 className="mt-1 text-2xl font-bold text-[#1A1614]">{roleHome.profile_label}</h1>
          </div>
          {activeMembership?.duties && activeMembership.duties.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {activeMembership.duties.map((d) => (
                <span
                  key={d}
                  className="rounded-md border border-[#E6DFD6] bg-[#FAF8F5] px-2.5 py-1 text-xs font-medium capitalize text-[#4A423C]"
                >
                  {d.replace(/_/g, ' ')}
                </span>
              ))}
            </div>
          )}
        </header>

        {roleHome.priorities.length > 0 && (
          <section
            aria-label="Today's priorities"
            className="grid gap-4 border-y border-[#EBE5DD] py-5 sm:grid-cols-3 sm:divide-x sm:divide-[#EBE5DD]"
          >
            {roleHome.priorities.map((item, idx) => {
              const inner = (
                <div className="flex items-baseline justify-between gap-3">
                  <div>
                    <p className="text-xs font-medium text-[#706760]">{item.label}</p>
                    {item.sublabel && (
                      <p className="mt-0.5 text-xs text-[#8A7F76]">{item.sublabel}</p>
                    )}
                  </div>
                  <span
                    className={`text-2xl font-bold tabular-nums ${
                      item.attention ? 'text-[#EA580C]' : 'text-[#1A1614]'
                    }`}
                  >
                    {item.value}
                  </span>
                </div>
              )
              const pad = idx === 0 ? 'sm:pr-6' : idx === 1 ? 'sm:px-6' : 'sm:pl-6'
              return item.to ? (
                <Link key={item.label} to={item.to} className={`${pad} transition hover:opacity-80`}>
                  {inner}
                </Link>
              ) : (
                <div key={item.label} className={pad}>
                  {inner}
                </div>
              )
            })}
          </section>
        )}

        <section className="grid gap-10 lg:grid-cols-2">
          {roleHome.primary_list_title && (
            <div>
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-base font-bold text-[#1A1614]">{roleHome.primary_list_title}</h2>
                {roleHome.primary_list_to && (
                  <Link
                    to={roleHome.primary_list_to}
                    className="text-xs font-medium text-[#4A423C] hover:underline"
                  >
                    Open section
                  </Link>
                )}
              </div>
              {roleHome.primary_list.length === 0 ? (
                <p className="border-t border-[#EBE5DD] py-5 text-sm text-[#706760]">
                  Nothing pending right now.
                </p>
              ) : (
                <ul className="divide-y divide-[#EBE5DD] border-t border-[#EBE5DD]">
                  {roleHome.primary_list.map((row, rIdx) => (
                    <li key={`${row.title}-${rIdx}`}>
                      <Link
                        to={row.to ?? roleHome.primary_list_to ?? '/dashboard'}
                        className="flex items-baseline justify-between gap-4 py-3 transition hover:bg-[#FAF8F5]"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[#1A1614]">
                            {row.title}
                          </p>
                          {row.subtitle && (
                            <p className="truncate text-xs text-[#706760]">{row.subtitle}</p>
                          )}
                        </div>
                        {row.meta && (
                          <span className="shrink-0 tabular-nums text-xs text-[#5C534C]">
                            {row.meta}
                          </span>
                        )}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {roleHome.secondary_list_title && (
            <div>
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-base font-bold text-[#1A1614]">
                  {roleHome.secondary_list_title}
                </h2>
                {roleHome.secondary_list_to && (
                  <Link
                    to={roleHome.secondary_list_to}
                    className="text-xs font-medium text-[#4A423C] hover:underline"
                  >
                    View all
                  </Link>
                )}
              </div>
              {roleHome.secondary_list.length === 0 ? (
                <p className="border-t border-[#EBE5DD] py-5 text-sm text-[#706760]">
                  None recorded.
                </p>
              ) : (
                <ul className="divide-y divide-[#EBE5DD] border-t border-[#EBE5DD]">
                  {roleHome.secondary_list.map((row, rIdx) => (
                    <li key={`${row.title}-${rIdx}`}>
                      <Link
                        to={row.to ?? roleHome.secondary_list_to ?? '/dashboard'}
                        className="flex items-baseline justify-between gap-4 py-3 transition hover:bg-[#FAF8F5]"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[#1A1614]">
                            {row.title}
                          </p>
                          {row.subtitle && (
                            <p className="truncate text-xs text-[#706760]">{row.subtitle}</p>
                          )}
                        </div>
                        {row.meta && (
                          <span className="shrink-0 tabular-nums text-xs text-[#5C534C]">
                            {row.meta}
                          </span>
                        )}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
      </div>
    )
  }

  const hasStudents = (ov?.total_students ?? 0) > 0
  const chartGrades = ov?.grade_distribution ?? []
  const maxBar = Math.max(
    1,
    ...chartGrades.map((g) => (hasStudents ? g.student_count : g.stream_count)),
  )

  const teacherIn =
    (ov?.teacher_attendance_today.present ?? 0) + (ov?.teacher_attendance_today.late ?? 0)

  const isSchoolDay = ov?.is_school_day ?? true
  const missingRollCalls = isSchoolDay ? (ov?.missing_roll_call_streams_count ?? 0) : 0
  const waitingApprovals =
    (ov?.pending_discipline_count ?? 0) +
    (ov?.pending_leave_requests_count ?? 0) +
    (ov?.pending_fee_adjustments_count ?? 0)
  const openAbsences = ov?.open_attendance_flags_count ?? 0

  return (
    <div className="space-y-8">
      {/* Header + Actionable Today List */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-[#706760]">
            {formatToday()}
            {ov?.calendar_status_label ? ` · ${ov.calendar_status_label}` : ''}
          </p>
          <h1 className="mt-1 text-2xl font-bold text-[#1A1614]">Today</h1>
        </div>

        {activeSchoolId && (
          <div className="flex items-center gap-2">
            <Link to="/timetables" className="sk-btn-secondary">
              Timetable
            </Link>
            <Link to="/students" className="sk-btn-primary">
              <Plus className="size-3.5" aria-hidden="true" />
              Admit student
            </Link>
          </div>
        )}
      </header>

      {/* Live Today Action List */}
      {activeSchoolId && ov && (
        <section
          aria-label="Today's priorities"
          className="grid gap-3 border-y border-[#EBE5DD] py-4 sm:grid-cols-3 sm:divide-x sm:divide-[#EBE5DD]"
        >
          <Link
            to="/students"
            className="flex items-baseline justify-between gap-3 pr-2 transition hover:opacity-80 sm:pr-5"
          >
            <div>
              <p className="text-xs font-medium text-[#706760]">Roll calls missing</p>
              <p className="mt-0.5 text-xs text-[#8A7F76]">
                {!isSchoolDay
                  ? `${ov.calendar_status_label ?? 'Non-school day'} — none due`
                  : missingRollCalls > 0
                    ? `${missingRollCalls} stream${missingRollCalls === 1 ? '' : 's'} pending today`
                    : 'All active streams submitted'}
              </p>
            </div>
            <span
              className={`text-2xl font-bold tabular-nums ${
                missingRollCalls > 0 ? 'text-[#EA580C]' : 'text-[#1A1614]'
              }`}
            >
              {isSchoolDay ? missingRollCalls : '—'}
            </span>
          </Link>

          <Link
            to={
              (ov.pending_fee_adjustments_count ?? 0) > 0
                ? '/finance'
                : (ov.pending_leave_requests_count ?? 0) > 0
                  ? '/staff'
                  : '/students'
            }
            className="flex items-baseline justify-between gap-3 transition hover:opacity-80 sm:px-5"
          >
            <div>
              <p className="text-xs font-medium text-[#706760]">Approvals waiting</p>
              <p className="mt-0.5 text-xs text-[#8A7F76]">
                {waitingApprovals > 0
                  ? `${ov.pending_discipline_count} discipline · ${ov.pending_leave_requests_count ?? 0} leave · ${ov.pending_fee_adjustments_count ?? 0} finance`
                  : 'No pending approvals'}
              </p>
            </div>
            <span
              className={`text-2xl font-bold tabular-nums ${
                waitingApprovals > 0 ? 'text-[#EA580C]' : 'text-[#1A1614]'
              }`}
            >
              {waitingApprovals}
            </span>
          </Link>

          <div className="flex items-baseline justify-between gap-3 sm:pl-5">
            <div>
              <p className="text-xs font-medium text-[#706760]">Absences to follow up</p>
              <p className="mt-0.5 text-xs text-[#8A7F76]">
                {openAbsences > 0
                  ? `${openAbsences} open parent follow-up${openAbsences === 1 ? '' : 's'}`
                  : 'All absence alerts resolved'}
              </p>
            </div>
            <span
              className={`text-2xl font-bold tabular-nums ${
                openAbsences > 0 ? 'text-[#EA580C]' : 'text-[#1A1614]'
              }`}
            >
              {openAbsences}
            </span>
          </div>
        </section>
      )}

      {/* Key School Numbers */}
      {activeSchoolId && ov && (
        <section
          aria-label="School totals"
          className="grid grid-cols-2 gap-y-5 border-b border-[#EBE5DD] pb-6 sm:grid-cols-4 sm:divide-x sm:divide-[#EBE5DD]"
        >
          <div className="sm:pr-6">
            <p className="text-xs font-medium text-[#706760]">Learners</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-[#1A1614]">
              {ov.total_students}
            </p>
            <p className="mt-0.5 text-xs text-[#8A7F76]">
              {ov.day_students} day · {ov.boarding_students} boarding
            </p>
          </div>

          <div className="sm:px-6">
            <p className="text-xs font-medium text-[#706760]">Attendance today</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-[#1A1614]">
              {isSchoolDay && ov.student_attendance_today.total_marked > 0
                ? `${ov.student_attendance_today.rate_percent}%`
                : '—'}
            </p>
            <p className="mt-0.5 text-xs text-[#8A7F76]">
              {!isSchoolDay
                ? (ov.calendar_status_label ?? 'School holiday')
                : ov.student_attendance_today.total_marked > 0
                  ? `${ov.student_attendance_today.present} present of ${ov.student_attendance_today.total_marked}`
                  : 'Not submitted yet'}
            </p>
          </div>

          <div className="sm:px-6">
            <p className="text-xs font-medium text-[#706760]">Teaching staff</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-[#1A1614]">
              {ov.total_teachers}
            </p>
            <p className="mt-0.5 text-xs text-[#8A7F76]">
              {isSchoolDay ? `${teacherIn} checked in · ` : ''}
              {ov.total_streams} streams
            </p>
          </div>

          <div className="sm:pl-6">
            <p className="text-xs font-medium text-[#706760]">Academic calendar</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-[#1A1614]">
              {ov.active_year_name ?? '—'}
            </p>
            <p className="mt-0.5 text-xs text-[#8A7F76]">
              {isSchoolDay && ov.active_term_name
                ? ov.active_term_name
                : (ov.calendar_status_label ?? 'Between terms')}
            </p>
          </div>
        </section>
      )}

      {/* Flat Attendance Escalations List (No Nested Boxes) */}
      {activeSchoolId && canReviewEscalations && (
        <section>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <AlertTriangle className="size-4 text-[#EA580C]" />
              <h2 className="text-sm font-bold text-[#1A1614]">Absence follow-ups</h2>
            </div>
            <button
              type="button"
              onClick={() => setShowWaLogs((v) => !v)}
              className="sk-btn-secondary !py-1.5 !text-xs"
            >
              <MessageSquare className="size-3.5 text-[#5C534C]" />
              {showWaLogs ? 'Hide WhatsApp log' : 'WhatsApp log'}
            </button>
          </div>

          {escalationsQuery.data && escalationsQuery.data.length > 0 ? (
            <ul className="divide-y divide-[#EBE5DD] border-y border-[#EBE5DD]">
              {escalationsQuery.data.map((flag) => (
                <li
                  key={flag.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/students/${flag.student_id}`}
                        className="font-semibold text-[#1A1614] hover:underline"
                      >
                        {flag.student_name}
                      </Link>
                      <span className="tabular-nums text-[#706760]">
                        {flag.admission_number} · {flag.stream_label}
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
                          flag.severity === 'high'
                            ? 'bg-red-50 text-red-700'
                            : 'bg-amber-50 text-amber-800'
                        }`}
                      >
                        {flag.consecutive_days >= 2
                          ? `${flag.consecutive_days} days absent`
                          : 'Unexcused absence'}
                      </span>
                      {flag.whatsapp_status && (
                        <span className="text-[11px] text-[#706760]">
                          WhatsApp: {flag.whatsapp_status}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 tabular-nums text-[11px] text-[#706760]">
                      {flag.attendance_date}
                      {flag.resolution_notes ? ` · ${flag.resolution_notes}` : ''}
                    </p>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {flag.status === 'resolved' ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#706760]">
                        <Check className="size-3 text-emerald-600" />
                        Resolved
                      </span>
                    ) : (
                      <>
                        {flag.status === 'open' && (
                          <button
                            type="button"
                            disabled={reviewFlagMutation.isPending}
                            onClick={() =>
                              reviewFlagMutation.mutate({
                                flagId: flag.id,
                                status: 'acknowledged',
                                notes: 'Acknowledged for parent follow-up',
                              })
                            }
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            Acknowledge
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={reviewFlagMutation.isPending}
                          onClick={() =>
                            reviewFlagMutation.mutate({
                              flagId: flag.id,
                              status: 'resolved',
                              notes: 'Parent contacted and follow-up completed',
                            })
                          }
                          className="sk-btn-primary !px-2.5 !py-1 !text-[11px]"
                        >
                          Resolve
                        </button>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="border-t border-[#EBE5DD] py-3 text-xs text-[#706760]">
              No open absence alerts.
            </p>
          )}

          {showWaLogs && (
            <div className="mt-4 border-t border-[#EBE5DD] pt-3">
              <p className="text-xs font-semibold text-[#1A1614]">Recent WhatsApp notices</p>
              {waLogsQuery.data && waLogsQuery.data.length > 0 ? (
                <ul className="mt-2 divide-y divide-[#F2ECE5] text-xs">
                  {waLogsQuery.data.map((log) => (
                    <li key={log.id} className="py-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="tabular-nums font-medium text-[#1A1614]">
                          +{log.recipient_phone}
                        </span>
                        <span className="text-[11px] text-[#706760]">
                          {log.delivery_status} · {log.provider_mode}
                        </span>
                      </div>
                      <p className="mt-0.5 whitespace-pre-line text-[11px] text-[#5C534C]">
                        {log.message_body}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-[#8A7F76]">No WhatsApp messages sent yet.</p>
              )}
            </div>
          )}
        </section>
      )}

      {/* Enrollment Chart — Single Colour Bars + Tabular Numbers */}
      {activeSchoolId && ov && (
        <section>
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-base font-bold text-[#1A1614]">
              {hasStudents ? 'Enrollment by grade' : 'Streams by grade'}
            </h2>
            <Link to="/academics" className="text-xs font-medium text-[#4A423C] hover:underline">
              Edit classes
            </Link>
          </div>

          <div className="rounded-xl border border-[#EBE5DD] bg-white p-5">
            {chartGrades.length === 0 ? (
              <p className="py-10 text-center text-sm text-[#706760]">No grades configured yet.</p>
            ) : (
              <div className="relative">
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 top-0 bottom-7 flex flex-col justify-between"
                >
                  <div className="border-t border-dashed border-[#ECE5DD]" />
                  <div className="border-t border-dashed border-[#ECE5DD]" />
                  <div className="border-t border-[#DED6CC]" />
                </div>

                {/* Single-Colour Chart Bars */}
                <div className="relative flex h-44 items-end gap-2 pt-4 sm:gap-3">
                  {chartGrades.map((grade) => {
                    const value = hasStudents ? grade.student_count : grade.stream_count
                    const heightPct =
                      value > 0 ? Math.max(14, Math.round((value / maxBar) * 100)) : 4

                    return (
                      <div
                        key={grade.grade_id}
                        className="group flex h-full min-w-0 flex-1 flex-col items-center justify-end"
                        title={`${grade.grade_name}: ${grade.student_count} learners, ${grade.stream_count} stream(s)`}
                      >
                        <span className="mb-1.5 tabular-nums text-[11px] font-medium text-[#706760] transition group-hover:text-[#1A1614]">
                          {value}
                        </span>
                        <div className="flex w-full flex-1 items-end justify-center">
                          <div
                            style={{
                              height: `${heightPct}%`,
                              backgroundColor: value > 0 ? '#EA580C' : '#EFEAE3',
                            }}
                            className="w-full max-w-10 rounded-t-sm transition-opacity group-hover:opacity-90"
                          />
                        </div>
                        <span className="mt-2.5 truncate tabular-nums text-[11px] font-medium text-[#5C534C]">
                          {grade.grade_code}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#EBE5DD] pt-3 text-[11px] text-[#706760]">
              <span>
                {hasStudents ? 'Active learners per grade' : 'Configured streams per grade'}
              </span>
              <span className="tabular-nums">
                {ov.total_subjects} subjects · {ov.total_streams} streams
              </span>
            </div>
          </div>
        </section>
      )}

      {/* Two-Column Operational Ledger */}
      {activeSchoolId && ov && (
        <section className="grid gap-10 lg:grid-cols-12">
          {/* Left: Today's Schedule */}
          <div className="lg:col-span-5">
            <div className="mb-4 flex items-baseline justify-between">
              <h2 className="text-base font-bold text-[#1A1614]">Today&apos;s classes</h2>
              <Link
                to="/timetables"
                className="text-xs font-medium text-[#4A423C] hover:underline"
              >
                Full schedule
              </Link>
            </div>

            {ov.today_lessons.length === 0 ? (
              <div className="border-t border-[#EBE5DD] py-6 text-sm text-[#706760]">
                {isSchoolDay
                  ? 'No lessons scheduled for today.'
                  : `${ov.calendar_status_label ?? 'School holiday'} — no classes today.`}
              </div>
            ) : (
              <ul className="divide-y divide-[#EBE5DD] border-t border-[#EBE5DD]">
                {ov.today_lessons.map((lesson) => (
                  <li key={lesson.slot_id} className="flex items-baseline gap-4 py-3">
                    <span className="w-24 shrink-0 tabular-nums text-xs font-medium text-[#5C534C]">
                      {lesson.start_time}–{lesson.end_time}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-[#1A1614]">
                        {lesson.subject_name}
                      </p>
                      <p className="truncate text-xs text-[#706760]">
                        {lesson.stream_label}
                        {lesson.teacher_name ? ` · ${lesson.teacher_name}` : ''}
                        {lesson.room ? ` · ${lesson.room}` : ''}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Right: People Ledger (Recent Students / Staff) */}
          <div className="lg:col-span-7">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex gap-5">
                <button
                  type="button"
                  onClick={() => setPeopleTab('students')}
                  className={`text-base font-bold transition ${
                    peopleTab === 'students'
                      ? 'text-[#1A1614]'
                      : 'text-[#A39A92] hover:text-[#4F4742]'
                  }`}
                >
                  Recent learners
                </button>
                {canManageMembers && (
                  <button
                    type="button"
                    onClick={() => setPeopleTab('staff')}
                    className={`text-base font-bold transition ${
                      peopleTab === 'staff'
                        ? 'text-[#1A1614]'
                        : 'text-[#A39A92] hover:text-[#4F4742]'
                    }`}
                  >
                    Staff ({membersQuery.data?.length ?? 0})
                  </button>
                )}
              </div>

              {peopleTab === 'students' ? (
                <Link to="/students" className="text-xs font-medium text-[#4A423C] hover:underline">
                  All students
                </Link>
              ) : (
                canManageMembers && (
                  <button
                    type="button"
                    onClick={() => setShowAddMember((prev) => !prev)}
                    className="text-xs font-semibold text-[#EA580C] hover:underline"
                  >
                    {showAddMember ? 'Cancel' : '+ Add staff'}
                  </button>
                )
              )}
            </div>

            {peopleTab === 'students' ? (
              ov.recent_students.length === 0 ? (
                <div className="border-t border-[#EBE5DD] py-6 text-sm text-[#706760]">
                  No students admitted yet.
                </div>
              ) : (
                <ul className="divide-y divide-[#EBE5DD] border-t border-[#EBE5DD]">
                  {ov.recent_students.map((stu) => (
                    <li key={stu.id}>
                      <Link
                        to={`/students/${stu.id}`}
                        className="flex items-center justify-between gap-4 py-3 transition hover:bg-[#FCFBF9]"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[#1A1614]">
                            {stu.full_name}
                          </p>
                          <p className="tabular-nums text-xs text-[#706760]">
                            {stu.admission_number}
                            {stu.stream_label ? ` · ${stu.stream_label}` : ''}
                          </p>
                        </div>
                        <span className="text-xs capitalize text-[#706760]">
                          {stu.boarding_status}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )
            ) : (
              <div className="border-t border-[#EBE5DD]">
                {showAddMember && canManageMembers && (
                  <form
                    onSubmit={handleAddMember}
                    className="my-4 grid gap-2.5 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-4 sm:grid-cols-2"
                  >
                    <input
                      type="text"
                      required
                      placeholder="Full name"
                      value={memberName}
                      onChange={(e) => setMemberName(e.target.value)}
                      className="sk-input"
                    />
                    <input
                      type="email"
                      required
                      placeholder="Email"
                      value={memberEmail}
                      onChange={(e) => setMemberEmail(e.target.value)}
                      className="sk-input"
                    />
                    <input
                      type="tel"
                      placeholder="Phone (e.g. +254712345678)"
                      value={memberPhone}
                      onChange={(e) => setMemberPhone(e.target.value)}
                      className="sk-input"
                    />
                    <input
                      type="password"
                      required
                      minLength={8}
                      placeholder="Password (8+ chars)"
                      value={memberPassword}
                      onChange={(e) => setMemberPassword(e.target.value)}
                      className="sk-input"
                    />
                    <select
                      value={memberRole}
                      onChange={(e) => setMemberRole(e.target.value as SchoolRole)}
                      aria-label="Member role"
                      className="sk-input capitalize"
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r.replace(/_/g, ' ')}
                        </option>
                      ))}
                    </select>
                    {memberRole === 'non_teaching_staff' && (
                      <select
                        value={memberDepartment}
                        onChange={(e) => setMemberDepartment(e.target.value as StaffDepartment)}
                        aria-label="Staff department"
                        className="sk-input capitalize"
                      >
                        {DEPARTMENTS.map((d) => (
                          <option key={d} value={d}>
                            Department: {d}
                          </option>
                        ))}
                      </select>
                    )}
                    <div className="sm:col-span-2">
                      <p className="mb-1.5 text-xs font-medium text-[#5C534C]">
                        Assignable duties (optional)
                      </p>
                      <div className="flex flex-wrap gap-3">
                        {DUTIES.map((duty) => {
                          const checked = memberDuties.includes(duty.key)
                          return (
                            <label
                              key={duty.key}
                              className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-[#2E2824]"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() =>
                                  setMemberDuties((prev) =>
                                    checked
                                      ? prev.filter((x) => x !== duty.key)
                                      : [...prev, duty.key],
                                  )
                                }
                                className="accent-[#EA580C]"
                              />
                              {duty.label}
                            </label>
                          )
                        })}
                      </div>
                    </div>
                    <div className="flex items-center justify-between sm:col-span-2">
                      {memberError ? (
                        <p role="alert" className="text-xs text-red-600">
                          {memberError}
                        </p>
                      ) : (
                        <span />
                      )}
                      <button
                        type="submit"
                        disabled={addMemberMutation.isPending}
                        className="sk-btn-primary"
                      >
                        Save Member
                      </button>
                    </div>
                  </form>
                )}

                <ul className="divide-y divide-[#EBE5DD]">
                  {membersQuery.data?.map((member) => (
                    <li
                      key={member.membership_id}
                      className="flex items-center justify-between gap-4 py-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-[#1A1614]">
                          {member.full_name}
                          {member.staff_number && (
                            <span className="ml-2 tabular-nums text-[11px] font-medium text-[#706760]">
                              {member.staff_number}
                            </span>
                          )}
                        </p>
                        <p className="truncate text-xs text-[#8A7F76]">
                          {member.email}
                          {member.duties && member.duties.length > 0
                            ? ` · ${member.duties.map((d) => d.replace(/_/g, ' ')).join(', ')}`
                            : ''}
                        </p>
                      </div>
                      <span className="shrink-0 text-xs font-medium capitalize text-[#5C534C]">
                        {member.role.replace(/_/g, ' ')}
                        {member.department ? ` · ${member.department}` : ''}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Platform Admin: School Onboarding */}
      {user?.is_platform_admin && (
        <section className="border-t border-[#EBE5DD] pt-8">
          <h2 className="text-base font-bold text-[#1A1614]">Registered schools</h2>
          <p className="mt-0.5 text-xs text-[#706760]">
            Add a new school to SmartSkuli with automatic CBC / CBE defaults (or legacy 8-4-4).
          </p>

          <form onSubmit={handleOnboardSchool} className="mt-4 grid gap-2.5 sm:grid-cols-4">
            <input
              type="text"
              required
              placeholder="School name"
              value={schoolName}
              onChange={(e) => setSchoolName(e.target.value)}
              className="sk-input"
            />
            <input
              type="text"
              required
              pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$"
              placeholder="slug (e.g. alliance-high)"
              value={schoolSlug}
              onChange={(e) => setSchoolSlug(e.target.value)}
              className="sk-input font-mono text-xs"
            />
            <select
              value={schoolPreset}
              onChange={(e) => setSchoolPreset(e.target.value as CurriculumPreset)}
              aria-label="Curriculum preset"
              className="sk-input uppercase"
            >
              <option value="cbc">CBC</option>
              <option value="844">8-4-4 / KCSE (Legacy — final cohort 2027)</option>
              <option value="custom">Custom</option>
            </select>
            <button
              type="submit"
              disabled={onboardSchoolMutation.isPending}
              className="sk-btn-primary"
            >
              Onboard School
            </button>
          </form>

          {onboardError && (
            <p role="alert" className="mt-2 text-xs text-red-600">
              {onboardError}
            </p>
          )}

          <ul className="mt-5 divide-y divide-[#EBE5DD] border-t border-[#EBE5DD]">
            {platformSchoolsQuery.data?.map((school) => (
              <li key={school.id} className="flex items-center justify-between py-3">
                <div>
                  <p className="text-sm font-semibold text-[#1A1614]">{school.name}</p>
                  <p className="font-mono text-xs text-[#8A7F76]">{school.slug}</p>
                </div>
                <span className="font-mono text-xs font-semibold uppercase text-[#C2410C]">
                  {school.curriculum_preset}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
