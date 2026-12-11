"""Comprehensive unit tests for weather thresholds, load rules, and route ranking."""

from datetime import datetime, timezone

from django.test import TestCase

from risk.classification import (
    RiskRank,
    apply_load_adjustment,
    classify_rain,
    classify_snow,
    classify_wind_base,
    evaluate_checkpoint_risk,
)
from risk.engine import evaluate_route_risk
from risk.recommendation import rank_and_recommend_routes
from routing.services.checkpoints import CheckpointPoint
from weather.services.forecast import WeatherSample


def _sample(wind=10.0, rain=0.0, snow=0.0, status='complete', missing=None):
    return WeatherSample(
        wind_speed_mph=wind,
        rain_in_hr=rain,
        snow_in_hr=snow,
        weather_status=status,
        missing_fields=missing or [],
        forecast_time='2026-12-12T08:00:00+00:00' if status != 'unavailable' else None,
    )


def _cp(idx: int, dist: float, seg: float, is_dest: bool = False) -> CheckpointPoint:
    return CheckpointPoint(
        index=idx,
        lat=40.0 + idx * 0.2,
        lon=-88.0,
        distance_miles=dist,
        segment_miles=seg,
        is_destination=is_dest,
        duration_from_origin_seconds=dist * 60.0,
        eta_iso=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc).isoformat(),
    )


class ThresholdBoundaryTests(TestCase):
    def test_wind_boundaries(self):
        self.assertEqual(classify_wind_base(24.99), RiskRank.LOW)
        self.assertEqual(classify_wind_base(25.0), RiskRank.MODERATE)
        self.assertEqual(classify_wind_base(34.99), RiskRank.MODERATE)
        self.assertEqual(classify_wind_base(35.0), RiskRank.HIGH)
        self.assertEqual(classify_wind_base(44.99), RiskRank.HIGH)
        self.assertEqual(classify_wind_base(45.0), RiskRank.SEVERE)
        self.assertEqual(classify_wind_base(54.99), RiskRank.SEVERE)
        self.assertEqual(classify_wind_base(55.0), RiskRank.NO_TRAVEL)
        self.assertIsNone(classify_wind_base(None))

    def test_rain_boundaries(self):
        self.assertEqual(classify_rain(0.099), RiskRank.LOW)
        self.assertEqual(classify_rain(0.10), RiskRank.MODERATE)
        self.assertEqual(classify_rain(0.25), RiskRank.MODERATE)
        self.assertEqual(classify_rain(0.251), RiskRank.HIGH)
        self.assertEqual(classify_rain(0.50), RiskRank.HIGH)
        self.assertEqual(classify_rain(0.501), RiskRank.SEVERE)
        self.assertEqual(classify_rain(1.00), RiskRank.SEVERE)
        self.assertEqual(classify_rain(1.001), RiskRank.NO_TRAVEL)
        self.assertIsNone(classify_rain(None))

    def test_snow_boundaries(self):
        self.assertEqual(classify_snow(0.499), RiskRank.LOW)
        self.assertEqual(classify_snow(0.5), RiskRank.MODERATE)
        self.assertEqual(classify_snow(1.0), RiskRank.MODERATE)
        self.assertEqual(classify_snow(1.01), RiskRank.HIGH)
        self.assertEqual(classify_snow(2.0), RiskRank.HIGH)
        self.assertEqual(classify_snow(2.01), RiskRank.SEVERE)
        self.assertEqual(classify_snow(3.0), RiskRank.SEVERE)
        self.assertEqual(classify_snow(3.01), RiskRank.NO_TRAVEL)
        self.assertIsNone(classify_snow(None))


class LoadRuleAndCombinedRiskTests(TestCase):
    def test_wind_55_plus_is_no_travel_even_with_zero_load(self):
        adj, applied, _ = apply_load_adjustment(55.0, RiskRank.NO_TRAVEL, load_weight_lbs=0.0)
        self.assertEqual(adj, RiskRank.NO_TRAVEL)
        self.assertFalse(applied)

    def test_wind_45_to_54_with_load_over_30000_escalates_to_no_travel(self):
        # Exactly 30,000 does NOT trigger (> 30,000 required)
        adj_at, applied_at, _ = apply_load_adjustment(48.0, RiskRank.SEVERE, load_weight_lbs=30000.0)
        self.assertEqual(adj_at, RiskRank.SEVERE)
        self.assertFalse(applied_at)

        # 30,001 triggers No Travel
        adj_over, applied_over, reason = apply_load_adjustment(48.0, RiskRank.SEVERE, load_weight_lbs=30001.0)
        self.assertEqual(adj_over, RiskRank.NO_TRAVEL)
        self.assertTrue(applied_over)
        self.assertIn('30,000', reason)

    def test_wind_35_to_44_with_load_over_40000_escalates_to_severe(self):
        adj_at, applied_at, _ = apply_load_adjustment(40.0, RiskRank.HIGH, load_weight_lbs=40000.0)
        self.assertEqual(adj_at, RiskRank.HIGH)
        self.assertFalse(applied_at)

        adj_over, applied_over, reason = apply_load_adjustment(40.0, RiskRank.HIGH, load_weight_lbs=40001.0)
        self.assertEqual(adj_over, RiskRank.SEVERE)
        self.assertTrue(applied_over)
        self.assertIn('40,000', reason)

    def test_final_checkpoint_risk_takes_max_across_wind_rain_snow(self):
        # Wind low (10), Rain high (0.4), Snow severe (2.5) -> final severe
        eval_res = evaluate_checkpoint_risk(
            _sample(wind=10.0, rain=0.40, snow=2.5),
            load_weight_lbs=20000.0,
        )
        self.assertEqual(eval_res.wind_risk, 'low')
        self.assertEqual(eval_res.rain_risk, 'high')
        self.assertEqual(eval_res.snow_risk, 'severe')
        self.assertEqual(eval_res.final_risk, 'severe')
        self.assertEqual(eval_res.data_confidence, 'high')

    def test_missing_snowfall_never_assumed_low_risk(self):
        eval_res = evaluate_checkpoint_risk(
            _sample(wind=10.0, rain=0.0, snow=None, status='partial', missing=['snowfall']),
            load_weight_lbs=20000.0,
        )
        self.assertEqual(eval_res.snow_risk, 'unavailable')
        self.assertEqual(eval_res.final_risk, 'unavailable')
        self.assertEqual(eval_res.data_confidence, 'reduced')

    def test_unavailable_forecast_remains_unavailable(self):
        eval_res = evaluate_checkpoint_risk(
            _sample(wind=None, rain=None, snow=None, status='unavailable', missing=['wind_speed_10m', 'rain', 'snowfall']),
            load_weight_lbs=20000.0,
        )
        self.assertEqual(eval_res.final_risk, 'unavailable')
        self.assertEqual(eval_res.data_confidence, 'unavailable')


class RouteMetricsAndRecommendationTests(TestCase):
    def _build_route(self, route_id: str, duration_s: float, segment_risks: list[tuple[float, WeatherSample]]):
        cps = []
        samples = []
        cum = 0.0
        for idx, (seg_miles, samp) in enumerate(segment_risks):
            cps.append(_cp(idx, cum, seg_miles, is_dest=(idx == len(segment_risks) - 1)))
            samples.append(samp)
            cum += seg_miles
        return evaluate_route_risk(
            route_id=route_id,
            name=f'Route {route_id}',
            distance_miles=cum,
            duration_seconds=duration_s,
            duration_source='segment_annotations',
            geometry=[(40.0, -88.0), (41.0, -88.0)],
            checkpoints=cps,
            weather_samples=samples,
            load_weight_lbs=35000.0,
        )

    def test_lexicographical_ranking_prefers_fewer_severe_miles_over_faster_time(self):
        fast_severe = self._build_route(
            'A',
            3600.0,
            [(50.0, _sample(wind=10.0)), (10.0, _sample(rain=0.80))],  # 10 severe mi
        )
        slower_high = self._build_route(
            'B',
            7200.0,
            [(20.0, _sample(wind=10.0)), (40.0, _sample(rain=0.40))],  # 0 severe mi, 40 high mi
        )
        ranked, overall = rank_and_recommend_routes([fast_severe, slower_high])
        self.assertEqual(ranked[0]['route_id'], 'B')
        self.assertTrue(ranked[0]['is_recommended'])
        self.assertEqual(overall['recommended_route_id'], 'B')
        self.assertFalse(overall['all_routes_no_travel'])

    def test_lexicographical_tiebreakers_high_then_avg_then_duration(self):
        # Same severe (0), same high (10), different avg risk (moderate vs low on remaining miles)
        more_mod = self._build_route(
            'A',
            3600.0,
            [(10.0, _sample(rain=0.40)), (40.0, _sample(wind=28.0))],
        )
        less_mod_slower = self._build_route(
            'B',
            5400.0,
            [(10.0, _sample(rain=0.40)), (40.0, _sample(wind=10.0))],
        )
        ranked, _ = rank_and_recommend_routes([more_mod, less_mod_slower])
        self.assertEqual(ranked[0]['route_id'], 'B')

        # Identical weather -> shortest duration wins
        faster = self._build_route('C', 3200.0, [(50.0, _sample(wind=10.0))])
        slower = self._build_route('D', 4500.0, [(50.0, _sample(wind=10.0))])
        ranked2, _ = rank_and_recommend_routes([slower, faster])
        self.assertEqual(ranked2[0]['route_id'], 'C')

    def test_all_no_travel_routes_warn_and_recommend_none(self):
        r1 = self._build_route('R1', 3600.0, [(50.0, _sample(wind=60.0))])
        r2 = self._build_route('R2', 4000.0, [(50.0, _sample(snow=3.5))])
        ranked, overall = rank_and_recommend_routes([r1, r2])
        self.assertTrue(overall['all_routes_no_travel'])
        self.assertIsNone(overall['recommended_route_id'])
        self.assertTrue(all(rt['recommendation_status'] == 'not_suitable_no_travel' for rt in ranked))
        self.assertTrue(all(not rt['is_recommended'] for rt in ranked))

    def test_fewer_high_miles_beats_fewer_moderate_miles_and_incomplete_weather_does_not_win(self):
        # Fewer High-risk miles (10 vs 20) wins even with more Moderate miles (40 vs 0)
        fewer_high_more_mod = self._build_route(
            'A', 3600.0, [(10.0, _sample(rain=0.40)), (40.0, _sample(wind=28.0))]
        )
        more_high_less_mod = self._build_route(
            'B', 3600.0, [(20.0, _sample(rain=0.40)), (30.0, _sample(wind=10.0))]
        )
        ranked, _ = rank_and_recommend_routes([more_high_less_mod, fewer_high_more_mod])
        self.assertEqual(ranked[0]['route_id'], 'A')

        # Incomplete weather (50% missing snowfall) must not beat verified complete Moderate route
        verified_mod = self._build_route('V', 3600.0, [(50.0, _sample(wind=28.0))])
        incomplete_low = self._build_route(
            'I',
            3000.0,
            [
                (25.0, _sample(wind=10.0)),
                (25.0, _sample(wind=10.0, rain=0.0, snow=None, status='partial', missing=['snowfall'])),
            ],
        )
        ranked2, _ = rank_and_recommend_routes([incomplete_low, verified_mod])
        self.assertEqual(ranked2[0]['route_id'], 'V')
