"""Checkpoint generation along actual route geometry."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from typing import Literal

from common.constants import METERS_PER_MILE
from routing.services.routing_provider import RawRoute

EARTH_RADIUS_MILES = 3958.7613


@dataclass
class CheckpointPoint:
    index: int
    lat: float
    lon: float
    distance_miles: float
    segment_miles: float
    is_destination: bool
    duration_from_origin_seconds: float
    eta_iso: str


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in statute miles between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _interpolate_point(
    p1: tuple[float, float],
    p2: tuple[float, float],
    ratio: float,
) -> tuple[float, float]:
    clamped = max(0.0, min(1.0, ratio))
    return (
        p1[0] + (p2[0] - p1[0]) * clamped,
        p1[1] + (p2[1] - p1[1]) * clamped,
    )


def _compute_cumulative_arrays(
    route: RawRoute,
) -> tuple[list[float], list[float], Literal['segment_annotations', 'distance_interpolated']]:
    """Return cumulative distance (miles) and duration (seconds) for each vertex."""
    coords = route.geometry
    n = len(coords)
    cum_miles = [0.0] * n
    cum_secs = [0.0] * n

    if (
        route.segment_distances_m is not None
        and route.segment_durations_s is not None
        and len(route.segment_distances_m) == n - 1
        and len(route.segment_durations_s) == n - 1
    ):
        for i in range(n - 1):
            cum_miles[i + 1] = cum_miles[i] + route.segment_distances_m[i] / METERS_PER_MILE
            cum_secs[i + 1] = cum_secs[i] + route.segment_durations_s[i]

        # Align tiny floating-point rounding drift with route totals if positive
        if cum_miles[-1] > 0 and route.distance_meters > 0:
            dist_scale = route.distance_miles / cum_miles[-1]
            if abs(dist_scale - 1.0) > 1e-6:
                cum_miles = [m * dist_scale for m in cum_miles]
        if cum_secs[-1] > 0 and route.duration_seconds > 0:
            dur_scale = route.duration_seconds / cum_secs[-1]
            if abs(dur_scale - 1.0) > 1e-6:
                cum_secs = [s * dur_scale for s in cum_secs]
        return cum_miles, cum_secs, 'segment_annotations'

    # Fallback: Haversine segment lengths + proportional travel time interpolation
    raw_miles = [0.0] * n
    for i in range(n - 1):
        raw_miles[i + 1] = raw_miles[i] + haversine_miles(
            coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1]
        )

    total_haversine = raw_miles[-1]
    target_miles = route.distance_miles if route.distance_meters > 0 else total_haversine
    if total_haversine > 0:
        cum_miles = [(m / total_haversine) * target_miles for m in raw_miles]
        cum_secs = [(m / total_haversine) * route.duration_seconds for m in raw_miles]
    return cum_miles, cum_secs, 'distance_interpolated'


def _assign_segment_miles(checkpoints: list[CheckpointPoint], total_miles: float) -> None:
    """Assign each checkpoint the exact distance slice it represents along the route."""
    count = len(checkpoints)
    if count == 0:
        return
    if count == 1:
        checkpoints[0].segment_miles = round(total_miles, 4)
        return

    for idx, cp in enumerate(checkpoints):
        if idx == 0:
            left = 0.0
        else:
            left = (checkpoints[idx - 1].distance_miles + cp.distance_miles) / 2.0

        if idx == count - 1:
            right = total_miles
        else:
            right = (cp.distance_miles + checkpoints[idx + 1].distance_miles) / 2.0

        cp.segment_miles = round(max(0.0, right - left), 4)


def generate_checkpoints(
    route: RawRoute,
    departure_dt: datetime,
    interval_miles: int,
) -> tuple[list[CheckpointPoint], Literal['segment_annotations', 'distance_interpolated']]:
    """Sample checkpoints along route geometry at interval_miles plus destination."""
    if interval_miles <= 0:
        raise ValueError('interval_miles must be positive.')

    coords = route.geometry
    cum_miles, cum_secs, duration_source = _compute_cumulative_arrays(route)
    total_miles = cum_miles[-1]
    total_secs = cum_secs[-1]

    # Build target distances: 0, interval, 2*interval, ..., total_miles
    targets: list[float] = [0.0]
    next_mile = float(interval_miles)
    while next_mile < total_miles - 0.05:
        targets.append(next_mile)
        next_mile += float(interval_miles)

    if total_miles > 0.01:
        targets.append(total_miles)

    checkpoints: list[CheckpointPoint] = []
    seg_idx = 0
    num_segments = len(coords) - 1

    for idx, target_mile in enumerate(targets):
        is_dest = idx == len(targets) - 1 and total_miles > 0.01

        if idx == 0:
            lat, lon = coords[0]
            elapsed_s = 0.0
        elif is_dest:
            lat, lon = coords[-1]
            elapsed_s = total_secs
        else:
            while seg_idx < num_segments - 1 and cum_miles[seg_idx + 1] < target_mile:
                seg_idx += 1
            seg_start_m = cum_miles[seg_idx]
            seg_end_m = cum_miles[seg_idx + 1]
            span = seg_end_m - seg_start_m
            ratio = (target_mile - seg_start_m) / span if span > 1e-9 else 0.0
            lat, lon = _interpolate_point(coords[seg_idx], coords[seg_idx + 1], ratio)
            elapsed_s = cum_secs[seg_idx] + (cum_secs[seg_idx + 1] - cum_secs[seg_idx]) * max(
                0.0, min(1.0, ratio)
            )

        eta_dt = departure_dt + timedelta(seconds=elapsed_s)
        checkpoints.append(
            CheckpointPoint(
                index=idx,
                lat=round(lat, 6),
                lon=round(lon, 6),
                distance_miles=round(target_mile, 2),
                segment_miles=0.0,
                is_destination=is_dest,
                duration_from_origin_seconds=round(elapsed_s, 1),
                eta_iso=eta_dt.isoformat(),
            )
        )

    _assign_segment_miles(checkpoints, total_miles)
    return checkpoints, duration_source
