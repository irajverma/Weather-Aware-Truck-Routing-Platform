"""Deterministic weather risk classification and truck load adjustment rules.

Boundary convention (documented to avoid endpoint overlap ambiguity):
- Wind speed (mph) uses continuous half-open intervals [lower, upper):
    Low:       < 25.0
    Moderate:  [25.0, 35.0)
    High:      [35.0, 45.0)
    Severe:    [45.0, 55.0)
    No Travel: >= 55.0
- Rainfall intensity (in/hr):
    Low:       < 0.10
    Moderate:  [0.10, 0.25]
    High:      (0.25, 0.50]
    Severe:    (0.50, 1.00]
    No Travel: > 1.00
- Snowfall intensity (in/hr):
    Low:       < 0.5
    Moderate:  [0.5, 1.0]
    High:      (1.0, 2.0]
    Severe:    (2.0, 3.0]
    No Travel: > 3.0
"""

from dataclasses import asdict, dataclass
from enum import IntEnum
from typing import Optional

from weather.services.forecast import WeatherSample


class RiskRank(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


RISK_LABELS: dict[RiskRank, str] = {
    RiskRank.LOW: 'low',
    RiskRank.MODERATE: 'moderate',
    RiskRank.HIGH: 'high',
    RiskRank.SEVERE: 'severe',
    RiskRank.NO_TRAVEL: 'no_travel',
}

LABEL_TO_RANK: dict[str, RiskRank] = {v: k for k, v in RISK_LABELS.items()}


@dataclass
class CheckpointRiskEvaluation:
    wind_risk: str
    wind_risk_before_load: str
    rain_risk: str
    snow_risk: str
    final_risk: str
    load_adjustment_applied: bool
    load_adjustment_reason: Optional[str]
    data_confidence: str  # 'high' | 'reduced' | 'unavailable'

    def to_dict(self) -> dict:
        return asdict(self)


def classify_wind_base(wind_mph: Optional[float]) -> Optional[RiskRank]:
    if wind_mph is None:
        return None
    if wind_mph < 25.0:
        return RiskRank.LOW
    if wind_mph < 35.0:
        return RiskRank.MODERATE
    if wind_mph < 45.0:
        return RiskRank.HIGH
    if wind_mph < 55.0:
        return RiskRank.SEVERE
    return RiskRank.NO_TRAVEL


def classify_rain(rain_in_hr: Optional[float]) -> Optional[RiskRank]:
    if rain_in_hr is None:
        return None
    if rain_in_hr < 0.10:
        return RiskRank.LOW
    if rain_in_hr <= 0.25:
        return RiskRank.MODERATE
    if rain_in_hr <= 0.50:
        return RiskRank.HIGH
    if rain_in_hr <= 1.00:
        return RiskRank.SEVERE
    return RiskRank.NO_TRAVEL


def classify_snow(snow_in_hr: Optional[float]) -> Optional[RiskRank]:
    if snow_in_hr is None:
        return None
    if snow_in_hr < 0.5:
        return RiskRank.LOW
    if snow_in_hr <= 1.0:
        return RiskRank.MODERATE
    if snow_in_hr <= 2.0:
        return RiskRank.HIGH
    if snow_in_hr <= 3.0:
        return RiskRank.SEVERE
    return RiskRank.NO_TRAVEL


def apply_load_adjustment(
    wind_mph: Optional[float],
    base_wind_rank: Optional[RiskRank],
    load_weight_lbs: float,
) -> tuple[Optional[RiskRank], bool, Optional[str]]:
    """Apply truck load rules to wind risk without ever reducing risk."""
    if wind_mph is None or base_wind_rank is None:
        return None, False, None

    adjusted = base_wind_rank
    reason: Optional[str] = None

    if wind_mph >= 55.0:
        adjusted = max(adjusted, RiskRank.NO_TRAVEL)
    elif 45.0 <= wind_mph < 55.0 and load_weight_lbs > 30000.0:
        if RiskRank.NO_TRAVEL > adjusted:
            adjusted = RiskRank.NO_TRAVEL
            reason = 'Wind 45–54 mph with load > 30,000 lb escalated to No Travel'
    elif 35.0 <= wind_mph < 45.0 and load_weight_lbs > 40000.0:
        if RiskRank.SEVERE > adjusted:
            adjusted = RiskRank.SEVERE
            reason = 'Wind 35–44 mph with load > 40,000 lb escalated to Severe'

    applied = adjusted > base_wind_rank
    return adjusted, applied, reason


def evaluate_checkpoint_risk(
    weather: WeatherSample,
    load_weight_lbs: float,
) -> CheckpointRiskEvaluation:
    """Evaluate individual and combined weather risk for a single checkpoint."""
    base_wind = classify_wind_base(weather.wind_speed_mph)
    adj_wind, load_applied, load_reason = apply_load_adjustment(
        weather.wind_speed_mph, base_wind, load_weight_lbs
    )
    rain_rank = classify_rain(weather.rain_in_hr)
    snow_rank = classify_snow(weather.snow_in_hr)

    known_ranks = [r for r in (adj_wind, rain_rank, snow_rank) if r is not None]

    if weather.weather_status == 'unavailable' or not known_ranks:
        final_label = 'unavailable'
        confidence = 'unavailable'
    elif weather.weather_status == 'partial':
        max_known = max(known_ranks)
        # Do not treat partial data whose known metrics are merely Low as verified Low
        final_label = RISK_LABELS[max_known] if max_known >= RiskRank.MODERATE else 'unavailable'
        confidence = 'reduced'
    else:
        final_label = RISK_LABELS[max(known_ranks)]
        confidence = 'high'

    return CheckpointRiskEvaluation(
        wind_risk=RISK_LABELS[adj_wind] if adj_wind is not None else 'unavailable',
        wind_risk_before_load=RISK_LABELS[base_wind] if base_wind is not None else 'unavailable',
        rain_risk=RISK_LABELS[rain_rank] if rain_rank is not None else 'unavailable',
        snow_risk=RISK_LABELS[snow_rank] if snow_rank is not None else 'unavailable',
        final_risk=final_label,
        load_adjustment_applied=load_applied,
        load_adjustment_reason=load_reason,
        data_confidence=confidence,
    )
