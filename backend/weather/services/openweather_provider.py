"""OpenWeather One Call 3.0 hourly fallback provider."""

from datetime import datetime, timezone
import logging
from typing import Optional

from django.conf import settings
import requests

from common.exceptions import ServiceUnavailableError
from weather.services.weather_provider import (
    CoordinateForecastSeries,
    HourlyWeatherPoint,
    convert_precip_to_in_hr,
    convert_wind_to_mph,
)

logger = logging.getLogger(__name__)


def _extract_1h_precip_mm(
    hour_obj: dict,
    field: str,
    other_field: str,
) -> Optional[float]:
    """Extract strict 1h mm precipitation without fabricating from 3h fields."""
    if field in hour_obj:
        val = hour_obj[field]
        if isinstance(val, dict) and '1h' in val and val['1h'] is not None:
            return float(val['1h'])
        return None

    # OpenWeather omits 'rain'/'snow' when dry; treat as 0.0 only when explicitly dry (pop == 0)
    # or when the companion precip field is present with a valid 1h value.
    if hour_obj.get('pop') == 0:
        return 0.0
    other_val = hour_obj.get(other_field)
    if isinstance(other_val, dict) and '1h' in other_val and other_val['1h'] is not None:
        return 0.0
    return None


def _parse_openweather_payload(
    lat: float,
    lon: float,
    payload: dict,
) -> CoordinateForecastSeries:
    hourly_list = payload.get('hourly')
    if not isinstance(hourly_list, list) or not hourly_list:
        raise ServiceUnavailableError(
            provider='openweather',
            message='Fallback weather provider returned an incomplete hourly forecast.',
        )

    series: dict[datetime, HourlyWeatherPoint] = {}
    parsed_times: list[datetime] = []

    for item in hourly_list:
        if not isinstance(item, dict) or 'dt' not in item:
            continue
        dt = datetime.fromtimestamp(int(item['dt']), tz=timezone.utc).replace(
            minute=0, second=0, microsecond=0
        )
        parsed_times.append(dt)

        raw_wind_ms = item.get('wind_speed')
        raw_rain_mm = _extract_1h_precip_mm(item, 'rain', 'snow')
        raw_snow_mm = _extract_1h_precip_mm(item, 'snow', 'rain')

        series[dt] = HourlyWeatherPoint(
            timestamp=dt,
            wind_speed_mph=convert_wind_to_mph(
                float(raw_wind_ms) if raw_wind_ms is not None else None,
                'm/s',
            ),
            rain_in_hr=convert_precip_to_in_hr(raw_rain_mm, 'mm'),
            snow_in_hr=convert_precip_to_in_hr(raw_snow_mm, 'mm'),
        )

    if not series:
        raise ServiceUnavailableError(
            provider='openweather',
            message='Fallback weather provider returned no usable hourly forecast entries.',
        )

    return CoordinateForecastSeries(
        lat=float(payload.get('lat', lat)),
        lon=float(payload.get('lon', lon)),
        hourly=series,
        horizon_start=min(parsed_times),
        horizon_end=max(parsed_times),
        provider='openweather',
    )


def fetch_openweather_for_coordinates(
    coordinates: list[tuple[float, float]],
) -> list[CoordinateForecastSeries]:
    """Fetch 48-hour 1-hourly forecasts from OpenWeather One Call 3.0."""
    api_key = getattr(settings, 'OPENWEATHER_API_KEY', '').strip()
    if not api_key:
        raise ServiceUnavailableError(
            provider='openweather',
            message='Fallback weather provider API key is not configured.',
        )

    headers = {'User-Agent': settings.GEOCODING_USER_AGENT}
    results: list[CoordinateForecastSeries] = []

    for lat, lon in coordinates:
        resp = None
        try:
            resp = requests.get(
                f'{settings.OPENWEATHER_BASE_URL}/onecall',
                params={
                    'lat': f'{lat:.4f}',
                    'lon': f'{lon:.4f}',
                    'exclude': 'current,minutely,daily,alerts',
                    'units': 'metric',
                    'appid': api_key,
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
            body_snippet = (
                raw_text[:300].replace('\n', ' ').replace(api_key, '[REDACTED]')
                if isinstance(raw_text, str)
                else ''
            )
            logger.error(
                'OpenWeather request failed | exc_type=%s | upstream_status=%s | coord=%s,%s | body=%s',
                type(exc).__name__,
                upstream_status,
                f'{lat:.2f}',
                f'{lon:.2f}',
                body_snippet,
            )
            if upstream_status in (401, 403):
                raise ServiceUnavailableError(
                    provider='openweather',
                    message='Fallback weather provider rejected the API key or One Call 3.0 subscription.',
                ) from exc
            if upstream_status == 429:
                raise ServiceUnavailableError(
                    provider='openweather',
                    message='Fallback weather provider rate limit reached. Please try again later.',
                    status_code=429,
                    code='rate_limit_exceeded',
                ) from exc
            raise ServiceUnavailableError(
                provider='openweather',
                message='Fallback weather forecast provider is currently unavailable.',
            ) from exc

        results.append(_parse_openweather_payload(lat, lon, payload))

    return results
