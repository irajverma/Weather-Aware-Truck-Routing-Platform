import type { Checkpoint, RiskBreakdown, RiskLevel, WeatherMetrics } from '../types/api'

export type HeatmapLayerMode = 'risk' | 'wind' | 'rain' | 'snow'

export const RISK_META: Record<
  RiskLevel,
  {
    label: string
    hex: string
    bgClass: string
    textClass: string
    borderClass: string
    rank: number
  }
> = {
  low: {
    label: 'Low',
    hex: '#16a34a',
    bgClass: 'bg-emerald-50',
    textClass: 'text-emerald-800',
    borderClass: 'border-emerald-200',
    rank: 0,
  },
  moderate: {
    label: 'Moderate',
    hex: '#eab308',
    bgClass: 'bg-amber-50',
    textClass: 'text-amber-800',
    borderClass: 'border-amber-200',
    rank: 1,
  },
  high: {
    label: 'High',
    hex: '#f97316',
    bgClass: 'bg-orange-50',
    textClass: 'text-orange-800',
    borderClass: 'border-orange-200',
    rank: 2,
  },
  severe: {
    label: 'Severe',
    hex: '#dc2626',
    bgClass: 'bg-red-50',
    textClass: 'text-red-800',
    borderClass: 'border-red-200',
    rank: 3,
  },
  no_travel: {
    label: 'No Travel',
    hex: '#7f1d1d',
    bgClass: 'bg-red-950',
    textClass: 'text-red-50',
    borderClass: 'border-red-900',
    rank: 4,
  },
  unavailable: {
    label: 'Unavailable',
    hex: '#64748b',
    bgClass: 'bg-slate-100',
    textClass: 'text-slate-700',
    borderClass: 'border-slate-300',
    rank: -1,
  },
}

export const ROUTE_COLORS = ['#1d4ed8', '#0284c7', '#0f766e']

export function formatUtcIso(iso: string | null | undefined): string {
  if (!iso) return 'N/A'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export interface CheckpointDisplayState {
  weather: WeatherMetrics
  risk: RiskBreakdown
  displayTimeIso: string
  isEtaMode: boolean
}

export function getCheckpointStateAtOffset(
  checkpoint: Checkpoint,
  sliderMode: 'eta' | 'forecast',
  offsetHours: number,
): CheckpointDisplayState {
  if (sliderMode === 'eta' || !checkpoint.hourly_timeline) {
    return {
      weather: checkpoint.weather,
      risk: checkpoint.risk,
      displayTimeIso: checkpoint.eta_iso,
      isEtaMode: true,
    }
  }

  const slot =
    checkpoint.hourly_timeline.find((entry) => entry.offset_hours === offsetHours) ??
    checkpoint.hourly_timeline[0]

  if (!slot) {
    return {
      weather: checkpoint.weather,
      risk: checkpoint.risk,
      displayTimeIso: checkpoint.eta_iso,
      isEtaMode: false,
    }
  }

  return {
    weather: {
      wind_speed_mph: slot.wind_speed_mph,
      rain_in_hr: slot.rain_in_hr,
      snow_in_hr: slot.snow_in_hr,
      temperature_f: slot.temperature_f ?? checkpoint.weather.temperature_f ?? null,
      weather_status: slot.weather_status,
      missing_fields: [],
      forecast_time: slot.timestamp,
      data_source: checkpoint.weather.data_source,
    },
    risk: slot.risk,
    displayTimeIso: slot.timestamp,
    isEtaMode: false,
  }
}
