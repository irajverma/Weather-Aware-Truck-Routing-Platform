"""Unit and API tests for weather unit conversions, caching, horizon, and batching."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.db import OperationalError
from django.test import TestCase, override_settings
import requests
from rest_framework.test import APIClient

from common.exceptions import ServiceUnavailableError
from risk.classification import evaluate_checkpoint_risk
from weather.services.forecast import (
    compute_required_forecast_days,
    get_forecasts_for_coordinates,
    match_weather_at_time,
)
from weather.services.weather_provider import (
    convert_precip_to_in_hr,
    convert_wind_to_mph,
    fetch_open_meteo_batch,
)


def _mock_open_meteo_item(lat: float, lon: float, include_null_snow: bool = False) -> dict:
    return {
        'latitude': lat,
        'longitude': lon,
        'hourly_units': {
            'time': 'iso8601',
            'wind_speed_10m': 'km/h',
            'rain': 'mm',
            'snowfall': 'cm',
        },
        'hourly': {
            'time': ['2026-12-12T08:00', '2026-12-12T09:00', '2026-12-12T10:00'],
            'wind_speed_10m': [40.2336, 56.327, 88.5139],  # ~25, 35, 55 mph
            'rain': [0.0, 6.35, 25.4],  # 0.0, 0.25, 1.00 in/hr
            'snowfall': [0.0, None if include_null_snow else 2.54, 5.08],  # 0.0, None/1.0, 2.0 in/hr
        },
    }


class WeatherConversionAndForecastTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_unit_conversions_accuracy(self):
        self.assertAlmostEqual(convert_wind_to_mph(100.0, 'km/h'), 62.14, places=2)
        self.assertAlmostEqual(convert_precip_to_in_hr(25.4, 'mm'), 1.0, places=4)
        self.assertAlmostEqual(convert_precip_to_in_hr(2.54, 'cm'), 1.0, places=4)
        self.assertIsNone(convert_wind_to_mph(None, 'km/h'))
        self.assertIsNone(convert_precip_to_in_hr(None, 'mm'))

    @patch('weather.services.weather_provider.requests.get')
    def test_batching_deduplication_and_caching_reduce_upstream_calls(self, mock_get):
        # 45 coords spaced 0.2 deg apart -> 45 unique 0.1-deg grid cells -> 2 batches (40 + 5)
        coords = [(41.0 + i * 0.2, -88.0) for i in range(45)]

        def side_effect(url, params=None, headers=None, timeout=None):
            lats = [float(x) for x in params['latitude'].split(',')]
            lons = [float(x) for x in params['longitude'].split(',')]
            resp = Mock()
            resp.raise_for_status = Mock()
            resp.json.return_value = [
                _mock_open_meteo_item(la, lo) for la, lo in zip(lats, lons)
            ]
            return resp

        mock_get.side_effect = side_effect

        first = get_forecasts_for_coordinates(coords)
        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(len(first), 45)

        # Second call with same coordinates must hit cache completely
        second = get_forecasts_for_coordinates(coords)
        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(len(second), 45)

    @patch('weather.services.weather_provider.requests.get')
    def test_coordinate_snapping_deduplicates_dense_and_parallel_points(self, mock_get):
        # 4 points within the same 0.1-deg cell (41.80-41.84, -87.60-87.64) collapse to 1 lookup
        dense_coords = [
            (41.81, -87.61),
            (41.82, -87.62),
            (41.83, -87.63),
            (41.84, -87.64),
        ]
        resp = Mock()
        resp.raise_for_status = Mock()
        resp.json.return_value = _mock_open_meteo_item(41.8, -87.6)
        mock_get.return_value = resp

        forecasts = get_forecasts_for_coordinates(dense_coords)
        self.assertEqual(mock_get.call_count, 1)
        self.assertEqual(len(forecasts), 1)

    def test_dynamic_forecast_days_minimizes_horizon_for_near_term_trips(self):
        now = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
        # +48h from 10:00Z -> Dec 13 10:00Z -> 3 forecast days instead of 7
        self.assertEqual(compute_required_forecast_days(now + timedelta(hours=48), now_utc=now), 3)
        # +120h -> 6 forecast days
        self.assertEqual(compute_required_forecast_days(now + timedelta(hours=120), now_utc=now), 6)
        # +200h -> capped at 7
        self.assertEqual(compute_required_forecast_days(now + timedelta(hours=200), now_utc=now), 7)

    @patch('weather.services.weather_provider.requests.get')
    def test_missing_snowfall_is_not_assumed_zero_and_horizon_respected(self, mock_get):
        resp = Mock()
        resp.raise_for_status = Mock()
        resp.json.return_value = _mock_open_meteo_item(41.88, -87.63, include_null_snow=True)
        mock_get.return_value = resp

        series = fetch_open_meteo_batch([(41.88, -87.63)])[0]

        # 09:20 rounds to 09:00 where snowfall is None -> partial status
        sample_partial = match_weather_at_time(
            series, datetime(2026, 12, 12, 9, 20, tzinfo=timezone.utc)
        )
        self.assertEqual(sample_partial.weather_status, 'partial')
        self.assertIsNone(sample_partial.snow_in_hr)
        self.assertEqual(sample_partial.missing_fields, ['snowfall'])
        self.assertAlmostEqual(sample_partial.wind_speed_mph, 35.0, delta=0.1)
        self.assertAlmostEqual(sample_partial.rain_in_hr, 0.25, places=4)

        # Out-of-horizon timestamp -> unavailable
        sample_oob = match_weather_at_time(
            series, datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(sample_oob.weather_status, 'unavailable')
        self.assertIsNone(sample_oob.wind_speed_mph)
        self.assertIsNone(sample_oob.rain_in_hr)
        self.assertIsNone(sample_oob.snow_in_hr)

    @patch('weather.services.weather_provider.requests.get')
    def test_weather_forecast_endpoint(self, mock_get):
        resp = Mock()
        resp.raise_for_status = Mock()
        resp.json.return_value = _mock_open_meteo_item(41.88, -87.63)
        mock_get.return_value = resp

        api_resp = self.client.get(
            '/api/weather/forecast/',
            {'lat': '41.88', 'lon': '-87.63', 'timestamp': '2026-12-12T10:00:00Z'},
        )
        self.assertEqual(api_resp.status_code, 200)
        loc = api_resp.json()['locations'][0]
        self.assertEqual(loc['weather']['weather_status'], 'complete')
        self.assertAlmostEqual(loc['weather']['wind_speed_mph'], 55.0, delta=0.1)
        self.assertAlmostEqual(loc['weather']['rain_in_hr'], 1.0, places=4)
        self.assertAlmostEqual(loc['weather']['snow_in_hr'], 2.0, places=4)

    @patch('weather.services.weather_provider.requests.get')
    def test_open_meteo_http_429_logs_details_and_returns_502_payload(self, mock_get):
        err_resp = Mock()
        err_resp.status_code = 429
        err_resp.text = '{"error":true,"reason":"Minutely API request limit exceeded."}'
        http_err = requests.HTTPError('429 Client Error: Too Many Requests', response=err_resp)
        err_resp.raise_for_status.side_effect = http_err
        mock_get.return_value = err_resp

        with self.assertLogs('weather.services.weather_provider', level='ERROR') as cm:
            with self.assertRaises(ServiceUnavailableError) as ctx:
                fetch_open_meteo_batch([(41.88, -87.63)])

        self.assertEqual(ctx.exception.provider, 'open-meteo')
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertEqual(ctx.exception.code, 'rate_limit_exceeded')
        self.assertIn('rate limit', ctx.exception.message.lower())
        self.assertEqual(mock_get.call_count, 1)
        log_line = '\n'.join(cm.output)
        self.assertIn('exc_type=HTTPError', log_line)
        self.assertIn('upstream_status=429', log_line)
        self.assertIn('Minutely API request limit exceeded.', log_line)

    @patch('weather.services.weather_provider.requests.get')
    def test_open_meteo_daily_quota_429_returns_429_without_retrying(self, mock_get):
        err_resp = Mock()
        err_resp.status_code = 429
        err_resp.text = '{"error":true,"reason":"Daily API request limit exceeded. Please try again tomorrow."}'
        err_resp.raise_for_status.side_effect = requests.HTTPError(
            '429 Client Error: Too Many Requests', response=err_resp
        )
        mock_get.return_value = err_resp

        api_resp = self.client.get('/api/weather/forecast/', {'lat': '41.88', 'lon': '-87.63'})
        self.assertEqual(mock_get.call_count, 1)
        self.assertEqual(api_resp.status_code, 429)
        self.assertEqual(api_resp.json()['error']['code'], 'rate_limit_exceeded')
        self.assertIn('daily api quota', api_resp.json()['error']['message'].lower())

    @patch('weather.services.weather_provider.requests.get')
    def test_missing_weather_never_treated_as_low_risk(self, mock_get):
        resp = Mock()
        resp.raise_for_status = Mock()
        resp.json.return_value = _mock_open_meteo_item(41.88, -87.63, include_null_snow=True)
        mock_get.return_value = resp

        series = fetch_open_meteo_batch([(41.88, -87.63)])[0]
        oob_sample = match_weather_at_time(
            series, datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
        )
        risk_eval = evaluate_checkpoint_risk(oob_sample, load_weight_lbs=20000.0)
        self.assertEqual(risk_eval.final_risk, 'unavailable')
        self.assertNotEqual(risk_eval.final_risk, 'low')

    @patch('weather.services.forecast.cache.set', side_effect=OperationalError('no such table: weather_cache_table'))
    @patch('weather.services.forecast.cache.get', side_effect=OperationalError('no such table: weather_cache_table'))
    @patch('weather.services.weather_provider.requests.get')
    def test_cache_table_unavailable_falls_back_to_live_fetch(self, mock_get, _mock_cache_get, _mock_cache_set):
        resp = Mock()
        resp.raise_for_status = Mock()
        resp.json.return_value = _mock_open_meteo_item(41.8, -87.6)
        mock_get.return_value = resp

        forecasts = get_forecasts_for_coordinates([(41.84, -87.62)])
        self.assertEqual(mock_get.call_count, 1)
        self.assertIn((41.8, -87.6), forecasts)

    @patch('weather.services.weather_provider.requests.get')
    def test_weather_endpoint_logs_and_preserves_502_error_format_on_timeout(self, mock_get):
        mock_get.side_effect = requests.Timeout('Read timed out')

        with self.assertLogs('common.exceptions', level='WARNING') as cm:
            api_resp = self.client.get(
                '/api/weather/forecast/',
                {'lat': '41.88', 'lon': '-87.63'},
            )

        self.assertEqual(api_resp.status_code, 502)
        self.assertEqual(
            api_resp.json(),
            {
                'error': {
                    'code': 'upstream_service_error',
                    'provider': 'open-meteo',
                    'message': 'Weather forecast provider is currently unavailable.',
                }
            },
        )
        log_line = '\n'.join(cm.output)
        self.assertIn('provider=open-meteo', log_line)
        self.assertIn('status=502', log_line)
        self.assertIn('path=/api/weather/forecast/', log_line)


class OpenWeatherFallbackTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    @override_settings(OPENWEATHER_API_KEY='test-ow-secret-key')
    @patch('requests.get')
    def test_falls_back_to_openweather_on_open_meteo_429_and_caches_result(self, mock_get):
        dt_08 = int(datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc).timestamp())
        dt_09 = int(datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc).timestamp())

        def dispatch(url, params=None, headers=None, timeout=None):
            if 'open-meteo.com' in url:
                err_resp = Mock()
                err_resp.status_code = 429
                err_resp.text = '{"error":true,"reason":"Daily API request limit exceeded."}'
                err_resp.raise_for_status.side_effect = requests.HTTPError(
                    '429 Client Error', response=err_resp
                )
                return err_resp

            resp = Mock()
            resp.raise_for_status = Mock()
            resp.json.return_value = {
                'lat': 41.8,
                'lon': -87.6,
                'hourly': [
                    {
                        'dt': dt_08,
                        'wind_speed': 10.0,  # 22.37 mph
                        'pop': 0.8,
                        'rain': {'1h': 12.7},  # 0.50 in/hr -> high
                        'snow': {'1h': 25.4},  # 1.00 in/hr -> moderate
                    },
                    {
                        'dt': dt_09,
                        'wind_speed': 5.0,
                        'pop': 0,  # explicitly dry hour -> 0.0
                    },
                ],
            }
            return resp

        mock_get.side_effect = dispatch

        with self.assertLogs('weather.services.forecast', level='INFO') as cm:
            forecasts = get_forecasts_for_coordinates([(41.82, -87.63)])

        series = forecasts[(41.8, -87.6)]
        self.assertEqual(series.provider, 'openweather')
        sample = match_weather_at_time(
            series, datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(sample.data_source, 'openweather')
        self.assertAlmostEqual(sample.wind_speed_mph, 22.37, places=2)
        self.assertAlmostEqual(sample.rain_in_hr, 0.5, places=4)
        self.assertAlmostEqual(sample.snow_in_hr, 1.0, places=4)
        self.assertEqual(sample.weather_status, 'complete')
        self.assertIn('providers=openweather', '\n'.join(cm.output))

        # Second call reuses cached OpenWeather series (Open-Meteo fails once, OpenWeather not called again)
        calls_before = mock_get.call_count
        forecasts_2 = get_forecasts_for_coordinates([(41.82, -87.63)])
        self.assertEqual(forecasts_2[(41.8, -87.6)].provider, 'openweather')
        self.assertEqual(mock_get.call_count, calls_before + 1)  # only Open-Meteo attempted, OW from cache

    @override_settings(OPENWEATHER_API_KEY='test-ow-secret-key')
    @patch('requests.get')
    def test_openweather_does_not_fabricate_1h_from_3h_and_never_classifies_missing_as_low(self, mock_get):
        dt_08 = int(datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc).timestamp())

        def dispatch(url, params=None, headers=None, timeout=None):
            if 'open-meteo.com' in url:
                raise requests.ConnectionError('Open-Meteo unreachable')
            resp = Mock()
            resp.raise_for_status = Mock()
            resp.json.return_value = {
                'lat': 41.8,
                'lon': -87.6,
                'hourly': [
                    {
                        'dt': dt_08,
                        'wind_speed': 3.0,
                        'pop': 0.5,
                        'rain': {'3h': 15.0},  # 3h must NOT be divided into 1h
                    }
                ],
            }
            return resp

        mock_get.side_effect = dispatch
        forecasts = get_forecasts_for_coordinates([(41.8, -87.6)])
        sample = match_weather_at_time(
            forecasts[(41.8, -87.6)], datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)
        )
        self.assertIsNone(sample.rain_in_hr)
        self.assertIsNone(sample.snow_in_hr)
        self.assertEqual(sample.weather_status, 'partial')
        risk_eval = evaluate_checkpoint_risk(sample, load_weight_lbs=20000.0)
        self.assertEqual(risk_eval.final_risk, 'unavailable')
        self.assertNotEqual(risk_eval.final_risk, 'low')

    @override_settings(OPENWEATHER_API_KEY='super-secret-ow-key-never-log')
    @patch('requests.get')
    def test_openweather_429_and_incomplete_response_raise_without_leaking_api_key(self, mock_get):
        def dispatch(url, params=None, headers=None, timeout=None):
            if 'open-meteo.com' in url:
                raise requests.Timeout('Open-Meteo timeout')
            err_resp = Mock()
            err_resp.status_code = 429
            err_resp.raise_for_status.side_effect = requests.HTTPError(
                '429 Client Error', response=err_resp
            )
            return err_resp

        mock_get.side_effect = dispatch

        with self.assertLogs('weather.services.openweather_provider', level='ERROR') as cm:
            api_resp = self.client.get('/api/weather/forecast/', {'lat': '41.8', 'lon': '-87.6'})

        self.assertEqual(api_resp.status_code, 429)
        self.assertEqual(api_resp.json()['error']['provider'], 'openweather')
        self.assertNotIn('super-secret-ow-key-never-log', '\n'.join(cm.output))

    @override_settings(OPENWEATHER_API_KEY='super-secret-ow-key-never-log')
    @patch('requests.get')
    def test_openweather_401_logs_sanitized_body_without_leaking_key(self, mock_get):
        def dispatch(url, params=None, headers=None, timeout=None):
            if 'open-meteo.com' in url:
                raise requests.Timeout('Open-Meteo timeout')
            err_resp = Mock()
            err_resp.status_code = 401
            err_resp.text = '{"cod":401,"message":"Please note that using One Call 3.0 requires a separate subscription to the One Call by Call plan."}'
            err_resp.raise_for_status.side_effect = requests.HTTPError(
                f'401 Client Error for url: {url}?appid=super-secret-ow-key-never-log',
                response=err_resp,
            )
            return err_resp

        mock_get.side_effect = dispatch

        with self.assertLogs('weather.services.openweather_provider', level='ERROR') as cm:
            api_resp = self.client.get('/api/weather/forecast/', {'lat': '41.8', 'lon': '-87.6'})

        self.assertEqual(api_resp.status_code, 502)
        self.assertEqual(api_resp.json()['error']['provider'], 'openweather')
        self.assertIn('One Call 3.0 subscription', api_resp.json()['error']['message'])
        logs = '\n'.join(cm.output)
        self.assertIn('upstream_status=401', logs)
        self.assertIn('One Call by Call plan', logs)
        self.assertNotIn('super-secret-ow-key-never-log', logs)
