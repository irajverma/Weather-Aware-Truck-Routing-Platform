import { Calendar, Clock, FlaskConical, Loader2, Route, Weight } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import type {
  AnalyzeRoutesRequest,
  GeocodeResult,
  SamplingIntervalMiles,
} from '../../types/api'
import { LocationAutocomplete } from './LocationAutocomplete'

interface RoutePlannerFormProps {
  isSubmitting: boolean
  onSubmit: (payload: AnalyzeRoutesRequest) => void
  onLoadDemo?: (params: {
    departure_date: string
    departure_time: string
    departure_timezone: string
  }) => void
}

function defaultDepartureDate(): string {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function defaultDepartureTime(): string {
  const now = new Date()
  const nextHour = (now.getHours() + 1) % 24
  return `${String(nextHour).padStart(2, '0')}:00`
}

const INTERVAL_OPTIONS: SamplingIntervalMiles[] = [10, 25, 50]
const WEIGHT_PRESETS = [20000, 35000, 45000]

export function RoutePlannerForm({ isSubmitting, onSubmit, onLoadDemo }: RoutePlannerFormProps) {
  const [origin, setOrigin] = useState('')
  const [destination, setDestination] = useState('')
  const [originCoords, setOriginCoords] = useState<GeocodeResult | null>(null)
  const [destinationCoords, setDestinationCoords] = useState<GeocodeResult | null>(null)
  const [departureDate, setDepartureDate] = useState(defaultDepartureDate)
  const [departureTime, setDepartureTime] = useState(defaultDepartureTime)
  const [loadWeight, setLoadWeight] = useState('35000')
  const [intervalMiles, setIntervalMiles] = useState<SamplingIntervalMiles>(25)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const validate = (): AnalyzeRoutesRequest | null => {
    const nextErrors: Record<string, string> = {}
    const trimmedOrigin = origin.trim()
    const trimmedDest = destination.trim()
    const parsedWeight = Number(loadWeight)

    if (trimmedOrigin.length < 2) {
      nextErrors.origin = 'Enter a valid origin city or address.'
    }
    if (trimmedDest.length < 2) {
      nextErrors.destination = 'Enter a valid destination city or address.'
    }
    if (
      trimmedOrigin.length >= 2 &&
      trimmedDest.length >= 2 &&
      trimmedOrigin.toLowerCase() === trimmedDest.toLowerCase()
    ) {
      nextErrors.destination = 'Destination must differ from origin.'
    }
    if (!departureDate) {
      nextErrors.departureDate = 'Select a departure date.'
    }
    if (!departureTime) {
      nextErrors.departureTime = 'Select a departure time.'
    }
    if (!Number.isFinite(parsedWeight) || parsedWeight < 0 || parsedWeight > 200000) {
      nextErrors.loadWeight = 'Enter load weight between 0 and 200,000 lb.'
    }

    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return null

    const timezoneName = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

    return {
      origin: trimmedOrigin,
      destination: trimmedDest,
      ...(originCoords
        ? {
            origin_coords: {
              lat: originCoords.lat,
              lon: originCoords.lon,
              label: originCoords.label,
            },
          }
        : {}),
      ...(destinationCoords
        ? {
            destination_coords: {
              lat: destinationCoords.lat,
              lon: destinationCoords.lon,
              label: destinationCoords.label,
            },
          }
        : {}),
      departure_date: departureDate,
      departure_time: departureTime,
      load_weight_lbs: parsedWeight,
      sampling_interval_miles: intervalMiles,
      departure_timezone: timezoneName,
    } as AnalyzeRoutesRequest & { departure_timezone: string }
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (isSubmitting) return
    const payload = validate()
    if (payload) onSubmit(payload)
  }

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-900">Trip &amp; Load Parameters</h2>
        <span className="text-[11px] text-slate-500">Up to 3 route alternatives</span>
      </div>

      <div className="space-y-3">
        <LocationAutocomplete
          label="Origin"
          placeholder="e.g., Chicago, IL"
          value={origin}
          selectedCoords={originCoords}
          onChangeText={setOrigin}
          onSelectLocation={setOriginCoords}
          error={errors.origin}
        />

        <LocationAutocomplete
          label="Destination"
          placeholder="e.g., Denver, CO"
          value={destination}
          selectedCoords={destinationCoords}
          onChangeText={setDestination}
          onSelectLocation={setDestinationCoords}
          error={errors.destination}
        />

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="departure-date" className="block text-xs font-medium text-slate-700">
              Departure Date
            </label>
            <div className="relative mt-1">
              <Calendar className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-slate-400" />
              <input
                id="departure-date"
                type="date"
                value={departureDate}
                onChange={(e) => setDepartureDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-2 pl-8 text-sm text-slate-900 focus:border-slate-900 focus:ring-2 focus:ring-slate-200 focus:outline-none"
              />
            </div>
            {errors.departureDate && (
              <p className="mt-1 text-xs text-red-600">{errors.departureDate}</p>
            )}
          </div>

          <div>
            <label htmlFor="departure-time" className="block text-xs font-medium text-slate-700">
              Departure Time
            </label>
            <div className="relative mt-1">
              <Clock className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-slate-400" />
              <input
                id="departure-time"
                type="time"
                value={departureTime}
                onChange={(e) => setDepartureTime(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-2 pl-8 text-sm text-slate-900 focus:border-slate-900 focus:ring-2 focus:ring-slate-200 focus:outline-none"
              />
            </div>
            {errors.departureTime && (
              <p className="mt-1 text-xs text-red-600">{errors.departureTime}</p>
            )}
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between">
            <label htmlFor="load-weight" className="block text-xs font-medium text-slate-700">
              Truck Load Weight (lb)
            </label>
            <div className="flex gap-1">
              {WEIGHT_PRESETS.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setLoadWeight(String(preset))}
                  className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 hover:bg-slate-100"
                >
                  {(preset / 1000).toFixed(0)}k
                </button>
              ))}
            </div>
          </div>
          <div className="relative mt-1">
            <Weight className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-slate-400" />
            <input
              id="load-weight"
              type="number"
              min={0}
              max={200000}
              step={500}
              value={loadWeight}
              onChange={(e) => setLoadWeight(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-10 pl-8 text-sm text-slate-900 focus:border-slate-900 focus:ring-2 focus:ring-slate-200 focus:outline-none"
            />
            <span className="pointer-events-none absolute top-2.5 right-3 text-xs text-slate-400">
              lb
            </span>
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Wind penalties trigger at &gt;30,000 lb (45+ mph) and &gt;40,000 lb (35+ mph).
          </p>
          {errors.loadWeight && <p className="mt-1 text-xs text-red-600">{errors.loadWeight}</p>}
        </div>

        <div>
          <span className="block text-xs font-medium text-slate-700">
            Weather Sampling Interval
          </span>
          <div className="mt-1 grid grid-cols-3 gap-2" role="group" aria-label="Sampling interval">
            {INTERVAL_OPTIONS.map((opt) => {
              const active = intervalMiles === opt
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setIntervalMiles(opt)}
                  className={`rounded-lg border py-1.5 text-xs font-semibold transition-colors ${
                    active
                      ? 'border-slate-900 bg-slate-900 text-white'
                      : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {opt} mi
                </button>
              )
            })}
          </div>
        </div>

        <button
          type="submit"
          disabled={isSubmitting}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-400"
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Analyzing Routes &amp; Weather...</span>
            </>
          ) : (
            <>
              <Route className="h-4 w-4" />
              <span>Find &amp; Evaluate Routes</span>
            </>
          )}
        </button>

        {onLoadDemo && (
          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => {
              const timezoneName = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
              setOrigin('Bhopal, Madhya Pradesh, India')
              setDestination('Kanpur, Uttar Pradesh, India')
              setOriginCoords({
                label: 'Bhopal, Madhya Pradesh, India',
                lat: 23.2599,
                lon: 77.4126,
                provider: 'demo',
              })
              setDestinationCoords({
                label: 'Kanpur, Uttar Pradesh, India',
                lat: 26.4499,
                lon: 80.3319,
                provider: 'demo',
              })
              setLoadWeight('38000')
              setIntervalMiles(25)
              setErrors({})
              onLoadDemo({
                departure_date: departureDate,
                departure_time: departureTime,
                departure_timezone: timezoneName,
              })
            }}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-xs font-semibold text-amber-900 transition-colors hover:bg-amber-100 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <FlaskConical className="h-3.5 w-3.5" />
            <span>Load Demo (Bhopal &rarr; Kanpur)</span>
          </button>
        )}
      </div>
    </form>
  )
}
