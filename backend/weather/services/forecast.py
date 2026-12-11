"""Weather forecast caching and arrival-time interpolation/matching."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import logging
import math
from typing import Optional

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError

from common.constants import OPEN_METEO_FORECAST_DAYS
from common.exceptions import ServiceUnavailableError
from weather.services.openweather_provider import fetch_openweather_for_coordinates
from weather.services.weather_provider import (
    CoordinateForecastSeries,
    HourlyWeatherPoint,
    fetch_open_meteo_batch,
)

logger = logging.getLogger(__name__)


def _safe_cache_get(key: str):
    try:
        return cache.get(key)
    except (DatabaseError, Exception) as exc:
        logger.warning('Weather cache read failed (%s): %s', type(exc).__name__, exc)
        return None


def _safe_cache_set(key: str, value: dict, timeout: int) -> None:
    try:
        cache.set(key, value, timeout=timeout)
    except (DatabaseError, Exception) as exc:
        logger.warning('Weather cache write failed (%s): %s', type(exc).__name__, exc)


@dataclass
class WeatherSample:
    wind_speed_mph: Optional[float]
    rain_in_hr: Optional[float]
    snow_in_hr: Optional[float]
    weather_status: str  # 'complete' | 'partial' | 'unavailable'
    missing_fields: list[str]
    forecast_time: Optional[str]
    data_source: str = 'open-meteo'
    temperature_f: Optional[float] = None

    def to_dict(self) -> dict:
        return asdict(self)


def coord_cache_key(lat: float, lon: float) -> tuple[float, float]:
    """Snap coordinates to 0.1 deg (~6.9 mi) grid matching NWP weather model resolution."""
    return (round(lat, 1), round(lon, 1))


def compute_required_forecast_days(
    target_end_dt: Optional[datetime],
    now_utc: Optional[datetime] = None,
) -> int:
    """Request the minimal Open-Meteo forecast_days (3 to 7) covering target_end_dt."""
    if target_end_dt is None:
        return 3
    ref_now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    day_start = ref_now.replace(hour=0, minute=0, second=0, microsecond=0)
    target_utc = target_end_dt.astimezone(timezone.utc)
    days_needed = math.ceil((target_utc - day_start).total_seconds() / 86400.0)
    return max(3, min(OPEN_METEO_FORECAST_DAYS, days_needed))


def _serialize_series(series: CoordinateForecastSeries) -> dict:
    return {
        'lat': series.lat,
        'lon': series.lon,
        'horizon_start': series.horizon_start.isoformat() if series.horizon_start else None,
        'horizon_end': series.horizon_end.isoformat() if series.horizon_end else None,
        'provider': series.provider,
        'hourly': {
            dt.isoformat(): {
                'w': pt.wind_speed_mph,
                'r': pt.rain_in_hr,
                's': pt.snow_in_hr,
            }
            for dt, pt in series.hourly.items()
        },
    }


def _deserialize_series(data: dict) -> CoordinateForecastSeries:
    hourly: dict[datetime, HourlyWeatherPoint] = {}
    for iso_str, vals in data['hourly'].items():
        dt = datetime.fromisoformat(iso_str).astimezone(timezone.utc)
        hourly[dt] = HourlyWeatherPoint(
            timestamp=dt,
            wind_speed_mph=vals['w'],
            rain_in_hr=vals['r'],
            snow_in_hr=vals['s'],
        )
    return CoordinateForecastSeries(
        lat=data['lat'],
        lon=data['lon'],
        hourly=hourly,
        horizon_start=datetime.fromisoformat(data['horizon_start']).astimezone(timezone.utc)
        if data['horizon_start']
        else None,
        horizon_end=datetime.fromisoformat(data['horizon_end']).astimezone(timezone.utc)
        if data['horizon_end']
        else None,
        provider=data.get('provider', 'open-meteo'),
    )


def get_forecasts_for_coordinates(
    coordinates: list[tuple[float, float]],
    target_end_dt: Optional[datetime] = None,
) -> dict[tuple[float, float], CoordinateForecastSeries]:
    """Retrieve cached or freshly fetched forecasts (Open-Meteo primary, OpenWeather fallback)."""
    snapped_unique = list(dict.fromkeys(coord_cache_key(lat, lon) for lat, lon in coordinates))
    utc_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    forecast_days = compute_required_forecast_days(target_end_dt)
    result: dict[tuple[float, float], CoordinateForecastSeries] = {}
    missing_coords: list[tuple[float, float]] = []

    for key_coord in snapped_unique:
        cached = None
        for d in range(forecast_days, OPEN_METEO_FORECAST_DAYS + 1):
            c_key = f'weather:openmeteo:{utc_date}:d{d}:{key_coord[0]:.1f}:{key_coord[1]:.1f}'
            cached = _safe_cache_get(c_key)
            if cached is not None:
                break
        if cached is not None:
            result[key_coord] = _deserialize_series(cached)
        else:
            missing_coords.append(key_coord)

    if missing_coords:
        try:
            fetched = fetch_open_meteo_batch(missing_coords, forecast_days=forecast_days)
            for key_coord, series in zip(missing_coords, fetched):
                c_key = f'weather:openmeteo:{utc_date}:d{forecast_days}:{key_coord[0]:.1f}:{key_coord[1]:.1f}'
                _safe_cache_set(c_key, _serialize_series(series), timeout=settings.WEATHER_CACHE_TTL_SECONDS)
                result[key_coord] = series
        except ServiceUnavailableError as primary_exc:
            if not getattr(settings, 'OPENWEATHER_API_KEY', '').strip():
                raise
            logger.warning(
                'Primary weather provider (%s) failed (%s, status=%s); falling back to openweather.',
                primary_exc.provider,
                primary_exc.code,
                primary_exc.status_code,
            )
            ow_missing: list[tuple[float, float]] = []
            for key_coord in missing_coords:
                ow_key = f'weather:openweather:{utc_date}:h48:{key_coord[0]:.1f}:{key_coord[1]:.1f}'
                ow_cached = _safe_cache_get(ow_key)
                if ow_cached is not None:
                    result[key_coord] = _deserialize_series(ow_cached)
                else:
                    ow_missing.append(key_coord)
            if ow_missing:
                ow_fetched = fetch_openweather_for_coordinates(ow_missing)
                for key_coord, series in zip(ow_missing, ow_fetched):
                    ow_key = f'weather:openweather:{utc_date}:h48:{key_coord[0]:.1f}:{key_coord[1]:.1f}'
                    _safe_cache_set(ow_key, _serialize_series(series), timeout=settings.WEATHER_CACHE_TTL_SECONDS)
                    result[key_coord] = series

    if result:
        providers_used = sorted({s.provider for s in result.values()})
        logger.info(
            'Weather forecasts supplied | providers=%s | grid_coords=%s',
            ','.join(providers_used),
            len(result),
        )

    return result


def match_weather_at_time(
    series: Optional[CoordinateForecastSeries],
    target_dt: datetime,
) -> WeatherSample:
    """Match target UTC datetime to nearest forecast hour within provider horizon."""
    if series is None or not series.hourly or series.horizon_start is None or series.horizon_end is None:
        return WeatherSample(
            wind_speed_mph=None,
            rain_in_hr=None,
            snow_in_hr=None,
            weather_status='unavailable',
            missing_fields=['wind_speed_10m', 'rain', 'snowfall'],
            forecast_time=None,
        )

    target_utc = target_dt.astimezone(timezone.utc)
    if (
        target_utc < series.horizon_start - timedelta(minutes=30)
        or target_utc > series.horizon_end + timedelta(minutes=30)
    ):
        return WeatherSample(
            wind_speed_mph=None,
            rain_in_hr=None,
            snow_in_hr=None,
            weather_status='unavailable',
            missing_fields=['wind_speed_10m', 'rain', 'snowfall'],
            forecast_time=None,
        )

    # Round to nearest UTC hour
    rounded = target_utc.replace(minute=0, second=0, microsecond=0)
    if target_utc.minute >= 30:
        rounded += timedelta(hours=1)

    point = series.hourly.get(rounded)
    if point is None:
        # Fallback to closest available hour within 60 minutes
        closest_dt = min(series.hourly.keys(), key=lambda dt: abs((dt - target_utc).total_seconds()))
        if abs((closest_dt - target_utc).total_seconds()) <= 3600:
            point = series.hourly[closest_dt]
            rounded = closest_dt

    if point is None:
        return WeatherSample(
            wind_speed_mph=None,
            rain_in_hr=None,
            snow_in_hr=None,
            weather_status='unavailable',
            missing_fields=['wind_speed_10m', 'rain', 'snowfall'],
            forecast_time=None,
        )

    missing_fields: list[str] = []
    if point.wind_speed_mph is None:
        missing_fields.append('wind_speed_10m')
    if point.rain_in_hr is None:
        missing_fields.append('rain')
    if point.snow_in_hr is None:
        missing_fields.append('snowfall')

    if len(missing_fields) == 3:
        status = 'unavailable'
    elif missing_fields:
        status = 'partial'
    else:
        status = 'complete'

    return WeatherSample(
        wind_speed_mph=point.wind_speed_mph,
        rain_in_hr=point.rain_in_hr,
        snow_in_hr=point.snow_in_hr,
        weather_status=status,
        missing_fields=missing_fields,
        forecast_time=rounded.isoformat(),
        data_source=series.provider,
        temperature_f=point.temperature_f,
    )
