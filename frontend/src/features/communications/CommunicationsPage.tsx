import {
  CheckCircle2,
  Download,
  LifeBuoy,
  Lock,
  Megaphone,
  Paperclip,
  Plus,
  Send,
  ShieldAlert,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest, getAccessToken } from '../../lib/api'
import type {
  BroadcastAudience,
  ComplaintCategory,
  ComplaintRecipient,
  ComplaintStatus,
  GradeLevelOut,
  StaffComplaintOut,
  SupportCategory,
  SupportPriority,
  SupportStatus,
  SupportTicketOut,
  WhatsAppBroadcastOut,
} from '../../lib/types'

type TabKey = 'complaints' | 'support' | 'whatsapp'

export function CommunicationsPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const isGuardian = activeMembership?.role === 'guardian'
  const isHeadmaster = activeMembership?.role === 'principal' && !user?.is_platform_admin
  const isBomChair = activeMembership?.role === 'bom_chair' && !user?.is_platform_admin
  const isGovernanceReviewer = isHeadmaster || isBomChair
  const canBroadcastAndManageSupport =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'senior_teacher' ||
    activeMembership?.role === 'bursar'

  const [tab, setTab] = useState<TabKey>(isGuardian ? 'support' : 'complaints')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [complaints, setComplaints] = useState<StaffComplaintOut[]>([])
  const [tickets, setTickets] = useState<SupportTicketOut[]>([])
  const [broadcasts, setBroadcasts] = useState<WhatsAppBroadcastOut[]>([])
  const [grades, setGrades] = useState<GradeLevelOut[]>([])

  // Confidential Complaint Form
  const [showComplaintForm, setShowComplaintForm] = useState(false)
  const [cmpRecipient, setCmpRecipient] = useState<ComplaintRecipient>('principal')
  const [cmpCategory, setCmpCategory] = useState<ComplaintCategory>('workplace_conduct')
  const [cmpSubject, setCmpSubject] = useState('')
  const [cmpDate, setCmpDate] = useState('')
  const [cmpDetails, setCmpDetails] = useState('')
  const [cmpPeople, setCmpPeople] = useState('')
  const [cmpWitnesses, setCmpWitnesses] = useState('')
  const [cmpFiles, setCmpFiles] = useState<File[]>([])
  const [submittingComplaint, setSubmittingComplaint] = useState(false)

  // Support Ticket Form & Replies
  const [showTicketForm, setShowTicketForm] = useState(false)
  const [tkCategory, setTkCategory] = useState<SupportCategory>('general')
  const [tkPriority, setTkPriority] = useState<SupportPriority>('normal')
  const [tkSubject, setTkSubject] = useState('')
  const [tkDesc, setTkDesc] = useState('')
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({})

  // WhatsApp Broadcast Form
  const [bcTitle, setBcTitle] = useState('')
  const [bcCategory, setBcCategory] = useState('general')
  const [bcAudience, setBcAudience] = useState<BroadcastAudience>('all_parents')
  const [bcStreamId, setBcStreamId] = useState('')
  const [bcBody, setBcBody] = useState('')
  const [sendingBroadcast, setSendingBroadcast] = useState(false)

  const allStreams = useMemo(
    () =>
      grades.flatMap((g) =>
        g.streams.map((s) => ({ id: s.id, label: `${g.name} ${s.name}` })),
      ),
    [grades],
  )

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const [ticketData, complaintData, bcData, gradeData] = await Promise.all([
        apiRequest<SupportTicketOut[]>('/api/v1/support/tickets', { requireSchool: true }),
        !isGuardian
          ? apiRequest<StaffComplaintOut[]>('/api/v1/complaints', { requireSchool: true })
          : Promise.resolve([]),
        canBroadcastAndManageSupport
          ? apiRequest<WhatsAppBroadcastOut[]>('/api/v1/communications/whatsapp/broadcasts', {
              requireSchool: true,
            })
          : Promise.resolve([]),
        canBroadcastAndManageSupport
          ? apiRequest<GradeLevelOut[]>('/api/v1/academics/grade-levels', {
              requireSchool: true,
            }).catch(() => [])
          : Promise.resolve([]),
      ])
      setTickets(ticketData)
      setComplaints(complaintData)
      setBroadcasts(bcData)
      setGrades(gradeData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load communications')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId, isGuardian, canBroadcastAndManageSupport])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  async function uploadEvidenceFiles(complaintId: string, files: File[]) {
    if (!activeSchoolId || files.length === 0) return
    const token = getAccessToken()
    const apiBase = import.meta.env.VITE_API_BASE_URL ?? ''
    for (const f of files) {
      const fd = new FormData()
      fd.append('file', f)
      const res = await fetch(`${apiBase}/api/v1/complaints/${complaintId}/evidence`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          'X-School-Id': activeSchoolId,
        },
        body: fd,
      })
      if (!res.ok) {
        const text = await res.text()
        throw new Error(text || `Evidence upload failed for ${f.name}`)
      }
    }
  }

  async function handleSubmitComplaint(e: React.FormEvent) {
    e.preventDefault()
    setSubmittingComplaint(true)
    setError(null)
    try {
      const created = await apiRequest<StaffComplaintOut>('/api/v1/complaints', {
        method: 'POST',
        requireSchool: true,
        body: {
          recipient_role: cmpRecipient,
          category: cmpCategory,
          subject: cmpSubject.trim(),
          incident_date: cmpDate || null,
          details: cmpDetails.trim(),
          people_involved: cmpPeople
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          witnesses: cmpWitnesses
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
        },
      })
      if (cmpFiles.length > 0) {
        await uploadEvidenceFiles(created.id, cmpFiles)
      }
      setShowComplaintForm(false)
      setCmpSubject('')
      setCmpDate('')
      setCmpDetails('')
      setCmpPeople('')
      setCmpWitnesses('')
      setCmpFiles([])
      setNotice(
        `Confidential complaint ${created.reference_code} escalated directly to the Headmaster.`,
      )
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit confidential complaint')
    } finally {
      setSubmittingComplaint(false)
    }
  }

  async function handleDownloadEvidence(complaintId: string, evidenceId: string, filename: string) {
    if (!activeSchoolId) return
    try {
      const token = getAccessToken()
      const apiBase = import.meta.env.VITE_API_BASE_URL ?? ''
      const res = await fetch(
        `${apiBase}/api/v1/complaints/${complaintId}/evidence/${evidenceId}`,
        {
          credentials: 'include',
          headers: {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            'X-School-Id': activeSchoolId,
          },
        },
      )
      if (!res.ok) throw new Error(`Download blocked (${res.status})`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evidence download failed')
    }
  }

  async function handleHeadmasterReview(c: StaffComplaintOut, nextStatus: ComplaintStatus) {
    const notes = window.prompt(
      `Confidential Headmaster notes for ${c.reference_code} (${nextStatus}):`,
      c.headmaster_notes ?? '',
    )
    if (notes === null) return
    try {
      await apiRequest(`/api/v1/complaints/${c.id}/review`, {
        method: 'PATCH',
        requireSchool: true,
        body: { status: nextStatus, headmaster_notes: notes.trim() || null },
      })
      setNotice(`Complaint ${c.reference_code} updated to ${nextStatus.replace('_', ' ')}.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update complaint status')
    }
  }

  async function handleCreateTicket(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await apiRequest('/api/v1/support/tickets', {
        method: 'POST',
        requireSchool: true,
        body: {
          category: tkCategory,
          priority: tkPriority,
          subject: tkSubject.trim(),
          description: tkDesc.trim(),
        },
      })
      setShowTicketForm(false)
      setTkSubject('')
      setTkDesc('')
      setNotice('Support ticket opened — school office will respond shortly.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to open support ticket')
    }
  }

  async function handleReplyTicket(ticketId: string) {
    const body = (replyDrafts[ticketId] ?? '').trim()
    if (!body) return
    setError(null)
    try {
      await apiRequest(`/api/v1/support/tickets/${ticketId}/messages`, {
        method: 'POST',
        requireSchool: true,
        body: { body },
      })
      setReplyDrafts((prev) => ({ ...prev, [ticketId]: '' }))
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to send reply')
    }
  }

  async function handleTicketStatus(ticketId: string, nextStatus: SupportStatus) {
    try {
      await apiRequest(`/api/v1/support/tickets/${ticketId}/status`, {
        method: 'PATCH',
        requireSchool: true,
        body: { status: nextStatus },
      })
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update ticket status')
    }
  }

  async function handleSendBroadcast(e: React.FormEvent) {
    e.preventDefault()
    setSendingBroadcast(true)
    setError(null)
    try {
      const res = await apiRequest<WhatsAppBroadcastOut>(
        '/api/v1/communications/whatsapp/broadcasts',
        {
          method: 'POST',
          requireSchool: true,
          body: {
            title: bcTitle.trim(),
            category: bcCategory,
            audience: bcAudience,
            stream_id: bcAudience === 'stream_parents' && bcStreamId ? bcStreamId : null,
            message_body: bcBody.trim(),
          },
        },
      )
      setBcTitle('')
      setBcBody('')
      setNotice(
        `WhatsApp notice dispatched to ${res.recipient_count} recipient(s) (${res.delivered_count} WhatsApp delivered).`,
      )
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to broadcast WhatsApp notice')
    } finally {
      setSendingBroadcast(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            {isGuardian ? 'Parent Helpdesk' : 'School Communications & Escalations'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            {isGuardian
              ? 'Customer Support Tickets'
              : 'Confidential Complaints, Support & WhatsApp Notices'}
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            {isGuardian
              ? 'Log fee, transport, or academic inquiries directly with the school administration and track resolution status.'
              : 'Headmaster-only confidential staff escalation channel with evidence uploads, customer support ticketing, and WhatsApp notice broadcasting.'}
          </p>
        </div>
      </div>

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
          <button type="button" onClick={() => setNotice(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="inline-flex flex-wrap rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
        {!isGuardian && (
          <button
            type="button"
            onClick={() => setTab('complaints')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'complaints'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Lock className="size-3.5 text-[#EA580C]" />
            {isHeadmaster
              ? 'Headmaster Confidential Inbox'
              : isBomChair
                ? 'BoM Chair Confidential Inbox'
                : 'Confidential Complaints'}{' '}
            ({complaints.length})
          </button>
        )}
        <button
          type="button"
          onClick={() => setTab('support')}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
            tab === 'support'
              ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
              : 'text-[#706760]'
          }`}
        >
          <LifeBuoy className="size-3.5 text-[#EA580C]" />
          Customer Support ({tickets.length})
        </button>
        {canBroadcastAndManageSupport && (
          <button
            type="button"
            onClick={() => setTab('whatsapp')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'whatsapp'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Megaphone className="size-3.5 text-[#EA580C]" />
            WhatsApp Notices ({broadcasts.length})
          </button>
        )}
      </div>

      {/* TAB 1: CONFIDENTIAL STAFF COMPLAINTS */}
      {!isGuardian && tab === 'complaints' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-950">
            <div className="flex items-center gap-2">
              <ShieldAlert className="size-4 shrink-0 text-[#C2410C]" />
              <span>
                <strong>Strict Confidentiality:</strong> Standard complaints go exclusively to the{' '}
                <strong>Headmaster (Principal)</strong>. Complaints involving the Headmaster can be
                routed directly to the <strong>Board of Management Chair</strong> — the Headmaster
                cannot read or access them.
              </span>
            </div>
            <button
              type="button"
              onClick={() => setShowComplaintForm((v) => !v)}
              className="sk-btn-primary !py-1.5 !text-xs"
            >
              <Plus className="size-3.5" />
              Submit Confidential Complaint
            </button>
          </div>

          {showComplaintForm && (
            <form onSubmit={handleSubmitComplaint} className="sk-card space-y-3 p-5">
              <div className="flex items-center justify-between border-b border-[#EBE5DD] pb-2">
                <h2 className="text-sm font-bold text-[#1A1614]">
                  {cmpRecipient === 'bom_chair'
                    ? 'Confidential Escalation to Board of Management Chair'
                    : 'Confidential Escalation to Headmaster'}
                </h2>
                <button type="button" onClick={() => setShowComplaintForm(false)}>
                  <X className="size-4 text-[#706760]" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                    Deliver Confidentially To
                  </label>
                  <select
                    value={cmpRecipient}
                    onChange={(e) => setCmpRecipient(e.target.value as ComplaintRecipient)}
                    className="sk-input w-full text-xs"
                  >
                    <option value="principal">Headmaster / Principal</option>
                    <option value="bom_chair">
                      Board of Management Chair (complaints about the Headmaster)
                    </option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#5C534C]">Category</label>
                  <select
                    value={cmpCategory}
                    onChange={(e) => setCmpCategory(e.target.value as ComplaintCategory)}
                    className="sk-input w-full text-xs"
                  >
                    <option value="workplace_conduct">Workplace Conduct</option>
                    <option value="harassment">Harassment / Bullying</option>
                    <option value="safety">Campus Safety / Child Protection</option>
                    <option value="finance_integrity">Financial Integrity</option>
                    <option value="academic_malpractice">Exam / Academic Malpractice</option>
                    <option value="other">Other Confidential Matter</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  value={cmpSubject}
                  onChange={(e) => setCmpSubject(e.target.value)}
                  placeholder="Subject / Summary"
                  className="sk-input text-xs"
                />
                <input
                  type="date"
                  value={cmpDate}
                  onChange={(e) => setCmpDate(e.target.value)}
                  className="sk-input text-xs"
                />
              </div>
              <textarea
                required
                rows={4}
                minLength={10}
                value={cmpDetails}
                onChange={(e) => setCmpDetails(e.target.value)}
                placeholder="Describe what happened in detail (dates, location, sequence of events)..."
                className="sk-input w-full text-xs"
              />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  value={cmpPeople}
                  onChange={(e) => setCmpPeople(e.target.value)}
                  placeholder="People Involved (comma-separated names/roles)"
                  className="sk-input text-xs"
                />
                <input
                  value={cmpWitnesses}
                  onChange={(e) => setCmpWitnesses(e.target.value)}
                  placeholder="Witnesses (comma-separated names/contacts)"
                  className="sk-input text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#5C534C]">
                  Attach Evidence Files (PDF, PNG, JPG, DOCX, TXT · max 10MB each)
                </label>
                <input
                  type="file"
                  multiple
                  accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,.txt"
                  onChange={(e) => setCmpFiles(Array.from(e.target.files ?? []))}
                  className="sk-input w-full text-xs"
                />
              </div>
              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={submittingComplaint}
                  className="sk-btn-primary !text-xs"
                >
                  {submittingComplaint
                    ? 'Sending...'
                    : cmpRecipient === 'bom_chair'
                      ? 'Escalate to BoM Chair'
                      : 'Escalate to Headmaster'}
                </button>
              </div>
            </form>
          )}

          {loading ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">Loading...</div>
          ) : complaints.length === 0 ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              {isGovernanceReviewer
                ? 'No staff complaints escalated to your inbox yet.'
                : 'You have not submitted any confidential complaints.'}
            </div>
          ) : (
            <div className="space-y-3">
              {complaints.map((c) => {
                const canReviewThis =
                  (isHeadmaster && c.recipient_role === 'principal') ||
                  (isBomChair && c.recipient_role === 'bom_chair')
                return (
                <div key={c.id} className="sk-card space-y-3 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="tabular-nums text-xs font-bold text-[#1A1614]">
                          {c.reference_code}
                        </span>
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[10px] font-semibold text-[#5C534C]">
                          To: {c.recipient_role === 'bom_chair' ? 'BoM Chair' : 'Headmaster'}
                        </span>
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[10px] font-semibold capitalize text-[#5C534C]">
                          {c.category.replace(/_/g, ' ')}
                        </span>
                        <span className="rounded bg-amber-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-amber-800">
                          {c.status.replace('_', ' ')}
                        </span>
                      </div>
                      <h3 className="mt-1 text-sm font-bold text-[#1A1614]">{c.subject}</h3>
                      <p className="text-[11px] text-[#706760]">
                        Submitted by <strong>{c.submitted_by_name}</strong>
                        {c.incident_date ? ` · Incident Date: ${c.incident_date}` : ''}
                      </p>
                    </div>
                    {canReviewThis && (
                      <div className="flex flex-wrap gap-1.5">
                        {(['under_review', 'resolved', 'dismissed'] as ComplaintStatus[]).map(
                          (st) => (
                            <button
                              key={st}
                              type="button"
                              onClick={() => void handleHeadmasterReview(c, st)}
                              className="sk-btn-secondary !px-2.5 !py-1 !text-[11px] capitalize"
                            >
                              {st.replace('_', ' ')}
                            </button>
                          ),
                        )}
                      </div>
                    )}
                  </div>

                  <p className="whitespace-pre-wrap text-xs leading-relaxed text-[#2E2824]">
                    {c.details}
                  </p>

                  <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                    {c.people_involved.length > 0 && (
                      <div className="rounded-lg bg-[#FAF8F5] p-2.5">
                        <p className="text-[10px] font-bold uppercase text-[#8A7F76]">
                          People Involved
                        </p>
                        <p className="mt-0.5 text-[#1A1614]">{c.people_involved.join(', ')}</p>
                      </div>
                    )}
                    {c.witnesses.length > 0 && (
                      <div className="rounded-lg bg-[#FAF8F5] p-2.5">
                        <p className="text-[10px] font-bold uppercase text-[#8A7F76]">Witnesses</p>
                        <p className="mt-0.5 text-[#1A1614]">{c.witnesses.join(', ')}</p>
                      </div>
                    )}
                  </div>

                  {c.evidence_files.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#5C534C]">
                        <Paperclip className="size-3" /> Evidence:
                      </span>
                      {c.evidence_files.map((ev) => (
                        <button
                          key={ev.id}
                          type="button"
                          onClick={() =>
                            void handleDownloadEvidence(c.id, ev.id, ev.original_filename)
                          }
                          className="inline-flex items-center gap-1 rounded-md border border-[#DFD8CE] bg-white px-2.5 py-1 text-[11px] font-medium text-[#1A1614] hover:border-[#EA580C]"
                        >
                          <Download className="size-3 text-[#EA580C]" />
                          {ev.original_filename}
                        </button>
                      ))}
                    </div>
                  )}

                  {c.headmaster_notes && (
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950">
                      <strong>
                        {c.recipient_role === 'bom_chair'
                          ? 'BoM Chair Resolution Note:'
                          : 'Headmaster Resolution Note:'}
                      </strong>{' '}
                      {c.headmaster_notes}
                    </div>
                  )}
                </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: CUSTOMER SUPPORT TICKETS */}
      {tab === 'support' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setShowTicketForm((v) => !v)}
              className="sk-btn-primary !text-xs"
            >
              <Plus className="size-3.5" />
              Open Support Ticket
            </button>
          </div>

          {showTicketForm && (
            <form onSubmit={handleCreateTicket} className="sk-card space-y-3 p-5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <select
                  value={tkCategory}
                  onChange={(e) => setTkCategory(e.target.value as SupportCategory)}
                  className="sk-input text-xs"
                >
                  <option value="fees_billing">Fees &amp; M-Pesa Billing</option>
                  <option value="transport">School Transport &amp; Bus</option>
                  <option value="academics">Academics &amp; Report Cards</option>
                  <option value="boarding_catering">Boarding &amp; Catering</option>
                  <option value="portal_access">Portal Login / Access</option>
                  <option value="general">General Inquiry</option>
                </select>
                <select
                  value={tkPriority}
                  onChange={(e) => setTkPriority(e.target.value as SupportPriority)}
                  className="sk-input text-xs"
                >
                  <option value="low">Low Priority</option>
                  <option value="normal">Normal Priority</option>
                  <option value="high">High Priority</option>
                  <option value="urgent">Urgent</option>
                </select>
                <input
                  required
                  value={tkSubject}
                  onChange={(e) => setTkSubject(e.target.value)}
                  placeholder="Subject"
                  className="sk-input text-xs"
                />
              </div>
              <textarea
                required
                rows={3}
                value={tkDesc}
                onChange={(e) => setTkDesc(e.target.value)}
                placeholder="How can the school office assist you?"
                className="sk-input w-full text-xs"
              />
              <div className="flex justify-end">
                <button type="submit" className="sk-btn-primary !text-xs">
                  Submit Ticket
                </button>
              </div>
            </form>
          )}

          <div className="space-y-3">
            {tickets.length === 0 ? (
              <div className="sk-card p-8 text-center text-sm text-[#706760]">
                No support tickets open yet.
              </div>
            ) : (
              tickets.map((t) => (
                <div key={t.id} className="sk-card space-y-3 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-[#C2410C]">
                          {t.ticket_number}
                        </span>
                        <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[10px] font-semibold uppercase text-[#5C534C]">
                          {t.status.replace('_', ' ')}
                        </span>
                        <span className="text-[11px] capitalize text-[#706760]">
                          {t.priority} · {t.category.replace('_', ' ')}
                        </span>
                      </div>
                      <h3 className="mt-1 text-sm font-bold text-[#1A1614]">{t.subject}</h3>
                      <p className="text-[11px] text-[#706760]">
                        Opened by {t.submitted_by_name} ({t.submitter_role.replace('_', ' ')})
                      </p>
                    </div>
                    {canBroadcastAndManageSupport && (
                      <div className="flex gap-1.5">
                        {(['in_progress', 'resolved', 'closed'] as SupportStatus[]).map((st) => (
                          <button
                            key={st}
                            type="button"
                            onClick={() => void handleTicketStatus(t.id, st)}
                            className="sk-btn-secondary !px-2 !py-1 !text-[11px] capitalize"
                          >
                            {st.replace('_', ' ')}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                  <p className="text-xs text-[#2E2824]">{t.description}</p>

                  {t.messages.length > 0 && (
                    <div className="space-y-1.5 border-l-2 border-[#EBE5DD] pl-3">
                      {t.messages.map((m) => (
                        <div key={m.id} className="rounded-lg bg-[#FAF8F5] px-3 py-2 text-xs">
                          <span className="font-semibold text-[#1A1614]">{m.sender_name}</span>{' '}
                          <span className="text-[10px] capitalize text-[#8A7F76]">
                            ({m.sender_role.replace('_', ' ')})
                          </span>
                          <p className="mt-0.5 text-[#2E2824]">{m.body}</p>
                        </div>
                      ))}
                    </div>
                  )}

                  {t.status !== 'closed' && (
                    <div className="flex gap-2">
                      <input
                        value={replyDrafts[t.id] ?? ''}
                        onChange={(e) =>
                          setReplyDrafts((prev) => ({ ...prev, [t.id]: e.target.value }))
                        }
                        placeholder="Write a reply..."
                        className="sk-input flex-1 !py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => void handleReplyTicket(t.id)}
                        className="sk-btn-secondary !px-3 !py-1.5 !text-xs"
                      >
                        <Send className="size-3.5 text-[#EA580C]" />
                        Reply
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 3: WHATSAPP NOTICES BROADCASTER */}
      {canBroadcastAndManageSupport && tab === 'whatsapp' && (
        <div className="space-y-4">
          <form onSubmit={handleSendBroadcast} className="sk-card space-y-3 p-5">
            <h2 className="text-sm font-bold text-[#1A1614]">
              Broadcast Official WhatsApp &amp; In-App Notice
            </h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <input
                required
                value={bcTitle}
                onChange={(e) => setBcTitle(e.target.value)}
                placeholder="Notice Title (e.g. Mid-Term Break & Fee Reminder)"
                className="sk-input text-xs"
              />
              <select
                value={bcAudience}
                onChange={(e) => setBcAudience(e.target.value as BroadcastAudience)}
                className="sk-input text-xs"
              >
                <option value="all_parents">All Parents / Guardians</option>
                <option value="stream_parents">Parents in Specific Stream</option>
                <option value="all_staff">All Teaching &amp; Non-Teaching Staff</option>
                <option value="teaching_staff">Teaching Staff Only</option>
                <option value="non_teaching_staff">Non-Teaching Staff Only</option>
              </select>
              <select
                value={bcCategory}
                onChange={(e) => setBcCategory(e.target.value)}
                className="sk-input text-xs"
              >
                <option value="general">General Announcement / Event</option>
                <option value="fee_receipt">Fee Reminder / Bursar Notice</option>
                <option value="attendance_alert">Attendance / Reporting Notice</option>
              </select>
            </div>
            {bcAudience === 'stream_parents' && (
              <select
                required
                value={bcStreamId}
                onChange={(e) => setBcStreamId(e.target.value)}
                className="sk-input text-xs"
              >
                <option value="">Select target stream...</option>
                {allStreams.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            )}
            <textarea
              required
              rows={3}
              value={bcBody}
              onChange={(e) => setBcBody(e.target.value)}
              placeholder="Write your WhatsApp notice message..."
              className="sk-input w-full text-xs"
            />
            <div className="flex justify-end">
              <button type="submit" disabled={sendingBroadcast} className="sk-btn-primary !text-xs">
                <Send className="size-3.5" />
                {sendingBroadcast ? 'Dispatching...' : 'Send WhatsApp Broadcast'}
              </button>
            </div>
          </form>

          <div className="sk-card divide-y divide-[#F2ECE5]">
            {broadcasts.length === 0 ? (
              <div className="p-8 text-center text-sm text-[#706760]">
                No WhatsApp broadcasts sent yet.
              </div>
            ) : (
              broadcasts.map((b) => (
                <div key={b.id} className="space-y-1 p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-[#1A1614]">{b.title}</span>
                    <span className="font-mono text-[11px] font-semibold text-emerald-700">
                      {b.delivered_count}/{b.recipient_count} WhatsApp delivered
                    </span>
                  </div>
                  <p className="text-[#4A423C]">{b.message_body}</p>
                  <p className="text-[11px] text-[#8A7F76]">
                    Audience: <span className="capitalize">{b.audience.replace(/_/g, ' ')}</span> ·
                    Sent by {b.sent_by_name ?? 'Leadership'}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
