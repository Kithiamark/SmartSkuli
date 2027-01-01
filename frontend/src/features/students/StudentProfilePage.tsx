import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  Camera,
  Check,
  CheckCircle2,
  CloudOff,
  Mail,
  MessageSquare,
  Pencil,
  Phone,
  Plus,
  Send,
  Trash2,
  X,
} from 'lucide-react'
import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'

import { useAuth } from '../../app/AuthContext'
import { ApiError, apiRequest } from '../../lib/api'
import {
  enqueueOfflineMutation,
  getCachedDossier,
  isNetworkError,
  patchCachedRosterItem,
  resizePassportPhoto,
  saveCachedDossier,
} from '../../lib/offlineStore'
import type {
  AcademicYearOut,
  BoardingStatus,
  DisciplineCategory,
  DisciplineSeverity,
  GradeLevelOut,
  GuardianRelationship,
  StudentDossierOut,
  StudentStatus,
} from '../../lib/types'
import { useOfflineSync } from '../../lib/useOfflineSync'
import { StudentBoardingLifecycleTab, StudentImmunizationsSection } from './StudentPhase2Panels'
import {
  StudentGuardianConsentsSection,
  StudentMedicalAccessLogSection,
  StudentSeniorPathwayPanel,
} from './StudentPhase4Panels'

type DossierTab =
  | 'activity'
  | 'subjects'
  | 'boarding'
  | 'messages'
  | 'guardians'
  | 'discipline'
  | 'medical'
  | 'attendance'

export function StudentProfilePage() {
  const { studentId } = useParams<{ studentId: string }>()
  const { user, activeSchoolId, activeMembership } = useAuth()
  const queryClient = useQueryClient()
  const { isOnline, pendingCount, syncNow } = useOfflineSync(activeSchoolId)

  const [tab, setTab] = useState<DossierTab>('activity')
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [offlineDossier, setOfflineDossier] = useState<StudentDossierOut | null>(null)

  const isSecretary =
    activeMembership?.role === 'non_teaching_staff' &&
    activeMembership.department === 'administration'
  const isNurse =
    activeMembership?.role === 'non_teaching_staff' && activeMembership.department === 'clinic'
  const canAdmin =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    isSecretary ||
    Boolean(user?.is_platform_admin)
  const canStaff =
    canAdmin ||
    activeMembership?.role === 'senior_teacher' ||
    activeMembership?.role === 'teacher'
  const canEditMedical = canStaff || isNurse
  const isGuardian = activeMembership?.role === 'guardian' && !user?.is_platform_admin
  const canEditConsents = canAdmin || isGuardian
  const canViewMedicalLogs =
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    isNurse ||
    isGuardian ||
    Boolean(user?.is_platform_admin)

  // Hydrate offline copy from IndexedDB immediately
  useEffect(() => {
    if (!activeSchoolId || !studentId) return
    let mounted = true
    void getCachedDossier(activeSchoolId, studentId).then((cached) => {
      if (mounted && cached) setOfflineDossier(cached)
    })
    return () => {
      mounted = false
    }
  }, [activeSchoolId, studentId])

  const dossierQuery = useQuery({
    queryKey: ['student-dossier', activeSchoolId, studentId],
    queryFn: async () => {
      if (!activeSchoolId || !studentId) throw new Error('Missing student')
      try {
        const fresh = await apiRequest<StudentDossierOut>(`/api/v1/students/${studentId}`, {
          requireSchool: true,
        })
        await saveCachedDossier(activeSchoolId, fresh)
        setOfflineDossier(fresh)
        return fresh
      } catch (err) {
        const cached = await getCachedDossier(activeSchoolId, studentId)
        if (cached) {
          setOfflineDossier(cached)
          return cached
        }
        throw err
      }
    },
    enabled: Boolean(activeSchoolId) && Boolean(studentId),
  })

  const yearsQuery = useQuery({
    queryKey: ['academics-years', activeSchoolId],
    queryFn: () => apiRequest<AcademicYearOut[]>('/api/v1/academics/years', { requireSchool: true }),
    enabled: Boolean(activeSchoolId) && canAdmin,
  })

  const gradesQuery = useQuery({
    queryKey: ['academics-grades', activeSchoolId],
    queryFn: () =>
      apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', { requireSchool: true }),
    enabled: Boolean(activeSchoolId) && canAdmin,
  })

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['student-dossier', activeSchoolId, studentId] })
    queryClient.invalidateQueries({ queryKey: ['discipline-pending', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['students', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['students-roster-cache', activeSchoolId] })
    queryClient.invalidateQueries({ queryKey: ['school-overview', activeSchoolId] })
  }

  async function applyLocalDossierUpdate(updater: (prev: StudentDossierOut) => StudentDossierOut) {
    const current = dossierQuery.data ?? offlineDossier
    if (!current || !activeSchoolId || !studentId) return
    const next = updater(current)
    setOfflineDossier(next)
    queryClient.setQueryData(['student-dossier', activeSchoolId, studentId], next)
    await saveCachedDossier(activeSchoolId, next)
  }

  // Passport Photo Update (works online AND offline!)
  const [photoBusy, setPhotoBusy] = useState(false)
  async function handlePhotoUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file || !activeSchoolId || !studentId) return
    setError(null)
    setNotice(null)
    setPhotoBusy(true)
    try {
      const dataUrl = await resizePassportPhoto(file)
      const endpoint = `/api/v1/students/${studentId}/photo`
      const body = { photo_data_url: dataUrl }
      try {
        const updated = await apiRequest<StudentDossierOut>(endpoint, {
          method: 'PUT',
          requireSchool: true,
          body,
        })
        await saveCachedDossier(activeSchoolId, updated)
        await patchCachedRosterItem(activeSchoolId, studentId, { photo_url: dataUrl })
        setOfflineDossier(updated)
        queryClient.setQueryData(['student-dossier', activeSchoolId, studentId], updated)
        setNotice('Passport photo updated.')
        refresh()
      } catch (err) {
        if (isNetworkError(err)) {
          await applyLocalDossierUpdate((prev) => ({ ...prev, photo_url: dataUrl }))
          await patchCachedRosterItem(activeSchoolId, studentId, { photo_url: dataUrl })
          await enqueueOfflineMutation({
            schoolId: activeSchoolId,
            studentId,
            kind: 'upload_photo',
            endpoint,
            method: 'PUT',
            body,
            summary: 'Update student passport photo',
          })
          setNotice('Passport photo saved offline — visible now and queued to sync.')
        } else {
          setError(err instanceof ApiError ? err.detail : 'Failed to update photo.')
        }
      }
    } catch {
      setError('Could not process that image file.')
    } finally {
      setPhotoBusy(false)
      e.target.value = ''
    }
  }

  // Default-to-All Subject Opt-Out Toggle (works online AND offline!)
  async function handleToggleSubject(subjectId: string, subjectName: string, nextTaking: boolean) {
    if (!activeSchoolId || !studentId) return
    setError(null)
    setNotice(null)
    const endpoint = `/api/v1/students/${studentId}/subjects/${subjectId}`
    const body = {
      is_taking: nextTaking,
      reason: nextTaking ? null : 'Checked out by teacher',
    }
    // Optimistically update UI immediately
    await applyLocalDossierUpdate((prev) => ({
      ...prev,
      subjects: prev.subjects.map((subj) =>
        subj.subject_id === subjectId
          ? {
              ...subj,
              is_taking: nextTaking,
              exemption_reason: nextTaking ? null : 'Checked out by teacher',
            }
          : subj,
      ),
    }))
    try {
      const updated = await apiRequest<StudentDossierOut>(endpoint, {
        method: 'PUT',
        requireSchool: true,
        body,
      })
      await saveCachedDossier(activeSchoolId, updated)
      setOfflineDossier(updated)
      queryClient.setQueryData(['student-dossier', activeSchoolId, studentId], updated)
      setNotice(
        nextTaking
          ? `${subjectName} marked as taken.`
          : `${subjectName} checked out (student not taking).`,
      )
    } catch (err) {
      if (isNetworkError(err)) {
        await enqueueOfflineMutation({
          schoolId: activeSchoolId,
          studentId,
          kind: 'toggle_subject',
          endpoint,
          method: 'PUT',
          body,
          summary: `${nextTaking ? 'Enable' : 'Check out'} ${subjectName}`,
        })
        setNotice(`${subjectName} updated offline — will sync automatically.`)
      } else {
        setError(err instanceof ApiError ? err.detail : 'Could not update subject.')
        refresh()
      }
    }
  }

  // Post Subject Score / Grade (works online AND offline!)
  const [scoreSubjectId, setScoreSubjectId] = useState('')
  const [scoreAssessment, setScoreAssessment] = useState('CAT 1')
  const [scoreValue, setScoreValue] = useState('')
  const [scoreMax, setScoreMax] = useState('100')
  const [scoreRemarks, setScoreRemarks] = useState('')

  async function handlePostScore(e: FormEvent) {
    e.preventDefault()
    if (!activeSchoolId || !studentId || !scoreSubjectId || !scoreValue) return
    setError(null)
    setNotice(null)
    const numScore = Number(scoreValue)
    const numMax = Number(scoreMax) || 100
    const endpoint = `/api/v1/students/${studentId}/scores`
    const body = {
      subject_id: scoreSubjectId,
      assessment_name: scoreAssessment.trim() || 'CAT 1',
      score: numScore,
      max_score: numMax,
      remarks: scoreRemarks.trim() || null,
    }
    try {
      await apiRequest(endpoint, { method: 'POST', requireSchool: true, body })
      setScoreValue('')
      setScoreRemarks('')
      setNotice('Subject grade posted and guardian notified.')
      refresh()
    } catch (err) {
      if (isNetworkError(err)) {
        const subj = (dossierQuery.data ?? offlineDossier)?.subjects.find(
          (item) => item.subject_id === scoreSubjectId,
        )
        const pct = Math.round((numScore / numMax) * 1000) / 10
        const nowIso = new Date().toISOString()
        await applyLocalDossierUpdate((prev) => ({
          ...prev,
          scores: [
            {
              id: `offline-${Date.now()}`,
              subject_id: scoreSubjectId,
              subject_name: subj?.subject_name ?? 'Subject',
              subject_code: subj?.subject_code ?? 'SUBJ',
              term_id: 'offline',
              term_name: 'Current Term (Pending Sync)',
              assessment_name: body.assessment_name,
              score: numScore,
              max_score: numMax,
              percentage: pct,
              grade_label: pct >= 80 ? 'EE' : pct >= 65 ? 'ME' : pct >= 50 ? 'AE' : 'BE',
              remarks: body.remarks,
              recorded_by_name: user?.full_name ?? 'Teacher',
              created_at: nowIso,
            },
            ...prev.scores,
          ],
          activity_feed: [
            {
              id: `offline-grade-${Date.now()}`,
              kind: 'grade',
              title: `${subj?.subject_name ?? 'Subject'} · ${body.assessment_name}`,
              detail: `Scored ${numScore}/${numMax} (${pct}%) — saved offline`,
              badge: 'pending sync',
              occurred_at: nowIso,
            },
            ...prev.activity_feed,
          ],
        }))
        await enqueueOfflineMutation({
          schoolId: activeSchoolId,
          studentId,
          kind: 'post_score',
          endpoint,
          method: 'POST',
          body,
          summary: `Post ${body.assessment_name} grade`,
        })
        setScoreValue('')
        setScoreRemarks('')
        setNotice('Grade saved offline — visible on profile and queued to sync.')
      } else {
        setError(err instanceof ApiError ? err.detail : 'Failed to post grade.')
      }
    }
  }

  // Parent <-> Class Teacher Messaging (works online AND offline!)
  const [msgSubject, setMsgSubject] = useState('')
  const [msgBody, setMsgBody] = useState('')

  async function handleSendMessage(e: FormEvent) {
    e.preventDefault()
    if (!activeSchoolId || !studentId || !msgBody.trim()) return
    setError(null)
    setNotice(null)
    const endpoint = `/api/v1/students/${studentId}/messages`
    const body = {
      subject: msgSubject.trim() || null,
      body: msgBody.trim(),
    }
    try {
      await apiRequest(endpoint, { method: 'POST', requireSchool: true, body })
      setMsgSubject('')
      setMsgBody('')
      setNotice(
        isGuardian
          ? 'Message sent to the class teacher.'
          : 'Reply sent to the student’s parent/guardian.',
      )
      refresh()
    } catch (err) {
      if (isNetworkError(err)) {
        const nowIso = new Date().toISOString()
        await applyLocalDossierUpdate((prev) => ({
          ...prev,
          messages: [
            ...prev.messages,
            {
              id: `offline-msg-${Date.now()}`,
              student_id: studentId,
              sender_user_id: user?.id ?? 'me',
              sender_name: `${user?.full_name ?? 'You'} (queued offline)`,
              sender_role: activeMembership?.role ?? 'teacher',
              recipient_name: prev.class_teacher?.full_name ?? null,
              subject: body.subject,
              body: body.body,
              created_at: nowIso,
            },
          ],
        }))
        await enqueueOfflineMutation({
          schoolId: activeSchoolId,
          studentId,
          kind: 'send_message',
          endpoint,
          method: 'POST',
          body,
          summary: 'Send parent/teacher message',
        })
        setMsgSubject('')
        setMsgBody('')
        setNotice('Message saved offline — will deliver automatically once connected.')
      } else {
        setError(err instanceof ApiError ? err.detail : 'Failed to send message.')
      }
    }
  }

  // Edit Student state
  const [editingStudent, setEditingStudent] = useState(false)
  const [editFirst, setEditFirst] = useState('')
  const [editLast, setEditLast] = useState('')
  const [editNemis, setEditNemis] = useState('')
  const [editStatus, setEditStatus] = useState<StudentStatus>('active')
  const [editBoarding, setEditBoarding] = useState<BoardingStatus>('day')

  const editStudentMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/students/${studentId}`, {
        method: 'PATCH',
        requireSchool: true,
        body: {
          first_name: editFirst.trim(),
          last_name: editLast.trim(),
          nemis_upi: editNemis.trim() || null,
          status: editStatus,
          boarding_status: editBoarding,
        },
      }),
    onSuccess: () => {
      setEditingStudent(false)
      setError(null)
      setNotice('Student details updated.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Update failed.'),
  })

  // Enrollment Transfer/Assign state
  const [enrYearId, setEnrYearId] = useState('')
  const [enrStreamId, setEnrStreamId] = useState('')

  const enrollMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/students/${studentId}/enrollments`, {
        method: 'POST',
        requireSchool: true,
        body: {
          academic_year_id: enrYearId || yearsQuery.data?.[0]?.id,
          stream_id: enrStreamId,
        },
      }),
    onSuccess: () => {
      setEnrStreamId('')
      setError(null)
      setNotice('Stream enrollment updated.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to enroll.'),
  })

  // Guardian state
  const [gName, setGName] = useState('')
  const [gEmail, setGEmail] = useState('')
  const [gPhone, setGPhone] = useState('')
  const [gRel, setGRel] = useState<GuardianRelationship>('mother')

  const linkGuardianMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/students/${studentId}/guardians`, {
        method: 'POST',
        requireSchool: true,
        body: {
          full_name: gName.trim(),
          email: gEmail.trim(),
          phone: gPhone.trim() || null,
          relationship_type: gRel,
          is_primary: true,
        },
      }),
    onSuccess: () => {
      setGName('')
      setGEmail('')
      setGPhone('')
      setError(null)
      setNotice('Parent/Guardian linked — they can now sign in with their phone or email.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to link guardian.'),
  })

  const unlinkGuardianMutation = useMutation({
    mutationFn: (linkId: string) =>
      apiRequest<void>(`/api/v1/students/${studentId}/guardians/${linkId}`, {
        method: 'DELETE',
        requireSchool: true,
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Guardian unlinked.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Unlink failed.'),
  })

  // Discipline state (offline-aware)
  const [dCategory, setDCategory] = useState<DisciplineCategory>('minor')
  const [dSeverity, setDSeverity] = useState<DisciplineSeverity>('low')
  const [dTitle, setDTitle] = useState('')
  const [dDescription, setDDescription] = useState('')
  const [dAction, setDAction] = useState('')

  async function handleLogDiscipline(e: FormEvent) {
    e.preventDefault()
    if (!activeSchoolId || !studentId) return
    setError(null)
    setNotice(null)
    const endpoint = `/api/v1/students/${studentId}/discipline`
    const body = {
      category: dCategory,
      severity: dSeverity,
      title: dTitle.trim(),
      description: dDescription.trim(),
      action_taken: dAction.trim() || null,
    }
    try {
      await apiRequest(endpoint, { method: 'POST', requireSchool: true, body })
      setDTitle('')
      setDDescription('')
      setDAction('')
      setNotice('Discipline record saved.')
      refresh()
    } catch (err) {
      if (isNetworkError(err)) {
        const nowIso = new Date().toISOString()
        await applyLocalDossierUpdate((prev) => ({
          ...prev,
          discipline_records: [
            {
              id: `offline-disc-${Date.now()}`,
              student_id: studentId,
              student_name: prev.full_name,
              student_admission_number: prev.admission_number,
              incident_date: nowIso.slice(0, 10),
              category: dCategory,
              severity: dSeverity,
              title: body.title,
              description: body.description,
              action_taken: body.action_taken,
              approval_status: 'approved',
              reported_by_name: `${user?.full_name ?? 'Teacher'} (offline)`,
              approved_by_name: null,
              approved_at: null,
              review_notes: 'Saved offline · pending sync',
              visible_to_guardian: true,
              parent_notified: false,
              resolution_status: 'open',
              created_at: nowIso,
            },
            ...prev.discipline_records,
          ],
          activity_feed: [
            {
              id: `offline-disc-act-${Date.now()}`,
              kind: 'discipline',
              title: body.title,
              detail: `${body.description} (saved offline)`,
              badge: dCategory,
              occurred_at: nowIso,
            },
            ...prev.activity_feed,
          ],
        }))
        await enqueueOfflineMutation({
          schoolId: activeSchoolId,
          studentId,
          kind: 'log_discipline',
          endpoint,
          method: 'POST',
          body,
          summary: `Log discipline: ${body.title}`,
        })
        setDTitle('')
        setDDescription('')
        setDAction('')
        setNotice('Discipline log saved offline — visible now and queued to sync.')
      } else {
        setError(err instanceof ApiError ? err.detail : 'Failed to log discipline record.')
      }
    }
  }

  const reviewDisciplineMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'approved' | 'rejected' }) =>
      apiRequest(`/api/v1/students/discipline/${id}/review`, {
        method: 'PATCH',
        requireSchool: true,
        body: { decision, visible_to_guardian: decision === 'approved' },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Discipline review saved.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Review failed.'),
  })

  const resolveDisciplineMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/students/discipline/${id}/resolve`, {
        method: 'PATCH',
        requireSchool: true,
        body: { resolution_status: 'resolved' },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Incident marked resolved.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to resolve.'),
  })

  // Medical & Sickbay state (offline-aware clinic visit)
  const [bloodGroup, setBloodGroup] = useState('')
  const [allergies, setAllergies] = useState('')
  const [chronic, setChronic] = useState('')
  const [emergencyName, setEmergencyName] = useState('')
  const [emergencyPhone, setEmergencyPhone] = useState('')

  const saveMedicalMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/students/${studentId}/medical`, {
        method: 'PUT',
        requireSchool: true,
        body: {
          blood_group: bloodGroup.trim() || null,
          allergies: allergies.trim() || null,
          chronic_conditions: chronic.trim() || null,
          emergency_contact_name: emergencyName.trim() || null,
          emergency_contact_phone: emergencyPhone.trim() || null,
        },
      }),
    onSuccess: () => {
      setError(null)
      setNotice('Medical profile updated.')
      refresh()
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : 'Failed to save medical info.'),
  })

  const [symptoms, setSymptoms] = useState('')
  const [clinicAction, setClinicAction] = useState('')

  async function handleLogClinic(e: FormEvent) {
    e.preventDefault()
    if (!activeSchoolId || !studentId) return
    setError(null)
    setNotice(null)
    const endpoint = `/api/v1/students/${studentId}/clinic-visits`
    const body = { symptoms: symptoms.trim(), action_taken: clinicAction.trim() }
    try {
      await apiRequest(endpoint, { method: 'POST', requireSchool: true, body })
      setSymptoms('')
      setClinicAction('')
      setNotice('Sickbay visit logged.')
      refresh()
    } catch (err) {
      if (isNetworkError(err)) {
        const nowIso = new Date().toISOString()
        await applyLocalDossierUpdate((prev) => ({
          ...prev,
          clinic_visits: [
            {
              id: `offline-clinic-${Date.now()}`,
              student_id: studentId,
              visit_date: nowIso.slice(0, 10),
              symptoms: body.symptoms,
              action_taken: body.action_taken,
              referred_to_hospital: false,
              parent_notified: false,
              recorded_by_name: `${user?.full_name ?? 'Staff'} (offline)`,
              created_at: nowIso,
            },
            ...prev.clinic_visits,
          ],
        }))
        await enqueueOfflineMutation({
          schoolId: activeSchoolId,
          studentId,
          kind: 'log_clinic',
          endpoint,
          method: 'POST',
          body,
          summary: `Log sickbay visit`,
        })
        setSymptoms('')
        setClinicAction('')
        setNotice('Sickbay visit saved offline — visible now and queued to sync.')
      } else {
        setError(err instanceof ApiError ? err.detail : 'Failed to log clinic visit.')
      }
    }
  }

  const s = dossierQuery.data ?? offlineDossier

  if (dossierQuery.isLoading && !s) {
    return <p className="text-sm text-[#706760]">Loading student profile...</p>
  }

  if (!s) {
    return (
      <div className="space-y-3">
        <Link to="/students" className="inline-flex items-center gap-1 text-sm text-[#EA580C]">
          <ArrowLeft className="size-4" /> Back to Students
        </Link>
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Unable to load student profile.
        </div>
      </div>
    )
  }

  const allStreams =
    gradesQuery.data?.flatMap((g) =>
      g.streams.map((st) => ({ id: st.id, label: `${g.name} ${st.name}` })),
    ) ?? []

  const takingSubjects = s.subjects.filter((subj) => subj.is_taking)
  const optedOutCount = s.subjects.length - takingSubjects.length

  function startEdit() {
    if (!s) return
    setEditFirst(s.first_name)
    setEditLast(s.last_name)
    setEditNemis(s.nemis_upi ?? '')
    setEditStatus(s.status)
    setEditBoarding(s.boarding_status)
    setEditingStudent(true)
  }

  function onSubmit(e: FormEvent, fn: () => void) {
    e.preventDefault()
    setError(null)
    setNotice(null)
    fn()
  }

  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          to="/students"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#706760] hover:text-[#EA580C]"
        >
          <ArrowLeft className="size-3.5" aria-hidden="true" />
          {isGuardian ? 'Back to My Children' : 'Back to Students'}
        </Link>

        {(!isOnline || pendingCount > 0) && (
          <button
            type="button"
            onClick={() => {
              if (isOnline && pendingCount > 0) void syncNow()
            }}
            className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-[11px] font-semibold text-amber-900"
          >
            <CloudOff className="size-3" aria-hidden="true" />
            {!isOnline
              ? 'Offline Copy · Changes save locally'
              : `${pendingCount} offline update(s) ready to sync`}
          </button>
        )}
      </div>

      {/* Passport Photo + Clean Typographic Student Header */}
      <header className="flex flex-wrap items-start justify-between gap-6 border-b border-[#EBE5DD] pb-6">
        <div className="flex items-start gap-4">
          <div className="relative shrink-0">
            {s.photo_url ? (
              <img
                src={s.photo_url}
                alt={`Passport photo of ${s.full_name}`}
                className="h-24 w-22 rounded-xl border border-[#E6DFD6] bg-[#FAF8F5] object-cover shadow-xs"
              />
            ) : (
              <div className="flex h-24 w-22 items-center justify-center rounded-xl border border-[#E6DFD6] bg-[#FFF4EC] font-mono text-xl font-bold text-[#C2410C]">
                {s.first_name[0]}
                {s.last_name[0]}
              </div>
            )}
            {canStaff && (
              <label
                title="Update passport photo (works offline too)"
                className="absolute -right-1.5 -bottom-1.5 flex size-7 cursor-pointer items-center justify-center rounded-full border border-white bg-[#EA580C] text-white shadow-sm transition hover:bg-[#C2410C]"
              >
                <Camera className="size-3.5" aria-hidden="true" />
                <span className="sr-only">Update passport photo</span>
                <input
                  type="file"
                  accept="image/*"
                  disabled={photoBusy}
                  onChange={handlePhotoUpload}
                  className="sr-only"
                />
              </label>
            )}
          </div>

          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold text-[#1A1614]">{s.full_name}</h1>
              <span className="rounded bg-[#FFF4EC] px-2 py-0.5 text-xs font-semibold capitalize text-[#C2410C]">
                {s.status}
              </span>
              <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-xs font-medium capitalize text-[#5C534C]">
                {s.boarding_status}
              </span>
            </div>
            <p className="mt-1.5 text-sm text-[#706760]">
              Adm No. <strong className="font-mono text-[#1A1614]">{s.admission_number}</strong>
              {(s.kemis_upi || s.nemis_upi) && (
                <>
                  {' · '}KEMIS{' '}
                  <strong className="tabular-nums text-[#1A1614]">
                    {s.kemis_upi ?? s.nemis_upi}
                  </strong>
                </>
              )}
              {s.enrollments[0] && (
                <>
                  {' · '}
                  <strong className="text-[#1A1614]">{s.enrollments[0].stream_label}</strong>
                </>
              )}
            </p>
            {s.class_teacher && (
              <div className="mt-2.5 flex flex-wrap items-center gap-3 text-xs text-[#5C534C]">
                <span>
                  Class Teacher:{' '}
                  <strong className="text-[#1A1614]">{s.class_teacher.full_name}</strong>
                </span>
                {s.class_teacher.phone && (
                  <a
                    href={`tel:${s.class_teacher.phone}`}
                    className="inline-flex items-center gap-1 font-mono text-[#706760] hover:text-[#EA580C]"
                  >
                    <Phone className="size-3" aria-hidden="true" />
                    {s.class_teacher.phone}
                  </a>
                )}
                <button
                  type="button"
                  onClick={() => setTab('messages')}
                  className="inline-flex items-center gap-1 font-semibold text-[#EA580C] hover:underline"
                >
                  <MessageSquare className="size-3" aria-hidden="true" />
                  Contact Class Teacher
                </button>
              </div>
            )}
          </div>
        </div>

        <div className="flex items-center gap-5">
          <div className="text-right">
            <p className="font-mono text-lg font-bold text-[#1A1614]">
              {takingSubjects.length}/{s.subjects.length}
            </p>
            <p className="text-[11px] text-[#8A7F76]">Subjects</p>
          </div>
          <div className="h-7 w-px bg-[#EBE5DD]" />
          <div className="text-right">
            <p className="font-mono text-lg font-bold text-[#1A1614]">{s.scores.length}</p>
            <p className="text-[11px] text-[#8A7F76]">Grades</p>
          </div>
          <div className="h-7 w-px bg-[#EBE5DD]" />
          <div className="text-right">
            <p className="font-mono text-lg font-bold text-[#1A1614]">
              {s.attendance_summary.present}
            </p>
            <p className="text-[11px] text-[#8A7F76]">Present</p>
          </div>
          {canAdmin && !editingStudent && (
            <button type="button" onClick={startEdit} className="sk-btn-secondary">
              <Pencil className="size-3.5" aria-hidden="true" /> Edit
            </button>
          )}
        </div>
      </header>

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

      {editingStudent && canAdmin && (
        <form
          onSubmit={(e) => onSubmit(e, () => editStudentMutation.mutate())}
          className="rounded-xl border border-[#FDBA74] bg-[#FCFBF9] p-5"
        >
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#9A3412]">
            Edit student record
          </h2>
          <div className="grid gap-3 sm:grid-cols-5">
            <input
              type="text"
              required
              placeholder="First name"
              value={editFirst}
              onChange={(e) => setEditFirst(e.target.value)}
              className="sk-input"
            />
            <input
              type="text"
              required
              placeholder="Last name"
              value={editLast}
              onChange={(e) => setEditLast(e.target.value)}
              className="sk-input"
            />
            <input
              type="text"
              placeholder="KEMIS UPI"
              value={editNemis}
              onChange={(e) => setEditNemis(e.target.value)}
              className="sk-input font-mono text-xs"
            />
            <select
              value={editBoarding}
              onChange={(e) => setEditBoarding(e.target.value as BoardingStatus)}
              aria-label="Boarding status"
              className="sk-input"
            >
              <option value="day">Day Scholar</option>
              <option value="boarding">Boarder</option>
            </select>
            <select
              value={editStatus}
              onChange={(e) => setEditStatus(e.target.value as StudentStatus)}
              aria-label="Student status"
              className="sk-input capitalize"
            >
              <option value="active">Active</option>
              <option value="graduated">Graduated</option>
              <option value="transferred">Transferred</option>
              <option value="suspended">Suspended</option>
              <option value="withdrawn">Withdrawn</option>
            </select>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEditingStudent(false)}
              className="sk-btn-secondary"
            >
              Cancel
            </button>
            <button type="submit" className="sk-btn-primary">
              Save Changes
            </button>
          </div>
        </form>
      )}

      {/* Editorial Underline Tabs */}
      <div role="tablist" className="flex flex-wrap gap-6 border-b border-[#EBE5DD]">
        {(
          [
            ['activity', 'Activity & Overview'],
            ['subjects', `Subjects & Grades (${s.scores.length})`],
            ['boarding', 'Boarding & Lifecycle'],
            ['messages', `Class Teacher (${s.messages.length})`],
            ['guardians', `Parents (${s.guardians.length})`],
            ['discipline', `Discipline (${s.discipline_records.length})`],
            ['medical', 'Medical'],
            ['attendance', 'Attendance'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`-mb-px border-b-2 pb-3 text-[13.5px] font-semibold transition ${
              tab === id
                ? 'border-[#EA580C] text-[#1A1614]'
                : 'border-transparent text-[#8A7F76] hover:text-[#1A1614]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* TAB 2B: Boarding, Checklists & Enrollment Lifecycle */}
      {tab === 'boarding' && activeSchoolId && (
        <StudentBoardingLifecycleTab
          schoolId={activeSchoolId}
          student={s}
          grades={gradesQuery.data ?? []}
          canAdmin={canAdmin}
          canStaff={canStaff}
          onStudentMutated={refresh}
        />
      )}

      {/* TAB 1: Unified Activity Timeline + Profile Details */}
      {tab === 'activity' && (
        <div className="grid gap-8 lg:grid-cols-12">
          <section className="lg:col-span-7">
            <div className="mb-3 flex items-baseline justify-between">
              <h2 className="text-sm font-bold text-[#1A1614]">Student Activity Timeline</h2>
              <span className="text-xs text-[#8A7F76]">
                Grades, attendance, discipline &amp; notes
              </span>
            </div>

            {s.activity_feed.length === 0 ? (
              <p className="border-t border-[#EBE5DD] py-8 text-sm text-[#706760]">
                No activity recorded for this student yet.
              </p>
            ) : (
              <ul className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD]">
                {s.activity_feed.map((act) => (
                  <li key={act.id} className="flex items-start justify-between gap-4 py-3.5">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                            act.kind === 'grade'
                              ? 'bg-[#FFF4EC] text-[#C2410C]'
                              : act.kind === 'discipline'
                                ? 'bg-amber-100 text-amber-900'
                                : act.kind === 'clinic'
                                  ? 'bg-red-50 text-red-700'
                                  : 'bg-[#F7F4F0] text-[#5C534C]'
                          }`}
                        >
                          {act.kind}
                        </span>
                        <p className="text-sm font-semibold text-[#1A1614]">{act.title}</p>
                      </div>
                      <p className="mt-1 text-xs text-[#5C534C]">{act.detail}</p>
                    </div>
                    <div className="shrink-0 text-right">
                      {act.badge && (
                        <span className="inline-block rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-xs font-bold uppercase text-[#C2410C]">
                          {act.badge}
                        </span>
                      )}
                      <p className="mt-1 font-mono text-[10px] text-[#9A9087]">
                        {act.occurred_at.slice(0, 10)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <aside className="space-y-6 lg:col-span-5">
            <section>
              <h2 className="mb-3 text-sm font-bold text-[#1A1614]">Student Details</h2>
              <dl className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD] text-sm">
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#706760]">Admission No.</dt>
                  <dd className="font-mono text-xs font-semibold text-[#C2410C]">
                    {s.admission_number}
                  </dd>
                </div>
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#706760]">Gender</dt>
                  <dd className="font-medium capitalize text-[#1A1614]">{s.gender}</dd>
                </div>
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#706760]">Admission Date</dt>
                  <dd className="font-mono text-xs text-[#1A1614]">{s.admission_date}</dd>
                </div>
                {s.home_address && (
                  <div className="flex justify-between gap-4 py-2.5">
                    <dt className="text-[#706760]">Residence</dt>
                    <dd className="text-right font-medium text-[#1A1614]">{s.home_address}</dd>
                  </div>
                )}
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#706760]">Portal Access</dt>
                  <dd className="text-xs font-medium text-[#5C534C]">Parent phone / email only</dd>
                </div>
              </dl>
            </section>

            <section className="space-y-3">
              <h2 className="text-sm font-bold text-[#1A1614]">Class &amp; Stream History</h2>
              {s.enrollments.length === 0 ? (
                <p className="border-t border-[#EBE5DD] py-3 text-sm text-[#706760]">
                  No stream enrollments recorded yet.
                </p>
              ) : (
                <ul className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD]">
                  {s.enrollments.map((enr) => (
                    <li key={enr.id} className="flex items-center justify-between py-2.5 text-sm">
                      <span className="font-semibold text-[#1A1614]">
                        {enr.academic_year_name} · {enr.stream_label}
                      </span>
                      <span className="text-xs capitalize text-[#706760]">{enr.status}</span>
                    </li>
                  ))}
                </ul>
              )}

              {canAdmin && (
                <form
                  onSubmit={(e) => onSubmit(e, () => enrollMutation.mutate())}
                  className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-4"
                >
                  <p className="mb-2 text-xs font-semibold text-[#1A1614]">
                    Assign or transfer stream
                  </p>
                  <div className="grid gap-2 sm:grid-cols-3">
                    <select
                      required
                      value={enrYearId || yearsQuery.data?.[0]?.id || ''}
                      onChange={(e) => setEnrYearId(e.target.value)}
                      aria-label="Academic year"
                      className="sk-input"
                    >
                      {yearsQuery.data?.map((y) => (
                        <option key={y.id} value={y.id}>
                          Year {y.name}
                        </option>
                      ))}
                    </select>
                    <select
                      required
                      value={enrStreamId}
                      onChange={(e) => setEnrStreamId(e.target.value)}
                      aria-label="Target stream"
                      className="sk-input"
                    >
                      <option value="">Stream...</option>
                      {allStreams.map((st) => (
                        <option key={st.id} value={st.id}>
                          {st.label}
                        </option>
                      ))}
                    </select>
                    <button type="submit" className="sk-btn-primary">
                      Save
                    </button>
                  </div>
                </form>
              )}
            </section>
          </aside>
        </div>
      )}

      {/* TAB 2: Subjects (Grades 10–12 Pathways OR PP1–Grade 9 Default-All + Exemptions) + Grades */}
      {tab === 'subjects' && (
        <div className="space-y-8">
          {s.subject_selection_mode === 'pathway_electives' && activeSchoolId ? (
            <StudentSeniorPathwayPanel
              schoolId={activeSchoolId}
              student={s}
              canEdit={canStaff}
              onSaved={refresh}
            />
          ) : (
            <section>
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-[#1A1614]">
                    Student Subjects ({takingSubjects.length} taking
                    {optedOutCount > 0 ? ` · ${optedOutCount} checked out` : ''})
                  </h2>
                  <p className="text-xs text-[#706760]">
                    {canStaff
                      ? 'All subjects are enabled by default. Uncheck any subject this student is not taking.'
                      : 'Subjects currently taken by your child and their latest posted grades.'}
                  </p>
                </div>
              </div>

              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {s.subjects.map((subj) => (
                  <div
                    key={subj.subject_id}
                    className={`flex items-start justify-between gap-3 rounded-xl border p-3.5 transition ${
                      subj.is_taking
                        ? 'border-[#EBE5DD] bg-white'
                        : 'border-dashed border-[#DFD7CE] bg-[#FAF8F5] opacity-75'
                    }`}
                  >
                    <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                      {canStaff ? (
                        <input
                          type="checkbox"
                          checked={subj.is_taking}
                          onChange={(e) =>
                            void handleToggleSubject(
                              subj.subject_id,
                              subj.subject_name,
                              e.target.checked,
                            )
                          }
                          className="mt-0.5 size-4 shrink-0"
                        />
                      ) : (
                        <span
                          className={`mt-1 size-2 shrink-0 rounded-full ${
                            subj.is_taking ? 'bg-[#EA580C]' : 'bg-[#C4BBB2]'
                          }`}
                        />
                      )}
                      <div className="min-w-0">
                        <p
                          className={`truncate text-sm font-semibold ${
                            subj.is_taking ? 'text-[#1A1614]' : 'line-through text-[#8A7F76]'
                          }`}
                        >
                          {subj.subject_name}
                        </p>
                        <p className="text-[11px] text-[#8A7F76]">
                          <span className="tabular-nums">{subj.subject_code}</span>
                          {subj.teacher_name ? ` · ${subj.teacher_name}` : ''}
                        </p>
                        {!subj.is_taking && (
                          <p className="mt-0.5 text-[11px] italic text-[#9A3412]">
                            Not taking{subj.exemption_reason ? ` — ${subj.exemption_reason}` : ''}
                          </p>
                        )}
                      </div>
                    </label>

                    {subj.is_taking && subj.latest_grade && (
                      <div className="shrink-0 text-right">
                        <span className="rounded bg-[#FFF4EC] px-2 py-0.5 text-xs font-bold tabular-nums text-[#C2410C]">
                          {subj.latest_grade}
                        </span>
                        <p className="mt-0.5 text-[10px] tabular-nums text-[#706760]">
                          {subj.latest_score}/{subj.latest_max_score}
                        </p>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {canStaff && (
            <form
              onSubmit={handlePostScore}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                Post Subject Grade (Appears Immediately on Student &amp; Parent Profile)
              </h3>
              <div className="grid gap-3 sm:grid-cols-6">
                <select
                  required
                  value={scoreSubjectId}
                  onChange={(e) => setScoreSubjectId(e.target.value)}
                  aria-label="Subject"
                  className="sk-input sm:col-span-2"
                >
                  <option value="">Select subject...</option>
                  {takingSubjects.map((subj) => (
                    <option key={subj.subject_id} value={subj.subject_id}>
                      {subj.subject_name} ({subj.subject_code})
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  required
                  placeholder="Assessment (e.g. CAT 1)"
                  value={scoreAssessment}
                  onChange={(e) => setScoreAssessment(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  required
                  placeholder="Score"
                  value={scoreValue}
                  onChange={(e) => setScoreValue(e.target.value)}
                  className="sk-input font-mono"
                />
                <input
                  type="number"
                  min="1"
                  required
                  placeholder="Out of"
                  value={scoreMax}
                  onChange={(e) => setScoreMax(e.target.value)}
                  className="sk-input font-mono"
                />
                <input
                  type="text"
                  placeholder="Teacher remark"
                  value={scoreRemarks}
                  onChange={(e) => setScoreRemarks(e.target.value)}
                  className="sk-input"
                />
              </div>
              <button type="submit" className="sk-btn-primary mt-3">
                <Plus className="size-3.5" aria-hidden="true" /> Post Grade
              </button>
            </form>
          )}

          <section>
            <h3 className="mb-3 text-sm font-bold text-[#1A1614]">Posted Grades &amp; Assessments</h3>
            {s.scores.length === 0 ? (
              <p className="border-t border-[#EBE5DD] py-6 text-sm text-[#706760]">
                No grades posted yet for this student.
              </p>
            ) : (
              <div className="overflow-x-auto border-t border-[#EBE5DD]">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#EBE5DD] text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                    <tr>
                      <th className="py-2.5 pr-4">Subject</th>
                      <th className="py-2.5 pr-4">Assessment</th>
                      <th className="py-2.5 pr-4">Score</th>
                      <th className="py-2.5 pr-4">Grade</th>
                      <th className="py-2.5">Remarks</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EFEAE3]">
                    {s.scores.map((sc) => (
                      <tr key={sc.id}>
                        <td className="py-3 pr-4 font-semibold text-[#1A1614]">
                          {sc.subject_name}
                          <span className="ml-1.5 font-mono text-[11px] font-normal text-[#8A7F76]">
                            {sc.subject_code}
                          </span>
                        </td>
                        <td className="py-3 pr-4 text-xs text-[#5C534C]">
                          {sc.term_name} · {sc.assessment_name}
                        </td>
                        <td className="py-3 pr-4 font-mono text-xs text-[#1A1614]">
                          {sc.score}/{sc.max_score} ({sc.percentage}%)
                        </td>
                        <td className="py-3 pr-4">
                          <span className="rounded bg-[#FFF4EC] px-2 py-0.5 font-mono text-xs font-bold text-[#C2410C]">
                            {sc.grade_label}
                          </span>
                        </td>
                        <td className="py-3 text-xs text-[#5C534C]">{sc.remarks ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 3: Contact Class Teacher & Message Thread */}
      {tab === 'messages' && (
        <div className="grid gap-8 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <h2 className="text-sm font-bold text-[#1A1614]">
              Parent ↔ Class Teacher Conversation
            </h2>

            <div className="space-y-3 border-t border-[#EBE5DD] pt-4">
              {s.messages.length === 0 ? (
                <p className="py-4 text-sm text-[#706760]">
                  No messages yet. Use the form below to reach the class teacher directly.
                </p>
              ) : (
                s.messages.map((m) => {
                  const isFromParent = m.sender_role === 'guardian'
                  return (
                    <div
                      key={m.id}
                      className={`rounded-xl border p-4 ${
                        isFromParent
                          ? 'border-[#FED7AA] bg-[#FFF4EC]/60'
                          : 'border-[#EBE5DD] bg-[#FCFBF9]'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="font-bold text-[#1A1614]">
                          {m.sender_name}{' '}
                          <span className="ml-1 rounded bg-white px-1.5 py-0.5 text-[10px] font-semibold uppercase text-[#C2410C]">
                            {isFromParent ? 'Parent' : m.sender_role.replace('_', ' ')}
                          </span>
                        </span>
                        <span className="font-mono text-[11px] text-[#8A7F76]">
                          {m.created_at.slice(0, 16).replace('T', ' ')}
                        </span>
                      </div>
                      {m.subject && (
                        <p className="mt-1.5 text-xs font-semibold text-[#3D3631]">{m.subject}</p>
                      )}
                      <p className="mt-1 text-sm text-[#3D3631]">{m.body}</p>
                    </div>
                  )
                })
              )}
            </div>

            <form
              onSubmit={handleSendMessage}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-4"
            >
              <p className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                {isGuardian
                  ? `Message ${s.class_teacher?.full_name ?? 'Class Teacher'}`
                  : 'Reply to Parent / Guardian'}
              </p>
              <div className="space-y-2.5">
                <input
                  type="text"
                  placeholder="Subject (optional)"
                  value={msgSubject}
                  onChange={(e) => setMsgSubject(e.target.value)}
                  className="sk-input w-full"
                />
                <textarea
                  required
                  rows={3}
                  placeholder="Write your message..."
                  value={msgBody}
                  onChange={(e) => setMsgBody(e.target.value)}
                  className="sk-input w-full"
                />
              </div>
              <button type="submit" className="sk-btn-primary mt-3">
                <Send className="size-3.5" aria-hidden="true" /> Send Message
              </button>
            </form>
          </div>

          <aside className="lg:col-span-4">
            <div className="sk-card p-5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#8A7F76]">
                Class Teacher Contact
              </p>
              {s.class_teacher ? (
                <div className="mt-3 space-y-2">
                  <p className="text-base font-bold text-[#1A1614]">{s.class_teacher.full_name}</p>
                  <p className="text-xs font-medium text-[#C2410C]">
                    {s.class_teacher.stream_label}
                  </p>
                  <div className="space-y-1.5 pt-2 text-xs text-[#5C534C]">
                    <p className="flex items-center gap-2">
                      <Mail className="size-3.5 text-[#EA580C]" aria-hidden="true" />
                      {s.class_teacher.email}
                    </p>
                    {s.class_teacher.phone && (
                      <p className="flex items-center gap-2 font-mono">
                        <Phone className="size-3.5 text-[#EA580C]" aria-hidden="true" />
                        {s.class_teacher.phone}
                      </p>
                    )}
                  </div>
                </div>
              ) : (
                <p className="mt-2 text-xs text-[#706760]">
                  No class teacher assigned to this stream yet. Assign one under Academics → Grades
                  &amp; Streams.
                </p>
              )}
            </div>
          </aside>
        </div>
      )}

      {/* TAB 4: Parents / Guardians */}
      {tab === 'guardians' && (
        <div className="space-y-5">
          {canAdmin && (
            <form
              onSubmit={(e) => onSubmit(e, () => linkGuardianMutation.mutate())}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h2 className="mb-1 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                Link parent / guardian
              </h2>
              <p className="mb-3 text-xs text-[#8A7F76]">
                Parents sign in using their phone number or email to view this student&apos;s
                dashboard and contact the class teacher.
              </p>
              <div className="grid gap-3 sm:grid-cols-5">
                <input
                  type="text"
                  required
                  placeholder="Full name"
                  value={gName}
                  onChange={(e) => setGName(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="email"
                  required
                  placeholder="Email"
                  value={gEmail}
                  onChange={(e) => setGEmail(e.target.value)}
                  className="sk-input"
                />
                <input
                  type="tel"
                  placeholder="Phone (+254...)"
                  value={gPhone}
                  onChange={(e) => setGPhone(e.target.value)}
                  className="sk-input"
                />
                <select
                  value={gRel}
                  onChange={(e) => setGRel(e.target.value as GuardianRelationship)}
                  aria-label="Relationship"
                  className="sk-input capitalize"
                >
                  <option value="mother">Mother</option>
                  <option value="father">Father</option>
                  <option value="guardian">Guardian</option>
                  <option value="sponsor">Sponsor</option>
                </select>
                <button type="submit" className="sk-btn-primary">
                  <Plus className="size-3.5" /> Link
                </button>
              </div>
            </form>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            {s.guardians.map((g) => (
              <div key={g.id} className="sk-card flex items-start justify-between p-4">
                <div>
                  <p className="font-bold text-[#1A1614]">{g.full_name}</p>
                  <p className="text-xs font-semibold capitalize text-[#EA580C]">
                    {g.relationship_type}
                  </p>
                  <p className="mt-1.5 text-xs text-[#706760]">{g.email}</p>
                  {g.phone && <p className="font-mono text-xs text-[#706760]">{g.phone}</p>}
                </div>
                {canAdmin && (
                  <button
                    type="button"
                    aria-label={`Unlink ${g.full_name}`}
                    onClick={() => unlinkGuardianMutation.mutate(g.id)}
                    className="rounded p-1 text-[#9A9087] hover:bg-red-50 hover:text-red-600"
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>

          {activeSchoolId && (
            <StudentGuardianConsentsSection
              schoolId={activeSchoolId}
              studentId={s.id}
              canEditConsents={canEditConsents}
            />
          )}
        </div>
      )}

      {/* TAB 5: Discipline */}
      {tab === 'discipline' && (
        <div className="space-y-5">
          {canStaff && (
            <form
              onSubmit={handleLogDiscipline}
              className="rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-5"
            >
              <h2 className="mb-1 text-xs font-semibold uppercase tracking-wider text-[#706760]">
                Record incident or commendation
              </h2>
              <p className="mb-3 text-xs text-[#8A7F76]">
                Major incidents and suspensions logged by teachers require Principal approval before
                parents are notified.
              </p>
              <div className="grid gap-3 sm:grid-cols-3">
                <select
                  value={dCategory}
                  onChange={(e) => setDCategory(e.target.value as DisciplineCategory)}
                  aria-label="Category"
                  className="sk-input capitalize"
                >
                  <option value="commendation">Commendation</option>
                  <option value="minor">Minor Incident</option>
                  <option value="major">Major Incident</option>
                  <option value="suspension">Suspension</option>
                  <option value="expulsion">Expulsion</option>
                </select>
                <select
                  value={dSeverity}
                  onChange={(e) => setDSeverity(e.target.value as DisciplineSeverity)}
                  aria-label="Severity"
                  className="sk-input capitalize"
                >
                  <option value="positive">Positive</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
                <input
                  type="text"
                  required
                  placeholder="Summary title"
                  value={dTitle}
                  onChange={(e) => setDTitle(e.target.value)}
                  className="sk-input"
                />
                <textarea
                  required
                  rows={2}
                  placeholder="Describe what happened..."
                  value={dDescription}
                  onChange={(e) => setDDescription(e.target.value)}
                  className="sk-input sm:col-span-2"
                />
                <input
                  type="text"
                  placeholder="Action taken (optional)"
                  value={dAction}
                  onChange={(e) => setDAction(e.target.value)}
                  className="sk-input"
                />
              </div>
              <button type="submit" className="sk-btn-primary mt-3">
                <Plus className="size-3.5" /> Save Record
              </button>
            </form>
          )}

          <div className="divide-y divide-[#EBE5DD] border-t border-[#EBE5DD]">
            {s.discipline_records.length === 0 ? (
              <p className="py-8 text-center text-sm text-[#706760]">
                No discipline records on file.
              </p>
            ) : (
              s.discipline_records.map((rec) => (
                <div key={rec.id} className="py-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[11px] font-semibold uppercase text-[#5C534C]">
                          {rec.category}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-[11px] font-semibold capitalize ${
                            rec.approval_status === 'approved'
                              ? 'bg-[#FFF4EC] text-[#C2410C]'
                              : rec.approval_status === 'pending_approval'
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-red-100 text-red-700'
                          }`}
                        >
                          {rec.approval_status.replace('_', ' ')}
                        </span>
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[11px] capitalize text-[#5C534C]">
                          {rec.resolution_status}
                        </span>
                        {rec.parent_notified && (
                          <span className="text-[11px] font-medium text-[#EA580C]">
                            Parent notified
                          </span>
                        )}
                      </div>
                      <h3 className="mt-1.5 font-bold text-[#1A1614]">{rec.title}</h3>
                      <p className="text-xs text-[#8A7F76]">
                        {rec.incident_date} · Reported by {rec.reported_by_name ?? 'Staff'}
                      </p>
                      <p className="mt-1.5 text-sm text-[#3D3631]">{rec.description}</p>
                      {rec.effective_start_date && (
                        <p className="mt-1 font-mono text-xs font-semibold text-red-700">
                          Effective: {rec.effective_start_date}
                          {rec.effective_end_date ? ` → Return: ${rec.effective_end_date}` : ''}
                          {rec.auto_updated_student_status ? ' · Student status updated' : ''}
                        </p>
                      )}
                      {rec.action_taken && (
                        <p className="mt-1 text-xs text-[#5C534C]">
                          <strong>Action:</strong> {rec.action_taken}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {canAdmin && rec.approval_status === 'pending_approval' && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              reviewDisciplineMutation.mutate({ id: rec.id, decision: 'approved' })
                            }
                            className="sk-btn-primary"
                          >
                            <Check className="size-3.5" /> Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              reviewDisciplineMutation.mutate({ id: rec.id, decision: 'rejected' })
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100"
                          >
                            <X className="size-3.5" /> Reject
                          </button>
                        </>
                      )}
                      {canAdmin &&
                        rec.approval_status === 'approved' &&
                        rec.resolution_status === 'open' && (
                          <button
                            type="button"
                            onClick={() => resolveDisciplineMutation.mutate(rec.id)}
                            className="sk-btn-secondary"
                          >
                            <CheckCircle2 className="size-3.5 text-[#EA580C]" /> Mark Resolved
                          </button>
                        )}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 6: Medical & Sickbay */}
      {tab === 'medical' && (
        <div className="grid gap-8 md:grid-cols-2">
          <div className="space-y-4">
            <h2 className="text-sm font-bold text-[#1A1614]">Baseline Medical Profile</h2>
            {s.medical_profile ? (
              <dl className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD] text-sm">
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#706760]">Blood Group</dt>
                  <dd className="font-mono font-semibold text-[#C2410C]">
                    {s.medical_profile.blood_group ?? '—'}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 py-2.5">
                  <dt className="text-[#706760]">Allergies</dt>
                  <dd className="text-right font-medium text-[#1A1614]">
                    {s.medical_profile.allergies ?? 'None'}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 py-2.5">
                  <dt className="text-[#706760]">Chronic Conditions</dt>
                  <dd className="text-right font-medium text-[#1A1614]">
                    {s.medical_profile.chronic_conditions ?? 'None'}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 py-2.5">
                  <dt className="text-[#706760]">Emergency Contact</dt>
                  <dd className="text-right font-medium text-[#1A1614]">
                    {s.medical_profile.emergency_contact_name ?? '—'}{' '}
                    {s.medical_profile.emergency_contact_phone
                      ? `(${s.medical_profile.emergency_contact_phone})`
                      : ''}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="border-t border-[#EBE5DD] py-4 text-sm text-[#706760]">
                No medical profile saved yet.
              </p>
            )}

            {canStaff && (
              <form
                onSubmit={(e) => onSubmit(e, () => saveMedicalMutation.mutate())}
                className="space-y-2.5 rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-4"
              >
                <p className="text-xs font-semibold uppercase tracking-wider text-[#706760]">
                  Update medical details
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <input
                    type="text"
                    placeholder="Blood group (e.g. O+)"
                    value={bloodGroup}
                    onChange={(e) => setBloodGroup(e.target.value)}
                    className="sk-input"
                  />
                  <input
                    type="text"
                    placeholder="Allergies"
                    value={allergies}
                    onChange={(e) => setAllergies(e.target.value)}
                    className="sk-input"
                  />
                  <input
                    type="text"
                    placeholder="Chronic conditions"
                    value={chronic}
                    onChange={(e) => setChronic(e.target.value)}
                    className="sk-input sm:col-span-2"
                  />
                  <input
                    type="text"
                    placeholder="Emergency contact name"
                    value={emergencyName}
                    onChange={(e) => setEmergencyName(e.target.value)}
                    className="sk-input"
                  />
                  <input
                    type="tel"
                    placeholder="Emergency phone"
                    value={emergencyPhone}
                    onChange={(e) => setEmergencyPhone(e.target.value)}
                    className="sk-input"
                  />
                </div>
                <button type="submit" className="sk-btn-primary">
                  Save Medical Profile
                </button>
              </form>
            )}
          </div>

          <div className="space-y-4">
            <h2 className="text-sm font-bold text-[#1A1614]">Sickbay / Clinic Visits</h2>
            {canStaff && (
              <form
                onSubmit={handleLogClinic}
                className="space-y-2.5 rounded-xl border border-[#EBE5DD] bg-[#FCFBF9] p-4"
              >
                <input
                  type="text"
                  required
                  placeholder="Symptoms observed"
                  value={symptoms}
                  onChange={(e) => setSymptoms(e.target.value)}
                  className="sk-input w-full"
                />
                <input
                  type="text"
                  required
                  placeholder="Action taken / medication"
                  value={clinicAction}
                  onChange={(e) => setClinicAction(e.target.value)}
                  className="sk-input w-full"
                />
                <button type="submit" className="sk-btn-primary">
                  <Plus className="size-3.5" /> Log Visit
                </button>
              </form>
            )}

            <div className="divide-y divide-[#EFEAE3] border-t border-[#EBE5DD]">
              {s.clinic_visits.length === 0 ? (
                <p className="py-4 text-sm text-[#706760]">No sickbay visits logged.</p>
              ) : (
                s.clinic_visits.map((v) => (
                  <div key={v.id} className="py-3 text-sm">
                    <p className="font-mono text-xs text-[#8A7F76]">{v.visit_date}</p>
                    <p className="mt-0.5 font-semibold text-[#1A1614]">{v.symptoms}</p>
                    <p className="text-xs text-[#5C534C]">{v.action_taken}</p>
                  </div>
                ))
              )}
            </div>

            {activeSchoolId && (
              <>
                <StudentImmunizationsSection
                  schoolId={activeSchoolId}
                  studentId={s.id}
                  canEditMedical={canEditMedical}
                />
                <StudentMedicalAccessLogSection
                  schoolId={activeSchoolId}
                  studentId={s.id}
                  canViewLogs={canViewMedicalLogs}
                />
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 7: Attendance History */}
      {tab === 'attendance' && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 divide-y divide-[#EBE5DD] border-y border-[#EBE5DD] sm:grid-cols-4 sm:divide-x sm:divide-y-0">
            {[
              ['Present', s.attendance_summary.present],
              ['Absent', s.attendance_summary.absent],
              ['Late', s.attendance_summary.late],
              ['Excused', s.attendance_summary.excused],
            ].map(([label, val]) => (
              <div key={String(label)} className="px-4 py-4">
                <p className="text-xs text-[#706760]">{label}</p>
                <p className="mt-1 font-mono text-2xl font-bold text-[#1A1614]">{val}</p>
              </div>
            ))}
          </div>

          <div className="divide-y divide-[#EFEAE3]">
            {s.recent_attendance.length === 0 ? (
              <p className="py-6 text-center text-sm text-[#706760]">
                No daily attendance records yet.
              </p>
            ) : (
              s.recent_attendance.map((rec) => (
                <div key={rec.id} className="flex items-center justify-between py-2.5 text-sm">
                  <span className="font-mono text-xs text-[#5C534C]">{rec.attendance_date}</span>
                  <span
                    className={`rounded px-2.5 py-0.5 text-xs font-semibold capitalize ${
                      rec.status === 'present'
                        ? 'bg-[#FFF4EC] text-[#C2410C]'
                        : rec.status === 'absent'
                          ? 'bg-red-50 text-red-700'
                          : 'bg-amber-50 text-amber-800'
                    }`}
                  >
                    {rec.status}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
