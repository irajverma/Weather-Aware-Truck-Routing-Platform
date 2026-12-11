import { AlertTriangle, Clock, CloudRain, CloudSnow, Layers, Wind } from 'lucide-react'
import { formatUtcIso, type HeatmapLayerMode } from '../../utils/risk'

interface WeatherTimelineSliderProps {
  departureIso: string
  horizonEndIso: string | null
  sliderMode: 'eta' | 'forecast'
  offsetHours: number
  heatmapMode: HeatmapLayerMode
  onChangeMode: (mode: 'eta' | 'forecast') => void
  onChangeOffset: (hours: number) => void
  onChangeHeatmapMode: (mode: HeatmapLayerMode) => void
}

const HEATMAP_MODES: Array<{ id: HeatmapLayerMode; label: string; icon: typeof Layers }> = [
  { id: 'risk', label: 'Risk', icon: Layers },
  { id: 'wind', label: 'Wind', icon: Wind },
  { id: 'rain', label: 'Rain', icon: CloudRain },
  { id: 'snow', label: 'Snow', icon: CloudSnow },
]

export function WeatherTimelineSlider({
  departureIso,
  horizonEndIso,
  sliderMode,
  offsetHours,
  heatmapMode,
  onChangeMode,
  onChangeOffset,
  onChangeHeatmapMode,
}: WeatherTimelineSliderProps) {
  const departureMs = new Date(departureIso).getTime()
  const selectedIso = Number.isNaN(departureMs)
    ? departureIso
    : new Date(departureMs + offsetHours * 3600 * 1000).toISOString()

  const horizonEndMs = horizonEndIso ? new Date(horizonEndIso).getTime() : null
  const isBeyondHorizon =
    sliderMode === 'forecast' &&
    horizonEndMs !== null &&
    !Number.isNaN(departureMs) &&
    departureMs + offsetHours * 3600 * 1000 > horizonEndMs + 30 * 60 * 1000

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-slate-500" />
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-900">
                Weather Corridor Timeline (0–48h)
              </span>
              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                {sliderMode === 'eta'
                  ? 'Matched to Truck ETA'
                  : `+${offsetHours}h (${formatUtcIso(selectedIso)})`}
              </span>
            </div>
            {horizonEndIso && (
              <p className="text-[11px] text-slate-500">
                Forecast coverage through {formatUtcIso(horizonEndIso)}
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            <button
              type="button"
              onClick={() => onChangeMode('eta')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                sliderMode === 'eta'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Truck ETA
            </button>
            <button
              type="button"
              onClick={() => onChangeMode('forecast')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                sliderMode === 'forecast'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              0–48h Scrub
            </button>
          </div>

          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            {HEATMAP_MODES.map((m) => {
              const Icon = m.icon
              const active = heatmapMode === m.id
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => onChangeHeatmapMode(m.id)}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                    active
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{m.label}</span>
                </button>
              )
            })}
          </div>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-3">
        <span className="w-8 text-[11px] font-medium text-slate-500">+0h</span>
        <input
          type="range"
          min={0}
          max={48}
          step={1}
          aria-label="Forecast hour offset (0 to 48 hours)"
          value={offsetHours}
          onChange={(e) => {
            if (sliderMode !== 'forecast') onChangeMode('forecast')
            onChangeOffset(Number(e.target.value))
          }}
          className="h-2 w-full cursor-pointer accent-slate-900"
        />
        <span className="w-10 text-right text-[11px] font-medium text-slate-500">+48h</span>
      </div>

      {isBeyondHorizon && (
        <div className="mt-2.5 flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
          <span>
            Selected forecast time (+{offsetHours}h) exceeds the weather provider&apos;s available horizon. Checkpoints show unavailable status rather than fabricated data.
          </span>
        </div>
      )}
    </div>
  )
}
