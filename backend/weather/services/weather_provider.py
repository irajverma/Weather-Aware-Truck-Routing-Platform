"""Open-Meteo batch weather provider with accurate unit conversions."""

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from typing import Optional

from django.conf import settings
import requests

from common.constants import (
    CM_TO_INCHES,
    KMH_TO_MPH,
    MM_TO_INCHES,
    OPEN_METEO_FORECAST_DAYS,
)
from common.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

MAX_COORDS_PER_BATCH = 40


@dataclass
class HourlyWeatherPoint:
    timestamp: datetime
    wind_speed_mph: Optional[float]
    rain_in_hr: Optional[float]
    snow_in_hr: Optional[float]
    temperature_f: Optional[float] = None


@dataclass
class CoordinateForecastSeries:
    lat: float
    lon: float
    hourly: dict[datetime, HourlyWeatherPoint]
    horizon_start: Optional[datetime]
    horizon_end: Optional[datetime]
    provider: str = 'open-meteo'


def convert_wind_to_mph(value: Optional[float], unit: str) -> Optional[float]:
    if value is None:
        return None
    normalized = (unit or '').lower().strip()
    if normalized in ('mp/h', 'mph'):
        return round(float(value), 2)
    if normalized in ('km/h', 'kmh'):
        return round(float(value) * KMH_TO_MPH, 2)
    if normalized in ('m/s', 'ms'):
        return round(float(value) * 2.2369362920544, 2)
    if normalized in ('kn', 'knots'):
        return round(float(value) * 1.1507794480235, 2)
    raise ValueError(f'Unsupported wind unit from weather provider: {unit}')


def convert_precip_to_in_hr(value: Optional[float], unit: str) -> Optional[float]:
    if value is None:
        return None
    normalized = (unit or '').lower().strip()
    if normalized in ('inch', 'in', 'inches'):
        return round(float(value), 4)
    if normalized == 'mm':
        return round(float(value) * MM_TO_INCHES, 4)
    if normalized == 'cm':
        return round(float(value) * CM_TO_INCHES, 4)
    raise ValueError(f'Unsupported precipitation unit from weather provider: {unit}')


def _parse_iso_utc(ts_str: str) -> datetime:
    dt = datetime.fromisoformat(ts_str.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_single_location_payload(item: dict) -> CoordinateForecastSeries:
    units = item.get('hourly_units', {})
    hourly_block = item.get('hourly', {})
    times = hourly_block.get('time', [])
    winds = hourly_block.get('wind_speed_10m', [])
    rains = hourly_block.get('rain', [])
    snows = hourly_block.get('snowfall', [])

    wind_unit = units.get('wind_speed_10m', 'km/h')
    rain_unit = units.get('rain', 'mm')
    snow_unit = units.get('snowfall', 'cm')

    series: dict[datetime, HourlyWeatherPoint] = {}
    parsed_times: list[datetime] = []

    for idx, ts_str in enumerate(times):
        dt = _parse_iso_utc(ts_str)
        parsed_times.append(dt)
        raw_wind = winds[idx] if idx < len(winds) else None
        raw_rain = rains[idx] if idx < len(rains) else None
        raw_snow = snows[idx] if idx < len(snows) else None

        series[dt] = HourlyWeatherPoint(
            timestamp=dt,
            wind_speed_mph=convert_wind_to_mph(raw_wind, wind_unit),
            rain_in_hr=convert_precip_to_in_hr(raw_rain, rain_unit),
            snow_in_hr=convert_precip_to_in_hr(raw_snow, snow_unit),
        )

    return CoordinateForecastSeries(
        lat=float(item['latitude']),
        lon=float(item['longitude']),
        hourly=series,
        horizon_start=min(parsed_times) if parsed_times else None,
        horizon_end=max(parsed_times) if parsed_times else None,
    )


def fetch_open_meteo_batch(
    coordinates: list[tuple[float, float]],
    forecast_days: int = OPEN_METEO_FORECAST_DAYS,
) -> list[CoordinateForecastSeries]:
    """Fetch hourly wind, rain, and snowfall forecasts in chunked batches."""
    if not coordinates:
        return []

    results: list[CoordinateForecastSeries] = []
    headers = {'User-Agent': settings.GEOCODING_USER_AGENT}

    for start in range(0, len(coordinates), MAX_COORDS_PER_BATCH):
        chunk = coordinates[start : start + MAX_COORDS_PER_BATCH]
        lat_param = ','.join(f'{lat:.4f}' for lat, _ in chunk)
        lon_param = ','.join(f'{lon:.4f}' for _, lon in chunk)

        resp = None
        try:
            resp = requests.get(
                f'{settings.OPEN_METEO_BASE_URL}/forecast',
                params={
                    'latitude': lat_param,
                    'longitude': lon_param,
                    'hourly': 'wind_speed_10m,rain,snowfall',
                    'wind_speed_unit': 'kmh',
                    'precipitation_unit': 'mm',
                    'timezone': 'UTC',
                    'forecast_days': str(forecast_days),
                },
                headers=headers,
                timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            err_resp = getattr(exc, 'response', None) or resp
            upstream_status = getattr(err_resp, 'status_code', None)
            raw_text = getattr(err_resp, 'text', '')
            body_snippet = raw_text[:300].replace('\n', ' ') if isinstance(raw_text, str) else ''
            logger.error(
                'Open-Meteo request failed | exc_type=%s | upstream_status=%s | batch_size=%s | '
                'total_coords=%s | forecast_days=%s | sample_coord=%s | message=%s | body=%s',
                type(exc).__name__,
                upstream_status,
                len(chunk),
                len(coordinates),
                forecast_days,
                f'{chunk[0][0]:.2f},{chunk[0][1]:.2f}',
                str(exc),
                body_snippet,
            )
            if upstream_status == 429:
                is_daily_limit = 'daily' in body_snippet.lower()
                user_msg = (
                    'Weather provider daily API quota has been reached. Please try again later.'
                    if is_daily_limit
                    else 'Weather provider rate limit reached. Please wait a moment and try again.'
                )
                raise ServiceUnavailableError(
                    provider='open-meteo',
                    message=user_msg,
                    status_code=429,
                    code='rate_limit_exceeded',
                ) from exc
            raise ServiceUnavailableError(
                provider='open-meteo',
                message='Weather forecast provider is currently unavailable.',
            ) from exc

        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(chunk):
            logger.error(
                'Open-Meteo batch length mismatch | expected=%s | actual=%s | sample_coord=%s',
                len(chunk),
                len(items),
                f'{chunk[0][0]:.2f},{chunk[0][1]:.2f}',
            )
            raise ServiceUnavailableError(
                provider='open-meteo',
                message='Unexpected batch response length from weather provider.',
            )

        for item in items:
            results.append(_parse_single_location_payload(item))

    return results
