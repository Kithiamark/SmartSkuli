import {
  Bus,
  CheckCircle2,
  MapPin,
  Phone,
  Plus,
  Trash2,
  Users,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { useAuth } from '../../app/AuthContext'
import { apiRequest } from '../../lib/api'
import type {
  StudentListItem,
  StudentTransportOut,
  TransportRouteOut,
  TransportTripMode,
} from '../../lib/types'
import { DropOffMap } from './DropOffMap'

type TabKey = 'map_routes' | 'manifest'

const ROUTE_COLORS = ['#EA580C', '#0284C7', '#16A34A', '#9333EA', '#D97706', '#DC2626']

export function TransportPage() {
  const { user, activeMembership, activeSchoolId } = useAuth()
  const isGuardian = activeMembership?.role === 'guardian'
  const canManageTransport =
    Boolean(user?.is_platform_admin) ||
    activeMembership?.role === 'school_admin' ||
    activeMembership?.role === 'principal' ||
    activeMembership?.role === 'bursar' ||
    (activeMembership?.role === 'non_teaching_staff' &&
      activeMembership?.department === 'transport')

  const [tab, setTab] = useState<TabKey>('map_routes')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [routes, setRoutes] = useState<TransportRouteOut[]>([])
  const [assignments, setAssignments] = useState<StudentTransportOut[]>([])
  const [students, setStudents] = useState<StudentListItem[]>([])
  const [selectedRouteId, setSelectedRouteId] = useState('')

  // New Route Form
  const [showRouteForm, setShowRouteForm] = useState(false)
  const [rtName, setRtName] = useState('')
  const [rtCode, setRtCode] = useState('')
  const [rtZone, setRtZone] = useState('')
  const [rtReg, setRtReg] = useState('')
  const [rtDriver, setRtDriver] = useState('')
  const [rtPhone, setRtPhone] = useState('')
  const [rtTwoWay, setRtTwoWay] = useState(12000)
  const [rtOneWay, setRtOneWay] = useState(7500)
  const [rtColor, setRtColor] = useState('#EA580C')
  const [savingRoute, setSavingRoute] = useState(false)

  // New Stop Form (with map click-to-pick)
  const [stopRouteId, setStopRouteId] = useState('')
  const [stopName, setStopName] = useState('')
  const [stopLandmark, setStopLandmark] = useState('')
  const [stopOrder, setStopOrder] = useState(1)
  const [stopLat, setStopLat] = useState('-1.2921')
  const [stopLng, setStopLng] = useState('36.8219')
  const [stopPickup, setStopPickup] = useState('06:30')
  const [stopDropoff, setStopDropoff] = useState('16:45')
  const [stopFeeOverride, setStopFeeOverride] = useState('')
  const [savingStop, setSavingStop] = useState(false)

  // Assign Student Form
  const [showAssignForm, setShowAssignForm] = useState(false)
  const [assignStudentId, setAssignStudentId] = useState('')
  const [assignRouteId, setAssignRouteId] = useState('')
  const [assignStopId, setAssignStopId] = useState('')
  const [assignMode, setAssignMode] = useState<TransportTripMode>('two_way')
  const [assignNotes, setAssignNotes] = useState('')
  const [savingAssign, setSavingAssign] = useState(false)

  const loadAll = useCallback(async () => {
    if (!activeSchoolId) return
    setLoading(true)
    setError(null)
    try {
      const [routeData, assignData, studentData] = await Promise.all([
        apiRequest<TransportRouteOut[]>('/api/v1/transport/routes', { requireSchool: true }),
        apiRequest<StudentTransportOut[]>('/api/v1/transport/assignments', { requireSchool: true }),
        canManageTransport
          ? apiRequest<StudentListItem[]>('/api/v1/students', { requireSchool: true }).catch(
              () => [],
            )
          : Promise.resolve([]),
      ])
      setRoutes(routeData)
      setAssignments(assignData)
      setStudents(studentData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load transport data')
    } finally {
      setLoading(false)
    }
  }, [activeSchoolId, canManageTransport])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const selectedAssignRoute = useMemo(
    () => routes.find((r) => r.id === assignRouteId) ?? null,
    [routes, assignRouteId],
  )

  const pickedCoords = useMemo(() => {
    if (!stopRouteId) return null
    const lat = Number(stopLat)
    const lng = Number(stopLng)
    if (Number.isNaN(lat) || Number.isNaN(lng)) return null
    return { lat, lng }
  }, [stopRouteId, stopLat, stopLng])

  async function handleCreateRoute(e: React.FormEvent) {
    e.preventDefault()
    setSavingRoute(true)
    setError(null)
    try {
      await apiRequest<TransportRouteOut>('/api/v1/transport/routes', {
        method: 'POST',
        requireSchool: true,
        body: {
          name: rtName.trim(),
          code: rtCode.trim().toUpperCase(),
          zone_label: rtZone.trim() || null,
          vehicle_reg: rtReg.trim() || null,
          driver_name: rtDriver.trim() || null,
          driver_phone: rtPhone.trim() || null,
          termly_fee_two_way: rtTwoWay,
          termly_fee_one_way: rtOneWay,
          color_hex: rtColor,
        },
      })
      setShowRouteForm(false)
      setRtName('')
      setRtCode('')
      setRtZone('')
      setRtReg('')
      setRtDriver('')
      setRtPhone('')
      setNotice('Transport route created.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create transport route')
    } finally {
      setSavingRoute(false)
    }
  }

  async function handleAddStop(e: React.FormEvent) {
    e.preventDefault()
    if (!stopRouteId) return
    setSavingStop(true)
    setError(null)
    try {
      await apiRequest(`/api/v1/transport/routes/${stopRouteId}/stops`, {
        method: 'POST',
        requireSchool: true,
        body: {
          name: stopName.trim(),
          landmark: stopLandmark.trim() || null,
          stop_order: stopOrder,
          latitude: Number(stopLat),
          longitude: Number(stopLng),
          pickup_time: stopPickup.trim() || null,
          dropoff_time: stopDropoff.trim() || null,
          zone_fee_override: stopFeeOverride ? Number(stopFeeOverride) : null,
        },
      })
      setStopName('')
      setStopLandmark('')
      setStopOrder((o) => o + 1)
      setStopFeeOverride('')
      setNotice('Drop-off stop pinned to route map.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add drop-off stop')
    } finally {
      setSavingStop(false)
    }
  }

  async function handleDeleteStop(stopId: string) {
    if (!window.confirm('Remove this drop-off stop from the route?')) return
    try {
      await apiRequest(`/api/v1/transport/stops/${stopId}`, {
        method: 'DELETE',
        requireSchool: true,
      })
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove stop')
    }
  }

  async function handleAssignStudent(e: React.FormEvent) {
    e.preventDefault()
    if (!assignStudentId || !assignRouteId) return
    setSavingAssign(true)
    setError(null)
    try {
      await apiRequest('/api/v1/transport/assignments', {
        method: 'PUT',
        requireSchool: true,
        body: {
          student_id: assignStudentId,
          route_id: assignRouteId,
          stop_id: assignStopId || null,
          trip_mode: assignMode,
          pickup_notes: assignNotes.trim() || null,
        },
      })
      setShowAssignForm(false)
      setAssignStudentId('')
      setAssignStopId('')
      setAssignNotes('')
      setNotice('Learner assigned to bus route — fee will auto-sync on next term invoice.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to assign student transport')
    } finally {
      setSavingAssign(false)
    }
  }

  async function handleRemoveAssignment(id: string) {
    if (!window.confirm('Remove this student from school transport?')) return
    try {
      await apiRequest(`/api/v1/transport/assignments/${id}`, {
        method: 'DELETE',
        requireSchool: true,
      })
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove assignment')
    }
  }

  const totalStops = useMemo(
    () => routes.reduce((acc, r) => acc + r.stops.length, 0),
    [routes],
  )

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#EBE5DD] pb-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#C2410C]">
            {isGuardian ? 'Parent Transport Tracker' : 'Fleet Logistics & Zone Billing'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#1A1614]">
            School Transport &amp; Drop-Off Maps
          </h1>
          <p className="mt-1 text-sm text-[#706760]">
            {isGuardian
              ? 'Inspect school bus routes, your child’s exact pick-up/drop-off point on the live map, and driver contact details.'
              : 'Manage bus routes, pin geo-located drop-off stops on OpenStreetMap, and tie route zone fees directly into Bursar billing.'}
          </p>
        </div>

        {canManageTransport && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowRouteForm((v) => !v)}
              className="sk-btn-secondary !text-xs"
            >
              <Plus className="size-3.5 text-[#EA580C]" />
              New Route
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('manifest')
                setShowAssignForm(true)
              }}
              className="sk-btn-primary !text-xs"
            >
              <Users className="size-3.5" />
              Assign Learner
            </button>
          </div>
        )}
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <div className="sk-card p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            Active Bus Routes
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#1A1614]">{routes.length}</p>
        </div>
        <div className="sk-card p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            Mapped Drop-Off Points
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#C2410C]">{totalStops}</p>
        </div>
        <div className="sk-card col-span-2 p-4 sm:col-span-1">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
            {isGuardian ? 'My Children on Bus' : 'Learners Enrolled'}
          </p>
          <p className="mt-1 font-mono text-2xl font-bold text-[#1A1614]">{assignments.length}</p>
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

      {/* New Route Form */}
      {canManageTransport && showRouteForm && (
        <form onSubmit={handleCreateRoute} className="sk-card space-y-3 p-5">
          <div className="flex items-center justify-between border-b border-[#EBE5DD] pb-2">
            <h2 className="text-sm font-bold text-[#1A1614]">Create School Transport Route</h2>
            <button type="button" onClick={() => setShowRouteForm(false)}>
              <X className="size-4 text-[#706760]" />
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              required
              value={rtName}
              onChange={(e) => setRtName(e.target.value)}
              placeholder="Route Name (e.g. Karen – Lang'ata)"
              className="sk-input text-xs sm:col-span-2"
            />
            <input
              required
              value={rtCode}
              onChange={(e) => setRtCode(e.target.value)}
              placeholder="Code (e.g. RT-A)"
              className="sk-input font-mono text-xs uppercase"
            />
            <input
              value={rtZone}
              onChange={(e) => setRtZone(e.target.value)}
              placeholder="Zone (e.g. Zone 1)"
              className="sk-input text-xs"
            />
            <input
              value={rtReg}
              onChange={(e) => setRtReg(e.target.value)}
              placeholder="Bus Reg (e.g. KDL 402B)"
              className="sk-input font-mono text-xs uppercase"
            />
            <input
              value={rtDriver}
              onChange={(e) => setRtDriver(e.target.value)}
              placeholder="Driver Full Name"
              className="sk-input text-xs"
            />
            <input
              value={rtPhone}
              onChange={(e) => setRtPhone(e.target.value)}
              placeholder="Driver Phone (+2547...)"
              className="sk-input font-mono text-xs"
            />
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#5C534C]">
                Termly Fee (Two-Way KES)
              </label>
              <input
                type="number"
                min={0}
                value={rtTwoWay}
                onChange={(e) => setRtTwoWay(Number(e.target.value))}
                className="sk-input w-full font-mono text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#5C534C]">
                Termly Fee (One-Way KES)
              </label>
              <input
                type="number"
                min={0}
                value={rtOneWay}
                onChange={(e) => setRtOneWay(Number(e.target.value))}
                className="sk-input w-full font-mono text-xs"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex items-center gap-1.5 text-xs text-[#5C534C]">
              <span>Route Color:</span>
              {ROUTE_COLORS.map((hex) => (
                <button
                  key={hex}
                  type="button"
                  onClick={() => setRtColor(hex)}
                  style={{ backgroundColor: hex }}
                  className={`size-5 rounded-full border-2 ${
                    rtColor === hex ? 'border-[#1A1614] scale-110' : 'border-white'
                  }`}
                />
              ))}
            </div>
            <button type="submit" disabled={savingRoute} className="sk-btn-primary !text-xs">
              {savingRoute ? 'Saving...' : 'Save Route'}
            </button>
          </div>
        </form>
      )}

      {/* Tabs + Route Filter */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-[#E6DFD6] bg-[#FAF8F5] p-1">
          <button
            type="button"
            onClick={() => setTab('map_routes')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'map_routes'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <MapPin className="size-3.5 text-[#EA580C]" />
            Interactive Drop-Off Map &amp; Routes
          </button>
          <button
            type="button"
            onClick={() => setTab('manifest')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'manifest'
                ? 'bg-white text-[#1A1614] shadow-xs ring-1 ring-[#E6DFD6]'
                : 'text-[#706760]'
            }`}
          >
            <Bus className="size-3.5 text-[#EA580C]" />
            {isGuardian ? 'My Children’s Drop-Off Info' : `Bus Manifest (${assignments.length})`}
          </button>
        </div>

        <select
          value={selectedRouteId}
          onChange={(e) => setSelectedRouteId(e.target.value)}
          className="sk-input !py-1.5 text-xs"
        >
          <option value="">All Routes on Map</option>
          {routes.map((r) => (
            <option key={r.id} value={r.id}>
              {r.code} · {r.name}
            </option>
          ))}
        </select>
      </div>

      {/* TAB 1: INTERACTIVE DROP-OFF MAP & ROUTES */}
      {tab === 'map_routes' && (
        <div className="space-y-4">
          <DropOffMap
            routes={routes}
            selectedRouteId={selectedRouteId}
            highlightedAssignments={isGuardian ? assignments : []}
            pickMode={Boolean(stopRouteId)}
            pickedCoords={pickedCoords}
            onMapPick={(lat, lng) => {
              setStopLat(String(lat))
              setStopLng(String(lng))
            }}
          />

          {/* Pin a new drop-off stop panel */}
          {canManageTransport && stopRouteId && (
            <form onSubmit={handleAddStop} className="sk-card space-y-3 border-[#EA580C]/40 p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-[#C2410C]">
                  Add Drop-Off Stop (click map above to auto-fill Lat / Lng)
                </h3>
                <button
                  type="button"
                  onClick={() => setStopRouteId('')}
                  className="text-xs text-[#706760] hover:text-[#1A1614]"
                >
                  Close
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                <input
                  required
                  value={stopName}
                  onChange={(e) => setStopName(e.target.value)}
                  placeholder="Stop Name (e.g. Galleria Mall)"
                  className="sk-input text-xs sm:col-span-2"
                />
                <input
                  value={stopLandmark}
                  onChange={(e) => setStopLandmark(e.target.value)}
                  placeholder="Landmark / Estate Gate"
                  className="sk-input text-xs"
                />
                <input
                  type="number"
                  min={1}
                  value={stopOrder}
                  onChange={(e) => setStopOrder(Number(e.target.value))}
                  placeholder="Stop #"
                  className="sk-input font-mono text-xs"
                />
                <input
                  required
                  value={stopLat}
                  onChange={(e) => setStopLat(e.target.value)}
                  placeholder="Latitude"
                  className="sk-input font-mono text-xs"
                />
                <input
                  required
                  value={stopLng}
                  onChange={(e) => setStopLng(e.target.value)}
                  placeholder="Longitude"
                  className="sk-input font-mono text-xs"
                />
                <input
                  value={stopPickup}
                  onChange={(e) => setStopPickup(e.target.value)}
                  placeholder="Pick-up (06:30)"
                  className="sk-input font-mono text-xs"
                />
                <input
                  value={stopDropoff}
                  onChange={(e) => setStopDropoff(e.target.value)}
                  placeholder="Drop-off (16:45)"
                  className="sk-input font-mono text-xs"
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <input
                  type="number"
                  min={0}
                  value={stopFeeOverride}
                  onChange={(e) => setStopFeeOverride(e.target.value)}
                  placeholder="Optional Zone Fee Override (KES)"
                  className="sk-input w-56 font-mono text-xs"
                />
                <button type="submit" disabled={savingStop} className="sk-btn-primary !text-xs">
                  {savingStop ? 'Pinning...' : 'Pin Drop-Off Stop'}
                </button>
              </div>
            </form>
          )}

          {/* Route Cards */}
          {loading ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              Loading transport routes...
            </div>
          ) : routes.length === 0 ? (
            <div className="sk-card p-8 text-center text-sm text-[#706760]">
              No transport routes configured yet.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {routes.map((r) => (
                <div key={r.id} className="sk-card space-y-3 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span
                          className="inline-block size-2.5 rounded-full"
                          style={{ backgroundColor: r.color_hex }}
                        />
                        <span className="font-mono text-xs font-bold text-[#C2410C]">{r.code}</span>
                        {r.zone_label && (
                          <span className="rounded bg-[#F7F4F0] px-1.5 py-0.5 text-[10px] font-semibold text-[#5C534C]">
                            {r.zone_label}
                          </span>
                        )}
                      </div>
                      <h3 className="mt-1 text-sm font-bold text-[#1A1614]">{r.name}</h3>
                      <p className="mt-0.5 text-xs text-[#706760]">
                        {r.vehicle_reg ? `${r.vehicle_reg} · ` : ''}
                        {r.driver_name ?? 'Driver TBD'}
                        {r.driver_phone ? ` (${r.driver_phone})` : ''}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-xs font-bold text-[#1A1614]">
                        KES {r.termly_fee_two_way.toLocaleString()}
                      </p>
                      <p className="text-[10px] text-[#8A7F76]">
                        2-way · 1-way KES {r.termly_fee_one_way.toLocaleString()}
                      </p>
                    </div>
                  </div>

                  {/* Stops List */}
                  <div className="space-y-1.5 border-t border-[#F2ECE5] pt-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#8A7F76]">
                        Stops ({r.stops.length}) · {r.assigned_students_count}/{r.capacity} seats
                      </span>
                      {canManageTransport && (
                        <button
                          type="button"
                          onClick={() => {
                            setStopRouteId(r.id)
                            setSelectedRouteId(r.id)
                            setStopOrder(r.stops.length + 1)
                          }}
                          className="text-[11px] font-semibold text-[#EA580C] hover:underline"
                        >
                          + Pin Stop on Map
                        </button>
                      )}
                    </div>
                    {r.stops.length === 0 ? (
                      <p className="text-xs text-[#9A9087]">No stops pinned yet.</p>
                    ) : (
                      r.stops.map((s) => (
                        <div
                          key={s.id}
                          className="flex items-center justify-between rounded-lg bg-[#FAF8F5] px-2.5 py-1.5 text-xs"
                        >
                          <div className="min-w-0">
                            <span className="mr-1.5 font-mono font-bold text-[#C2410C]">
                              #{s.stop_order}
                            </span>
                            <span className="font-medium text-[#1A1614]">{s.name}</span>
                            {s.pickup_time && (
                              <span className="ml-2 font-mono text-[11px] text-[#706760]">
                                {s.pickup_time} / {s.dropoff_time ?? '—'}
                              </span>
                            )}
                          </div>
                          {canManageTransport && (
                            <button
                              type="button"
                              onClick={() => void handleDeleteStop(s.id)}
                              className="rounded p-1 text-[#9A9087] hover:text-red-600"
                            >
                              <Trash2 className="size-3" />
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: STUDENT BUS MANIFEST */}
      {tab === 'manifest' && (
        <div className="space-y-4">
          {canManageTransport && showAssignForm && (
            <form onSubmit={handleAssignStudent} className="sk-card space-y-3 p-5">
              <div className="flex items-center justify-between border-b border-[#EBE5DD] pb-2">
                <h2 className="text-sm font-bold text-[#1A1614]">
                  Assign Learner to Bus Route &amp; Drop-Off Point
                </h2>
                <button type="button" onClick={() => setShowAssignForm(false)}>
                  <X className="size-4 text-[#706760]" />
                </button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <select
                  required
                  value={assignStudentId}
                  onChange={(e) => setAssignStudentId(e.target.value)}
                  className="sk-input text-xs"
                >
                  <option value="">Select student...</option>
                  {students.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.admission_number} · {st.full_name}
                    </option>
                  ))}
                </select>
                <select
                  required
                  value={assignRouteId}
                  onChange={(e) => {
                    setAssignRouteId(e.target.value)
                    setAssignStopId('')
                  }}
                  className="sk-input text-xs"
                >
                  <option value="">Select route...</option>
                  {routes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.code} · {r.name} (KES {r.termly_fee_two_way.toLocaleString()})
                    </option>
                  ))}
                </select>
                <select
                  value={assignStopId}
                  onChange={(e) => setAssignStopId(e.target.value)}
                  className="sk-input text-xs"
                  disabled={!selectedAssignRoute}
                >
                  <option value="">Select drop-off stop...</option>
                  {(selectedAssignRoute?.stops ?? []).map((s) => (
                    <option key={s.id} value={s.id}>
                      #{s.stop_order} {s.name}
                    </option>
                  ))}
                </select>
                <select
                  value={assignMode}
                  onChange={(e) => setAssignMode(e.target.value as TransportTripMode)}
                  className="sk-input text-xs"
                >
                  <option value="two_way">Two-Way (Morning + Evening)</option>
                  <option value="morning_only">Morning Pick-up Only</option>
                  <option value="evening_only">Evening Drop-off Only</option>
                </select>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <input
                  value={assignNotes}
                  onChange={(e) => setAssignNotes(e.target.value)}
                  placeholder="Authorized pick-up person / gate notes (optional)"
                  className="sk-input flex-1 text-xs"
                />
                <button type="submit" disabled={savingAssign} className="sk-btn-primary !text-xs">
                  {savingAssign ? 'Saving...' : 'Save Bus Assignment'}
                </button>
              </div>
            </form>
          )}

          <div className="sk-card overflow-hidden">
            {assignments.length === 0 ? (
              <div className="p-8 text-center text-sm text-[#706760]">
                No transport assignments recorded yet.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#EBE5DD] bg-[#FAF8F5] text-[11px] uppercase tracking-wider text-[#706760]">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Learner</th>
                      <th className="px-4 py-3 font-semibold">Route &amp; Vehicle</th>
                      <th className="px-4 py-3 font-semibold">Drop-Off Stop &amp; Times</th>
                      <th className="px-4 py-3 font-semibold">Driver Contact</th>
                      <th className="px-4 py-3 text-right font-semibold">Termly Fee</th>
                      {canManageTransport && <th className="px-4 py-3 text-right font-semibold" />}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F2ECE5]">
                    {assignments.map((a) => (
                      <tr key={a.id} className="hover:bg-[#FAF8F5]/60">
                        <td className="px-4 py-3">
                          <p className="font-semibold text-[#1A1614]">{a.student_name}</p>
                          <p className="font-mono text-[11px] text-[#706760]">
                            {a.admission_number} · {a.trip_mode.replace('_', ' ')}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-semibold text-[#C2410C]">
                            {a.route_code} · {a.route_name}
                          </p>
                          <p className="font-mono text-[11px] text-[#706760]">
                            {a.vehicle_reg ?? 'Bus TBD'}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-medium text-[#1A1614]">
                            {a.stop_name ?? 'Default Route Stop'}
                          </p>
                          <p className="font-mono text-[11px] text-[#706760]">
                            AM {a.pickup_time ?? '—'} · PM {a.dropoff_time ?? '—'}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <p className="text-[#1A1614]">{a.driver_name ?? '—'}</p>
                          {a.driver_phone && (
                            <p className="inline-flex items-center gap-1 font-mono text-[11px] text-[#5C534C]">
                              <Phone className="size-3 text-[#EA580C]" />
                              {a.driver_phone}
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-bold text-[#1A1614]">
                          KES {a.agreed_termly_fee.toLocaleString()}
                        </td>
                        {canManageTransport && (
                          <td className="px-4 py-3 text-right">
                            <button
                              type="button"
                              onClick={() => void handleRemoveAssignment(a.id)}
                              className="rounded p-1 text-[#9A9087] hover:text-red-600"
                            >
                              <Trash2 className="size-3.5" />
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
        </div>
      )}
    </div>
  )
}
