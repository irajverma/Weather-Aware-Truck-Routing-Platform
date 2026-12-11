"""Deterministic Demo Mode service for Bhopal, MP -> Kanpur, UP."""

from datetime import datetime, timedelta, timezone
import math

from common.constants import MAX_FORECAST_SLIDER_HOURS, METERS_PER_MILE
from common.exceptions import ServiceUnavailableError, UpstreamNotFoundError
from risk.engine import evaluate_route_risk
from risk.recommendation import rank_and_recommend_routes
from routing.services.checkpoints import generate_checkpoints
from routing.services.routing_provider import RawRoute, fetch_alternative_routes
from weather.services.forecast import coord_cache_key, match_weather_at_time
from weather.services.weather_provider import CoordinateForecastSeries, HourlyWeatherPoint

DEMO_ORIGIN = {
    'label': 'Bhopal, Madhya Pradesh, India',
    'lat': 23.2599,
    'lon': 77.4126,
    'city': 'Bhopal',
    'state': 'Madhya Pradesh',
    'country': 'India',
    'provider': 'demo',
}

DEMO_DESTINATION = {
    'label': 'Kanpur, Uttar Pradesh, India',
    'lat': 26.4499,
    'lon': 80.3319,
    'city': 'Kanpur',
    'state': 'Uttar Pradesh',
    'country': 'India',
    'provider': 'demo',
}

DEMO_LOAD_WEIGHT_LBS = 38000.0
DEMO_INTERVAL_MILES = 25


def _illustrative_bhopal_kanpur_routes() -> list[RawRoute]:
    """Geographically plausible fallback corridors when OSRM is unreachable."""
    return [
        RawRoute(
            route_id='route-1',
            name='Primary Route via NH-46 & NH-27 (Jhansi Corridor) [Illustrative]',
            distance_meters=332.0 * METERS_PER_MILE,
            duration_seconds=6.5 * 3600.0,
            geometry=[
                (23.2599, 77.4126),  # Bhopal
                (23.5204, 77.8120),  # Vidisha
                (24.1850, 78.1510),  # Bina
                (24.6879, 78.4120),  # Lalitpur
                (25.4484, 78.5685),  # Jhansi
                (25.9870, 79.4520),  # Orai
                (26.2100, 79.8800),  # Bhognipur
                (26.4499, 80.3319),  # Kanpur
            ],
        ),
        RawRoute(
            route_id='route-2',
            name='Alternative 1 via Sagar & Hamirpur [Illustrative]',
            distance_meters=354.0 * METERS_PER_MILE,
            duration_seconds=7.2 * 3600.0,
            geometry=[
                (23.2599, 77.4126),  # Bhopal
                (23.4500, 77.9500),  # Raisen/Gyaraspur
                (23.8388, 78.7378),  # Sagar
                (24.9164, 79.5812),  # Chhatarpur
                (25.2910, 79.8730),  # Mahoba
                (25.9560, 80.1500),  # Hamirpur
                (26.4499, 80.3319),  # Kanpur
            ],
        ),
        RawRoute(
            route_id='route-3',
            name='Alternative 2 via Guna & Etawah [Illustrative]',
            distance_meters=388.0 * METERS_PER_MILE,
            duration_seconds=7.8 * 3600.0,
            geometry=[
                (23.2599, 77.4126),  # Bhopal
                (24.0200, 77.2600),  # Biaora
                (24.6470, 77.3130),  # Guna
                (25.4240, 77.6610),  # Shivpuri
                (26.2183, 78.1828),  # Gwalior
                (26.7769, 79.0210),  # Etawah
                (26.4499, 80.3319),  # Kanpur
            ],
        ),
    ]


def _simulated_weather_point(
    route_idx: int,
    progress_ratio: float,
    offset_hour: int,
    ts: datetime,
) -> HourlyWeatherPoint:
    """Generate deterministic, spatially and temporally varying weather for demo."""
    # Shift storm cell smoothly along route over 0-48h slider
    storm_center = 0.45 + 0.18 * math.sin((offset_hour / 48.0) * 2.0 * math.pi)
    dist_from_cell = abs(progress_ratio - storm_center)
    intensity = max(0.0, 1.0 - dist_from_cell / 0.28)
    diurnal = math.sin(((offset_hour % 24) / 24.0) * math.pi)
    temp_f = round(58.0 + 16.0 * diurnal - 6.0 * intensity, 1)

    if route_idx == 0:
        # Primary route hits severe crosswinds (46+ mph -> No Travel with 38k lb load) & heavy rain
        wind = round(16.0 + 33.0 * intensity + 2.0 * math.cos(offset_hour * 0.3), 1)
        rain = round(0.62 * intensity, 2) if intensity > 0.2 else 0.0
        snow = round(0.25 * intensity, 2) if intensity > 0.75 else 0.0
    elif route_idx == 1:
        # Alternative 1 stays safer: Low to Moderate winds/rain -> becomes Recommended
        wind = round(12.0 + 16.0 * intensity, 1)
        rain = round(0.16 * intensity, 2) if intensity > 0.4 else 0.0
        snow = 0.0
    else:
        # Alternative 2 hits High rain/wind band
        wind = round(18.0 + 20.0 * intensity, 1)
        rain = round(0.42 * intensity, 2) if intensity > 0.25 else 0.0
        snow = round(0.65 * intensity, 2) if intensity > 0.65 else 0.0

    return HourlyWeatherPoint(
        timestamp=ts,
        wind_speed_mph=wind,
        rain_in_hr=rain,
        snow_in_hr=snow,
        temperature_f=temp_f,
    )


def build_demo_analysis(departure_dt_utc: datetime) -> dict:
    """Build deterministic Bhopal -> Kanpur demo analysis using real risk engine."""
    base_hour = departure_dt_utc.replace(minute=0, second=0, microsecond=0)

    geometry_source = 'osrm'
    try:
        routing_result = fetch_alternative_routes(
            origin_lat=DEMO_ORIGIN['lat'],
            origin_lon=DEMO_ORIGIN['lon'],
            dest_lat=DEMO_DESTINATION['lat'],
            dest_lon=DEMO_DESTINATION['lon'],
            requested_alternatives=3,
        )
        raw_routes = routing_result.routes
        routing_note = routing_result.alternative_routes_note
    except (ServiceUnavailableError, UpstreamNotFoundError):
        raw_routes = _illustrative_bhopal_kanpur_routes()
        geometry_source = 'illustrative_fallback'
        routing_note = (
            'Using illustrative Bhopal -> Kanpur corridor geometry (live routing service unavailable).'
        )

    evaluated_routes = []
    for route_idx, rt in enumerate(raw_routes):
        checkpoints, duration_source = generate_checkpoints(
            route=rt,
            departure_dt=departure_dt_utc,
            interval_miles=DEMO_INTERVAL_MILES,
        )
        total_miles = max(1.0, rt.distance_miles)

        forecasts_by_coord: dict[tuple[float, float], CoordinateForecastSeries] = {}
        weather_samples = []

        for cp in checkpoints:
            progress = min(1.0, max(0.0, cp.distance_miles / total_miles))
            hourly: dict[datetime, HourlyWeatherPoint] = {}
            for offset in range(MAX_FORECAST_SLIDER_HOURS + 1):
                ts = base_hour + timedelta(hours=offset)
                hourly[ts] = _simulated_weather_point(route_idx, progress, offset, ts)

            series = CoordinateForecastSeries(
                lat=cp.lat,
                lon=cp.lon,
                hourly=hourly,
                horizon_start=base_hour,
                horizon_end=base_hour + timedelta(hours=MAX_FORECAST_SLIDER_HOURS),
                provider='demo-simulated',
            )
            forecasts_by_coord[coord_cache_key(cp.lat, cp.lon)] = series
            cp_eta = datetime.fromisoformat(cp.eta_iso).astimezone(timezone.utc)
            weather_samples.append(match_weather_at_time(series, cp_eta))

        evaluated_routes.append(
            evaluate_route_risk(
                route_id=rt.route_id,
                name=rt.name,
                distance_miles=rt.distance_miles,
                duration_seconds=rt.duration_seconds,
                duration_source=duration_source,
                geometry=rt.geometry,
                checkpoints=checkpoints,
                weather_samples=weather_samples,
                load_weight_lbs=DEMO_LOAD_WEIGHT_LBS,
                forecasts_by_coord=forecasts_by_coord,
                departure_dt=departure_dt_utc,
            )
        )

    ranked_routes, overall_recommendation = rank_and_recommend_routes(evaluated_routes)

    return {
        'is_demo': True,
        'demo_banner': 'DEMO DATA — SIMULATED WEATHER',
        'request': {
            'origin': DEMO_ORIGIN,
            'destination': DEMO_DESTINATION,
            'departure_iso': departure_dt_utc.isoformat(),
            'load_weight_lbs': DEMO_LOAD_WEIGHT_LBS,
            'sampling_interval_miles': DEMO_INTERVAL_MILES,
        },
        'routing_metadata': {
            'provider': geometry_source,
            'requested_alternatives': 3,
            'returned_alternatives': len(ranked_routes),
            'alternative_routes_note': routing_note,
        },
        'weather_metadata': {
            'provider': 'demo-simulated',
            'forecast_horizon_end_iso': (
                base_hour + timedelta(hours=MAX_FORECAST_SLIDER_HOURS)
            ).isoformat(),
            'slider_max_hours': MAX_FORECAST_SLIDER_HOURS,
            'departure_within_horizon': True,
            'notes': [
                'DEMO DATA — SIMULATED WEATHER: Readings are deterministic illustrative forecasts for demonstration only.'
            ],
        },
        'overall_recommendation': overall_recommendation,
        'routes': ranked_routes,
    }
