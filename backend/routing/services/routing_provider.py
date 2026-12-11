"""Routing provider service backed by OSRM driving routes."""

from dataclasses import dataclass
from typing import Optional

from django.conf import settings
import requests

from common.constants import METERS_PER_MILE
from common.exceptions import ServiceUnavailableError, UpstreamNotFoundError


@dataclass
class RawRoute:
    route_id: str
    name: str
    distance_meters: float
    duration_seconds: float
    geometry: list[tuple[float, float]]  # (lat, lon)
    segment_distances_m: Optional[list[float]] = None
    segment_durations_s: Optional[list[float]] = None

    @property
    def distance_miles(self) -> float:
        return self.distance_meters / METERS_PER_MILE


@dataclass
class RoutingResult:
    provider: str
    requested_alternatives: int
    returned_alternatives: int
    alternative_routes_note: Optional[str]
    routes: list[RawRoute]


def _build_route_name(index: int, summary: str) -> str:
    base = 'Primary Route' if index == 0 else f'Alternative {index}'
    cleaned = (summary or '').strip()
    if cleaned:
        return f'{base} via {cleaned}'
    return base


def fetch_alternative_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    requested_alternatives: int = 3,
) -> RoutingResult:
    """Request up to 3 genuinely distinct driving routes from OSRM."""
    url = (
        f'{settings.OSRM_BASE_URL}/route/v1/driving/'
        f'{origin_lon:.6f},{origin_lat:.6f};{dest_lon:.6f},{dest_lat:.6f}'
    )
    params = {
        'alternatives': str(requested_alternatives),
        'overview': 'full',
        'geometries': 'geojson',
        'annotations': 'duration,distance',
    }
    headers = {'User-Agent': settings.GEOCODING_USER_AGENT}

    try:
        resp = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise ServiceUnavailableError(
            provider='osrm',
            message='Routing service is currently unreachable. Please try again.',
        ) from exc

    if resp.status_code >= 500:
        raise ServiceUnavailableError(
            provider='osrm',
            message=f'Routing service returned HTTP {resp.status_code}.',
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise ServiceUnavailableError(
            provider='osrm',
            message='Routing service returned invalid JSON.',
        ) from exc

    code = data.get('code')
    if code in ('NoRoute', 'NoSegment', 'InvalidQuery'):
        raise UpstreamNotFoundError(
            code='no_route_found',
            message='No drivable truck route could be found between the selected origin and destination.',
        )
    if code != 'Ok':
        raise ServiceUnavailableError(
            provider='osrm',
            message=data.get('message') or f'Routing provider error: {code}',
        )

    raw_routes: list[RawRoute] = []
    seen_signatures: set[tuple] = set()

    for idx, rt in enumerate(data.get('routes', [])[:requested_alternatives]):
        coords_lon_lat = rt.get('geometry', {}).get('coordinates', [])
        if len(coords_lon_lat) < 2:
            continue

        geometry = [(float(pt[1]), float(pt[0])) for pt in coords_lon_lat]
        dist_m = float(rt.get('distance', 0.0))
        dur_s = float(rt.get('duration', 0.0))

        # Guard against near-identical duplicate geometries from upstream
        sig = (
            round(dist_m, -1),
            round(dur_s, -1),
            len(geometry),
            round(geometry[len(geometry) // 2][0], 3),
            round(geometry[len(geometry) // 2][1], 3),
        )
        if sig in seen_signatures:
            continue
        seen_signatures.add(sig)

        legs = rt.get('legs', [])
        summary = ' / '.join(
            leg.get('summary', '').strip()
            for leg in legs
            if leg.get('summary', '').strip()
        )

        # Combine multi-leg annotations if present
        seg_dist: list[float] = []
        seg_dur: list[float] = []
        annotations_complete = bool(legs)
        for leg in legs:
            ann = leg.get('annotation') or {}
            d_list = ann.get('distance')
            t_list = ann.get('duration')
            if isinstance(d_list, list) and isinstance(t_list, list) and len(d_list) == len(t_list):
                seg_dist.extend(float(x) for x in d_list)
                seg_dur.extend(float(x) for x in t_list)
            else:
                annotations_complete = False
                break

        expected_segments = len(geometry) - 1
        has_valid_annotations = (
            annotations_complete
            and len(seg_dist) == expected_segments
            and len(seg_dur) == expected_segments
        )

        raw_routes.append(
            RawRoute(
                route_id=f'route-{len(raw_routes) + 1}',
                name=_build_route_name(len(raw_routes), summary),
                distance_meters=dist_m,
                duration_seconds=dur_s,
                geometry=geometry,
                segment_distances_m=seg_dist if has_valid_annotations else None,
                segment_durations_s=seg_dur if has_valid_annotations else None,
            )
        )

    if not raw_routes:
        raise UpstreamNotFoundError(
            code='no_route_found',
            message='Routing service returned no usable route geometry.',
        )

    note = None
    if len(raw_routes) < requested_alternatives:
        note = (
            f'Routing provider returned {len(raw_routes)} distinct route'
            f'{"s" if len(raw_routes) != 1 else ""} for this corridor '
            f'(requested {requested_alternatives}). Duplicate routes are never fabricated.'
        )

    return RoutingResult(
        provider='osrm',
        requested_alternatives=requested_alternatives,
        returned_alternatives=len(raw_routes),
        alternative_routes_note=note,
        routes=raw_routes,
    )
