import { Loader2, MapPin, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { searchLocations } from '../../services/api'
import type { GeocodeResult } from '../../types/api'

interface LocationAutocompleteProps {
  label: string
  placeholder: string
  value: string
  selectedCoords: GeocodeResult | null
  onChangeText: (text: string) => void
  onSelectLocation: (loc: GeocodeResult | null) => void
  error?: string
}

export function LocationAutocomplete({
  label,
  placeholder,
  value,
  selectedCoords,
  onChangeText,
  onSelectLocation,
  error,
}: LocationAutocompleteProps) {
  const inputId = useId()
  const containerRef = useRef<HTMLDivElement>(null)
  const [suggestions, setSuggestions] = useState<GeocodeResult[]>([])
  const [isOpen, setIsOpen] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const [lookupError, setLookupError] = useState<string | null>(null)

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [])

  useEffect(() => {
    const trimmed = value.trim()
    if (trimmed.length < 3 || (selectedCoords && selectedCoords.label === value)) {
      return
    }

    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      setIsLoading(true)
      setLookupError(null)
      try {
        const res = await searchLocations(trimmed, controller.signal)
        setSuggestions(res.results)
        setIsOpen(true)
        setActiveIndex(-1)
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          setLookupError('Location lookup unavailable; will geocode on submit.')
          setSuggestions([])
        }
      } finally {
        setIsLoading(false)
      }
    }, 350)

    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [value, selectedCoords])

  const choose = (item: GeocodeResult) => {
    onChangeText(item.label)
    onSelectLocation(item)
    setSuggestions([])
    setIsOpen(false)
  }

  return (
    <div ref={containerRef} className="relative">
      <label htmlFor={inputId} className="block text-xs font-medium text-slate-700">
        {label}
      </label>
      <div className="relative mt-1">
        <MapPin className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-slate-400" />
        <input
          id={inputId}
          type="text"
          value={value}
          placeholder={placeholder}
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={isOpen && suggestions.length > 0}
          onChange={(e) => {
            const nextVal = e.target.value
            onChangeText(nextVal)
            if (selectedCoords) onSelectLocation(null)
            if (nextVal.trim().length < 3) {
              setSuggestions([])
              setIsLoading(false)
              setLookupError(null)
            }
          }}
          onFocus={() => {
            if (suggestions.length > 0) setIsOpen(true)
          }}
          onKeyDown={(e) => {
            if (!isOpen || suggestions.length === 0) return
            if (e.key === 'ArrowDown') {
              e.preventDefault()
              setActiveIndex((prev) => (prev + 1) % suggestions.length)
            } else if (e.key === 'ArrowUp') {
              e.preventDefault()
              setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1))
            } else if (e.key === 'Enter' && activeIndex >= 0) {
              e.preventDefault()
              choose(suggestions[activeIndex])
            } else if (e.key === 'Escape') {
              setIsOpen(false)
            }
          }}
          className={`w-full rounded-lg border bg-white py-2 pr-8 pl-8 text-sm text-slate-900 placeholder:text-slate-400 focus:ring-2 focus:outline-none ${
            error
              ? 'border-red-300 focus:border-red-500 focus:ring-red-200'
              : 'border-slate-300 focus:border-slate-900 focus:ring-slate-200'
          }`}
        />
        {isLoading ? (
          <Loader2 className="absolute top-2.5 right-2.5 h-4 w-4 animate-spin text-slate-400" />
        ) : value ? (
          <button
            type="button"
            aria-label={`Clear ${label}`}
            onClick={() => {
              onChangeText('')
              onSelectLocation(null)
              setSuggestions([])
            }}
            className="absolute top-2 right-2 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        ) : null}
      </div>

      {selectedCoords && (
        <p className="mt-1 text-[11px] text-emerald-700">
          Verified coordinates: {selectedCoords.lat.toFixed(3)}, {selectedCoords.lon.toFixed(3)}
        </p>
      )}
      {lookupError && <p className="mt-1 text-[11px] text-amber-700">{lookupError}</p>}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}

      {isOpen && suggestions.length > 0 && (
        <ul
          role="listbox"
          className="absolute z-30 mt-1 max-h-56 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {suggestions.map((item, idx) => (
            <li key={`${item.label}-${item.lat}-${item.lon}`}>
              <button
                type="button"
                role="option"
                aria-selected={idx === activeIndex}
                onClick={() => choose(item)}
                className={`flex w-full items-start gap-2 px-3 py-2 text-left text-xs ${
                  idx === activeIndex ? 'bg-slate-100 text-slate-900' : 'text-slate-700 hover:bg-slate-50'
                }`}
              >
                <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                <div>
                  <div className="font-medium text-slate-900">{item.label}</div>
                  <div className="text-[11px] text-slate-500">
                    {item.lat.toFixed(3)}, {item.lon.toFixed(3)}
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
