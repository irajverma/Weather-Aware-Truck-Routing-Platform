import { Activity, BookOpen, Navigation, Truck } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import type { HealthResponse } from '../../types/api'

interface HeaderProps {
  health: HealthResponse | null
  healthError: boolean
}

export function Header({ health, healthError }: HeaderProps) {
  const statusLabel = healthError
    ? 'API Offline'
    : health?.status === 'healthy'
      ? 'System Ready'
      : health
        ? 'Degraded'
        : 'Checking...'

  const dotClass = healthError
    ? 'bg-red-500'
    : health?.status === 'healthy'
      ? 'bg-emerald-500'
      : 'bg-amber-500'

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-[1600px] items-center justify-between px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
            <Truck className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold tracking-tight text-slate-900">
                RouteWeather Dispatch
              </span>
              <span className="hidden rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600 sm:inline-block">
                Fleet Safety Ops
              </span>
            </div>
            <p className="text-xs text-slate-500">
              Weather-aware truck routing &amp; load risk evaluation
            </p>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <nav className="flex items-center gap-1" aria-label="Primary navigation">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                `inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`
              }
            >
              <Navigation className="h-4 w-4" />
              <span>Route Planner</span>
            </NavLink>
            <NavLink
              to="/methodology"
              className={({ isActive }) =>
                `inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`
              }
            >
              <BookOpen className="h-4 w-4" />
              <span>Risk Rules</span>
            </NavLink>
          </nav>

          <div
            className="hidden items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 md:flex"
            title={
              health
                ? `Routing: ${health.providers.routing} | Weather: ${health.providers.weather}`
                : 'Backend status'
            }
          >
            <span className={`h-2 w-2 rounded-full ${dotClass}`} />
            <Activity className="h-3.5 w-3.5 text-slate-400" />
            <span>{statusLabel}</span>
          </div>
        </div>
      </div>
    </header>
  )
}
