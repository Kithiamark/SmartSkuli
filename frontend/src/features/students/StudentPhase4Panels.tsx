import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Compass, Eye, Lock, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'

import { ApiError, apiRequest } from '../../lib/api'
import type {
  GuardianConsentOut,
  MedicalAccessLogOut,
  SeniorPathwaysCatalogOut,
  StudentDossierOut,
  StudentPathwayOut,
} from '../../lib/types'

export function StudentSeniorPathwayPanel({
  schoolId,
  student,
  canEdit,
  onSaved,
}: {
  schoolId: string
  student: StudentDossierOut
  canEdit: boolean
  onSaved: () => void
}) {
  const queryClient = useQueryClient()
  const [pathwayCode, setPathwayCode] = useState<'stem' | 'social_sciences' | 'arts_sports'>(
    (student.senior_pathway?.pathway_code as 'stem' | 'social_sciences' | 'arts_sports') ?? 'stem',
  )
  const [selectedElectives, setSelectedElectives] = useState<string[]>(
    student.senior_pathway?.elective_subject_ids ?? [],
  )
  const [notes, setNotes] = useState(student.senior_pathway?.notes ?? '')
  const [msg, setMsg] = useState<string | null>(null)
  const [errMsg, setErrMsg] = useState<string | null>(null)

  useEffect(() => {
    if (student.senior_pathway) {
      setPathwayCode(
        student.senior_pathway.pathway_code as 'stem' | 'social_sciences' | 'arts_sports',
      )
      setSelectedElectives(student.senior_pathway.elective_subject_ids)
      setNotes(student.senior_pathway.notes ?? '')
    }
  }, [student.senior_pathway])

  const catalogQuery = useQuery({
    queryKey: ['senior-pathways-catalog', schoolId],
    queryFn: () =>
      apiRequest<SeniorPathwaysCatalogOut>('/api/v1/academics/pathways', { requireSchool: true }),
    enabled: Boolean(schoolId),
  })

  const saveMutation = useMutation({
    mutationFn: () =>
      apiRequest<StudentPathwayOut>(`/api/v1/students/${student.id}/pathway`, {
        method: 'PUT',
        requireSchool: true,
        body: {
          pathway_code: pathwayCode,
          elective_subject_ids: selectedElectives,
          notes: notes.trim() || null,
        },
      }),
    onSuccess: (res) => {
      setMsg(
        `Saved ${res.pathway_label} (${res.core_subject_ids.length} core + ${res.elective_subject_ids.length} electives = ${res.total_selected_subjects} subjects).`,
      )
      setErrMsg(null)
      queryClient.invalidateQueries({ queryKey: ['student-dossier', schoolId, student.id] })
      onSaved()
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.detail : 'Failed to save pathway'),
  })

  const catalog = catalogQuery.data
  const activeTrack = catalog?.pathways.find((p) => p.code === pathwayCode)

  function toggleElective(subjectId: string) {
    setSelectedElectives((prev) =>
      prev.includes(subjectId) ? prev.filter((id) => id !== subjectId) : [...prev, subjectId],
    )
  }

  return (
    <div className="sk-card space-y-5 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#1A1614]">
            <Compass className="size-4 text-[#EA580C]" />
            CBC Senior School Pathway &amp; Subject Selection (Grades 10–12)
          </h2>
          <p className="mt-0.5 text-xs text-[#706760]">
            KICD 7-subject model: 4 compulsory core subjects + 3 electives from the learner&apos;s
            pathway.
          </p>
        </div>
        {student.senior_pathway && (
          <span className="rounded bg-[#FFF4EC] px-2.5 py-1 text-xs font-semibold text-[#C2410C]">
            {student.senior_pathway.pathway_label} · {student.senior_pathway.total_selected_subjects}{' '}
            subjects
          </span>
        )}
      </div>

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

      {/* Compulsory KICD Core Subjects */}
      {catalog && (
        <div>
          <p className="mb-2 text-xs font-semibold text-[#4F4742]">
            Compulsory Core Subjects ({catalog.core_subjects.length})
          </p>
          <div className="flex flex-wrap gap-2">
            {catalog.core_subjects.map((c) => (
              <span
                key={c.id}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#EBE5DD] bg-[#FAF8F5] px-2.5 py-1 text-xs font-medium text-[#1A1614]"
              >
                <CheckCircle2 className="size-3.5 text-[#EA580C]" />
                {c.name}
                <span className="text-[11px] tabular-nums text-[#706760]">{c.code}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* 3 Official KICD Pathways */}
      {catalog && (
        <div className="space-y-3">
          <p className="text-xs font-semibold text-[#4F4742]">Select Pathway</p>
          <div className="grid gap-2.5 sm:grid-cols-3">
            {catalog.pathways.map((track) => {
              const active = pathwayCode === track.code
              return (
                <button
                  key={track.code}
                  type="button"
                  disabled={!canEdit}
                  onClick={() => {
                    setPathwayCode(track.code as 'stem' | 'social_sciences' | 'arts_sports')
                    const trackIds = new Set(track.subjects.map((s) => s.id))
                    setSelectedElectives((prev) => prev.filter((id) => trackIds.has(id)))
                  }}
                  className={`rounded-xl border p-3.5 text-left transition ${
                    active
                      ? 'border-[#EA580C] bg-[#FFF4EC]'
                      : 'border-[#EBE5DD] bg-white hover:border-[#D6C9BB]'
                  } disabled:cursor-default`}
                >
                  <p className="text-xs font-bold text-[#1A1614]">{track.name}</p>
                  <p className="mt-1 text-[11px] text-[#706760]">{track.description}</p>
                </button>
              )
            })}
          </div>
        </div>
      )}

      {/* Pathway Electives Checkboxes */}
      {activeTrack && (
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold text-[#4F4742]">
              {activeTrack.name} Electives (recommended {activeTrack.recommended_electives})
            </p>
            <span className="text-xs font-semibold tabular-nums text-[#C2410C]">
              {selectedElectives.length} selected
            </span>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {activeTrack.subjects.map((subj) => {
              const checked = selectedElectives.includes(subj.id)
              return (
                <label
                  key={subj.id}
                  className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-xs transition ${
                    checked
                      ? 'border-[#EA580C] bg-[#FFF4EC] font-semibold text-[#1A1614]'
                      : 'border-[#EBE5DD] bg-white text-[#4F4742]'
                  }`}
                >
                  <input
                    type="checkbox"
                    disabled={!canEdit}
                    checked={checked}
                    onChange={() => toggleElective(subj.id)}
                    className="size-3.5 accent-[#EA580C]"
                  />
                  <span className="flex-1 truncate">{subj.name}</span>
                  <span className="text-[11px] tabular-nums text-[#8A7F76]">{subj.code}</span>
                </label>
              )
            })}
          </div>
        </div>
      )}

      {canEdit && (
        <div className="flex flex-wrap items-center gap-2.5 border-t border-[#F2ECE5] pt-4">
          <input
            type="text"
            placeholder="Career / advisor notes (optional)"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="sk-input flex-1 text-xs"
          />
          <button
            type="button"
            disabled={saveMutation.isPending}
            onClick={() => saveMutation.mutate()}
            className="sk-btn-primary !py-2 !text-xs"
          >
            {saveMutation.isPending ? 'Saving...' : 'Save Pathway & Electives'}
          </button>
        </div>
      )}
    </div>
  )
}

export function StudentGuardianConsentsSection({
  schoolId,
  studentId,
  canEditConsents,
}: {
  schoolId: string
  studentId: string
  canEditConsents: boolean
}) {
  const queryClient = useQueryClient()
  const [errMsg, setErrMsg] = useState<string | null>(null)

  const consentsQuery = useQuery({
    queryKey: ['student-consents', schoolId, studentId],
    queryFn: () =>
      apiRequest<GuardianConsentOut[]>(`/api/v1/students/${studentId}/consents`, {
        requireSchool: true,
      }),
    enabled: Boolean(schoolId && studentId),
  })

  const toggleMutation = useMutation({
    mutationFn: ({ purpose, granted }: { purpose: GuardianConsentOut['purpose']; granted: boolean }) =>
      apiRequest<GuardianConsentOut>(`/api/v1/students/${studentId}/consents/${purpose}`, {
        method: 'PUT',
        requireSchool: true,
        body: { granted },
      }),
    onSuccess: () => {
      setErrMsg(null)
      queryClient.invalidateQueries({ queryKey: ['student-consents', schoolId, studentId] })
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.detail : 'Failed to update consent'),
  })

  return (
    <div className="sk-card mt-6 space-y-3 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#1A1614]">
            <ShieldCheck className="size-4 text-[#EA580C]" />
            ODPC Children&apos;s Data &amp; Guardian Consents
          </h3>
          <p className="text-xs text-[#706760]">
            Explicit, revocable guardian permissions under Kenya Data Protection Act (ODPC Guidance).
          </p>
        </div>
      </div>

      {errMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {errMsg}
        </div>
      )}

      {consentsQuery.data && (
        <ul className="divide-y divide-[#F2ECE5]">
          {consentsQuery.data.map((c) => (
            <li key={c.purpose} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold text-[#1A1614]">{c.label}</p>
                <p className="mt-0.5 text-[11px] text-[#706760]">{c.description}</p>
                {(c.consented_at || c.withdrawn_at) && (
                  <p className="mt-0.5 text-[11px] tabular-nums text-[#8A7F76]">
                    {c.granted
                      ? `Granted ${c.consented_at?.slice(0, 10)}`
                      : `Withdrawn ${c.withdrawn_at?.slice(0, 10)}`}
                    {c.guardian_name ? ` · ${c.guardian_name}` : ''}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                    c.granted
                      ? 'bg-emerald-50 text-emerald-700'
                      : 'bg-[#F7F4F0] text-[#706760]'
                  }`}
                >
                  {c.granted ? 'Granted' : 'Not granted'}
                </span>
                {canEditConsents && (
                  <button
                    type="button"
                    disabled={toggleMutation.isPending}
                    onClick={() => toggleMutation.mutate({ purpose: c.purpose, granted: !c.granted })}
                    className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                  >
                    {c.granted ? 'Withdraw' : 'Grant'}
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function StudentMedicalAccessLogSection({
  schoolId,
  studentId,
  canViewLogs,
}: {
  schoolId: string
  studentId: string
  canViewLogs: boolean
}) {
  const logsQuery = useQuery({
    queryKey: ['student-medical-access-logs', schoolId, studentId],
    queryFn: () =>
      apiRequest<MedicalAccessLogOut[]>(`/api/v1/students/${studentId}/medical/access-logs`, {
        requireSchool: true,
      }),
    enabled: Boolean(schoolId && studentId && canViewLogs),
  })

  if (!canViewLogs) return null

  return (
    <div className="mt-6 space-y-3 border-t border-[#EBE5DD] pt-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#1A1614]">
          <Lock className="size-4 text-[#EA580C]" />
          ODPC Medical Access Audit Log
        </h3>
        <span className="inline-flex items-center gap-1 text-[11px] text-[#706760]">
          <Eye className="size-3.5" /> Every medical read/write is logged
        </span>
      </div>

      {logsQuery.data && logsQuery.data.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wide text-[#706760]">
              <tr>
                <th className="py-2 pr-3">When</th>
                <th className="py-2 pr-3">Accessed By</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F2ECE5]">
              {logsQuery.data.map((log) => (
                <tr key={log.id}>
                  <td className="py-2 pr-3 tabular-nums text-[#706760]">
                    {log.created_at.replace('T', ' ').slice(0, 16)}
                  </td>
                  <td className="py-2 pr-3 font-medium text-[#1A1614]">{log.actor_name}</td>
                  <td className="py-2 pr-3 capitalize text-[#5C534C]">
                    {log.actor_role.replace('_', ' ')}
                    {log.actor_department ? ` (${log.actor_department})` : ''}
                  </td>
                  <td className="py-2 text-[#5C534C]">
                    {log.action.replace(/_/g, ' ')}
                    {log.notes ? ` · ${log.notes}` : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-xs text-[#706760]">No medical access events recorded yet.</p>
      )}
    </div>
  )
}
