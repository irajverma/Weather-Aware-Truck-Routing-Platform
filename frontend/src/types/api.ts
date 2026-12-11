export type RiskLevel =
  | 'low'
  | 'moderate'
  | 'high'
  | 'severe'
  | 'no_travel'
  | 'unavailable'

export type SamplingIntervalMiles = 10 | 25 | 50

export interface HealthResponse {
  status: 'healthy' | 'degraded'
  timestamp: string
  services: {
    database: 'ok' | 'error'
    cache: 'ok' | 'error'
  }
  providers: {
    routing: string
    geocoding: string
    weather: string
    weather_cache_ttl_seconds: number
  }
}

export interface GeocodeResult {
  label: string
  lat: number
  lon: number
  city?: string | null
  state?: string | null
  country?: string | null
  provider: string
}

export interface WeatherMetrics {
  wind_speed_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
  temperature_f?: number | null
  weather_status: 'complete' | 'partial' | 'unavailable'
  missing_fields: string[]
  forecast_time: string | null
  data_source: string
}

export interface RiskBreakdown {
  wind_risk: RiskLevel
  wind_risk_before_load: RiskLevel
  rain_risk: RiskLevel
  snow_risk: RiskLevel
  final_risk: RiskLevel
  load_adjustment_applied: boolean
  load_adjustment_reason: string | null
  data_confidence: 'high' | 'reduced' | 'unavailable'
}

export interface Checkpoint {
  index: number
  lat: number
  lon: number
  distance_miles: number
  segment_miles: number
  is_destination: boolean
  eta_iso: string
  duration_from_origin_seconds: number
  weather: WeatherMetrics
  risk: RiskBreakdown
  hourly_timeline?: Array<{
    offset_hours: number
    timestamp: string
    wind_speed_mph: number | null
    rain_in_hr: number | null
    snow_in_hr: number | null
    temperature_f?: number | null
    weather_status: 'complete' | 'partial' | 'unavailable'
    risk: RiskBreakdown
  }>
}

export interface RiskDistribution {
  low_miles: number
  moderate_miles: number
  high_miles: number
  severe_miles: number
  no_travel_miles: number
  unavailable_miles: number
  low_pct: number
  moderate_pct: number
  high_pct: number
  severe_pct: number
  no_travel_pct: number
  unavailable_pct: number
}

export interface RouteAnalysis {
  route_id: string
  name: string
  rank: number
  is_recommended: boolean
  recommendation_status: 'recommended' | 'not_suitable_no_travel' | 'alternative'
  recommendation_reason: string
  has_no_travel: boolean
  reduced_confidence: boolean
  weather_coverage_pct: number
  distance_miles: number
  duration_seconds: number
  duration_display: string
  duration_source: 'segment_annotations' | 'distance_interpolated'
  checkpoint_count: number
  average_risk_score: number | null
  max_risk_level: RiskLevel
  risk_distribution: RiskDistribution
  geometry: Array<[number, number]>
  checkpoints: Checkpoint[]
}

export interface AnalyzeRoutesRequest {
  origin: string
  destination: string
  origin_coords?: { lat: number; lon: number; label?: string }
  destination_coords?: { lat: number; lon: number; label?: string }
  departure_date: string
  departure_time: string
  load_weight_lbs: number
  sampling_interval_miles: SamplingIntervalMiles
}

export interface AnalyzeRoutesResponse {
  is_demo?: boolean
  demo_banner?: string
  request: {
    origin: GeocodeResult
    destination: GeocodeResult
    departure_iso: string
    load_weight_lbs: number
    sampling_interval_miles: SamplingIntervalMiles
  }
  routing_metadata: {
    provider: string
    requested_alternatives: number
    returned_alternatives: number
    alternative_routes_note: string | null
  }
  weather_metadata: {
    provider: string
    forecast_horizon_end_iso: string | null
    slider_max_hours: number
    departure_within_horizon: boolean
    notes: string[]
  }
  overall_recommendation: {
    all_routes_no_travel: boolean
    recommended_route_id: string | null
    summary: string
  }
  routes: RouteAnalysis[]
}
