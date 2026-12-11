import { ShieldAlert } from 'lucide-react'
import { useState } from 'react'
import type { Checkpoint, RiskLevel, RouteAnalysis } from '../../types/api'
import { formatUtcIso, getCheckpointStateAtOffset, RISK_META } from '../../utils/risk'

interface CheckpointListPanelProps {
  route: RouteAnalysis
  sliderMode: 'eta' | 'forecast'
  offsetHours: number
  selectedCheckpointIndex: number | null
  onSelectCheckpoint: (cp: Checkpoint) => void
}

export function CheckpointListPanel({
  route,
  sliderMode,
  offsetHours,
  selectedCheckpointIndex,
  onSelectCheckpoint,
}: CheckpointListPanelProps) {
  const [riskFilter, setRiskFilter] = useState<'all' | RiskLevel>('all')

  const enriched = route.checkpoints.map((cp) => ({
    cp,
    state: getCheckpointStateAtOffset(cp, sliderMode, offsetHours),
  }))

  const filtered =
    riskFilter === 'all'
      ? enriched
      : enriched.filter(({ state }) => state.risk.final_risk === riskFilter)

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Route Checkpoints &mdash; {route.name}
          </h3>
          <p className="text-xs text-slate-500">
            Duration source:{' '}
            {route.duration_source === 'segment_annotations'
              ? 'Exact OSRM segment durations'
              : 'Distance-interpolated travel time'}
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          <label htmlFor="checkpoint-filter" className="text-xs text-slate-500">
            Filter:
          </label>
          <select
            id="checkpoint-filter"
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value as 'all' | RiskLevel)}
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="all">All ({enriched.length})</option>
            <option value="no_travel">No Travel</option>
            <option value="severe">Severe</option>
            <option value="high">High</option>
            <option value="moderate">Moderate</option>
            <option value="low">Low</option>
            <option value="unavailable">Unavailable</option>
          </select>
        </div>
      </div>

      <div className="max-h-80 overflow-auto">
        <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-[11px] font-semibold text-slate-600">
            <tr>
              <th className="px-3 py-2">Mile</th>
              <th className="px-3 py-2">{sliderMode === 'eta' ? 'Est. Arrival' : 'Forecast Time'}</th>
              <th className="px-3 py-2">Wind</th>
              <th className="px-3 py-2">Rain</th>
              <th className="px-3 py-2">Snow</th>
              <th className="px-3 py-2">Temp</th>
              <th className="px-3 py-2">Final Risk</th>
              <th className="px-3 py-2">Load Rule</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map(({ cp, state }) => {
              const meta = RISK_META[state.risk.final_risk]
              const selected = cp.index === selectedCheckpointIndex
              return (
                <tr
                  key={cp.index}
                  onClick={() => onSelectCheckpoint(cp)}
                  className={`cursor-pointer transition-colors ${
                    selected ? 'bg-slate-100' : 'hover:bg-slate-50'
                  }`}
                >
                  <td className="px-3 py-2 font-medium text-slate-900">
                    {cp.distance_miles.toFixed(1)} mi
                    {cp.is_destination && (
                      <span className="ml-1 rounded bg-slate-200 px-1 py-0.5 text-[10px] text-slate-700">
                        Dest
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    {formatUtcIso(state.displayTimeIso)}
                  </td>
                  <td className="px-3 py-2 text-slate-800">
                    {state.weather.wind_speed_mph !== null
                      ? `${state.weather.wind_speed_mph.toFixed(1)} mph`
                      : 'N/A'}
                  </td>
                  <td className="px-3 py-2 text-slate-800">
                    {state.weather.rain_in_hr !== null
                      ? `${state.weather.rain_in_hr.toFixed(2)} in/h`
                      : 'N/A'}
                  </td>
                  <td className="px-3 py-2 text-slate-800">
                    {state.weather.snow_in_hr !== null
                      ? `${state.weather.snow_in_hr.toFixed(2)} in/h`
                      : 'N/A'}
                  </td>
                  <td className="px-3 py-2 text-slate-800">
                    {state.weather.temperature_f !== null && state.weather.temperature_f !== undefined
                      ? `${state.weather.temperature_f.toFixed(1)} °F`
                      : '—'}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-semibold ${meta.bgClass} ${meta.textClass}`}
                    >
                      <span
                        className="h-1.5 w-1.5 rounded-full"
                        style={{ backgroundColor: meta.hex }}
                      />
                      {meta.label}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-slate-600">
                    {state.risk.load_adjustment_applied ? (
                      <span className="inline-flex items-center gap-1 text-red-700">
                        <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                        <span>{state.risk.load_adjustment_reason}</span>
                      </span>
                    ) : (
                      <span className="text-slate-400">&mdash;</span>
                    )}
                  </td>
                </tr>
              )
            })}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-6 text-center text-slate-500">
                  No checkpoints match the selected risk filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
