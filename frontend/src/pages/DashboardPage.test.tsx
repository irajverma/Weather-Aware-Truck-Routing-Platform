import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import * as api from '../services/api'
import type { AnalyzeRoutesResponse } from '../types/api'
import { DashboardPage } from './DashboardPage'

const SAMPLE_RESPONSE: AnalyzeRoutesResponse = {
  request: {
    origin: { label: 'Chicago, IL', lat: 41.8781, lon: -87.6298, provider: 'photon' },
    destination: { label: 'St. Louis, MO', lat: 38.627, lon: -90.1994, provider: 'photon' },
    departure_iso: '2026-12-12T12:00:00+00:00',
    load_weight_lbs: 38000,
    sampling_interval_miles: 25,
  },
  routing_metadata: {
    provider: 'osrm',
    requested_alternatives: 3,
    returned_alternatives: 2,
    alternative_routes_note:
      'Routing provider returned 2 distinct routes for this corridor (requested 3). Duplicate routes are never fabricated.',
  },
  weather_metadata: {
    provider: 'open-meteo',
    forecast_horizon_end_iso: '2026-12-12T15:00:00+00:00',
    slider_max_hours: 48,
    departure_within_horizon: true,
    notes: [],
  },
  overall_recommendation: {
    all_routes_no_travel: false,
    recommended_route_id: 'route-2',
    summary: 'Recommended: Alternative 1 via I-57 S — Avoids No-Travel conditions present on alternative(s).',
  },
  routes: [
    {
      route_id: 'route-2',
      name: 'Alternative 1 via I-57 S',
      rank: 1,
      is_recommended: true,
      recommendation_status: 'recommended',
      recommendation_reason: 'Avoids No-Travel conditions present on alternative(s).',
      has_no_travel: false,
      reduced_confidence: false,
      weather_coverage_pct: 100,
      distance_miles: 309.5,
      duration_seconds: 20820,
      duration_display: '5h 47m',
      duration_source: 'segment_annotations',
      checkpoint_count: 2,
      average_risk_score: 0.25,
      max_risk_level: 'moderate',
      risk_distribution: {
        low_miles: 250.0,
        moderate_miles: 59.5,
        high_miles: 0,
        severe_miles: 0,
        no_travel_miles: 0,
        unavailable_miles: 0,
        low_pct: 80.8,
        moderate_pct: 19.2,
        high_pct: 0,
        severe_pct: 0,
        no_travel_pct: 0,
        unavailable_pct: 0,
      },
      geometry: [
        [41.8781, -87.6298],
        [38.627, -90.1994],
      ],
      checkpoints: [
        {
          index: 0,
          lat: 41.8781,
          lon: -87.6298,
          distance_miles: 0,
          segment_miles: 154.75,
          is_destination: false,
          eta_iso: '2026-12-12T12:00:00+00:00',
          duration_from_origin_seconds: 0,
          weather: {
            wind_speed_mph: 14.2,
            rain_in_hr: 0.0,
            snow_in_hr: 0.0,
            weather_status: 'complete',
            missing_fields: [],
            forecast_time: '2026-12-12T12:00:00+00:00',
            data_source: 'open-meteo',
          },
          risk: {
            wind_risk: 'low',
            wind_risk_before_load: 'low',
            rain_risk: 'low',
            snow_risk: 'low',
            final_risk: 'low',
            load_adjustment_applied: false,
            load_adjustment_reason: null,
            data_confidence: 'high',
          },
          hourly_timeline: [
            {
              offset_hours: 0,
              timestamp: '2026-12-12T12:00:00+00:00',
              wind_speed_mph: 14.2,
              rain_in_hr: 0.0,
              snow_in_hr: 0.0,
              weather_status: 'complete',
              risk: {
                wind_risk: 'low',
                wind_risk_before_load: 'low',
                rain_risk: 'low',
                snow_risk: 'low',
                final_risk: 'low',
                load_adjustment_applied: false,
                load_adjustment_reason: null,
                data_confidence: 'high',
              },
            },
            {
              offset_hours: 3,
              timestamp: '2026-12-12T15:00:00+00:00',
              wind_speed_mph: 31.4,
              rain_in_hr: 0.15,
              snow_in_hr: 0.0,
              weather_status: 'complete',
              risk: {
                wind_risk: 'moderate',
                wind_risk_before_load: 'moderate',
                rain_risk: 'moderate',
                snow_risk: 'low',
                final_risk: 'moderate',
                load_adjustment_applied: false,
                load_adjustment_reason: null,
                data_confidence: 'high',
              },
            },
          ],
        },
        {
          index: 1,
          lat: 38.627,
          lon: -90.1994,
          distance_miles: 309.5,
          segment_miles: 154.75,
          is_destination: true,
          eta_iso: '2026-12-12T17:47:00+00:00',
          duration_from_origin_seconds: 20820,
          weather: {
            wind_speed_mph: 27.0,
            rain_in_hr: 0.05,
            snow_in_hr: 0.0,
            weather_status: 'complete',
            missing_fields: [],
            forecast_time: '2026-12-12T18:00:00+00:00',
            data_source: 'open-meteo',
          },
          risk: {
            wind_risk: 'moderate',
            wind_risk_before_load: 'moderate',
            rain_risk: 'low',
            snow_risk: 'low',
            final_risk: 'moderate',
            load_adjustment_applied: false,
            load_adjustment_reason: null,
            data_confidence: 'high',
          },
        },
      ],
    },
    {
      route_id: 'route-1',
      name: 'Primary Route via I-55 S',
      rank: 2,
      is_recommended: false,
      recommendation_status: 'not_suitable_no_travel',
      recommendation_reason: 'Not suitable for travel: 100.0 mi exceed No-Travel thresholds.',
      has_no_travel: true,
      reduced_confidence: false,
      weather_coverage_pct: 100,
      distance_miles: 295.9,
      duration_seconds: 20100,
      duration_display: '5h 35m',
      duration_source: 'segment_annotations',
      checkpoint_count: 1,
      average_risk_score: 4.0,
      max_risk_level: 'no_travel',
      risk_distribution: {
        low_miles: 195.9,
        moderate_miles: 0,
        high_miles: 0,
        severe_miles: 0,
        no_travel_miles: 100.0,
        unavailable_miles: 0,
        low_pct: 66.2,
        moderate_pct: 0,
        high_pct: 0,
        severe_pct: 0,
        no_travel_pct: 33.8,
        unavailable_pct: 0,
      },
      geometry: [
        [41.8781, -87.6298],
        [38.627, -90.1994],
      ],
      checkpoints: [
        {
          index: 0,
          lat: 41.8781,
          lon: -87.6298,
          distance_miles: 150.0,
          segment_miles: 295.9,
          is_destination: true,
          eta_iso: '2026-12-12T15:00:00+00:00',
          duration_from_origin_seconds: 10800,
          weather: {
            wind_speed_mph: 48.5,
            rain_in_hr: 0.0,
            snow_in_hr: 0.0,
            weather_status: 'complete',
            missing_fields: [],
            forecast_time: '2026-12-12T15:00:00+00:00',
            data_source: 'open-meteo',
          },
          risk: {
            wind_risk: 'no_travel',
            wind_risk_before_load: 'severe',
            rain_risk: 'low',
            snow_risk: 'low',
            final_risk: 'no_travel',
            load_adjustment_applied: true,
            load_adjustment_reason: 'Wind 45–54 mph with load > 30,000 lb escalated to No Travel',
            data_confidence: 'high',
          },
        },
      ],
    },
  ],
}

describe('DashboardPage workflow and interactions', () => {
  it('validates required inputs before calling analyzeRoutes', async () => {
    const user = userEvent.setup()
    const spy = vi.spyOn(api, 'analyzeRoutes')

    render(<DashboardPage />)
    await user.click(screen.getByRole('button', { name: /find & evaluate routes/i }))

    expect(screen.getByText('Enter a valid origin city or address.')).toBeInTheDocument()
    expect(screen.getByText('Enter a valid destination city or address.')).toBeInTheDocument()
    expect(spy).not.toHaveBeenCalled()
  })

  it('displays structured API errors when route analysis fails', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'searchLocations').mockResolvedValue({ results: [] })
    vi.spyOn(api, 'analyzeRoutes').mockRejectedValue(
      new api.ApiError('No drivable truck route could be found.', 404, 'no_route_found'),
    )

    render(<DashboardPage />)
    await user.type(screen.getByLabelText('Origin'), 'Chicago, IL')
    await user.type(screen.getByLabelText('Destination'), 'Honolulu, HI')
    await user.click(screen.getByRole('button', { name: /find & evaluate routes/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No drivable truck route could be found.',
    )
  })

  it('renders map, route cards, route selection, checkpoint interaction, and 0-48h slider', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'searchLocations').mockResolvedValue({ results: [] })
    vi.spyOn(api, 'analyzeRoutes').mockResolvedValue(SAMPLE_RESPONSE)

    render(<DashboardPage />)
    await user.type(screen.getByLabelText('Origin'), 'Chicago, IL')
    await user.type(screen.getByLabelText('Destination'), 'St. Louis, MO')
    await user.click(screen.getByRole('button', { name: '50 mi' }))
    await user.click(screen.getByRole('button', { name: /find & evaluate routes/i }))

    // Recommended route & honest <3 alternatives note rendered
    expect(await screen.findByText('Dispatch Recommendation')).toBeInTheDocument()
    expect(
      screen.getByText(/Routing provider returned 2 distinct routes/i),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Interactive truck route and weather risk map')).toBeInTheDocument()

    // Initial ETA mode shows 14.2 mph on checkpoint 0
    expect(screen.getByText('14.2 mph')).toBeInTheDocument()

    // Scrub 0-48h forecast slider to +3h -> updates checkpoint weather to 31.4 mph
    const slider = screen.getByLabelText('Forecast hour offset (0 to 48 hours)')
    fireEvent.change(slider, { target: { value: '3' } })
    await waitFor(() => {
      expect(screen.getByText('31.4 mph')).toBeInTheDocument()
    })

    // Scrub beyond horizon (+12h > 15:00Z horizon) -> shows explicit horizon warning
    fireEvent.change(slider, { target: { value: '12' } })
    expect(
      await screen.findByText(/exceeds the weather provider's available horizon/i),
    ).toBeInTheDocument()

    // Click alternative route card (Primary Route via I-55 S) -> updates checkpoint table & shows load rule
    await user.click(screen.getByText('Primary Route via I-55 S'))
    expect(screen.getByText('48.5 mph')).toBeInTheDocument()
    expect(
      screen.getByText(/Wind 45–54 mph with load > 30,000 lb escalated to No Travel/i),
    ).toBeInTheDocument()

    // Click checkpoint row to select it without errors
    await user.click(screen.getByText('150.0 mi'))
  })

  it('prominently warns when all routes contain No-Travel conditions', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'searchLocations').mockResolvedValue({ results: [] })
    vi.spyOn(api, 'analyzeRoutes').mockResolvedValue({
      ...SAMPLE_RESPONSE,
      overall_recommendation: {
        all_routes_no_travel: true,
        recommended_route_id: null,
        summary:
          'Warning: All available route alternatives contain No-Travel weather or wind-load conditions.',
      },
      routes: [SAMPLE_RESPONSE.routes[1]],
    })

    render(<DashboardPage />)
    await user.type(screen.getByLabelText('Origin'), 'Chicago, IL')
    await user.type(screen.getByLabelText('Destination'), 'St. Louis, MO')
    await user.click(screen.getByRole('button', { name: /find & evaluate routes/i }))

    expect(await screen.findByText('No Safe Route Available')).toBeInTheDocument()
    expect(
      screen.getByText(/All available route alternatives contain No-Travel/i),
    ).toBeInTheDocument()
  })

  it('loads deterministic Bhopal -> Kanpur demo mode only on explicit click and updates with slider', async () => {
    const user = userEvent.setup()
    const analyzeSpy = vi.spyOn(api, 'analyzeRoutes')
    const demoSpy = vi.spyOn(api, 'loadDemoRoutes').mockResolvedValue({
      ...SAMPLE_RESPONSE,
      is_demo: true,
      demo_banner: 'DEMO DATA — SIMULATED WEATHER',
      request: {
        origin: { label: 'Bhopal, Madhya Pradesh, India', lat: 23.2599, lon: 77.4126, provider: 'demo' },
        destination: { label: 'Kanpur, Uttar Pradesh, India', lat: 26.4499, lon: 80.3319, provider: 'demo' },
        departure_iso: '2026-12-12T12:00:00+00:00',
        load_weight_lbs: 38000,
        sampling_interval_miles: 25,
      },
    })

    render(<DashboardPage />)
    await user.click(screen.getByRole('button', { name: /load demo/i }))

    expect(demoSpy).toHaveBeenCalledTimes(1)
    expect(analyzeSpy).not.toHaveBeenCalled()
    expect(await screen.findByText('DEMO DATA — SIMULATED WEATHER')).toBeInTheDocument()
    expect(screen.getByLabelText('Origin')).toHaveValue('Bhopal, Madhya Pradesh, India')
    expect(screen.getByLabelText('Destination')).toHaveValue('Kanpur, Uttar Pradesh, India')

    // Slider & heatmap controls update cleanly in demo mode
    fireEvent.change(screen.getByLabelText('Forecast hour offset (0 to 48 hours)'), {
      target: { value: '3' },
    })
    await waitFor(() => {
      expect(screen.getByText('31.4 mph')).toBeInTheDocument()
    })
    await user.click(screen.getByRole('button', { name: 'Wind' }))
    await user.click(screen.getByRole('button', { name: 'Rain' }))
    await user.click(screen.getByRole('button', { name: 'Snow' }))
  })
})
