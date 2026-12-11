import { AlertCircle, CloudOff, FlaskConical } from 'lucide-react'
import { useCallback, useState } from 'react'
import { RoutePlannerForm } from '../components/forms/RoutePlannerForm'
import { RouteMap } from '../components/map/RouteMap'
import { CheckpointListPanel } from '../components/routes/CheckpointListPanel'
import { RouteComparisonPanel } from '../components/routes/RouteComparisonPanel'
import { WeatherTimelineSlider } from '../components/weather/WeatherTimelineSlider'
import { analyzeRoutes, ApiError, loadDemoRoutes } from '../services/api'
import type { AnalyzeRoutesRequest, AnalyzeRoutesResponse, Checkpoint } from '../types/api'
import type { HeatmapLayerMode } from '../utils/risk'

export function DashboardPage() {
  const [analysis, setAnalysis] = useState<AnalyzeRoutesResponse | null>(null)
  const [selectedRouteId, setSelectedRouteId] = useState<string>('')
  const [selectedCheckpointIndex, setSelectedCheckpointIndex] = useState<number | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const [sliderMode, setSliderMode] = useState<'eta' | 'forecast'>('eta')
  const [offsetHours, setOffsetHours] = useState<number>(0)
  const [heatmapMode, setHeatmapMode] = useState<HeatmapLayerMode>('risk')

  const handleAnalyze = useCallback(async (payload: AnalyzeRoutesRequest) => {
    setIsSubmitting(true)
    setErrorMessage(null)
    try {
      const result = await analyzeRoutes(payload)
      setAnalysis(result)
      const initialRouteId =
        result.overall_recommendation.recommended_route_id ?? result.routes[0]?.route_id ?? ''
      setSelectedRouteId(initialRouteId)
      setSelectedCheckpointIndex(null)
      setSliderMode('eta')
      setOffsetHours(0)
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message)
      } else {
        setErrorMessage('Unable to reach routing analysis service. Verify the backend is running.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }, [])

  const handleLoadDemo = useCallback(
    async (params: {
      departure_date: string
      departure_time: string
      departure_timezone: string
    }) => {
      setIsSubmitting(true)
      setErrorMessage(null)
      try {
        const result = await loadDemoRoutes(params)
        setAnalysis(result)
        const initialRouteId =
          result.overall_recommendation.recommended_route_id ?? result.routes[0]?.route_id ?? ''
        setSelectedRouteId(initialRouteId)
        setSelectedCheckpointIndex(null)
        setSliderMode('eta')
        setOffsetHours(0)
      } catch (err) {
        if (err instanceof ApiError) {
          setErrorMessage(err.message)
        } else {
          setErrorMessage('Unable to load demo scenario. Verify the backend is running.')
        }
      } finally {
        setIsSubmitting(false)
      }
    },
    [],
  )

  const handleSelectRoute = useCallback((routeId: string) => {
    setSelectedRouteId(routeId)
    setSelectedCheckpointIndex(null)
  }, [])

  const handleSelectCheckpoint = useCallback((cp: Checkpoint) => {
    setSelectedCheckpointIndex(cp.index)
  }, [])

  const selectedRoute =
    analysis?.routes.find((r) => r.route_id === selectedRouteId) ?? analysis?.routes[0] ?? null

  return (
    <div className="mx-auto max-w-[1600px] px-4 py-5 sm:px-6">
      <div className="grid gap-5 lg:grid-cols-[380px_minmax(0,1fr)]">
        <aside className="space-y-4">
          <RoutePlannerForm
            isSubmitting={isSubmitting}
            onSubmit={handleAnalyze}
            onLoadDemo={handleLoadDemo}
          />

          {errorMessage && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs text-red-900"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <div>
                <p className="font-semibold">Route Analysis Failed</p>
                <p className="mt-0.5">{errorMessage}</p>
              </div>
            </div>
          )}

          {analysis && (
            <RouteComparisonPanel
              analysis={analysis}
              selectedRouteId={selectedRouteId}
              onSelectRoute={handleSelectRoute}
            />
          )}
        </aside>

        <section className="space-y-4">
          {analysis?.is_demo && (
            <div
              role="status"
              className="flex items-center justify-between gap-3 rounded-xl border-2 border-amber-400 bg-amber-50 px-4 py-2.5 text-xs text-amber-950"
            >
              <div className="flex items-center gap-2 font-bold tracking-wide uppercase">
                <FlaskConical className="h-4 w-4 shrink-0 text-amber-700" />
                <span>{analysis.demo_banner ?? 'DEMO DATA — SIMULATED WEATHER'}</span>
              </div>
              <span className="text-[11px] font-medium text-amber-900">
                Illustrative scenario (Bhopal &rarr; Kanpur, 38,000 lb) &bull; Not live forecast data
              </span>
            </div>
          )}

          {analysis && analysis.weather_metadata.notes.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <CloudOff className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
              <div className="space-y-0.5">
                {analysis.weather_metadata.notes.map((note) => (
                  <p key={note}>{note}</p>
                ))}
              </div>
            </div>
          )}

          {analysis && (
            <WeatherTimelineSlider
              departureIso={analysis.request.departure_iso}
              horizonEndIso={analysis.weather_metadata.forecast_horizon_end_iso}
              sliderMode={sliderMode}
              offsetHours={offsetHours}
              heatmapMode={heatmapMode}
              onChangeMode={setSliderMode}
              onChangeOffset={setOffsetHours}
              onChangeHeatmapMode={setHeatmapMode}
            />
          )}

          <RouteMap
            analysis={analysis}
            selectedRouteId={selectedRouteId}
            sliderMode={sliderMode}
            offsetHours={offsetHours}
            heatmapMode={heatmapMode}
            selectedCheckpointIndex={selectedCheckpointIndex}
            onSelectRoute={handleSelectRoute}
            onSelectCheckpoint={handleSelectCheckpoint}
          />

          {selectedRoute && (
            <CheckpointListPanel
              route={selectedRoute}
              sliderMode={sliderMode}
              offsetHours={offsetHours}
              selectedCheckpointIndex={selectedCheckpointIndex}
              onSelectCheckpoint={handleSelectCheckpoint}
            />
          )}
        </section>
      </div>
    </div>
  )
}
