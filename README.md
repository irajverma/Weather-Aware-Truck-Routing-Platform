# Weather-Aware Truck Routing Platform

A full-stack transportation intelligence application that evaluates driving route alternatives by sampling weather forecasts along exact route geometry at each checkpoint's estimated arrival time (ETA), applying cargo-weight risk rules, and recommending the safest route using deterministic lexicographical ranking.

---

## Architecture Overview

```text
├── backend/
│   ├── config/                 # Django settings, root URL routing, WSGI
│   ├── common/                 # Health endpoint, shared unit constants, structured API error handler
│   ├── routing/
│   │   ├── services/
│   │   │   ├── geocoding.py        # Photon autocomplete + Nominatim fallback + caching
│   │   │   ├── routing_provider.py # OSRM multi-route alternatives + segment annotations
│   │   │   └── checkpoints.py      # Polyline sampling (10/25/50 mi + dest) & ETA interpolation
│   │   ├── serializers.py          # Request validation & timezone-to-UTC conversion
│   │   ├── views.py                # /api/routes/geocode/ and /api/routes/analyze/
│   │   └── tests.py                # Routing, checkpoint, and mocked pipeline tests
│   ├── weather/
│   │   ├── services/
│   │   │   ├── weather_provider.py # Open-Meteo chunked batch client & unit conversions
│   │   │   └── forecast.py         # Cache layer, ETA matching, horizon enforcement
│   │   ├── views.py                # /api/weather/forecast/
│   │   └── tests.py                # Unit conversion, batching, caching, missing-data tests
│   └── risk/
│       ├── classification.py       # Wind/rain/snow thresholds & cargo load adjustments
│       ├── engine.py               # Distance-weighted route metrics & 0-48h timelines
│       ├── recommendation.py       # Lexicographical route ranking & No-Travel warnings
│       └── tests.py                # Boundary, load-rule, and ranking unit tests
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── common/Header.tsx
│       │   ├── forms/              # Debounced LocationAutocomplete & RoutePlannerForm
│       │   ├── map/RouteMap.tsx    # Imperative Leaflet + Canvas heatmap & checkpoint popups
│       │   ├── routes/             # RouteComparisonPanel & CheckpointListPanel
│       │   └── weather/            # WeatherTimelineSlider (0-48h + overlay switcher)
│       ├── pages/                  # DashboardPage & MethodologyPage
│       ├── services/api.ts         # Typed REST client
│       ├── types/api.ts            # TypeScript contracts
│       └── utils/risk.ts           # Risk palette & timeline selectors
├── .env.example
├── render.yaml
└── README.md
```

---

## Risk Calculation Engine

All risk classification, load adjustments, route-level metrics, and ranking live exclusively in `backend/risk/`.

### 1. Thresholds & Boundary Convention

- **Wind Speed (mph)** — half-open intervals `[lower, upper)`:
  - `Low`: `< 25.0`
  - `Moderate`: `25.0 <= wind < 35.0`
  - `High`: `35.0 <= wind < 45.0`
  - `Severe`: `45.0 <= wind < 55.0`
  - `No Travel`: `>= 55.0`
- **Rainfall Intensity (in/hr)**:
  - `Low`: `< 0.10` | `Moderate`: `0.10 – 0.25` | `High`: `> 0.25 – 0.50` | `Severe`: `> 0.50 – 1.00` | `No Travel`: `> 1.00`
- **Snowfall Intensity (in/hr)**:
  - `Low`: `< 0.5` | `Moderate`: `0.5 – 1.0` | `High`: `> 1.0 – 2.0` | `Severe`: `> 2.0 – 3.0` | `No Travel`: `> 3.0`

### 2. Truck Load Rules

1. `wind >= 55.0 mph` → **No Travel** regardless of cargo weight.
2. `45.0 <= wind < 55.0 mph` and `load > 30,000 lb` → escalated to **No Travel**.
3. `35.0 <= wind < 45.0 mph` and `load > 40,000 lb` → escalated to **Severe**.
4. Load adjustments never downgrade weather risk.

### 3. Combined Checkpoint Risk & Missing Data Policy

- Wind (post-load), rain, and snow are evaluated independently; `final_risk` is the maximum across `Low < Moderate < High < Severe < No Travel`.
- Missing snowfall, rain, or wind is **never** assumed to be `0`. Forecasts outside Open-Meteo's horizon or missing fields produce `unavailable` / `reduced` confidence without inflating `Low` risk miles.

### 4. Route Metrics & Lexicographical Recommendation

- Each checkpoint represents a midpoint-bounded distance interval along the route so risk-affected miles sum to total route distance.
- Numeric risk mapping for `average_risk_score`: `Low = 0`, `Moderate = 1`, `High = 2`, `Severe = 3`, `No Travel = 4` (distance-weighted mean over checkpoints with valid risk).
- Routes are ranked lexicographically in ascending order of:
  1. Presence / miles of `No Travel` exposure (viable routes always rank above `No Travel` routes)
  2. `Severe` risk miles
  3. `High` risk miles
  4. `average_risk_score`
  5. Estimated travel duration (seconds)
- If **all** returned routes contain `No Travel` conditions, `recommended_route_id` is `null` and a prominent safety warning states that no route is currently suitable.

---

## External APIs & Known Limitations

| Service | Provider | Notes & Limitations |
|---|---|---|
| **Routing** | **OSRM** (`router.project-osrm.org`) | Free, global interstate coverage, provides GeoJSON polylines and segment `annotations=duration,distance`. Public OSRM returns 1–3 distinct routes depending on corridor topology; fewer than 3 routes are reported transparently and never duplicated. *(OpenRouteService was evaluated and avoided as default because its `alternative_routes` endpoint caps distances at 100 km.)* |
| **Geocoding** | **Photon** (`photon.komoot.io`) + **Nominatim** fallback | Proxied through Django with server-side caching (`GEOCODE_CACHE_TTL_SECONDS`) and debounced (`350ms`) on the frontend to respect public fair-use policies. |
| **Weather** | **Open-Meteo** (`api.open-meteo.com`) | Batched in chunks of up to 40 snapped coordinates (`~0.02°`), queried in metric (`km/h`, `mm`, `cm`), and converted accurately to `mph` and `in/hr`. Forecast horizon is 7 days (168 hours UTC). Beyond this horizon, checkpoints report `unavailable` honestly. |

---

## Local Setup

### Prerequisites
- Python 3.12+
- Node.js 20+ and npm

### 1. Environment Variables
Copy `.env.example` to `.env` at the repository root (optional for local dev; safe defaults are preconfigured):

```bash
cp .env.example .env
```

### 2. Backend Setup (Django + DRF)

```bash
cd backend
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8000
```

### 3. Frontend Setup (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

---

## REST API Documentation

### `GET /api/health/`
Returns service, database, cache, and configured provider status.

### `GET /api/routes/geocode/?q=<query>&limit=5`
Searches matching locations for origin/destination autocomplete (`q` min 2 chars).

### `POST /api/routes/analyze/`
Request body:
```json
{
  "origin": "Chicago, IL",
  "destination": "St. Louis, MO",
  "departure_date": "2026-12-12",
  "departure_time": "08:00",
  "departure_timezone": "America/Chicago",
  "load_weight_lbs": 38000,
  "sampling_interval_miles": 25
}
```
Returns geocoded endpoints, routing & weather metadata, overall recommendation, ranked routes with risk distributions, polyline geometry, ETA-matched checkpoints, and `0–48h` hourly checkpoint timelines.

### `GET /api/weather/forecast/?lat=41.88&lon=-87.63&timestamp=2026-12-12T12:00:00Z`
Returns converted hourly weather metrics (`wind_speed_mph`, `rain_in_hr`, `snow_in_hr`) and forecast horizon bounds for comma-separated coordinates.

---

## Testing

All automated tests mock external HTTP providers and run completely offline:

### Backend Tests
```bash
cd backend
.\.venv\Scripts\python.exe manage.py test common routing weather risk
```

### Frontend Tests, Lint & Build
```bash
cd frontend
npm test
npm run lint
npm run build
```

---

## Deployment

### Backend (Render / Railway + PostgreSQL)
- Included files: `render.yaml`, `backend/Procfile`, `backend/build.sh`.
- Install PostgreSQL driver (`psycopg[binary]` or `psycopg2-binary`) when attaching a managed PostgreSQL instance and set `DATABASE_URL`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, and `CORS_ALLOWED_ORIGINS`.

### Frontend (Vercel)
- Included file: `frontend/vercel.json` (SPA fallback rewrite).
- Set `Root Directory` to `frontend` and configure `VITE_API_BASE_URL` to your deployed backend origin (e.g., `https://weather-truck-routing-api.onrender.com`).
