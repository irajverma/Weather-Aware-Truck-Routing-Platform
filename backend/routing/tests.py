"""Unit and API tests for routing, geocoding, and checkpoint generation."""

from datetime import datetime, timezone
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import TestCase
import requests
from rest_framework.test import APIClient

from common.constants import METERS_PER_MILE
from routing.services.checkpoints import generate_checkpoints
from routing.services.routing_provider import RawRoute, fetch_alternative_routes


def _make_straight_route(total_miles: float, with_annotations: bool = True) -> RawRoute:
    # ~1 degree latitude = ~69.0 miles
    steps = 10
    total_lat_delta = total_miles / 69.0
    geometry = [(40.0 + (total_lat_delta * i / steps), -88.0) for i in range(steps + 1)]
    total_meters = total_miles * METERS_PER_MILE
    total_seconds = total_miles * 60.0  # 60 mph average

    seg_dist = [total_meters / steps] * steps if with_annotations else None
    # Non-uniform segment durations (second half slower) to verify annotation usage
    if with_annotations:
        first_half = [total_seconds * 0.3 / (steps // 2)] * (steps // 2)
        second_half = [total_seconds * 0.7 / (steps - steps // 2)] * (steps - steps // 2)
        seg_dur = first_half + second_half
    else:
        seg_dur = None

    return RawRoute(
        route_id='route-1',
        name='Primary Route',
        distance_meters=total_meters,
        duration_seconds=total_seconds,
        geometry=geometry,
        segment_distances_m=seg_dist,
        segment_durations_s=seg_dur,
    )


class CheckpointGenerationTests(TestCase):
    def setUp(self):
        self.departure = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)

    def test_checkpoints_at_25_mile_interval_include_origin_and_destination(self):
        route = _make_straight_route(62.0, with_annotations=True)
        checkpoints, source = generate_checkpoints(route, self.departure, interval_miles=25)

        self.assertEqual(source, 'segment_annotations')
        distances = [cp.distance_miles for cp in checkpoints]
        self.assertEqual(distances, [0.0, 25.0, 50.0, 62.0])
        self.assertTrue(checkpoints[-1].is_destination)
        self.assertFalse(checkpoints[0].is_destination)

        # Segment miles must sum exactly to route distance
        total_seg = sum(cp.segment_miles for cp in checkpoints)
        self.assertAlmostEqual(total_seg, 62.0, places=2)

        # ETAs must increase monotonically and match non-uniform annotations
        etas = [cp.duration_from_origin_seconds for cp in checkpoints]
        self.assertEqual(etas[0], 0.0)
        self.assertTrue(all(etas[i] < etas[i + 1] for i in range(len(etas) - 1)))
        # Halfway (31 mi) takes 30% of time; at 25 mi it should be < 30% of 3720s = 1116s
        self.assertLess(etas[1], 1116.0)

    def test_distance_interpolation_fallback_when_annotations_missing(self):
        route = _make_straight_route(50.0, with_annotations=False)
        checkpoints, source = generate_checkpoints(route, self.departure, interval_miles=10)

        self.assertEqual(source, 'distance_interpolated')
        distances = [cp.distance_miles for cp in checkpoints]
        self.assertEqual(distances, [0.0, 10.0, 20.0, 30.0, 40.0, 50.0])
        self.assertTrue(checkpoints[-1].is_destination)
        # 50 miles at 60 mph = 3000s total; 10 mi = 600s
        self.assertAlmostEqual(checkpoints[1].duration_from_origin_seconds, 600.0, delta=5.0)

    def test_short_route_below_interval_still_evaluates_origin_and_destination(self):
        route = _make_straight_route(8.4, with_annotations=True)
        checkpoints, _ = generate_checkpoints(route, self.departure, interval_miles=50)

        self.assertEqual(len(checkpoints), 2)
        self.assertEqual(checkpoints[0].distance_miles, 0.0)
        self.assertEqual(checkpoints[1].distance_miles, 8.4)
        self.assertTrue(checkpoints[1].is_destination)
        self.assertAlmostEqual(sum(cp.segment_miles for cp in checkpoints), 8.4, places=2)


class RoutingProviderAndApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    @patch('routing.services.routing_provider.requests.get')
    def test_fewer_than_three_alternatives_never_duplicated(self, mock_get):
        mock_resp = Mock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'code': 'Ok',
            'routes': [
                {
                    'distance': 160934.4,
                    'duration': 6000.0,
                    'geometry': {
                        'type': 'LineString',
                        'coordinates': [[-87.6, 41.8], [-88.0, 40.8], [-89.6, 39.8]],
                    },
                    'legs': [
                        {
                            'summary': 'I-55 S',
                            'annotation': {
                                'distance': [80467.2, 80467.2],
                                'duration': [3000.0, 3000.0],
                            },
                        }
                    ],
                },
                {
                    'distance': 177027.84,
                    'duration': 6600.0,
                    'geometry': {
                        'type': 'LineString',
                        'coordinates': [[-87.6, 41.8], [-87.0, 40.5], [-89.6, 39.8]],
                    },
                    'legs': [
                        {
                            'summary': 'I-57 S',
                            'annotation': {
                                'distance': [88513.92, 88513.92],
                                'duration': [3300.0, 3300.0],
                            },
                        }
                    ],
                },
            ],
        }
        mock_get.return_value = mock_resp

        result = fetch_alternative_routes(41.8, -87.6, 39.8, -89.6, requested_alternatives=3)
        self.assertEqual(result.returned_alternatives, 2)
        self.assertEqual(len(result.routes), 2)
        self.assertIsNotNone(result.alternative_routes_note)
        self.assertIn('2 distinct routes', result.alternative_routes_note)

    @patch('routing.services.geocoding.requests.get')
    def test_geocode_falls_back_to_nominatim_when_photon_fails(self, mock_get):
        nominatim_resp = Mock()
        nominatim_resp.status_code = 200
        nominatim_resp.raise_for_status = Mock()
        nominatim_resp.json.return_value = [
            {
                'display_name': 'Chicago, Cook County, Illinois, United States',
                'lat': '41.8781',
                'lon': '-87.6298',
                'address': {'city': 'Chicago', 'state': 'Illinois', 'country': 'United States'},
            }
        ]
        mock_get.side_effect = [requests.Timeout('Photon timed out'), nominatim_resp]

        resp = self.client.get('/api/routes/geocode/', {'q': 'Chicago'})
        self.assertEqual(resp.status_code, 200)
        results = resp.json()['results']
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['provider'], 'nominatim')

    def test_analyze_rejects_invalid_sampling_interval(self):
        resp = self.client.post(
            '/api/routes/analyze/',
            {
                'origin': 'Chicago, IL',
                'destination': 'St. Louis, MO',
                'departure_date': '2026-12-12',
                'departure_time': '08:00',
                'load_weight_lbs': 35000,
                'sampling_interval_miles': 15,
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error']['code'], 'validation_error')

    @patch('requests.get')
    def test_full_analyze_pipeline_with_mocked_providers(self, mock_requests_get):
        def dispatch(url, params=None, headers=None, timeout=None):
            if 'photon.komoot.io' in url:
                q = (params or {}).get('q', '')
                resp = Mock()
                resp.raise_for_status = Mock()
                if 'Chicago' in q:
                    resp.json.return_value = {
                        'features': [
                            {
                                'geometry': {'coordinates': [-87.6298, 41.8781]},
                                'properties': {'name': 'Chicago', 'state': 'Illinois', 'country': 'United States'},
                            }
                        ]
                    }
                else:
                    resp.json.return_value = {
                        'features': [
                            {
                                'geometry': {'coordinates': [-89.6501, 39.7817]},
                                'properties': {'name': 'Springfield', 'state': 'Illinois', 'country': 'United States'},
                            }
                        ]
                    }
                return resp

            if 'project-osrm.org' in url:
                resp = Mock()
                resp.status_code = 200
                resp.json.return_value = {
                    'code': 'Ok',
                    'routes': [
                        {
                            'distance': 160934.4,
                            'duration': 7200.0,
                            'geometry': {
                                'type': 'LineString',
                                'coordinates': [[-87.6298, 41.8781], [-88.5, 40.8], [-89.6501, 39.7817]],
                            },
                            'legs': [{'summary': 'I-55 S'}],
                        },
                        {
                            'distance': 177027.84,
                            'duration': 7800.0,
                            'geometry': {
                                'type': 'LineString',
                                'coordinates': [[-87.6298, 41.8781], [-87.9, 40.6], [-89.6501, 39.7817]],
                            },
                            'legs': [{'summary': 'I-57 S'}],
                        },
                    ],
                }
                return resp

            lats = [float(x) for x in params['latitude'].split(',')]
            lons = [float(x) for x in params['longitude'].split(',')]
            items = []
            for la, lo in zip(lats, lons):
                is_windy_corridor = abs(lo - (-88.5)) < 0.3
                items.append(
                    {
                        'latitude': la,
                        'longitude': lo,
                        'hourly_units': {'wind_speed_10m': 'km/h', 'rain': 'mm', 'snowfall': 'cm'},
                        'hourly': {
                            'time': ['2026-12-12T08:00', '2026-12-12T09:00', '2026-12-12T10:00'],
                            'wind_speed_10m': [77.25 if is_windy_corridor else 20.0] * 3,
                            'rain': [0.0, 0.0, 0.0],
                            'snowfall': [0.0, 0.0, 0.0],
                        },
                    }
                )
            resp = Mock()
            resp.raise_for_status = Mock()
            resp.json.return_value = items if len(items) > 1 else items[0]
            return resp

        mock_requests_get.side_effect = dispatch

        api_resp = self.client.post(
            '/api/routes/analyze/',
            {
                'origin': 'Chicago, IL',
                'destination': 'Springfield, IL',
                'departure_date': '2026-12-12',
                'departure_time': '08:00',
                'load_weight_lbs': 35000,
                'sampling_interval_miles': 50,
            },
            format='json',
        )
        self.assertEqual(api_resp.status_code, 200)
        body = api_resp.json()
        self.assertEqual(body['routing_metadata']['returned_alternatives'], 2)
        self.assertEqual(body['overall_recommendation']['recommended_route_id'], 'route-2')
        self.assertEqual(body['routes'][0]['route_id'], 'route-2')
        self.assertTrue(body['routes'][0]['is_recommended'])
        self.assertEqual(body['routes'][1]['recommendation_status'], 'not_suitable_no_travel')
        self.assertIn('hourly_timeline', body['routes'][0]['checkpoints'][0])

    @patch('routing.services.demo.fetch_alternative_routes')
    def test_demo_endpoint_returns_deterministic_bhopal_kanpur_routes(self, mock_osrm_routes):
        from common.exceptions import ServiceUnavailableError

        mock_osrm_routes.side_effect = ServiceUnavailableError('osrm', 'Offline')

        payload = {
            'departure_date': '2026-12-12',
            'departure_time': '08:00',
            'departure_timezone': 'Asia/Kolkata',
        }
        resp1 = self.client.post('/api/routes/demo/', payload, format='json')
        resp2 = self.client.post('/api/routes/demo/', payload, format='json')

        self.assertEqual(resp1.status_code, 200)
        data = resp1.json()
        self.assertEqual(data, resp2.json())  # deterministic
        self.assertTrue(data['is_demo'])
        self.assertEqual(data['demo_banner'], 'DEMO DATA — SIMULATED WEATHER')
        self.assertIn('Bhopal', data['request']['origin']['label'])
        self.assertIn('Kanpur', data['request']['destination']['label'])
        self.assertEqual(data['request']['load_weight_lbs'], 38000.0)
        self.assertEqual(data['request']['sampling_interval_miles'], 25)
        self.assertEqual(len(data['routes']), 3)
        self.assertIsNotNone(data['overall_recommendation']['recommended_route_id'])

        first_cp = data['routes'][0]['checkpoints'][0]
        self.assertEqual(first_cp['weather']['data_source'], 'demo-simulated')
        self.assertIsNotNone(first_cp['weather']['temperature_f'])
        self.assertEqual(len(first_cp['hourly_timeline']), 49)

        # Ensure meaningful risk variation exists across routes/checkpoints
        max_risks = {rt['max_risk_level'] for rt in data['routes']}
        self.assertGreater(len(max_risks), 1)
