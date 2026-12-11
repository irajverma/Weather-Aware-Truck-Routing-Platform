"""Routing API views (geocoding autocomplete and complete route weather risk analysis)."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from common.constants import MAX_FORECAST_SLIDER_HOURS
from risk.engine import evaluate_route_risk
from risk.recommendation import rank_and_recommend_routes
from routing.serializers import RouteAnalyzeSerializer
from routing.services.checkpoints import CheckpointPoint, generate_checkpoints
from routing.services.demo import build_demo_analysis
from routing.services.geocoding import geocode_search, resolve_location
from routing.services.routing_provider import fetch_alternative_routes
from weather.services.forecast import (
    coord_cache_key,
    get_forecasts_for_coordinates,
    match_weather_at_time,
)


class GeocodeView(APIView):
    """GET /api/routes/geocode/?q=..."""

    def get(self, request):
        query = request.query_params.get('q', '').strip()
        if len(query) < 2:
            return Response(
                {
                    'error': {
                        'code': 'validation_error',
                        'message': 'Query parameter "q" must be at least 2 characters.',
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            limit = min(8, max(1, int(request.query_params.get('limit', '5'))))
        except ValueError:
            limit = 5

        results = geocode_search(query, limit=limit)
        return Response({'results': [item.to_dict() for item in results]})


class RouteAnalyzeView(APIView):
    """POST /api/routes/analyze/"""

    def post(self, request):
        serializer = RouteAnalyzeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        origin = resolve_location(
            data['origin'],
            explicit_coords=data.get('origin_coords'),
            role='origin',
        )
        destination = resolve_location(
            data['destination'],
            explicit_coords=data.get('destination_coords'),
            role='destination',
        )

        routing_result = fetch_alternative_routes(
            origin_lat=origin.lat,
            origin_lon=origin.lon,
            dest_lat=destination.lat,
            dest_lon=destination.lon,
            requested_alternatives=3,
        )

        departure_dt: datetime = data['departure_dt_utc']
        interval_miles: int = data['sampling_interval_miles']
        load_weight_lbs: float = data['load_weight_lbs']

        route_checkpoints: list[tuple] = []
        all_coords: list[tuple[float, float]] = []

        for rt in routing_result.routes:
            checkpoints, duration_source = generate_checkpoints(
                route=rt,
                departure_dt=departure_dt,
                interval_miles=interval_miles,
            )
            route_checkpoints.append((rt, checkpoints, duration_source))
            for cp in checkpoints:
                all_coords.append((cp.lat, cp.lon))

        slider_end_dt = departure_dt + timedelta(hours=MAX_FORECAST_SLIDER_HOURS)
        max_eta_dt = max(
            (
                datetime.fromisoformat(cp.eta_iso).astimezone(timezone.utc)
                for _, cps, _ in route_checkpoints
                for cp in cps
            ),
            default=slider_end_dt,
        )
        forecasts_by_coord = get_forecasts_for_coordinates(
            all_coords,
            target_end_dt=max(slider_end_dt, max_eta_dt),
        )

        horizon_ends = [
            s.horizon_end for s in forecasts_by_coord.values() if s.horizon_end is not None
        ]
        horizon_starts = [
            s.horizon_start for s in forecasts_by_coord.values() if s.horizon_start is not None
        ]
        earliest_end = min(horizon_ends) if horizon_ends else None
        latest_start = max(horizon_starts) if horizon_starts else None

        evaluated_routes = []
        for rt, checkpoints, duration_source in route_checkpoints:
            weather_samples = []
            for cp in checkpoints:
                series = forecasts_by_coord.get(coord_cache_key(cp.lat, cp.lon))
                cp_eta = datetime.fromisoformat(cp.eta_iso).astimezone(timezone.utc)
                weather_samples.append(match_weather_at_time(series, cp_eta))

            evaluated_routes.append(
                evaluate_route_risk(
                    route_id=rt.route_id,
                    name=rt.name,
                    distance_miles=rt.distance_miles,
                    duration_seconds=rt.duration_seconds,
                    duration_source=duration_source,
                    geometry=rt.geometry,
                    checkpoints=checkpoints,
                    weather_samples=weather_samples,
                    load_weight_lbs=load_weight_lbs,
                    forecasts_by_coord=forecasts_by_coord,
                    departure_dt=departure_dt,
                )
            )

        ranked_routes, overall_recommendation = rank_and_recommend_routes(evaluated_routes)

        weather_notes: list[str] = []
        departure_within_horizon = True
        if earliest_end is not None and latest_start is not None:
            if departure_dt < latest_start or departure_dt > earliest_end:
                departure_within_horizon = False
                weather_notes.append(
                    f'Selected departure ({departure_dt.isoformat()}) falls outside the live forecast horizon '
                    f'({latest_start.isoformat()} to {earliest_end.isoformat()}). Unavailable hours are not treated as safe.'
                )
        else:
            departure_within_horizon = False
            weather_notes.append('Weather forecast horizon metadata could not be determined.')

        if any(rt['reduced_confidence'] for rt in ranked_routes):
            weather_notes.append(
                'One or more routes contain incomplete or out-of-horizon weather checkpoints; confidence is reduced.'
            )

        providers_used = sorted({s.provider for s in forecasts_by_coord.values()})
        weather_provider_label = ' + '.join(providers_used) if providers_used else 'open-meteo'

        return Response(
            {
                'request': {
                    'origin': origin.to_dict(),
                    'destination': destination.to_dict(),
                    'departure_iso': departure_dt.isoformat(),
                    'load_weight_lbs': load_weight_lbs,
                    'sampling_interval_miles': interval_miles,
                },
                'routing_metadata': {
                    'provider': routing_result.provider,
                    'requested_alternatives': routing_result.requested_alternatives,
                    'returned_alternatives': routing_result.returned_alternatives,
                    'alternative_routes_note': routing_result.alternative_routes_note,
                },
                'weather_metadata': {
                    'provider': weather_provider_label,
                    'forecast_horizon_end_iso': earliest_end.isoformat() if earliest_end else None,
                    'slider_max_hours': MAX_FORECAST_SLIDER_HOURS,
                    'departure_within_horizon': departure_within_horizon,
                    'notes': weather_notes,
                },
                'overall_recommendation': overall_recommendation,
                'routes': ranked_routes,
            }
        )


class DemoRouteAnalyzeView(APIView):
    """POST /api/routes/demo/ — deterministic simulated Bhopal -> Kanpur demo."""

    def post(self, request):
        raw_date = request.data.get('departure_date')
        raw_time = request.data.get('departure_time')
        tz_name = request.data.get('departure_timezone', 'UTC')

        try:
            tz = ZoneInfo(str(tz_name))
        except ZoneInfoNotFoundError:
            tz = timezone.utc

        if raw_date and raw_time:
            try:
                parsed_date = datetime.strptime(str(raw_date), '%Y-%m-%d').date()
                parsed_time = datetime.strptime(str(raw_time)[:5], '%H:%M').time()
                departure_dt_utc = datetime.combine(parsed_date, parsed_time, tzinfo=tz).astimezone(
                    timezone.utc
                )
            except ValueError:
                return Response(
                    {
                        'error': {
                            'code': 'validation_error',
                            'message': 'Invalid departure_date or departure_time.',
                        }
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            now_local = datetime.now(tz).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            departure_dt_utc = now_local.astimezone(timezone.utc)

        return Response(build_demo_analysis(departure_dt_utc))
