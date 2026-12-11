import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import * as api from './services/api'

describe('App foundation', () => {
  it('renders header and system status from /api/health/', async () => {
    vi.spyOn(api, 'fetchHealth').mockResolvedValue({
      status: 'healthy',
      timestamp: '2026-12-11T12:00:00Z',
      services: { database: 'ok', cache: 'ok' },
      providers: {
        routing: 'osrm',
        geocoding: 'photon+nominatim',
        weather: 'open-meteo',
        weather_cache_ttl_seconds: 1800,
      },
    })

    render(<App />)
    expect(screen.getByText('RouteWeather Dispatch')).toBeInTheDocument()
    expect(await screen.findByText('System Ready')).toBeInTheDocument()
  })
})
