import { AlertOctagon, AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import type { AnalyzeRoutesResponse, RouteAnalysis } from '../../types/api'
import { RISK_META, ROUTE_COLORS } from '../../utils/risk'

interface RouteComparisonPanelProps {
  analysis: AnalyzeRoutesResponse
  selectedRouteId: string
  onSelectRoute: (routeId: string) => void
}

function RiskDistributionBar({ route }: { route: RouteAnalysis }) {
  const d = route.risk_distribution
  const segments = [
    { key: 'low', pct: d.low_pct, color: RISK_META.low.hex, label: 'Low' },
    { key: 'moderate', pct: d.moderate_pct, color: RISK_META.moderate.hex, label: 'Moderate' },
    { key: 'high', pct: d.high_pct, color: RISK_META.high.hex, label: 'High' },
    { key: 'severe', pct: d.severe_pct, color: RISK_META.severe.hex, label: 'Severe' },
    { key: 'no_travel', pct: d.no_travel_pct, color: RISK_META.no_travel.hex, label: 'No Travel' },
    { key: 'unavailable', pct: d.unavailable_pct, color: RISK_META.unavailable.hex, label: 'Unavailable' },
  ].filter((s) => s.pct > 0)

  return (
    <div className="mt-2.5">
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-100">
        {segments.map((seg) => (
          <div
            key={seg.key}
            style={{ width: `${seg.pct}%`, backgroundColor: seg.color }}
            title={`${seg.label}: ${seg.pct.toFixed(1)}%`}
          />
        ))}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-2.5 gap-y-0.5 text-[10px] text-slate-600">
        {segments.map((seg) => (
          <span key={seg.key} className="inline-flex items-center gap-1">
            <span
              className="inline-block h-1.5 w-1.5 rounded-full"
              style={{ backgroundColor: seg.color }}
            />
            {seg.label} {seg.pct.toFixed(0)}%
          </span>
        ))}
      </div>
    </div>
  )
}

export function RouteComparisonPanel({
  analysis,
  selectedRouteId,
  onSelectRoute,
}: RouteComparisonPanelProps) {
  const { routing_metadata, overall_recommendation, routes } = analysis

  return (
    <div className="space-y-3">
      {overall_recommendation.all_routes_no_travel ? (
        <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-900">
          <div className="flex items-start gap-2">
            <AlertOctagon className="mt-0.5 h-4 w-4 shrink-0 text-red-700" />
            <div>
              <p className="font-semibold">No Safe Route Available</p>
              <p className="mt-0.5">{overall_recommendation.summary}</p>
            </div>
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
          <div className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <div>
              <p className="font-semibold">Dispatch Recommendation</p>
              <p className="mt-0.5">{overall_recommendation.summary}</p>
            </div>
          </div>
        </div>
      )}

      {routing_metadata.alternative_routes_note && (
        <div className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-700">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
          <span>{routing_metadata.alternative_routes_note}</span>
        </div>
      )}

      <div className="space-y-2.5">
        {routes.map((route, idx) => {
          const isSelected = route.route_id === selectedRouteId
          const maxMeta = RISK_META[route.max_risk_level]
          const routeColor = ROUTE_COLORS[idx % ROUTE_COLORS.length]

          return (
            <button
              key={route.route_id}
              type="button"
              onClick={() => onSelectRoute(route.route_id)}
              className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                isSelected
                  ? 'border-slate-900 bg-white ring-2 ring-slate-900/10'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className="h-3 w-3 shrink-0 rounded-full"
                    style={{ backgroundColor: routeColor }}
                  />
                  <div>
                    <div className="text-sm font-semibold text-slate-900">{route.name}</div>
                    <div className="text-xs text-slate-500">
                      {route.distance_miles.toFixed(1)} mi &bull; {route.duration_display} &bull;{' '}
                      {route.checkpoint_count} checkpoints
                    </div>
                  </div>
                </div>

                <div className="flex flex-col items-end gap-1">
                  {route.is_recommended && (
                    <span className="rounded-full bg-emerald-700 px-2 py-0.5 text-[10px] font-semibold text-white">
                      Recommended
                    </span>
                  )}
                  {route.has_no_travel && (
                    <span className="rounded-full bg-red-900 px-2 py-0.5 text-[10px] font-semibold text-white">
                      No Travel
                    </span>
                  )}
                  {!route.is_recommended && !route.has_no_travel && (
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-700">
                      Rank #{route.rank}
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-3 grid grid-cols-4 gap-2 rounded-lg bg-slate-50 p-2 text-center">
                <div>
                  <div className="text-[10px] text-slate-500">Severe</div>
                  <div className="text-xs font-semibold text-slate-900">
                    {route.risk_distribution.severe_miles.toFixed(1)} mi
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-500">High Risk</div>
                  <div className="text-xs font-semibold text-slate-900">
                    {route.risk_distribution.high_miles.toFixed(1)} mi
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-500">Avg Score</div>
                  <div className="text-xs font-semibold text-slate-900">
                    {route.average_risk_score !== null ? route.average_risk_score.toFixed(2) : 'N/A'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-500">Max Risk</div>
                  <span
                    className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${maxMeta.bgClass} ${maxMeta.textClass}`}
                  >
                    {maxMeta.label}
                  </span>
                </div>
              </div>

              <RiskDistributionBar route={route} />

              {route.reduced_confidence && (
                <div className="mt-2 flex items-center gap-1.5 text-[11px] text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <span>
                    Reduced forecast confidence ({route.weather_coverage_pct.toFixed(0)}% complete coverage)
                  </span>
                </div>
              )}

              <p className="mt-2 text-[11px] text-slate-600">{route.recommendation_reason}</p>
            </button>
          )
        })}
      </div>
    </div>
  )
}
