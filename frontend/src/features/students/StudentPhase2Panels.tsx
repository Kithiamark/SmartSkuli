import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BedDouble, CheckCircle2, ClipboardList, DoorOpen, Plus, ShieldCheck, Syringe } from 'lucide-react'
import { useState, type FormEvent } from 'react'

import { ApiError, apiRequest } from '../../lib/api'
import type {
  BoardingAssignmentOut,
  BoardingExeatOut,
  BoardingHouseOut,
  ChecklistItemOut,
  GradeLevelOut,
  ImmunizationOut,
  LifecycleEventOut,
  LifecycleEventType,
  StudentDossierOut,
  StudentListItem,
} from '../../lib/types'

export function BoardingHousesTab({
  schoolId,
  canAdmin,
}: {
  schoolId: string | null
  canAdmin: boolean
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [gender, setGender] = useState<'mixed' | 'male' | 'female'>('mixed')
  const [capacity, setCapacity] = useState(40)
  const [patron, setPatron] = useState('')
  const [errMsg, setErrMsg] = useState<string | null>(null)

  const [exeatStudentId, setExeatStudentId] = useState('')
  const [exeatReason, setExeatReason] = useState('')
  const [exeatDestination, setExeatDestination] = useState('')
  const [exeatEscort, setExeatEscort] = useState('')
  const [exeatEscortPhone, setExeatEscortPhone] = useState('')
  const [exeatReturnDate, setExeatReturnDate] = useState(() => {
    const d = new Date()
    d.setDate(d.getDate() + 2)
    return d.toISOString().slice(0, 10)
  })

  const housesQuery = useQuery({
    queryKey: ['boarding-houses', schoolId],
    queryFn: () =>
      apiRequest<BoardingHouseOut[]>('/api/v1/students/boarding/houses', { requireSchool: true }),
    enabled: Boolean(schoolId),
  })

  const exeatsQuery = useQuery({
    queryKey: ['boarding-exeats', schoolId],
    queryFn: () =>
      apiRequest<BoardingExeatOut[]>('/api/v1/students/boarding/exeats', { requireSchool: true }),
    enabled: Boolean(schoolId),
  })

  const boardersQuery = useQuery({
    queryKey: ['boarder-students-select', schoolId],
    queryFn: () => apiRequest<StudentListItem[]>('/api/v1/students', { requireSchool: true }),
    enabled: Boolean(schoolId && canAdmin),
    select: (rows) => rows.filter((s) => s.boarding_status === 'boarding' && s.status === 'active'),
  })

  const issueExeatMutation = useMutation({
    mutationFn: () =>
      apiRequest<BoardingExeatOut>('/api/v1/students/boarding/exeats', {
        method: 'POST',
        requireSchool: true,
        body: {
          student_id: exeatStudentId,
          reason: exeatReason.trim(),
          destination: exeatDestination.trim() || null,
          departure_at: new Date().toISOString(),
          expected_return_at: new Date(`${exeatReturnDate}T17:00:00Z`).toISOString(),
          escort_name: exeatEscort.trim() || null,
          escort_phone: exeatEscortPhone.trim() || null,
        },
      }),
    onSuccess: () => {
      setExeatStudentId('')
      setExeatReason('')
      setExeatDestination('')
      setExeatEscort('')
      setExeatEscortPhone('')
      setErrMsg(null)
      queryClient.invalidateQueries({ queryKey: ['boarding-exeats', schoolId] })
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.detail : 'Failed to issue leave-out'),
  })

  const updateExeatMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: BoardingExeatOut['status'] }) =>
      apiRequest<BoardingExeatOut>(`/api/v1/students/boarding/exeats/${id}`, {
        method: 'PATCH',
        requireSchool: true,
        body: { status },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['boarding-exeats', schoolId] })
    },
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<BoardingHouseOut>('/api/v1/students/boarding/houses', {
        method: 'POST',
        requireSchool: true,
        body: {
          name: name.trim(),
          gender_restriction: gender,
          capacity,
          patron_or_matron: patron.trim() || null,
        },
      }),
    onSuccess: () => {
      setName('')
      setPatron('')
      setErrMsg(null)
      queryClient.invalidateQueries({ queryKey: ['boarding-houses', schoolId] })
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.detail : 'Failed to create house'),
  })

  function handleCreate(e: FormEvent) {
    e.preventDefault()
    if (!name.trim()) return
    createMutation.mutate()
  }

  return (
    <div className="space-y-5">
      {canAdmin && (
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-[#EBE5DD] bg-[#FAF8F5] p-4"
        >
          <p className="mb-3 text-xs font-bold uppercase tracking-wider text-[#9A3412]">
            Add Dormitory / Boarding House
          </p>
          <div className="grid gap-2.5 sm:grid-cols-4">
            <input
              required
              placeholder="House name (e.g. Mt. Kenya Dorm)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="sk-input bg-white text-xs"
            />
            <select
              value={gender}
              onChange={(e) => setGender(e.target.value as 'mixed' | 'male' | 'female')}
              className="sk-input bg-white text-xs"
            >
              <option value="mixed">Mixed</option>
              <option value="male">Boys Only</option>
              <option value="female">Girls Only</option>
            </select>
            <input
              type="number"
              min={1}
              max={500}
              value={capacity}
              onChange={(e) => setCapacity(Number(e.target.value))}
              placeholder="Bed capacity"
              className="sk-input bg-white text-xs"
            />
            <input
              placeholder="Patron / Matron name"
              value={patron}
              onChange={(e) => setPatron(e.target.value)}
              className="sk-input bg-white text-xs"
            />
          </div>
          <div className="mt-3 flex items-center justify-between">
            {errMsg ? <p className="text-xs text-red-600">{errMsg}</p> : <span />}
            <button type="submit" disabled={createMutation.isPending} className="sk-btn-primary">
              <Plus className="size-3.5" /> Add Boarding House
            </button>
          </div>
        </form>
      )}

      {housesQuery.data && housesQuery.data.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {housesQuery.data.map((h) => {
            const pct = Math.min(100, Math.round((h.occupied_beds / Math.max(1, h.capacity)) * 100))
            return (
              <div key={h.id} className="sk-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#1A1614]">
                      <BedDouble className="size-4 text-[#EA580C]" />
                      {h.name}
                    </h3>
                    <p className="mt-0.5 text-xs capitalize text-[#706760]">
                      {h.gender_restriction} · {h.patron_or_matron ?? 'No patron assigned'}
                    </p>
                  </div>
                  <span className="font-mono text-xs font-bold text-[#C2410C]">
                    {h.occupied_beds}/{h.capacity}
                  </span>
                </div>
                <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-[#F2ECE5]">
                  <div className="h-full rounded-full bg-[#EA580C]" style={{ width: `${pct}%` }} />
                </div>
              </div>
            )
          })}
        </div>
      ) : (
        <div className="sk-card p-8 text-center text-sm text-[#706760]">
          No boarding houses configured yet. Add your first dormitory above to allocate boarding
          students.
        </div>
      )}

      {/* Boarder Leave-Outs (Exeats) */}
      <div className="sk-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#1A1614]">
            <DoorOpen className="size-4 text-[#EA580C]" />
            Boarder Leave-Outs (Exeats)
          </h3>
          <span className="text-xs tabular-nums text-[#706760]">
            {exeatsQuery.data?.filter((e) => e.status !== 'returned').length ?? 0} active
          </span>
        </div>

        {canAdmin && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (exeatStudentId && exeatReason.trim()) issueExeatMutation.mutate()
            }}
            className="grid gap-2.5 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-3.5 sm:grid-cols-3"
          >
            <select
              required
              value={exeatStudentId}
              onChange={(e) => setExeatStudentId(e.target.value)}
              className="sk-input bg-white text-xs"
            >
              <option value="">Select boarding learner...</option>
              {(boardersQuery.data ?? []).map((b) => (
                <option key={b.id} value={b.id}>
                  {b.full_name} ({b.admission_number})
                </option>
              ))}
            </select>
            <input
              required
              placeholder="Reason (e.g. Medical review, family event)"
              value={exeatReason}
              onChange={(e) => setExeatReason(e.target.value)}
              className="sk-input bg-white text-xs"
            />
            <input
              placeholder="Destination (e.g. Karen, Nairobi)"
              value={exeatDestination}
              onChange={(e) => setExeatDestination(e.target.value)}
              className="sk-input bg-white text-xs"
            />
            <input
              placeholder="Parent / Escort name"
              value={exeatEscort}
              onChange={(e) => setExeatEscort(e.target.value)}
              className="sk-input bg-white text-xs"
            />
            <input
              placeholder="Escort phone (+254...)"
              value={exeatEscortPhone}
              onChange={(e) => setExeatEscortPhone(e.target.value)}
              className="sk-input bg-white text-xs"
            />
            <div className="flex items-center gap-2">
              <input
                type="date"
                required
                value={exeatReturnDate}
                onChange={(e) => setExeatReturnDate(e.target.value)}
                aria-label="Expected return date"
                className="sk-input flex-1 bg-white text-xs tabular-nums"
              />
              <button
                type="submit"
                disabled={issueExeatMutation.isPending}
                className="sk-btn-primary shrink-0 !py-1.5 !text-xs"
              >
                Issue Exeat
              </button>
            </div>
          </form>
        )}

        {exeatsQuery.data && exeatsQuery.data.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wide text-[#706760]">
                <tr>
                  <th className="py-2 pr-3">Learner</th>
                  <th className="py-2 pr-3">Reason &amp; Escort</th>
                  <th className="py-2 pr-3">Expected Return</th>
                  <th className="py-2 pr-3">Status</th>
                  {canAdmin && <th className="py-2 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F2ECE5]">
                {exeatsQuery.data.map((ex) => (
                  <tr key={ex.id}>
                    <td className="py-2.5 pr-3">
                      <p className="font-semibold text-[#1A1614]">{ex.student_name}</p>
                      <p className="text-[11px] tabular-nums text-[#706760]">
                        {ex.admission_number}
                        {ex.house_name ? ` · ${ex.house_name}` : ''}
                      </p>
                    </td>
                    <td className="py-2.5 pr-3 text-[#2E2824]">
                      <p>{ex.reason}</p>
                      {(ex.escort_name || ex.destination) && (
                        <p className="text-[11px] text-[#706760]">
                          {ex.destination ? `${ex.destination}` : ''}
                          {ex.escort_name ? ` · Escort: ${ex.escort_name}` : ''}
                          {ex.escort_phone ? ` (${ex.escort_phone})` : ''}
                        </p>
                      )}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-[#5C534C]">
                      {ex.expected_return_at.slice(0, 10)}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`inline-flex rounded px-2 py-0.5 text-[11px] font-semibold capitalize ${
                          ex.status === 'returned'
                            ? 'bg-emerald-50 text-emerald-700'
                            : ex.status === 'overdue'
                              ? 'bg-red-50 text-red-700'
                              : 'bg-[#FFF4EC] text-[#C2410C]'
                        }`}
                      >
                        {ex.status.replace('_', ' ')}
                      </span>
                    </td>
                    {canAdmin && (
                      <td className="py-2.5 text-right">
                        {ex.status !== 'returned' ? (
                          <button
                            type="button"
                            disabled={updateExeatMutation.isPending}
                            onClick={() =>
                              updateExeatMutation.mutate({ id: ex.id, status: 'returned' })
                            }
                            className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                          >
                            Mark Returned
                          </button>
                        ) : (
                          <span className="text-[11px] text-[#8A7F76]">Returned</span>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-[#706760]">No boarder leave-outs logged yet.</p>
        )}
      </div>
    </div>
  )
}

export function StudentBoardingLifecycleTab({
  schoolId,
  student,
  grades,
  canAdmin,
  canStaff,
  onStudentMutated,
}: {
  schoolId: string
  student: StudentDossierOut
  grades: GradeLevelOut[]
  canAdmin: boolean
  canStaff: boolean
  onStudentMutated: () => void
}) {
  const queryClient = useQueryClient()
  const [msg, setMsg] = useState<string | null>(null)
  const [errMsg, setErrMsg] = useState<string | null>(null)

  const housesQuery = useQuery({
    queryKey: ['boarding-houses', schoolId],
    queryFn: () =>
      apiRequest<BoardingHouseOut[]>('/api/v1/students/boarding/houses', { requireSchool: true }),
    enabled: canStaff,
  })

  const boardingQuery = useQuery({
    queryKey: ['student-boarding', schoolId, student.id],
    queryFn: () =>
      apiRequest<BoardingAssignmentOut | null>(`/api/v1/students/${student.id}/boarding`, {
        requireSchool: true,
      }),
  })

  const checklistQuery = useQuery({
    queryKey: ['student-checklists', schoolId, student.id],
    queryFn: () =>
      apiRequest<ChecklistItemOut[]>(`/api/v1/students/${student.id}/checklists`, {
        requireSchool: true,
      }),
  })

  const lifecycleQuery = useQuery({
    queryKey: ['student-lifecycle', schoolId, student.id],
    queryFn: () =>
      apiRequest<LifecycleEventOut[]>(`/api/v1/students/${student.id}/lifecycle`, {
        requireSchool: true,
      }),
  })

  // Boarding House Assignment
  const [houseId, setHouseId] = useState('')
  const [bedNumber, setBedNumber] = useState('')
  const assignHouseMutation = useMutation({
    mutationFn: () =>
      apiRequest<BoardingAssignmentOut>(`/api/v1/students/${student.id}/boarding/assign`, {
        method: 'PUT',
        requireSchool: true,
        body: { house_id: houseId, bed_number: bedNumber.trim() || null },
      }),
    onSuccess: () => {
      setMsg('Boarding house & bed updated.')
      setErrMsg(null)
      queryClient.invalidateQueries({ queryKey: ['student-boarding', schoolId, student.id] })
      queryClient.invalidateQueries({ queryKey: ['boarding-houses', schoolId] })
      onStudentMutated()
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.detail : 'Failed to assign house'),
  })

  // Checklist Preset & Status Toggle
  const presetChecklistMutation = useMutation({
    mutationFn: () =>
      apiRequest<ChecklistItemOut[]>(`/api/v1/students/${student.id}/checklists/preset`, {
        method: 'POST',
        requireSchool: true,
      }),
    onSuccess: () => {
      setMsg('Standard Kenyan boarding/day checklist loaded.')
      queryClient.invalidateQueries({ queryKey: ['student-checklists', schoolId, student.id] })
    },
  })

  const toggleItemMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: 'pending' | 'submitted' | 'issued' }) =>
      apiRequest<ChecklistItemOut>(`/api/v1/students/${student.id}/checklists/${id}`, {
        method: 'PATCH',
        requireSchool: true,
        body: { status },
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['student-checklists', schoolId, student.id] }),
  })

  // Lifecycle Action Form
  const [evType, setEvType] = useState<LifecycleEventType>('transfer_out')
  const [toStreamId, setToStreamId] = useState('')
  const [extSchool, setExtSchool] = useState('')
  const [clearanceRef, setClearanceRef] = useState('')
  const [gradYear, setGradYear] = useState(new Date().getFullYear())
  const [evReason, setEvReason] = useState('')

  const lifecycleMutation = useMutation({
    mutationFn: () =>
      apiRequest<LifecycleEventOut>(`/api/v1/students/${student.id}/lifecycle`, {
        method: 'POST',
        requireSchool: true,
        body: {
          event_type: evType,
          to_stream_id: toStreamId || null,
          external_school_name: extSchool.trim() || null,
          clearance_reference: clearanceRef.trim() || null,
          graduation_year: evType === 'graduation' ? gradYear : null,
          reason: evReason.trim() || null,
        },
      }),
    onSuccess: () => {
      setMsg(`Lifecycle event (${evType.replace('_', ' ')}) recorded and student status updated.`)
      setErrMsg(null)
      setExtSchool('')
      setClearanceRef('')
      setEvReason('')
      queryClient.invalidateQueries({ queryKey: ['student-lifecycle', schoolId, student.id] })
      onStudentMutated()
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.detail : 'Failed to record event'),
  })

  const allStreams = grades.flatMap((g) =>
    g.streams.map((st) => ({ id: st.id, label: `${g.name} ${st.name}` })),
  )

  return (
    <div className="space-y-6">
      {msg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-medium text-emerald-800">
          {msg}
        </div>
      )}
      {errMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-medium text-red-700">
          {errMsg}
        </div>
      )}

      {/* 1. Boarding House & Dorm Allocation */}
      <div className="sk-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#1A1614]">
            <BedDouble className="size-4 text-[#EA580C]" />
            Boarding &amp; House Allocation ({student.boarding_status.toUpperCase()})
          </h3>
          {boardingQuery.data && (
            <span className="rounded bg-[#FFF4EC] px-2.5 py-0.5 text-xs font-semibold text-[#C2410C]">
              {boardingQuery.data.house_name}
              {boardingQuery.data.bed_number ? ` · Bed ${boardingQuery.data.bed_number}` : ''}
            </span>
          )}
        </div>

        {canAdmin && housesQuery.data && housesQuery.data.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={houseId}
              onChange={(e) => setHouseId(e.target.value)}
              className="sk-input text-xs"
            >
              <option value="">Select boarding house...</option>
              {housesQuery.data.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name} ({h.occupied_beds}/{h.capacity} beds · {h.gender_restriction})
                </option>
              ))}
            </select>
            <input
              placeholder="Bed # (e.g. B-14)"
              value={bedNumber}
              onChange={(e) => setBedNumber(e.target.value)}
              className="sk-input w-36 text-xs"
            />
            <button
              type="button"
              disabled={!houseId || assignHouseMutation.isPending}
              onClick={() => assignHouseMutation.mutate()}
              className="sk-btn-primary !py-1.5 !text-xs"
            >
              Allocate Bed
            </button>
          </div>
        )}
      </div>

      {/* 2. Boarding / Day Requirement Checklist */}
      <div className="sk-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#1A1614]">
            <ClipboardList className="size-4 text-[#EA580C]" />
            {student.boarding_status === 'boarding' ? 'Boarding' : 'Day Scholar'} Requirement
            Checklist
          </h3>
          {canStaff && (
            <button
              type="button"
              disabled={presetChecklistMutation.isPending}
              onClick={() => presetChecklistMutation.mutate()}
              className="sk-btn-secondary !py-1 !text-xs"
            >
              Load Standard Kenyan Checklist
            </button>
          )}
        </div>

        {checklistQuery.data && checklistQuery.data.length > 0 ? (
          <ul className="divide-y divide-[#F2ECE5] text-xs">
            {checklistQuery.data.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div>
                  <span className="font-semibold text-[#1A1614]">{item.item_name}</span>
                  <span className="ml-2 rounded bg-[#F7F4F0] px-1.5 py-0.5 text-[10px] uppercase text-[#706760]">
                    {item.category} · qty {item.required_quantity}
                  </span>
                </div>
                {canStaff ? (
                  <select
                    value={item.status}
                    onChange={(e) =>
                      toggleItemMutation.mutate({
                        id: item.id,
                        status: e.target.value as 'pending' | 'submitted' | 'issued',
                      })
                    }
                    className="sk-input !py-1 text-xs capitalize"
                  >
                    <option value="pending">Pending</option>
                    <option value="submitted">Submitted / Checked</option>
                    <option value="issued">Issued by School</option>
                  </select>
                ) : (
                  <span className="font-semibold capitalize text-[#C2410C]">{item.status}</span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-[#706760]">
            No checklist items added yet. Click &ldquo;Load Standard Kenyan Checklist&rdquo; to
            populate default uniform &amp; boarding requirements.
          </p>
        )}
      </div>

      {/* 3. Enrollment Lifecycle (Transfers In/Out, Repeats, Graduation, Reinstatement) */}
      <div className="sk-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#1A1614]">
              Enrollment Lifecycle (Transfers, Repeats &amp; Graduation)
            </h3>
            <p className="text-xs text-[#706760]">
              Current status: <strong className="uppercase text-[#C2410C]">{student.status}</strong>
              {student.graduation_year ? ` · Graduated ${student.graduation_year}` : ''}
            </p>
          </div>
        </div>

        {canAdmin && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              lifecycleMutation.mutate()
            }}
            className="grid gap-2.5 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-3.5 sm:grid-cols-3"
          >
            <select
              value={evType}
              onChange={(e) => setEvType(e.target.value as LifecycleEventType)}
              className="sk-input bg-white text-xs"
            >
              <option value="transfer_out">Transfer Out (Clears learner)</option>
              <option value="transfer_in">Transfer In (Admit from another school)</option>
              <option value="class_repeat">Class Repeat</option>
              <option value="graduation">Mark Graduated</option>
              <option value="reinstatement">Reinstate to Active</option>
            </select>

            {(evType === 'transfer_in' || evType === 'class_repeat' || evType === 'reinstatement') && (
              <select
                value={toStreamId}
                onChange={(e) => setToStreamId(e.target.value)}
                className="sk-input bg-white text-xs"
              >
                <option value="">Target stream...</option>
                {allStreams.map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.label}
                  </option>
                ))}
              </select>
            )}

            {(evType === 'transfer_out' || evType === 'transfer_in') && (
              <input
                placeholder="Destination / Previous School Name"
                value={extSchool}
                onChange={(e) => setExtSchool(e.target.value)}
                className="sk-input bg-white text-xs"
              />
            )}

            {evType === 'graduation' && (
              <input
                type="number"
                value={gradYear}
                onChange={(e) => setGradYear(Number(e.target.value))}
                placeholder="Graduation Year"
                className="sk-input bg-white text-xs"
              />
            )}

            <input
              placeholder="Clearance Ref / KEMIS Transfer Code"
              value={clearanceRef}
              onChange={(e) => setClearanceRef(e.target.value)}
              className="sk-input bg-white text-xs"
            />
            <input
              placeholder="Reason / notes"
              value={evReason}
              onChange={(e) => setEvReason(e.target.value)}
              className="sk-input bg-white text-xs sm:col-span-2"
            />
            <div className="flex justify-end sm:col-span-3">
              <button type="submit" disabled={lifecycleMutation.isPending} className="sk-btn-primary !py-1.5 !text-xs">
                <CheckCircle2 className="size-3.5" /> Record Lifecycle Transition
              </button>
            </div>
          </form>
        )}

        {lifecycleQuery.data && lifecycleQuery.data.length > 0 ? (
          <ul className="divide-y divide-[#F2ECE5] text-xs">
            {lifecycleQuery.data.map((ev) => (
              <li key={ev.id} className="py-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-[#C2410C]">
                    {ev.event_type.replace('_', ' ')}
                  </span>
                  <span className="font-mono text-[11px] text-[#8A7F76]">{ev.event_date}</span>
                </div>
                <p className="mt-1 text-[#2E2824]">
                  {ev.external_school_name ? `School: ${ev.external_school_name} · ` : ''}
                  {ev.to_stream_label ? `Placed in ${ev.to_stream_label} · ` : ''}
                  {ev.reason ?? 'Recorded on student file'}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-[#706760]">No transfers, repeats, or graduations recorded.</p>
        )}
      </div>
    </div>
  )
}

export function StudentImmunizationsSection({
  schoolId,
  studentId,
  canEditMedical,
}: {
  schoolId: string
  studentId: string
  canEditMedical: boolean
}) {
  const queryClient = useQueryClient()
  const [vaccine, setVaccine] = useState('')
  const [dose, setDose] = useState('')
  const [adminDate, setAdminDate] = useState(new Date().toISOString().slice(0, 10))
  const [nextDue, setNextDue] = useState('')
  const [provider, setProvider] = useState('')

  const immQuery = useQuery({
    queryKey: ['student-immunizations', schoolId, studentId],
    queryFn: () =>
      apiRequest<ImmunizationOut[]>(`/api/v1/students/${studentId}/immunizations`, {
        requireSchool: true,
      }),
  })

  const addMutation = useMutation({
    mutationFn: () =>
      apiRequest<ImmunizationOut>(`/api/v1/students/${studentId}/immunizations`, {
        method: 'POST',
        requireSchool: true,
        body: {
          vaccine_name: vaccine.trim(),
          dose_label: dose.trim() || null,
          administered_date: adminDate,
          next_due_date: nextDue || null,
          provider_or_clinic: provider.trim() || null,
        },
      }),
    onSuccess: () => {
      setVaccine('')
      setDose('')
      setNextDue('')
      setProvider('')
      queryClient.invalidateQueries({ queryKey: ['student-immunizations', schoolId, studentId] })
    },
  })

  return (
    <div className="mt-6 space-y-3 border-t border-[#EBE5DD] pt-6">
      <div className="flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#1A1614]">
          <Syringe className="size-4 text-[#EA580C]" />
          Immunizations &amp; Vaccination Record
        </h3>
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
          <ShieldCheck className="size-3.5" /> Clinic-Protected Privacy
        </span>
      </div>

      {canEditMedical && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (vaccine.trim()) addMutation.mutate()
          }}
          className="grid gap-2 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] p-3 sm:grid-cols-5"
        >
          <input
            required
            placeholder="Vaccine (e.g. Tetanus, HPV)"
            value={vaccine}
            onChange={(e) => setVaccine(e.target.value)}
            className="sk-input bg-white text-xs sm:col-span-2"
          />
          <input
            placeholder="Dose (e.g. Booster)"
            value={dose}
            onChange={(e) => setDose(e.target.value)}
            className="sk-input bg-white text-xs"
          />
          <input
            type="date"
            required
            value={adminDate}
            onChange={(e) => setAdminDate(e.target.value)}
            className="sk-input bg-white text-xs"
          />
          <button type="submit" disabled={addMutation.isPending} className="sk-btn-primary !py-1.5 !text-xs">
            <Plus className="size-3.5" /> Add
          </button>
        </form>
      )}

      {immQuery.data && immQuery.data.length > 0 ? (
        <ul className="divide-y divide-[#F2ECE5] text-xs">
          {immQuery.data.map((im) => (
            <li key={im.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <div>
                <span className="font-semibold text-[#1A1614]">{im.vaccine_name}</span>
                {im.dose_label && <span className="ml-1.5 text-[#706760]">({im.dose_label})</span>}
                {im.provider_or_clinic && (
                  <span className="ml-2 text-[#8A7F76]">· {im.provider_or_clinic}</span>
                )}
              </div>
              <span className="font-mono text-[11px] text-[#5C534C]">{im.administered_date}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-[#706760]">No immunizations logged yet.</p>
      )}
    </div>
  )
}
