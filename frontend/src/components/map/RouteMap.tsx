import L from 'leaflet'
import { useEffect, useRef } from 'react'
import type { AnalyzeRoutesResponse, Checkpoint, RiskLevel } from '../../types/api'
import {
  formatUtcIso,
  getCheckpointStateAtOffset,
  type HeatmapLayerMode,
  RISK_META,
  ROUTE_COLORS,
} from '../../utils/risk'

interface RouteMapProps {
  analysis: AnalyzeRoutesResponse | null
  selectedRouteId: string
  sliderMode: 'eta' | 'forecast'
  offsetHours: number
  heatmapMode: HeatmapLayerMode
  selectedCheckpointIndex: number | null
  onSelectRoute: (routeId: string) => void
  onSelectCheckpoint: (checkpoint: Checkpoint) => void
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

function getHeatmapStyle(
  cp: Checkpoint,
  sliderMode: 'eta' | 'forecast',
  offsetHours: number,
  mode: HeatmapLayerMode,
): { color: string; fillOpacity: number; radiusMeters: number } {
  const state = getCheckpointStateAtOffset(cp, sliderMode, offsetHours)
  if (mode === 'wind') {
    const w = state.weather.wind_speed_mph
    if (w === null) return { color: '#94a3b8', fillOpacity: 0.14, radiusMeters: 16000 }
    if (w >= 55) return { color: '#7f1d1d', fillOpacity: 0.38, radiusMeters: 26000 }
    if (w >= 45) return { color: '#dc2626', fillOpacity: 0.32, radiusMeters: 24000 }
    if (w >= 35) return { color: '#f97316', fillOpacity: 0.28, radiusMeters: 22000 }
    if (w >= 25) return { color: '#eab308', fillOpacity: 0.22, radiusMeters: 20000 }
    return { color: '#38bdf8', fillOpacity: 0.12, radiusMeters: 16000 }
  }
  if (mode === 'rain') {
    const r = state.weather.rain_in_hr
    if (r === null) return { color: '#94a3b8', fillOpacity: 0.14, radiusMeters: 16000 }
    if (r > 1.0) return { color: '#7f1d1d', fillOpacity: 0.38, radiusMeters: 26000 }
    if (r > 0.5) return { color: '#dc2626', fillOpacity: 0.32, radiusMeters: 24000 }
    if (r > 0.25) return { color: '#f97316', fillOpacity: 0.28, radiusMeters: 22000 }
    if (r >= 0.1) return { color: '#eab308', fillOpacity: 0.22, radiusMeters: 20000 }
    return { color: r > 0 ? '#60a5fa' : '#94a3b8', fillOpacity: r > 0 ? 0.16 : 0.06, radiusMeters: 16000 }
  }
  if (mode === 'snow') {
    const s = state.weather.snow_in_hr
    if (s === null) return { color: '#94a3b8', fillOpacity: 0.14, radiusMeters: 16000 }
    if (s > 3.0) return { color: '#7f1d1d', fillOpacity: 0.38, radiusMeters: 26000 }
    if (s > 2.0) return { color: '#dc2626', fillOpacity: 0.32, radiusMeters: 24000 }
    if (s > 1.0) return { color: '#f97316', fillOpacity: 0.28, radiusMeters: 22000 }
    if (s >= 0.5) return { color: '#eab308', fillOpacity: 0.22, radiusMeters: 20000 }
    return { color: s > 0 ? '#a855f7' : '#94a3b8', fillOpacity: s > 0 ? 0.18 : 0.06, radiusMeters: 16000 }
  }

  const meta = RISK_META[state.risk.final_risk]
  const opacityMap: Record<RiskLevel, number> = {
    low: 0.13,
    moderate: 0.24,
    high: 0.30,
    severe: 0.36,
    no_travel: 0.44,
    unavailable: 0.14,
  }
  return {
    color: meta.hex,
    fillOpacity: opacityMap[state.risk.final_risk],
    radiusMeters: state.risk.final_risk === 'low' ? 17000 : 23000,
  }
}

function buildPopupHtml(
  cp: Checkpoint,
  sliderMode: 'eta' | 'forecast',
  offsetHours: number,
): string {
  const state = getCheckpointStateAtOffset(cp, sliderMode, offsetHours)
  const riskMeta = RISK_META[state.risk.final_risk]
  const windStr =
    state.weather.wind_speed_mph !== null ? `${state.weather.wind_speed_mph.toFixed(1)} mph` : 'Unavailable'
  const rainStr =
    state.weather.rain_in_hr !== null ? `${state.weather.rain_in_hr.toFixed(2)} in/hr` : 'Unavailable'
  const snowStr =
    state.weather.snow_in_hr !== null ? `${state.weather.snow_in_hr.toFixed(2)} in/hr` : 'Unavailable'
  const tempHtml =
    state.weather.temperature_f !== null && state.weather.temperature_f !== undefined
      ? `<span>Temp:</span><strong>${escapeHtml(state.weather.temperature_f.toFixed(1))} &deg;F</strong>`
      : ''
  const loadHtml = state.risk.load_adjustment_applied
    ? `<div style="margin-top:6px;padding:4px 6px;border-radius:4px;background:#fef2f2;color:#991b1b;font-size:11px;"><strong>Load Rule:</strong> ${escapeHtml(state.risk.load_adjustment_reason ?? '')}</div>`
    : ''

  return `
    <div style="min-width:210px;font-family:Inter,system-ui,sans-serif;font-size:12px;line-height:1.4;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
        <strong>${cp.is_destination ? 'Destination' : `Checkpoint #${cp.index + 1}`} (${cp.distance_miles.toFixed(1)} mi)</strong>
        <span style="padding:1px 6px;border-radius:999px;background:${riskMeta.hex};color:#fff;font-size:10px;font-weight:600;">
          ${escapeHtml(riskMeta.label)}
        </span>
      </div>
      <div style="color:#475569;font-size:11px;margin-bottom:6px;">
        ${state.isEtaMode ? 'ETA' : `Forecast (+${offsetHours}h)`}: ${escapeHtml(formatUtcIso(state.displayTimeIso))}
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:3px 8px;font-size:11px;">
        <span>Wind (${escapeHtml(RISK_META[state.risk.wind_risk].label)}):</span><strong>${escapeHtml(windStr)}</strong>
        <span>Rain (${escapeHtml(RISK_META[state.risk.rain_risk].label)}):</span><strong>${escapeHtml(rainStr)}</strong>
        <span>Snow (${escapeHtml(RISK_META[state.risk.snow_risk].label)}):</span><strong>${escapeHtml(snowStr)}</strong>
        ${tempHtml}
      </div>
      ${loadHtml}
    </div>
  `
}

export function RouteMap({
  analysis,
  selectedRouteId,
  sliderMode,
  offsetHours,
  heatmapMode,
  selectedCheckpointIndex,
  onSelectRoute,
  onSelectCheckpoint,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const canvasRendererRef = useRef<L.Canvas | null>(null)
  const routesLayerRef = useRef<L.LayerGroup | null>(null)
  const heatmapLayerRef = useRef<L.LayerGroup | null>(null)
  const checkpointsLayerRef = useRef<L.LayerGroup | null>(null)
  const endpointsLayerRef = useRef<L.LayerGroup | null>(null)
  const markerMapRef = useRef<Map<number, L.CircleMarker>>(new Map())

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    const map = L.map(containerRef.current, {
      center: [39.8283, -98.5795],
      zoom: 4,
      zoomControl: true,
    })

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(map)

    canvasRendererRef.current = L.canvas({ padding: 0.5 })
    heatmapLayerRef.current = L.layerGroup().addTo(map)
    routesLayerRef.current = L.layerGroup().addTo(map)
    checkpointsLayerRef.current = L.layerGroup().addTo(map)
    endpointsLayerRef.current = L.layerGroup().addTo(map)
    mapRef.current = map

    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Fit bounds + update origin/destination pins only when a new analysis arrives
  useEffect(() => {
    const map = mapRef.current
    const endpointsLayer = endpointsLayerRef.current
    if (!map || !endpointsLayer) return

    endpointsLayer.clearLayers()
    if (!analysis || analysis.routes.length === 0) return

    const allBounds = L.latLngBounds([])
    for (const rt of analysis.routes) {
      for (const [lat, lon] of rt.geometry) {
        allBounds.extend([lat, lon])
      }
    }

    const originIcon = L.divIcon({
      className: 'custom-endpoint-pin',
      html: `<div style="background:#0f172a;color:#fff;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.3);white-space:nowrap;">Origin</div>`,
      iconSize: [54, 24],
      iconAnchor: [27, 12],
    })
    const destIcon = L.divIcon({
      className: 'custom-endpoint-pin',
      html: `<div style="background:#dc2626;color:#fff;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.3);white-space:nowrap;">Dest</div>`,
      iconSize: [44, 24],
      iconAnchor: [22, 12],
    })

    L.marker([analysis.request.origin.lat, analysis.request.origin.lon], { icon: originIcon })
      .bindPopup(`<strong>Origin:</strong> ${escapeHtml(analysis.request.origin.label)}`)
      .addTo(endpointsLayer)
    L.marker([analysis.request.destination.lat, analysis.request.destination.lon], { icon: destIcon })
      .bindPopup(`<strong>Destination:</strong> ${escapeHtml(analysis.request.destination.label)}`)
      .addTo(endpointsLayer)

    if (allBounds.isValid()) {
      map.fitBounds(allBounds, { padding: [36, 36] })
    }
  }, [analysis])

  // Render route polylines when analysis or selected route changes
  useEffect(() => {
    const routesLayer = routesLayerRef.current
    if (!routesLayer) return
    routesLayer.clearLayers()
    if (!analysis) return

    // Draw unselected routes underneath first, then selected route on top
    const ordered = [...analysis.routes].sort((a, b) =>
      a.route_id === selectedRouteId ? 1 : b.route_id === selectedRouteId ? -1 : 0,
    )

    for (const rt of ordered) {
      const idx = analysis.routes.findIndex((r) => r.route_id === rt.route_id)
      const color = ROUTE_COLORS[idx % ROUTE_COLORS.length]
      const isSelected = rt.route_id === selectedRouteId

      const line = L.polyline(rt.geometry, {
        color,
        weight: isSelected ? 6 : 3.5,
        opacity: isSelected ? 0.92 : 0.45,
        dashArray: isSelected ? undefined : '6 6',
      })
      line.on('click', () => onSelectRoute(rt.route_id))
      line.bindTooltip(`${rt.name} (${rt.distance_miles.toFixed(1)} mi, ${rt.duration_display})`, {
        sticky: true,
      })
      line.addTo(routesLayer)
    }
  }, [analysis, selectedRouteId, onSelectRoute])

  // Render weather corridor heatmap + checkpoints on Canvas renderer
  useEffect(() => {
    const heatmapLayer = heatmapLayerRef.current
    const checkpointsLayer = checkpointsLayerRef.current
    const renderer = canvasRendererRef.current
    if (!heatmapLayer || !checkpointsLayer || !renderer) return

    heatmapLayer.clearLayers()
    checkpointsLayer.clearLayers()
    markerMapRef.current.clear()

    if (!analysis) return
    const selectedRoute =
      analysis.routes.find((r) => r.route_id === selectedRouteId) ?? analysis.routes[0]
    if (!selectedRoute) return

    for (const cp of selectedRoute.checkpoints) {
      const heat = getHeatmapStyle(cp, sliderMode, offsetHours, heatmapMode)
      L.circle([cp.lat, cp.lon], {
        renderer,
        radius: heat.radiusMeters,
        stroke: false,
        fillColor: heat.color,
        fillOpacity: heat.fillOpacity,
        interactive: false,
      }).addTo(heatmapLayer)

      const state = getCheckpointStateAtOffset(cp, sliderMode, offsetHours)
      const meta = RISK_META[state.risk.final_risk]
      const isFocused = cp.index === selectedCheckpointIndex

      const marker = L.circleMarker([cp.lat, cp.lon], {
        renderer,
        radius: isFocused ? 8 : cp.is_destination ? 7 : 5.5,
        color: isFocused ? '#0f172a' : '#ffffff',
        weight: isFocused ? 2.5 : 1.5,
        fillColor: meta.hex,
        fillOpacity: 0.95,
      })

      marker.bindPopup(() => buildPopupHtml(cp, sliderMode, offsetHours))
      marker.on('click', () => onSelectCheckpoint(cp))
      marker.addTo(checkpointsLayer)
      markerMapRef.current.set(cp.index, marker)
    }
  }, [
    analysis,
    selectedRouteId,
    sliderMode,
    offsetHours,
    heatmapMode,
    selectedCheckpointIndex,
    onSelectCheckpoint,
  ])

  // Pan and open popup when a checkpoint is clicked from the table
  useEffect(() => {
    const map = mapRef.current
    if (!map || selectedCheckpointIndex === null) return
    const marker = markerMapRef.current.get(selectedCheckpointIndex)
    if (marker) {
      map.panTo(marker.getLatLng(), { animate: true })
      marker.openPopup()
    }
  }, [selectedCheckpointIndex])

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
      <div
        ref={containerRef}
        className="h-[440px] w-full lg:h-[520px]"
        aria-label="Interactive truck route and weather risk map"
      />

      {!analysis && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-slate-900/5">
          <div className="rounded-xl border border-slate-200 bg-white/95 px-5 py-4 text-center shadow-sm">
            <p className="text-sm font-semibold text-slate-900">
              Enter origin, destination, and load weight
            </p>
            <p className="mt-1 text-xs text-slate-600">
              Routes, weather checkpoints, and corridor risk heatmap will appear here.
            </p>
          </div>
        </div>
      )}

      <div className="pointer-events-none absolute bottom-3 left-3 z-[400] flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white/95 px-3 py-1.5 text-[11px] shadow-xs">
        {(['low', 'moderate', 'high', 'severe', 'no_travel', 'unavailable'] as RiskLevel[]).map(
          (level) => (
            <span key={level} className="inline-flex items-center gap-1 text-slate-700">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: RISK_META[level].hex }}
              />
              {RISK_META[level].label}
            </span>
          ),
        )}
      </div>
    </div>
  )
}
