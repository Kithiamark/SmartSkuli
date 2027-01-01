import {
  CalendarDays,
  CheckCircle2,
  MapPin,
  Package,
  Plus,
  RotateCcw,
  Trophy,
  UserPlus,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  CoCurricularEventOut,
  CompetitionLevel,
  EventCategory,
  KitCategory,
  SportsKitIssueOut,
  SportsKitItemOut,
  StudentListItem,
} from '../../lib/types'

type TabKey = 'events' | 'kits'

const LEVEL_BADGE: Record<CompetitionLevel, string> = {
  school: 'bg-stone-100 text-[#5C534C]',
  sub_county: 'bg-sky-50 text-sky-700',
  county: 'bg-amber-50 text-amber-800',
  regional: 'bg-violet-50 text-violet-700',
  national: 'bg-[#FFF4EC] text-[#C2410C]',
  feasssa: 'bg-emerald-50 text-emerald-800',
}

export function CocurricularPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const canManage =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'senior_teacher' ||
    activeMembership?.role === 'teacher' ||
    (activeMembership?.role === 'non_teaching_staff' &&
      activeMembership?.department === 'inventory')

  const [tab, setTab] = useState<TabKey>('events')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [events, setEvents] = useState<CoCurricularEventOut[]>([])
  const [kits, setKits] = useState<SportsKitItemOut[]>([])
  const [issues, setIssues] = useState<SportsKitIssueOut[]>([])
  const [students, setStudents] = useState<StudentListItem[]>([])

  // New Event Form
  const [showEventForm, setShowEventForm] = useState(false)
  const [evTitle, setEvTitle] = useState('')
  const [evCategory, setEvCategory] = useState<EventCategory>('sports')
  const [evSport, setEvSport] = useState('')
  const [evLevel, setEvLevel] = useState<CompetitionLevel>('sub_county')
  const [evDate, setEvDate] = useState('')
  const [evVenue, setEvVenue] = useState('')
  const [evCoach, setEvCoach] = useState('')

  // Add Participant state
  const [addingToEventId, setAddingToEventId] = useState<string | null>(null)
  const [partStudentId, setPartStudentId] = useState('')
  const [partRole, setPartRole] = useState('')

  // New Sports Kit Form
  const [showKitForm, setShowKitForm] = useState(false)
  const [kitCode, setKitCode] = useState('')
  const [kitName, setKitName] = useState('')
  const [kitCategory, setKitCategory] = useState<KitCategory>('jersey_uniform')
  const [kitSport, setKitSport] = useState('')
  const [kitQty, setKitQty] = useState('22')
  const [kitLocation, setKitLocation] = useState('Games Store Room')

  // Issue Kit Form
  const [showIssueForm, setShowIssueForm] = useState(false)
  const [issKitId, setIssKitId] = useState('')
  const [issStudentId, setIssStudentId] = useState('')
  const [issLabel, setIssLabel] = useState('')
  const [issQty, setIssQty] = useState('1')
  const [issReturnDate, setIssReturnDate] = useState('')

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const evData = await apiRequest<CoCurricularEventOut[]>('/api/v1/cocurricular/events', {
        requireSchool: true,
      })
      setEvents(evData)
      if (canManage) {
        const [kitData, issueData, studentData] = await Promise.all([
          apiRequest<SportsKitItemOut[]>('/api/v1/cocurricular/kits', { requireSchool: true }),
          apiRequest<SportsKitIssueOut[]>('/api/v1/cocurricular/kit-issues', {
            requireSchool: true,
          }),
          apiRequest<StudentListItem[]>('/api/v1/students', { requireSchool: true }).catch(
            () => [],
          ),
        ])
        setKits(kitData)
        setIssues(issueData)
        setStudents(studentData)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load co-curricular activities')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId, canManage])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  async function handleCreateEvent(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await apiRequest('/api/v1/cocurricular/events', {
        method: 'POST',
        requireSchool: true,
        body: {
          title: evTitle.trim(),
          category: evCategory,
          sport_or_club: evSport.trim() || null,
          competition_level: evLevel,
          event_date: evDate,
          venue: evVenue.trim() || null,
          patron_or_coach: evCoach.trim() || null,
        },
      })
      setShowEventForm(false)
      setEvTitle('')
      setEvSport('')
      setEvVenue('')
      setNotice('Event added to school games & co-curricular calendar.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create event')
    }
  }

  async function handleAddParticipant(e: React.FormEvent) {
    e.preventDefault()
    if (!addingToEventId || !partStudentId) return
    setError(null)
    try {
      await apiRequest(`/api/v1/cocurricular/events/${addingToEventId}/participants`, {
        method: 'POST',
        requireSchool: true,
        body: {
          student_id: partStudentId,
          role_or_position: partRole.trim() || null,
        },
      })
      setPartStudentId('')
      setPartRole('')
      setAddingToEventId(null)
      setNotice('Learner registered on squad / event participant list.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add participant')
    }
  }

  async function handleCreateKit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await apiRequest('/api/v1/cocurricular/kits', {
        method: 'POST',
        requireSchool: true,
        body: {
          item_code: kitCode.trim().toUpperCase(),
          name: kitName.trim(),
          category: kitCategory,
          sport_name: kitSport.trim() || null,
          total_quantity: Number(kitQty),
          storage_location: kitLocation.trim() || null,
        },
      })
      setShowKitForm(false)
      setKitCode('')
      setKitName('')
      setNotice('Sports kit added to inventory.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add sports kit')
    }
  }

  async function handleIssueKit(e: React.FormEvent) {
    e.preventDefault()
    if (!issKitId) return
    setError(null)
    try {
      await apiRequest('/api/v1/cocurricular/kit-issues', {
        method: 'POST',
        requireSchool: true,
        body: {
          kit_item_id: issKitId,
          student_id: issStudentId || null,
          issued_to_label: issLabel.trim() || null,
          quantity_issued: Number(issQty),
          expected_return_date: issReturnDate || null,
        },
      })
      setShowIssueForm(false)
      setIssStudentId('')
      setIssLabel('')
      setNotice('Sports kit issued and available stock updated.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to issue sports kit')
    }
  }

  async function handleReturnKit(issue: SportsKitIssueOut) {
    const outstanding = issue.quantity_issued - issue.quantity_returned
    const qtyStr = window.prompt(
      `How many unit(s) of "${issue.kit_item_name}" are being returned? (Max ${outstanding})`,
      String(outstanding),
    )
    if (!qtyStr) return
    const qty = Number(qtyStr)
    if (!qty || qty < 1) return
    try {
      await apiRequest(`/api/v1/cocurricular/kit-issues/${issue.id}/return`, {
        method: 'PATCH',
        requireSchool: true,
        body: { quantity_returned: qty, return_condition: 'good' },
      })
      setNotice(`Returned ${qty} unit(s) of ${issue.kit_item_name} to store.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to return kit')
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            KSSSA Fixtures &amp; Equipment Store
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            Games, Sports Kits &amp; Co-Curricular
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            Organize sports tournaments, music/drama festivals, student squads with KEMIS IDs, and
            track sports kit check-out and post-tournament returns.
          </p>
        </div>

        {canManage && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                setTab('events')
                setShowEventForm(true)
              }}
              className="sk-btn-primary !text-xs"
            >
              <Plus className="size-3.5" />
              New Event / Fixture
            </button>
          </div>
        )}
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
      <div className="inline-flex rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
        <button
          type="button"
          onClick={() => setTab('events')}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
            tab === 'events'
              ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
              : 'text-[#706760]'
          }`}
        >
          <Trophy className="size-3.5 text-[#EA580C]" />
          Games &amp; Events Calendar ({events.length})
        </button>
        {canManage && (
          <button
            type="button"
            onClick={() => setTab('kits')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'kits'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Package className="size-3.5 text-[#EA580C]" />
            Sports Kits &amp; Issue Ledger ({kits.length})
          </button>
        )}
      </div>

      {/* TAB 1: GAMES & CO-CURRICULAR CALENDAR */}
      {tab === 'events' && (
        <div className="space-y-4">
          {canManage && showEventForm && (
            <form onSubmit={handleCreateEvent} className="sk-card space-y-3 p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-[#1A1614]">
                  Schedule Sports Fixture / Co-Curricular Event
                </h2>
                <button type="button" onClick={() => setShowEventForm(false)}>
                  <X className="size-4 text-[#706760]" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input
                  required
                  value={evTitle}
                  onChange={(e) => setEvTitle(e.target.value)}
                  placeholder="e.g. Sub-County KSSSA Football Finals"
                  className="sk-input text-xs sm:col-span-2"
                />
                <select
                  value={evCategory}
                  onChange={(e) => setEvCategory(e.target.value as EventCategory)}
                  className="sk-input text-xs"
                >
                  <option value="sports">Sports &amp; Athletics</option>
                  <option value="music_drama">Music &amp; Drama Festivals</option>
                  <option value="clubs_societies">Clubs &amp; Societies</option>
                  <option value="science_congress">Science &amp; Engineering Fair</option>
                  <option value="scouting">Scouting / St. John</option>
                  <option value="other">Other</option>
                </select>
                <input
                  value={evSport}
                  onChange={(e) => setEvSport(e.target.value)}
                  placeholder="Sport / Club (e.g. Football, Choir)"
                  className="sk-input text-xs"
                />
                <select
                  value={evLevel}
                  onChange={(e) => setEvLevel(e.target.value as CompetitionLevel)}
                  className="sk-input text-xs"
                >
                  <option value="school">Inter-House / School Level</option>
                  <option value="sub_county">KSSSA Sub-County</option>
                  <option value="county">KSSSA County</option>
                  <option value="regional">KSSSA Regional</option>
                  <option value="national">KSSSA National</option>
                  <option value="feasssa">FEASSSA East Africa</option>
                </select>
                <input
                  required
                  type="date"
                  value={evDate}
                  onChange={(e) => setEvDate(e.target.value)}
                  className="sk-input text-xs"
                />
                <input
                  value={evVenue}
                  onChange={(e) => setEvVenue(e.target.value)}
                  placeholder="Venue (e.g. Nyayo Stadium / School Field)"
                  className="sk-input text-xs sm:col-span-2"
                />
                <input
                  value={evCoach}
                  onChange={(e) => setEvCoach(e.target.value)}
                  placeholder="Coach / Patron Name"
                  className="sk-input text-xs"
                />
              </div>
              <div className="flex justify-end">
                <button type="submit" className="sk-btn-primary !text-xs">
                  Save Event
                </button>
              </div>
            </form>
          )}

          {loading ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">Loading events...</div>
          ) : events.length === 0 ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              No games or co-curricular events scheduled yet.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {events.map((ev) => (
                <div key={ev.id} className="sk-card space-y-3 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                            LEVEL_BADGE[ev.competition_level]
                          }`}
                        >
                          {ev.competition_level.replace('_', ' ')}
                        </span>
                        {ev.sport_or_club && (
                          <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[10px] font-semibold text-[#5C534C]">
                            {ev.sport_or_club}
                          </span>
                        )}
                      </div>
                      <h3 className="mt-1.5 text-sm font-bold text-[#1A1614]">{ev.title}</h3>
                      <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#706760]">
                        <span className="inline-flex items-center gap-1 font-mono">
                          <CalendarDays className="size-3 text-[#EA580C]" />
                          {ev.event_date}
                        </span>
                        {ev.venue && (
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="size-3" />
                            {ev.venue}
                          </span>
                        )}
                      </p>
                    </div>
                  </div>

                  {/* Squad / Participants */}
                  <div className="border-t border-[#F2ECE5] pt-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-semibold uppercase text-[#8A7F76]">
                        Squad / Participants ({ev.participants.length})
                      </span>
                      {canManage && (
                        <button
                          type="button"
                          onClick={() => setAddingToEventId(ev.id)}
                          className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#EA580C] hover:underline"
                        >
                          <UserPlus className="size-3" />
                          Add Learner
                        </button>
                      )}
                    </div>

                    {addingToEventId === ev.id && (
                      <form onSubmit={handleAddParticipant} className="mt-2 flex flex-wrap gap-1.5">
                        <select
                          required
                          value={partStudentId}
                          onChange={(e) => setPartStudentId(e.target.value)}
                          className="sk-input flex-1 !py-1 text-xs"
                        >
                          <option value="">Select student...</option>
                          {students.map((st) => (
                            <option key={st.id} value={st.id}>
                              {st.admission_number} · {st.full_name}
                            </option>
                          ))}
                        </select>
                        <input
                          value={partRole}
                          onChange={(e) => setPartRole(e.target.value)}
                          placeholder="Role / Position"
                          className="sk-input w-32 !py-1 text-xs"
                        />
                        <button type="submit" className="sk-btn-primary !px-2.5 !py-1 !text-xs">
                          Add
                        </button>
                      </form>
                    )}

                    {ev.participants.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {ev.participants.map((p) => (
                          <span
                            key={p.id}
                            className="rounded-full border border-[#E6DFD6] bg-[#FAF8F5] px-2.5 py-0.5 text-[11px] text-[#2E2824]"
                          >
                            <strong>{p.student_name}</strong>
                            {p.role_or_position ? ` · ${p.role_or_position}` : ''}
                            {p.nemis_upi ? ` (${p.nemis_upi})` : ''}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: SPORTS KITS & ISSUE LEDGER */}
      {canManage && tab === 'kits' && (
        <div className="space-y-4">
          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowKitForm((v) => !v)}
              className="sk-btn-secondary !text-xs"
            >
              <Plus className="size-3.5 text-[#EA580C]" />
              Add Sports Kit
            </button>
            <button
              type="button"
              onClick={() => setShowIssueForm((v) => !v)}
              className="sk-btn-primary !text-xs"
            >
              <Package className="size-3.5" />
              Issue Kit to Team / Learner
            </button>
          </div>

          {showKitForm && (
            <form onSubmit={handleCreateKit} className="sk-card space-y-3 p-4">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <input
                  required
                  value={kitCode}
                  onChange={(e) => setKitCode(e.target.value)}
                  placeholder="Code (e.g. FB-J01)"
                  className="sk-input font-mono text-xs uppercase"
                />
                <input
                  required
                  value={kitName}
                  onChange={(e) => setKitName(e.target.value)}
                  placeholder="Item Name (e.g. Senior Football Jerseys)"
                  className="sk-input text-xs sm:col-span-2"
                />
                <select
                  value={kitCategory}
                  onChange={(e) => setKitCategory(e.target.value as KitCategory)}
                  className="sk-input text-xs"
                >
                  <option value="jersey_uniform">Jersey / Uniform</option>
                  <option value="ball">Match / Training Ball</option>
                  <option value="footwear">Footwear / Spikes</option>
                  <option value="protective_gear">Protective Gear</option>
                  <option value="equipment">Equipment / Nets / Hurdles</option>
                  <option value="other">Other</option>
                </select>
                <input
                  value={kitSport}
                  onChange={(e) => setKitSport(e.target.value)}
                  placeholder="Sport (e.g. Football)"
                  className="sk-input text-xs"
                />
                <input
                  required
                  type="number"
                  min={1}
                  value={kitQty}
                  onChange={(e) => setKitQty(e.target.value)}
                  placeholder="Total Quantity"
                  className="sk-input font-mono text-xs"
                />
              </div>
              <div className="flex justify-between gap-2">
                <input
                  value={kitLocation}
                  onChange={(e) => setKitLocation(e.target.value)}
                  placeholder="Storage Location"
                  className="sk-input w-64 text-xs"
                />
                <button type="submit" className="sk-btn-primary !text-xs">
                  Save Kit Item
                </button>
              </div>
            </form>
          )}

          {showIssueForm && (
            <form onSubmit={handleIssueKit} className="sk-card space-y-3 p-4">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                <select
                  required
                  value={issKitId}
                  onChange={(e) => setIssKitId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">Select kit item...</option>
                  {kits.map((k) => (
                    <option key={k.id} value={k.id}>
                      {k.item_code} · {k.name} ({k.available_quantity} avail)
                    </option>
                  ))}
                </select>
                <select
                  value={issStudentId}
                  onChange={(e) => setIssStudentId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">Assign to Student (or type Team below)</option>
                  {students.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.admission_number} · {st.full_name}
                    </option>
                  ))}
                </select>
                <input
                  value={issLabel}
                  onChange={(e) => setIssLabel(e.target.value)}
                  placeholder="Team / Coach Name (if team issue)"
                  className="sk-input text-xs"
                />
                <div className="grid grid-cols-2 gap-1.5">
                  <input
                    required
                    type="number"
                    min={1}
                    value={issQty}
                    onChange={(e) => setIssQty(e.target.value)}
                    placeholder="Qty"
                    className="sk-input font-mono text-xs"
                  />
                  <input
                    type="date"
                    value={issReturnDate}
                    onChange={(e) => setIssReturnDate(e.target.value)}
                    className="sk-input text-xs"
                  />
                </div>
              </div>
              <div className="flex justify-end">
                <button type="submit" className="sk-btn-primary !text-xs">
                  Check-Out Kit
                </button>
              </div>
            </form>
          )}

          {/* Sports Kits Table */}
          <div className="sk-card overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                <tr>
                  <th className="px-4 py-3 font-semibold">Code / Item</th>
                  <th className="px-4 py-3 font-semibold">Sport &amp; Store</th>
                  <th className="px-4 py-3 text-center font-semibold">Available / Total</th>
                  <th className="px-4 py-3 text-center font-semibold">Issued Out</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F2ECE5]">
                {kits.map((k) => (
                  <tr key={k.id}>
                    <td className="px-4 py-3">
                      <span className="mr-2 font-mono font-bold text-[#C2410C]">{k.item_code}</span>
                      <span className="font-semibold text-[#1A1614]">{k.name}</span>
                    </td>
                    <td className="px-4 py-3 text-[#5C534C]">
                      {k.sport_name ?? 'General'} · {k.storage_location ?? 'Games Store'}
                    </td>
                    <td className="px-4 py-3 text-center font-mono font-bold text-emerald-700">
                      {k.available_quantity} / {k.total_quantity}
                    </td>
                    <td className="px-4 py-3 text-center font-mono font-semibold text-[#C2410C]">
                      {k.issued_quantity}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Issued Kits Ledger */}
          {issues.length > 0 && (
            <div className="sk-card overflow-hidden">
              <div className="border-b border-[#EBE5DD] bg-[#FAF8F5] px-4 py-2.5 text-xs font-bold text-[#5C534C]">
                Kit Check-Out &amp; Return Ledger
              </div>
              <div className="divide-y divide-[#F2ECE5]">
                {issues.map((iss) => (
                  <div
                    key={iss.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-[#1A1614]">
                        {iss.kit_item_code} · {iss.kit_item_name}{' '}
                        <span className="font-mono text-[#C2410C]">
                          ({iss.quantity_returned}/{iss.quantity_issued} returned)
                        </span>
                      </p>
                      <p className="text-[11px] text-[#706760]">
                        Issued to <strong>{iss.issued_to_label}</strong> on {iss.issued_date}
                        {iss.expected_return_date ? ` · Due ${iss.expected_return_date}` : ''}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-[#F7F4F0] px-2 py-0.5 text-[10px] font-semibold uppercase text-[#5C534C]">
                        {iss.status.replace('_', ' ')}
                      </span>
                      {(iss.status === 'issued' || iss.status === 'partially_returned') && (
                        <button
                          type="button"
                          onClick={() => void handleReturnKit(iss)}
                          className="sk-btn-secondary !px-2.5 !py-1 !text-[11px]"
                        >
                          <RotateCcw className="size-3 text-emerald-700" />
                          Record Return
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
