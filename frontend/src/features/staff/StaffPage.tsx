import {
  Briefcase,
  CalendarDays,
  Check,
  CheckCircle2,
  Clock,
  Pencil,
  Plus,
  ShieldCheck,
  Trash2,
  Users,
  X,
  XCircle,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  DutyRotaOut,
  DutyRotaType,
  LeaveRequestOut,
  LeaveStatus,
  LeaveType,
  StaffCategory,
  StaffDepartment,
  StaffProfileOut,
  TscEmploymentTerms,
} from '../../lib/types'

type TabKey = 'teaching' | 'non_teaching' | 'leave' | 'rotas'

const TSC_TERMS_LABELS: Record<string, string> = {
  pnp: 'TSC Permanent & Pensionable',
  internship: 'TSC Intern',
  bom: 'BOM Employed',
  contract: 'Contract',
}

const LEAVE_TYPE_LABELS: Record<LeaveType, string> = {
  annual: 'Annual Leave',
  sick: 'Sick / Medical Leave',
  maternity: 'Maternity Leave',
  paternity: 'Paternity Leave',
  compassionate: 'Compassionate Leave',
  study: 'Study Leave',
  special: 'Special / Official Duty',
  other: 'Other',
}

const ROTA_TYPE_META: Record<DutyRotaType, { label: string; badge: string }> = {
  teacher_on_duty: {
    label: 'Teacher on Duty (TOD)',
    badge: 'bg-orange-50 text-orange-800 border-orange-200',
  },
  non_teaching_shift: {
    label: 'Non-Teaching Shift',
    badge: 'bg-sky-50 text-sky-800 border-sky-200',
  },
  boarding_duty: {
    label: 'Boarding / Dorm Duty',
    badge: 'bg-violet-50 text-violet-800 border-violet-200',
  },
  gate_duty: {
    label: 'Gate & Security Duty',
    badge: 'bg-amber-50 text-amber-800 border-amber-200',
  },
}

const JOB_GROUPS = ['B5', 'C1', 'C2', 'C3', 'C4', 'C5', 'D1', 'D2', 'D3', 'D4', 'D5']

const DEPARTMENTS: StaffDepartment[] = [
  'academics',
  'catering',
  'transport',
  'clinic',
  'inventory',
  'administration',
  'general',
]

function leaveStatusBadge(status: LeaveStatus): string {
  if (status === 'approved') return 'bg-emerald-50 text-emerald-800 border-emerald-200'
  if (status === 'rejected') return 'bg-red-50 text-red-700 border-red-200'
  if (status === 'cancelled') return 'bg-stone-100 text-stone-600 border-stone-200'
  return 'bg-amber-50 text-amber-800 border-amber-200'
}

export function StaffPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const isLeadership =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'senior_teacher'

  const [tab, setTab] = useState<TabKey>('teaching')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [profiles, setProfiles] = useState<StaffProfileOut[]>([])
  const [leaves, setLeaves] = useState<LeaveRequestOut[]>([])
  const [rotas, setRotas] = useState<DutyRotaOut[]>([])

  // Edit HR / TSC Modal State
  const [editingProfile, setEditingProfile] = useState<StaffProfileOut | null>(null)
  const [hrCategory, setHrCategory] = useState<StaffCategory>('teaching')
  const [hrDesignation, setHrDesignation] = useState('')
  const [hrDepartment, setHrDepartment] = useState<StaffDepartment>('academics')
  const [hrTscNumber, setHrTscNumber] = useState('')
  const [hrTscTerms, setHrTscTerms] = useState<TscEmploymentTerms | ''>('')
  const [hrJobGroup, setHrJobGroup] = useState('')
  const [hrQualification, setHrQualification] = useState('')
  const [hrTpadStatus, setHrTpadStatus] = useState('')
  const [hrNationalId, setHrNationalId] = useState('')
  const [hrKraPin, setHrKraPin] = useState('')
  const [hrDateHired, setHrDateHired] = useState('')
  const [hrInsuranceProvider, setHrInsuranceProvider] = useState('')
  const [hrInsurancePolicy, setHrInsurancePolicy] = useState('')
  const [hrNokName, setHrNokName] = useState('')
  const [hrNokPhone, setHrNokPhone] = useState('')
  const [savingProfile, setSavingProfile] = useState(false)

  // Leave Application Form
  const [showLeaveForm, setShowLeaveForm] = useState(false)
  const [leaveType, setLeaveType] = useState<LeaveType>('annual')
  const [leaveStart, setLeaveStart] = useState('')
  const [leaveEnd, setLeaveEnd] = useState('')
  const [leaveReason, setLeaveReason] = useState('')
  const [submittingLeave, setSubmittingLeave] = useState(false)
  const [reviewingLeaveId, setReviewingLeaveId] = useState<string | null>(null)

  // Duty Rota Form & Filter
  const [rotaFilter, setRotaFilter] = useState<'' | DutyRotaType>('')
  const [showRotaForm, setShowRotaForm] = useState(false)
  const [rotaMemberId, setRotaMemberId] = useState('')
  const [rotaType, setRotaType] = useState<DutyRotaType>('teacher_on_duty')
  const [rotaWeekStart, setRotaWeekStart] = useState('')
  const [rotaWeekEnd, setRotaWeekEnd] = useState('')
  const [rotaShiftLabel, setRotaShiftLabel] = useState('')
  const [rotaStation, setRotaStation] = useState('')
  const [rotaNotes, setRotaNotes] = useState('')
  const [savingRota, setSavingRota] = useState(false)

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const [profileData, leaveData, rotaData] = await Promise.all([
        apiRequest<StaffProfileOut[]>('/api/v1/staff/profiles', { requireSchool: true }),
        apiRequest<LeaveRequestOut[]>('/api/v1/staff/leave', { requireSchool: true }),
        apiRequest<DutyRotaOut[]>('/api/v1/staff/duty-rotas', { requireSchool: true }),
      ])
      setProfiles(profileData)
      setLeaves(leaveData)
      setRotas(rotaData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load staff HR data')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const teachingStaff = useMemo(
    () => profiles.filter((p) => p.staff_category === 'teaching'),
    [profiles],
  )
  const nonTeachingStaff = useMemo(
    () => profiles.filter((p) => p.staff_category === 'non_teaching'),
    [profiles],
  )
  const pendingLeavesCount = useMemo(
    () => leaves.filter((l) => l.status === 'pending').length,
    [leaves],
  )
  const filteredRotas = useMemo(
    () => (rotaFilter ? rotas.filter((r) => r.rota_type === rotaFilter) : rotas),
    [rotas, rotaFilter],
  )

  function openEditModal(p: StaffProfileOut) {
    setEditingProfile(p)
    setHrCategory(p.staff_category)
    setHrDesignation(p.designation ?? '')
    setHrDepartment((p.department as StaffDepartment) || 'academics')
    setHrTscNumber(p.tsc_number ?? '')
    setHrTscTerms((p.tsc_employment_terms as TscEmploymentTerms) || '')
    setHrJobGroup(p.job_group ?? '')
    setHrQualification(p.qualification ?? '')
    setHrTpadStatus(p.tpad_status ?? '')
    setHrNationalId(p.national_id_number ?? '')
    setHrKraPin(p.kra_pin ?? '')
    setHrDateHired(p.date_hired ?? '')
    setHrInsuranceProvider(p.insurance_provider ?? '')
    setHrInsurancePolicy(p.insurance_policy_number ?? '')
    setHrNokName(p.next_of_kin_name ?? '')
    setHrNokPhone(p.next_of_kin_phone ?? '')
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault()
    if (!editingProfile) return
    setSavingProfile(true)
    setError(null)
    try {
      await apiRequest<StaffProfileOut>(
        `/api/v1/staff/profiles/${editingProfile.membership_id}`,
        {
          method: 'PUT',
          requireSchool: true,
          body: {
            staff_category: hrCategory,
            designation: hrDesignation.trim() || null,
            department: hrDepartment,
            tsc_number: hrTscNumber.trim() || null,
            tsc_employment_terms: hrTscTerms || null,
            job_group: hrJobGroup.trim() || null,
            qualification: hrQualification.trim() || null,
            tpad_status: hrTpadStatus.trim() || null,
            national_id_number: hrNationalId.trim() || null,
            kra_pin: hrKraPin.trim() || null,
            date_hired: hrDateHired || null,
            insurance_provider: hrInsuranceProvider.trim() || null,
            insurance_policy_number: hrInsurancePolicy.trim() || null,
            next_of_kin_name: hrNokName.trim() || null,
            next_of_kin_phone: hrNokPhone.trim() || null,
          },
        },
      )
      setNotice(`HR profile updated for ${editingProfile.full_name}.`)
      setEditingProfile(null)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save staff HR profile')
    } finally {
      setSavingProfile(false)
    }
  }

  async function handleSubmitLeave(e: React.FormEvent) {
    e.preventDefault()
    setSubmittingLeave(true)
    setError(null)
    try {
      await apiRequest<LeaveRequestOut>('/api/v1/staff/leave', {
        method: 'POST',
        requireSchool: true,
        body: {
          leave_type: leaveType,
          start_date: leaveStart,
          end_date: leaveEnd,
          reason: leaveReason.trim(),
        },
      })
      setShowLeaveForm(false)
      setLeaveStart('')
      setLeaveEnd('')
      setLeaveReason('')
      setNotice('Leave application submitted to school leadership.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit leave request')
    } finally {
      setSubmittingLeave(false)
    }
  }

  async function handleReviewLeave(leaveId: string, decision: 'approved' | 'rejected') {
    const notes = window.prompt(
      decision === 'approved'
        ? 'Optional approval note (e.g. cover teacher assigned):'
        : 'Reason for rejecting leave request:',
    )
    if (notes === null) return
    setReviewingLeaveId(leaveId)
    setError(null)
    try {
      await apiRequest<LeaveRequestOut>(`/api/v1/staff/leave/${leaveId}/review`, {
        method: 'PATCH',
        requireSchool: true,
        body: {
          decision,
          review_notes: notes.trim() || null,
        },
      })
      setNotice(`Leave application marked as ${decision}. Staff member notified.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update leave decision')
    } finally {
      setReviewingLeaveId(null)
    }
  }

  async function handleCreateRota(e: React.FormEvent) {
    e.preventDefault()
    if (!rotaMemberId) {
      setError('Please select a staff member for this duty rota.')
      return
    }
    setSavingRota(true)
    setError(null)
    try {
      await apiRequest<DutyRotaOut>('/api/v1/staff/duty-rotas', {
        method: 'POST',
        requireSchool: true,
        body: {
          membership_id: rotaMemberId,
          rota_type: rotaType,
          week_start_date: rotaWeekStart,
          week_end_date: rotaWeekEnd,
          shift_label: rotaShiftLabel.trim(),
          area_or_station: rotaStation.trim() || null,
          notes: rotaNotes.trim() || null,
        },
      })
      setShowRotaForm(false)
      setRotaMemberId('')
      setRotaShiftLabel('')
      setRotaStation('')
      setRotaNotes('')
      setNotice('Duty rota scheduled and assigned staff member notified.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to schedule duty rota')
    } finally {
      setSavingRota(false)
    }
  }

  async function handleDeleteRota(id: string) {
    if (!window.confirm('Remove this duty rota assignment?')) return
    setError(null)
    try {
      await apiRequest(`/api/v1/staff/duty-rotas/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      })
      setNotice('Duty rota removed.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove duty rota')
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            Human Resources &amp; Operations
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            Staff HR, TSC Records &amp; Duty Rotas
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            Manage TSC registration, BOM/non-teaching profiles, medical insurance cover, staff leave
            approvals, and weekly TOD / shift rotas.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setTab('leave')
              setShowLeaveForm(true)
            }}
            className="sk-btn-secondary !text-xs"
          >
            <Clock className="size-3.5 text-[#EA580C]" />
            Apply for Leave
          </button>
          {isLeadership && (
            <button
              type="button"
              onClick={() => {
                setTab('rotas')
                setShowRotaForm(true)
              }}
              className="sk-btn-primary !text-xs"
            >
              <Plus className="size-3.5" />
              Assign Duty Rota
            </button>
          )}
        </div>
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="sk-card p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            Teaching Staff
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#1A1614]">{teachingStaff.length}</p>
          <p className="mt-0.5 text-[11px] text-[#706760]">
            {teachingStaff.filter((t) => Boolean(t.tsc_number)).length} with TSC numbers
          </p>
        </div>
        <div className="sk-card p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            Non-Teaching Staff
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#1A1614]">
            {nonTeachingStaff.length}
          </p>
          <p className="mt-0.5 text-[11px] text-[#706760]">Catering, Clinic, Transport &amp; Admin</p>
        </div>
        <div className="sk-card p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            Pending Leave
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#C2410C]">{pendingLeavesCount}</p>
          <p className="mt-0.5 text-[11px] text-[#706760]">{leaves.length} total applications</p>
        </div>
        <div className="sk-card p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            Duty Rotas
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#1A1614]">{rotas.length}</p>
          <p className="mt-0.5 text-[11px] text-[#706760]">Weekly TOD &amp; shift assignments</p>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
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

      {/* Tabs */}
      <div className="inline-flex flex-wrap rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
        {(
          [
            { key: 'teaching', label: `Teaching Staff (${teachingStaff.length})`, icon: Users },
            {
              key: 'non_teaching',
              label: `Non-Teaching Staff (${nonTeachingStaff.length})`,
              icon: Briefcase,
            },
            {
              key: 'leave',
              label: `Leave Management${pendingLeavesCount ? ` (${pendingLeavesCount})` : ''}`,
              icon: Clock,
            },
            { key: 'rotas', label: `Weekly Duty Rotas (${rotas.length})`, icon: CalendarDays },
          ] as const
        ).map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
              tab === key
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760] hover:text-[#1A1614]'
            }`}
          >
            <Icon className={`size-3.5 ${tab === key ? 'text-[#EA580C]' : 'text-[#8A7F76]'}`} />
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: TEACHING STAFF (TSC) */}
      {tab === 'teaching' && (
        <div className="sk-card overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-sm text-[#706760]">Loading teaching staff...</div>
          ) : teachingStaff.length === 0 ? (
            <div className="p-8 text-center text-sm text-[#706760]">
              No teaching staff profiles found for this school.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Teacher / Staff #</th>
                    <th className="px-4 py-3 font-semibold">TSC Details &amp; Job Group</th>
                    <th className="px-4 py-3 font-semibold">Qualification &amp; TPAD</th>
                    <th className="px-4 py-3 font-semibold">Insurance Cover</th>
                    <th className="px-4 py-3 text-center font-semibold">Subjects</th>
                    {isLeadership && <th className="px-4 py-3 text-right font-semibold">Action</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2ECE5]">
                  {teachingStaff.map((p) => (
                    <tr key={p.membership_id} className="hover:bg-[#FAF8F5]/60">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-[#1A1614]">{p.full_name}</p>
                        <p className="mt-0.5 text-[11px] text-[#706760]">
                          <span className="font-mono font-semibold text-[#C2410C]">
                            {p.staff_number ?? 'No #'}
                          </span>{' '}
                          · <span className="capitalize">{p.role.replace(/_/g, ' ')}</span>
                          {p.designation ? ` · ${p.designation}` : ''}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        {p.tsc_number ? (
                          <p className="font-mono font-semibold text-[#1A1614]">
                            TSC {p.tsc_number}
                          </p>
                        ) : (
                          <p className="text-[#9A9087]">TSC # not set</p>
                        )}
                        <p className="mt-0.5 text-[11px] text-[#706760]">
                          {p.tsc_employment_terms
                            ? TSC_TERMS_LABELS[p.tsc_employment_terms] ?? p.tsc_employment_terms
                            : 'Terms unset'}
                          {p.job_group ? ` · Group ${p.job_group}` : ''}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-[#1A1614]">{p.qualification ?? '—'}</p>
                        {p.tpad_status && (
                          <span className="mt-0.5 inline-block rounded bg-[#FFF4EC] px-1.5 py-0.5 text-[10px] font-semibold text-[#C2410C]">
                            TPAD: {p.tpad_status}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {p.insurance_provider ? (
                          <>
                            <p className="flex items-center gap-1 font-medium text-[#1A1614]">
                              <ShieldCheck className="size-3 text-emerald-600" />
                              {p.insurance_provider}
                            </p>
                            {p.insurance_policy_number && (
                              <p className="font-mono text-[11px] text-[#706760]">
                                {p.insurance_policy_number}
                              </p>
                            )}
                          </>
                        ) : (
                          <span className="text-[#9A9087]">Not recorded</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className="inline-flex min-w-7 items-center justify-center rounded-full bg-[#F7F4F0] px-2 py-0.5 font-mono font-bold text-[#1A1614]">
                          {p.assigned_subjects_count}
                        </span>
                      </td>
                      {isLeadership && (
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => openEditModal(p)}
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            <Pencil className="size-3" />
                            Edit TSC / HR
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: NON-TEACHING STAFF HR */}
      {tab === 'non_teaching' && (
        <div className="sk-card overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-sm text-[#706760]">
              Loading non-teaching staff...
            </div>
          ) : nonTeachingStaff.length === 0 ? (
            <div className="p-8 text-center text-sm text-[#706760]">
              No non-teaching staff members found yet. Invite Bursar, Librarian, Catering, Clinic,
              or Transport staff from school settings.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Staff Member</th>
                    <th className="px-4 py-3 font-semibold">Department &amp; Designation</th>
                    <th className="px-4 py-3 font-semibold">Insurance Cover</th>
                    <th className="px-4 py-3 font-semibold">Next of Kin</th>
                    {isLeadership && <th className="px-4 py-3 text-right font-semibold">Action</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2ECE5]">
                  {nonTeachingStaff.map((p) => (
                    <tr key={p.membership_id} className="hover:bg-[#FAF8F5]/60">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-[#1A1614]">{p.full_name}</p>
                        <p className="mt-0.5 text-[11px] text-[#706760]">
                          <span className="font-mono font-semibold text-[#C2410C]">
                            {p.staff_number ?? 'No #'}
                          </span>{' '}
                          · {p.phone ?? p.email}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <span className="inline-block rounded bg-[#F7F4F0] px-2 py-0.5 text-[11px] font-semibold capitalize text-[#1A1614]">
                          {p.department ?? 'general'}
                        </span>
                        <p className="mt-0.5 text-[#5C534C]">
                          {p.designation ?? p.role.replace(/_/g, ' ')}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        {p.insurance_provider ? (
                          <>
                            <p className="flex items-center gap-1 font-medium text-[#1A1614]">
                              <ShieldCheck className="size-3 text-emerald-600" />
                              {p.insurance_provider}
                            </p>
                            {p.insurance_policy_number && (
                              <p className="font-mono text-[11px] text-[#706760]">
                                {p.insurance_policy_number}
                              </p>
                            )}
                          </>
                        ) : (
                          <span className="text-[#9A9087]">Not recorded</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {p.next_of_kin_name ? (
                          <>
                            <p className="font-medium text-[#1A1614]">{p.next_of_kin_name}</p>
                            <p className="font-mono text-[11px] text-[#706760]">
                              {p.next_of_kin_phone ?? ''}
                            </p>
                          </>
                        ) : (
                          <span className="text-[#9A9087]">—</span>
                        )}
                      </td>
                      {isLeadership && (
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => openEditModal(p)}
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            <Pencil className="size-3" />
                            Edit HR
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: LEAVE MANAGEMENT */}
      {tab === 'leave' && (
        <div className="space-y-4">
          {showLeaveForm && (
            <form onSubmit={handleSubmitLeave} className="sk-card space-y-3 p-5">
              <div className="flex items-center justify-between border-b border-[#EBE5DD] pb-2.5">
                <h2 className="text-sm font-bold text-[#1A1614]">Submit Leave Application</h2>
                <button
                  type="button"
                  onClick={() => setShowLeaveForm(false)}
                  className="rounded p-1 text-[#706760] hover:bg-[#F7F4F0]"
                >
                  <X className="size-4" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Leave Type
                  </label>
                  <select
                    value={leaveType}
                    onChange={(e) => setLeaveType(e.target.value as LeaveType)}
                    className="sk-input w-full text-xs"
                  >
                    {(Object.keys(LEAVE_TYPE_LABELS) as LeaveType[]).map((k) => (
                      <option key={k} value={k}>
                        {LEAVE_TYPE_LABELS[k]}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Start Date *
                  </label>
                  <input
                    required
                    type="date"
                    value={leaveStart}
                    onChange={(e) => setLeaveStart(e.target.value)}
                    className="sk-input w-full text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    End Date *
                  </label>
                  <input
                    required
                    type="date"
                    value={leaveEnd}
                    onChange={(e) => setLeaveEnd(e.target.value)}
                    className="sk-input w-full text-xs"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Reason &amp; Handover Notes *
                </label>
                <textarea
                  required
                  rows={2}
                  minLength={3}
                  value={leaveReason}
                  onChange={(e) => setLeaveReason(e.target.value)}
                  placeholder="State reason and who will cover your classes or shift..."
                  className="sk-input w-full text-xs"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowLeaveForm(false)}
                  className="sk-btn-secondary !text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingLeave}
                  className="sk-btn-primary !text-xs"
                >
                  {submittingLeave ? 'Submitting...' : 'Submit Leave Request'}
                </button>
              </div>
            </form>
          )}

          <div className="sk-card overflow-hidden">
            {leaves.length === 0 ? (
              <div className="p-8 text-center text-sm text-[#706760]">
                No leave applications recorded yet.
              </div>
            ) : (
              <div className="divide-y divide-[#F2ECE5]">
                {leaves.map((l) => (
                  <div
                    key={l.id}
                    className="flex flex-wrap items-start justify-between gap-4 p-4 hover:bg-[#FAF8F5]/60"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-bold text-[#1A1614]">{l.staff_name}</p>
                        {l.staff_number && (
                          <span className="font-mono text-[11px] font-semibold text-[#C2410C]">
                            {l.staff_number}
                          </span>
                        )}
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[10px] font-semibold text-[#5C534C]">
                          {LEAVE_TYPE_LABELS[l.leave_type] ?? l.leave_type}
                        </span>
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${leaveStatusBadge(
                            l.status,
                          )}`}
                        >
                          {l.status}
                        </span>
                      </div>
                      <p className="mt-1 text-xs font-medium text-[#5C534C]">
                        <span className="font-mono">{l.start_date}</span> →{' '}
                        <span className="font-mono">{l.end_date}</span> ({l.days_requested}{' '}
                        {l.days_requested === 1 ? 'day' : 'days'})
                        {l.department ? ` · ${l.department}` : ''}
                      </p>
                      <p className="mt-1 text-xs text-[#2E2824]">{l.reason}</p>
                      {l.reviewed_by_name && (
                        <p className="mt-1.5 text-[11px] text-[#706760]">
                          Reviewed by <strong>{l.reviewed_by_name}</strong>
                          {l.review_notes ? ` — "${l.review_notes}"` : ''}
                        </p>
                      )}
                    </div>

                    {isLeadership && l.status === 'pending' && (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={reviewingLeaveId === l.id}
                          onClick={() => void handleReviewLeave(l.id, 'approved')}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          <Check className="size-3.5" />
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={reviewingLeaveId === l.id}
                          onClick={() => void handleReviewLeave(l.id, 'rejected')}
                          className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-50"
                        >
                          <XCircle className="size-3.5" />
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: WEEKLY DUTY ROTAS */}
      {tab === 'rotas' && (
        <div className="space-y-4">
          {isLeadership && showRotaForm && (
            <form onSubmit={handleCreateRota} className="sk-card space-y-3 p-5">
              <div className="flex items-center justify-between border-b border-[#EBE5DD] pb-2.5">
                <h2 className="text-sm font-bold text-[#1A1614]">
                  Schedule Teacher-on-Duty / Staff Shift Rota
                </h2>
                <button
                  type="button"
                  onClick={() => setShowRotaForm(false)}
                  className="rounded p-1 text-[#706760] hover:bg-[#F7F4F0]"
                >
                  <X className="size-4" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Staff Member *
                  </label>
                  <select
                    required
                    value={rotaMemberId}
                    onChange={(e) => setRotaMemberId(e.target.value)}
                    className="sk-input w-full text-xs"
                  >
                    <option value="">Select staff member...</option>
                    {profiles.map((p) => (
                      <option key={p.membership_id} value={p.membership_id}>
                        {p.full_name} ({p.staff_number ?? p.role.replace(/_/g, ' ')})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">Rota Type</label>
                  <select
                    value={rotaType}
                    onChange={(e) => setRotaType(e.target.value as DutyRotaType)}
                    className="sk-input w-full text-xs"
                  >
                    {(Object.keys(ROTA_TYPE_META) as DutyRotaType[]).map((k) => (
                      <option key={k} value={k}>
                        {ROTA_TYPE_META[k].label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Shift / Week Label *
                  </label>
                  <input
                    required
                    value={rotaShiftLabel}
                    onChange={(e) => setRotaShiftLabel(e.target.value)}
                    placeholder="e.g. Week 4 TOD (Mon–Fri) or Kitchen AM Shift"
                    className="sk-input w-full text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Week Start *
                  </label>
                  <input
                    required
                    type="date"
                    value={rotaWeekStart}
                    onChange={(e) => setRotaWeekStart(e.target.value)}
                    className="sk-input w-full text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Week End *
                  </label>
                  <input
                    required
                    type="date"
                    value={rotaWeekEnd}
                    onChange={(e) => setRotaWeekEnd(e.target.value)}
                    className="sk-input w-full text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Area / Station
                  </label>
                  <input
                    value={rotaStation}
                    onChange={(e) => setRotaStation(e.target.value)}
                    placeholder="e.g. Assembly, Dining Hall, Main Gate"
                    className="sk-input w-full text-xs"
                  />
                </div>
              </div>
              <input
                value={rotaNotes}
                onChange={(e) => setRotaNotes(e.target.value)}
                placeholder="Additional duty instructions (optional)"
                className="sk-input w-full text-xs"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowRotaForm(false)}
                  className="sk-btn-secondary !text-xs"
                >
                  Cancel
                </button>
                <button type="submit" disabled={savingRota} className="sk-btn-primary !text-xs">
                  {savingRota ? 'Saving...' : 'Save Duty Rota'}
                </button>
              </div>
            </form>
          )}

          {/* Filter pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setRotaFilter('')}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                rotaFilter === ''
                  ? 'bg-[#1A1614] text-white'
                  : 'bg-[#F7F4F0] text-[#5C534C] hover:bg-[#EBE5DD]'
              }`}
            >
              All Duties ({rotas.length})
            </button>
            {(Object.keys(ROTA_TYPE_META) as DutyRotaType[]).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setRotaFilter(k)}
                className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                  rotaFilter === k
                    ? 'bg-[#EA580C] text-white'
                    : 'bg-[#F7F4F0] text-[#5C534C] hover:bg-[#EBE5DD]'
                }`}
              >
                {ROTA_TYPE_META[k].label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {filteredRotas.length === 0 ? (
              <div className="sk-card col-span-full p-8 text-center text-sm text-[#706760]">
                No duty rotas scheduled for this filter yet.
              </div>
            ) : (
              filteredRotas.map((r) => {
                const meta = ROTA_TYPE_META[r.rota_type] ?? ROTA_TYPE_META.teacher_on_duty
                return (
                  <div key={r.id} className="sk-card flex flex-col justify-between p-4">
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${meta.badge}`}
                        >
                          {meta.label}
                        </span>
                        {isLeadership && (
                          <button
                            type="button"
                            onClick={() => void handleDeleteRota(r.id)}
                            aria-label="Delete duty rota"
                            className="rounded p-1 text-[#9A9087] hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        )}
                      </div>
                      <h3 className="mt-2 text-sm font-bold text-[#1A1614]">{r.shift_label}</h3>
                      <p className="mt-0.5 text-xs font-semibold text-[#C2410C]">
                        {r.staff_name}
                        {r.staff_number ? ` · ${r.staff_number}` : ''}
                      </p>
                      <p className="mt-1 font-mono text-[11px] text-[#5C534C]">
                        {r.week_start_date} → {r.week_end_date}
                        {r.area_or_station ? ` · Station: ${r.area_or_station}` : ''}
                      </p>
                      {r.notes && <p className="mt-1.5 text-xs text-[#706760]">{r.notes}</p>}
                    </div>
                    {r.assigned_by_name && (
                      <p className="mt-3 border-t border-[#F2ECE5] pt-2 text-[11px] text-[#8A7F76]">
                        Assigned by {r.assigned_by_name}
                      </p>
                    )}
                  </div>
                )
              })
            )}
          </div>
        </div>
      )}

      {/* EDIT STAFF HR & TSC MODAL */}
      {editingProfile && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#1A1614]/45 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label="Edit Staff HR Profile"
        >
          <form
            onSubmit={handleSaveProfile}
            className="max-h-[90vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-xl border border-[#DFD8CE] bg-white p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4 border-b border-[#EBE5DD] pb-3">
              <div>
                <p className="font-mono text-[11px] font-semibold uppercase text-[#C2410C]">
                  {editingProfile.staff_number ?? 'Staff HR Record'}
                </p>
                <h2 className="mt-0.5 text-lg font-bold text-[#1A1614]">
                  {editingProfile.full_name}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setEditingProfile(null)}
                className="rounded-lg p-1 text-[#706760] hover:bg-[#F7F4F0]"
              >
                <X className="size-4" />
              </button>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">Category</label>
                <select
                  value={hrCategory}
                  onChange={(e) => setHrCategory(e.target.value as StaffCategory)}
                  className="sk-input w-full text-xs"
                >
                  <option value="teaching">Teaching Staff</option>
                  <option value="non_teaching">Non-Teaching Staff</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">Department</label>
                <select
                  value={hrDepartment}
                  onChange={(e) => setHrDepartment(e.target.value as StaffDepartment)}
                  className="sk-input w-full text-xs capitalize"
                >
                  {DEPARTMENTS.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Designation / Title
                </label>
                <input
                  value={hrDesignation}
                  onChange={(e) => setHrDesignation(e.target.value)}
                  placeholder={
                    hrCategory === 'teaching' ? 'e.g. HOD Sciences' : 'e.g. Head Chef / Nurse'
                  }
                  className="sk-input w-full text-xs"
                />
              </div>
            </div>

            {hrCategory === 'teaching' && (
              <div className="grid grid-cols-1 gap-3 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-3.5 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#1A1614]">
                    TSC Number
                  </label>
                  <input
                    value={hrTscNumber}
                    onChange={(e) => setHrTscNumber(e.target.value)}
                    placeholder="e.g. 612485"
                    className="sk-input w-full bg-white font-mono text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#1A1614]">
                    Employment Terms
                  </label>
                  <select
                    value={hrTscTerms}
                    onChange={(e) => setHrTscTerms(e.target.value as TscEmploymentTerms | '')}
                    className="sk-input w-full bg-white text-xs"
                  >
                    <option value="">Select terms...</option>
                    <option value="pnp">TSC Permanent &amp; Pensionable</option>
                    <option value="internship">TSC Intern</option>
                    <option value="bom">BOM Employed</option>
                    <option value="contract">Contract</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-[#1A1614]">
                    TSC Job Group
                  </label>
                  <select
                    value={hrJobGroup}
                    onChange={(e) => setHrJobGroup(e.target.value)}
                    className="sk-input w-full bg-white font-mono text-xs"
                  >
                    <option value="">Select group...</option>
                    {JOB_GROUPS.map((g) => (
                      <option key={g} value={g}>
                        {g}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Academic Qualification
                  </label>
                  <input
                    value={hrQualification}
                    onChange={(e) => setHrQualification(e.target.value)}
                    placeholder="e.g. B.Ed Science (Maths/Physics)"
                    className="sk-input w-full bg-white text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    TPAD Appraisal
                  </label>
                  <input
                    value={hrTpadStatus}
                    onChange={(e) => setHrTpadStatus(e.target.value)}
                    placeholder="e.g. Compliant Term 1"
                    className="sk-input w-full bg-white text-xs"
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Insurance Provider
                </label>
                <input
                  value={hrInsuranceProvider}
                  onChange={(e) => setHrInsuranceProvider(e.target.value)}
                  placeholder="e.g. Minet (TSC) / SHA"
                  className="sk-input w-full text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Insurance Policy #
                </label>
                <input
                  value={hrInsurancePolicy}
                  onChange={(e) => setHrInsurancePolicy(e.target.value)}
                  placeholder="Policy / Member No."
                  className="sk-input w-full font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">Date Hired</label>
                <input
                  type="date"
                  value={hrDateHired}
                  onChange={(e) => setHrDateHired(e.target.value)}
                  className="sk-input w-full text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  National ID #
                </label>
                <input
                  value={hrNationalId}
                  onChange={(e) => setHrNationalId(e.target.value)}
                  className="sk-input w-full font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">KRA PIN</label>
                <input
                  value={hrKraPin}
                  onChange={(e) => setHrKraPin(e.target.value)}
                  className="sk-input w-full font-mono text-xs uppercase"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Next of Kin Name
                </label>
                <input
                  value={hrNokName}
                  onChange={(e) => setHrNokName(e.target.value)}
                  className="sk-input w-full text-xs"
                />
              </div>
              <div className="sm:col-span-3">
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Next of Kin Phone
                </label>
                <input
                  value={hrNokPhone}
                  onChange={(e) => setHrNokPhone(e.target.value)}
                  placeholder="+2547..."
                  className="sk-input w-full font-mono text-xs sm:w-1/3"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 border-t border-[#EBE5DD] pt-3">
              <button
                type="button"
                onClick={() => setEditingProfile(null)}
                className="sk-btn-secondary !text-xs"
              >
                Cancel
              </button>
              <button type="submit" disabled={savingProfile} className="sk-btn-primary !text-xs">
                {savingProfile ? 'Saving...' : 'Save HR Profile'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
