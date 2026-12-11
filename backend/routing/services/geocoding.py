"""Geocoding and autocomplete service using Photon with Nominatim fallback."""

from dataclasses import asdict, dataclass
import hashlib
import logging
from typing import Optional

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError
import requests

from common.exceptions import ServiceUnavailableError, UpstreamNotFoundError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeocodeSuggestion:
    label: str
    lat: float
    lon: float
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    provider: str = 'photon'

    def to_dict(self) -> dict:
        return asdict(self)


def _cache_key(prefix: str, value: str) -> str:
    digest = hashlib.sha256(value.strip().lower().encode('utf-8')).hexdigest()[:24]
    return f'{prefix}:{digest}'


def _format_photon_label(props: dict) -> str:
    parts = []
    for key in ('name', 'city', 'county', 'state', 'country'):
        val = props.get(key)
        if val and isinstance(val, str) and val not in parts:
            parts.append(val)
    return ', '.join(parts) if parts else 'Unknown location'


def _query_photon(query: str, limit: int) -> list[GeocodeSuggestion]:
    headers = {'User-Agent': settings.GEOCODING_USER_AGENT}
    resp = requests.get(
        settings.PHOTON_BASE_URL,
        params={'q': query, 'limit': limit, 'lang': 'en'},
        headers=headers,
        timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    payload = resp.json()
    results: list[GeocodeSuggestion] = []
    seen_labels: set[str] = set()
    for feature in payload.get('features', []):
        coords = feature.get('geometry', {}).get('coordinates', [])
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        props = feature.get('properties', {})
        label = _format_photon_label(props)
        dedupe_key = f'{label.lower()}:{round(lat, 3)}:{round(lon, 3)}'
        if dedupe_key in seen_labels:
            continue
        seen_labels.add(dedupe_key)
        results.append(
            GeocodeSuggestion(
                label=label,
                lat=lat,
                lon=lon,
                city=props.get('city') or props.get('name'),
                state=props.get('state'),
                country=props.get('country'),
                provider='photon',
            )
        )
    return results


def _query_nominatim(query: str, limit: int) -> list[GeocodeSuggestion]:
    headers = {'User-Agent': settings.GEOCODING_USER_AGENT}
    resp = requests.get(
        f'{settings.NOMINATIM_BASE_URL}/search',
        params={'q': query, 'format': 'jsonv2', 'limit': limit, 'addressdetails': 1},
        headers=headers,
        timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    payload = resp.json()
    results: list[GeocodeSuggestion] = []
    for item in payload:
        addr = item.get('address', {})
        results.append(
            GeocodeSuggestion(
                label=item.get('display_name', query),
                lat=float(item['lat']),
                lon=float(item['lon']),
                city=addr.get('city') or addr.get('town') or addr.get('village'),
                state=addr.get('state'),
                country=addr.get('country'),
                provider='nominatim',
            )
        )
    return results


def geocode_search(query: str, limit: int = 5) -> list[GeocodeSuggestion]:
    """Search for matching geographic locations with caching and fallback."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []

    key = _cache_key('geocode', f'{cleaned}:{limit}')
    try:
        cached = cache.get(key)
    except (DatabaseError, Exception) as exc:
        logger.warning('Geocode cache read failed (%s): %s', type(exc).__name__, exc)
        cached = None
    if cached is not None:
        return [GeocodeSuggestion(**item) for item in cached]

    photon_error: Optional[Exception] = None
    try:
        results = _query_photon(cleaned, limit)
    except requests.RequestException as exc:
        photon_error = exc
        results = []

    if not results:
        try:
            results = _query_nominatim(cleaned, limit)
        except requests.RequestException as exc:
            if photon_error is not None:
                raise ServiceUnavailableError(
                    provider='geocoding',
                    message='Unable to reach geocoding providers. Please try again shortly.',
                ) from exc
            raise ServiceUnavailableError(
                provider='nominatim',
                message='Geocoding fallback service failed.',
            ) from exc

    if results:
        try:
            cache.set(
                key,
                [item.to_dict() for item in results],
                timeout=settings.GEOCODE_CACHE_TTL_SECONDS,
            )
        except (DatabaseError, Exception) as exc:
            logger.warning('Geocode cache write failed (%s): %s', type(exc).__name__, exc)
    return results


def resolve_location(
    label_or_query: str,
    explicit_coords: Optional[dict] = None,
    role: str = 'location',
) -> GeocodeSuggestion:
    """Resolve user-supplied text or preselected autocomplete coordinates."""
    if explicit_coords and 'lat' in explicit_coords and 'lon' in explicit_coords:
        return GeocodeSuggestion(
            label=(explicit_coords.get('label') or label_or_query).strip(),
            lat=float(explicit_coords['lat']),
            lon=float(explicit_coords['lon']),
            provider='autocomplete',
        )

    matches = geocode_search(label_or_query, limit=1)
    if not matches:
        raise UpstreamNotFoundError(
            code='location_not_found',
            message=f'Could not geocode {role}: "{label_or_query}". Please select a valid city or address.',
        )
    return matches[0]
