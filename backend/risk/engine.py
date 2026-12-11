"""Route-level risk aggregation and checkpoint enrichment."""

from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Optional

from common.constants import MAX_FORECAST_SLIDER_HOURS
from risk.classification import LABEL_TO_RANK, RISK_LABELS, evaluate_checkpoint_risk
from routing.services.checkpoints import CheckpointPoint
from weather.services.forecast import (
    CoordinateForecastSeries,
    WeatherSample,
    coord_cache_key,
    match_weather_at_time,
)


def format_duration_display(duration_seconds: float) -> str:
    total_minutes = max(0, int(round(duration_seconds / 60.0)))
    hours, minutes = divmod(total_minutes, 60)
    if hours == 0:
        return f'{minutes}m'
    return f'{hours}h {minutes:02d}m'


def _build_hourly_timeline(
    series: Optional[CoordinateForecastSeries],
    departure_dt: datetime,
    load_weight_lbs: float,
) -> list[dict]:
    timeline: list[dict] = []
    for offset in range(MAX_FORECAST_SLIDER_HOURS + 1):
        target_dt = departure_dt + timedelta(hours=offset)
        sample = match_weather_at_time(series, target_dt)
        risk_eval = evaluate_checkpoint_risk(sample, load_weight_lbs)
        timeline.append(
            {
                'offset_hours': offset,
                'timestamp': target_dt.isoformat(),
                'wind_speed_mph': sample.wind_speed_mph,
                'rain_in_hr': sample.rain_in_hr,
                'snow_in_hr': sample.snow_in_hr,
                'temperature_f': sample.temperature_f,
                'weather_status': sample.weather_status,
                'risk': risk_eval.to_dict(),
            }
        )
    return timeline


def evaluate_route_risk(
    route_id: str,
    name: str,
    distance_miles: float,
    duration_seconds: float,
    duration_source: str,
    geometry: list[tuple[float, float]],
    checkpoints: list[CheckpointPoint],
    weather_samples: list[WeatherSample],
    load_weight_lbs: float,
    forecasts_by_coord: Optional[dict[tuple[float, float], CoordinateForecastSeries]] = None,
    departure_dt: Optional[datetime] = None,
) -> dict:
    """Attach risk evaluations to checkpoints and compute exact route-level metrics."""
    miles_by_risk: dict[str, float] = {
        'low': 0.0,
        'moderate': 0.0,
        'high': 0.0,
        'severe': 0.0,
        'no_travel': 0.0,
        'unavailable': 0.0,
    }

    weighted_score_sum = 0.0
    known_miles = 0.0
    complete_weather_miles = 0.0
    max_rank_val = -1
    reduced_confidence = False

    enriched_checkpoints: list[dict] = []
    for cp, sample in zip(checkpoints, weather_samples):
        risk_eval = evaluate_checkpoint_risk(sample, load_weight_lbs)
        miles_by_risk[risk_eval.final_risk] += cp.segment_miles

        if sample.weather_status != 'complete':
            reduced_confidence = True
        else:
            complete_weather_miles += cp.segment_miles

        if risk_eval.final_risk != 'unavailable':
            rank = LABEL_TO_RANK[risk_eval.final_risk]
            weighted_score_sum += int(rank) * cp.segment_miles
            known_miles += cp.segment_miles
            if int(rank) > max_rank_val:
                max_rank_val = int(rank)

        cp_dict = asdict(cp)
        cp_dict['weather'] = sample.to_dict()
        cp_dict['risk'] = risk_eval.to_dict()
        if forecasts_by_coord is not None and departure_dt is not None:
            series = forecasts_by_coord.get(coord_cache_key(cp.lat, cp.lon))
            cp_dict['hourly_timeline'] = _build_hourly_timeline(
                series, departure_dt, load_weight_lbs
            )
        enriched_checkpoints.append(cp_dict)

    total_miles = max(0.0, distance_miles)
    if total_miles > 0:
        pct = {k: round((v / total_miles) * 100.0, 1) for k, v in miles_by_risk.items()}
        coverage_pct = round((complete_weather_miles / total_miles) * 100.0, 1)
    else:
        pct = {k: 0.0 for k in miles_by_risk}
        coverage_pct = 0.0

    avg_risk_score: Optional[float] = (
        round(weighted_score_sum / known_miles, 3) if known_miles > 0 else None
    )
    max_risk_level = (
        RISK_LABELS[max_rank_val] if max_rank_val >= 0 else 'unavailable'  # type: ignore[index]
    )

    rounded_miles = {k: round(v, 2) for k, v in miles_by_risk.items()}
    has_no_travel = rounded_miles['no_travel'] > 0.0

    return {
        'route_id': route_id,
        'name': name,
        'distance_miles': round(total_miles, 2),
        'duration_seconds': round(duration_seconds, 1),
        'duration_display': format_duration_display(duration_seconds),
        'duration_source': duration_source,
        'checkpoint_count': len(enriched_checkpoints),
        'has_no_travel': has_no_travel,
        'reduced_confidence': reduced_confidence,
        'weather_coverage_pct': coverage_pct,
        'average_risk_score': avg_risk_score,
        'max_risk_level': max_risk_level,
        'risk_distribution': {
            'low_miles': rounded_miles['low'],
            'moderate_miles': rounded_miles['moderate'],
            'high_miles': rounded_miles['high'],
            'severe_miles': rounded_miles['severe'],
            'no_travel_miles': rounded_miles['no_travel'],
            'unavailable_miles': rounded_miles['unavailable'],
            'low_pct': pct['low'],
            'moderate_pct': pct['moderate'],
            'high_pct': pct['high'],
            'severe_pct': pct['severe'],
            'no_travel_pct': pct['no_travel'],
            'unavailable_pct': pct['unavailable'],
        },
        'geometry': [[round(lat, 5), round(lon, 5)] for lat, lon in geometry],
        'checkpoints': enriched_checkpoints,
    }
