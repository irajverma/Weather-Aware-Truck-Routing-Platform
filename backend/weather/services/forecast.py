"""Weather forecast caching and arrival-time interpolation/matching."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from django.conf import settings
from django.core.cache import cache

from weather.services.weather_provider import (
    CoordinateForecastSeries,
    HourlyWeatherPoint,
    fetch_open_meteo_batch,
)


@dataclass
class WeatherSample:
    wind_speed_mph: Optional[float]
    rain_in_hr: Optional[float]
    snow_in_hr: Optional[float]
    weather_status: str  # 'complete' | 'partial' | 'unavailable'
    missing_fields: list[str]
    forecast_time: Optional[str]
    data_source: str = 'open-meteo'

    def to_dict(self) -> dict:
        return asdict(self)


def coord_cache_key(lat: float, lon: float) -> tuple[float, float]:
    """Snap coordinates to ~0.02 deg (~1.4 mi) grid for shared route/cache lookup."""
    return (round(lat, 2), round(lon, 2))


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
) -> dict[tuple[float, float], CoordinateForecastSeries]:
    """Retrieve cached or freshly batched Open-Meteo forecasts keyed by UTC date + snapped (lat, lon)."""
    snapped_unique = list(dict.fromkeys(coord_cache_key(lat, lon) for lat, lon in coordinates))
    utc_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    result: dict[tuple[float, float], CoordinateForecastSeries] = {}
    missing_coords: list[tuple[float, float]] = []

    for key_coord in snapped_unique:
        c_key = f'weather:openmeteo:{utc_date}:{key_coord[0]:.2f}:{key_coord[1]:.2f}'
        cached = cache.get(c_key)
        if cached is not None:
            result[key_coord] = _deserialize_series(cached)
        else:
            missing_coords.append(key_coord)

    if missing_coords:
        fetched = fetch_open_meteo_batch(missing_coords)
        for key_coord, series in zip(missing_coords, fetched):
            c_key = f'weather:openmeteo:{utc_date}:{key_coord[0]:.2f}:{key_coord[1]:.2f}'
            cache.set(c_key, _serialize_series(series), timeout=settings.WEATHER_CACHE_TTL_SECONDS)
            result[key_coord] = series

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
    )
