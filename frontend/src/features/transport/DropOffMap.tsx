import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef } from 'react'

import type { StudentTransportOut, TransportRouteOut } from '../../lib/types'

interface Props {
  routes: TransportRouteOut[]
  selectedRouteId: string
  highlightedAssignments?: StudentTransportOut[]
  pickMode?: boolean
  pickedCoords?: { lat: number; lng: number } | null
  onMapPick?: (lat: number, lng: number) => void
}

// Default center: Nairobi, Kenya
const NAIROBI_CENTER: [number, number] = [-1.2921, 36.8219]

export function DropOffMap({
  routes,
  selectedRouteId,
  highlightedAssignments = [],
  pickMode = false,
  pickedCoords = null,
  onMapPick,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const layerGroupRef = useRef<L.LayerGroup | null>(null)
  const onMapPickRef = useRef(onMapPick)
  const pickModeRef = useRef(pickMode)

  useEffect(() => {
    onMapPickRef.current = onMapPick
    pickModeRef.current = pickMode
  }, [onMapPick, pickMode])

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return
    const map = L.map(containerRef.current, {
      center: NAIROBI_CENTER,
      zoom: 12,
      scrollWheelZoom: true,
    })
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map)

    const group = L.layerGroup().addTo(map)
    map.on('click', (e: L.LeafletMouseEvent) => {
      if (pickModeRef.current && onMapPickRef.current) {
        onMapPickRef.current(
          Number(e.latlng.lat.toFixed(6)),
          Number(e.latlng.lng.toFixed(6)),
        )
      }
    })

    mapRef.current = map
    layerGroupRef.current = group
    return () => {
      map.remove()
      mapRef.current = null
      layerGroupRef.current = null
    }
  }, [])

  // Render routes, stop pins, and optional picked pin
  useEffect(() => {
    const map = mapRef.current
    const group = layerGroupRef.current
    if (!map || !group) return

    group.clearLayers()
    const visibleRoutes = selectedRouteId
      ? routes.filter((r) => r.id === selectedRouteId)
      : routes

    const highlightedStopIds = new Set(
      highlightedAssignments.map((a) => a.stop_id).filter(Boolean),
    )

    const allCoords: [number, number][] = []

    visibleRoutes.forEach((route) => {
      const sortedStops = [...route.stops].sort((a, b) => a.stop_order - b.stop_order)
      const routeLatLngs: [number, number][] = sortedStops.map((s) => [s.latitude, s.longitude])
      if (routeLatLngs.length >= 2) {
        L.polyline(routeLatLngs, {
          color: route.color_hex || '#EA580C',
          weight: 4,
          opacity: 0.82,
          dashArray: '6 4',
        }).addTo(group)
      }

      sortedStops.forEach((stop) => {
        allCoords.push([stop.latitude, stop.longitude])
        const isChildStop = highlightedStopIds.has(stop.id)
        const pinColor = isChildStop ? '#15803D' : route.color_hex || '#EA580C'
        const icon = L.divIcon({
          className: 'sk-map-pin',
          html: `<div style="display:flex;align-items:center;justify-content:center;width:${
            isChildStop ? 30 : 24
          }px;height:${
            isChildStop ? 30 : 24
          }px;border-radius:9999px;background:${pinColor};color:#fff;font-weight:700;font-size:11px;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.3);">${
            stop.stop_order
          }</div>`,
          iconSize: [isChildStop ? 30 : 24, isChildStop ? 30 : 24],
          iconAnchor: [isChildStop ? 15 : 12, isChildStop ? 15 : 12],
        })

        const feeText =
          stop.zone_fee_override !== null
            ? `KES ${stop.zone_fee_override.toLocaleString()}`
            : `KES ${route.termly_fee_two_way.toLocaleString()} (2-way)`
        const popupHtml = `
          <div style="min-width:190px;font-family:system-ui,sans-serif;font-size:12px;">
            <div style="font-weight:700;color:#1A1614;">${stop.name}</div>
            <div style="color:#C2410C;font-weight:600;font-size:11px;margin-top:2px;">${route.code} · ${route.name}</div>
            ${stop.landmark ? `<div style="color:#5C534C;margin-top:4px;">Landmark: ${stop.landmark}</div>` : ''}
            <div style="margin-top:4px;color:#2E2824;">
              ${stop.pickup_time ? `Pick-up: <strong>${stop.pickup_time}</strong>` : ''}
              ${stop.dropoff_time ? ` · Drop-off: <strong>${stop.dropoff_time}</strong>` : ''}
            </div>
            <div style="margin-top:4px;color:#5C534C;">Termly Fee: <strong>${feeText}</strong></div>
            <div style="margin-top:2px;color:#5C534C;">Learners at stop: <strong>${stop.assigned_students_count}</strong></div>
            ${route.driver_name ? `<div style="margin-top:4px;font-size:11px;color:#706760;">Driver: ${route.driver_name} ${route.driver_phone ?? ''}</div>` : ''}
          </div>
        `
        L.marker([stop.latitude, stop.longitude], { icon }).bindPopup(popupHtml).addTo(group)
      })
    })

    if (pickedCoords) {
      allCoords.push([pickedCoords.lat, pickedCoords.lng])
      const draftIcon = L.divIcon({
        className: 'sk-draft-pin',
        html: `<div style="width:22px;height:22px;border-radius:9999px;background:#1A1614;border:3px solid #EA580C;box-shadow:0 2px 8px rgba(0,0,0,0.35);"></div>`,
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      })
      L.marker([pickedCoords.lat, pickedCoords.lng], { icon: draftIcon })
        .bindPopup('New Drop-Off Stop Location')
        .addTo(group)
    }

    if (allCoords.length === 1) {
      map.setView(allCoords[0], 14)
    } else if (allCoords.length > 1) {
      map.fitBounds(L.latLngBounds(allCoords), { padding: [36, 36], maxZoom: 15 })
    }
  }, [routes, selectedRouteId, highlightedAssignments, pickedCoords])

  return (
    <div className="relative overflow-hidden rounded-xl border border-[#DFD8CE]">
      {pickMode && (
        <div className="pointer-events-none absolute top-3 left-1/2 z-[400] -translate-x-1/2 rounded-full bg-[#1A1614]/90 px-3.5 py-1.5 text-[11px] font-semibold text-white shadow">
          Click anywhere on the map to pin stop coordinates
        </div>
      )}
      <div ref={containerRef} className="h-[380px] w-full bg-[#F7F4F0]" />
    </div>
  )
}
