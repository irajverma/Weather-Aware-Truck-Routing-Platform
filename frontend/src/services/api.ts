import type {
  AnalyzeRoutesRequest,
  AnalyzeRoutesResponse,
  GeocodeResult,
  HealthResponse,
} from '../types/api'

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  code?: string
  details?: unknown

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })

  const text = await response.text()
  let parsed: Record<string, unknown> | null = null
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>
    } catch {
      parsed = null
    }
  }

  if (!response.ok) {
    const errObj = (parsed?.error ?? {}) as Record<string, unknown>
    const message =
      typeof errObj.message === 'string'
        ? errObj.message
        : `Request failed with status ${response.status}`
    throw new ApiError(
      message,
      response.status,
      typeof errObj.code === 'string' ? errObj.code : undefined,
      errObj.details,
    )
  }

  return parsed as T
}

export async function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/health/')
}

export async function searchLocations(
  query: string,
  signal?: AbortSignal,
): Promise<{ results: GeocodeResult[] }> {
  const params = new URLSearchParams({ q: query })
  return requestJson<{ results: GeocodeResult[] }>(`/api/routes/geocode/?${params.toString()}`, {
    signal,
  })
}

export async function analyzeRoutes(
  payload: AnalyzeRoutesRequest,
): Promise<AnalyzeRoutesResponse> {
  return requestJson<AnalyzeRoutesResponse>('/api/routes/analyze/', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function loadDemoRoutes(params?: {
  departure_date?: string
  departure_time?: string
  departure_timezone?: string
}): Promise<AnalyzeRoutesResponse> {
  return requestJson<AnalyzeRoutesResponse>('/api/routes/demo/', {
    method: 'POST',
    body: JSON.stringify(params ?? {}),
  })
}
