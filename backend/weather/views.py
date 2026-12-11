"""Weather forecast REST API endpoint."""

from datetime import datetime, timezone

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from weather.services.forecast import (
    coord_cache_key,
    get_forecasts_for_coordinates,
    match_weather_at_time,
)


class WeatherForecastView(APIView):
    """GET /api/weather/forecast/?lat=...&lon=...&timestamp=..."""

    def get(self, request):
        raw_lat = request.query_params.get('lat', '').strip()
        raw_lon = request.query_params.get('lon', '').strip()
        raw_ts = request.query_params.get('timestamp', '').strip()

        if not raw_lat or not raw_lon:
            return Response(
                {
                    'error': {
                        'code': 'validation_error',
                        'message': 'Query parameters "lat" and "lon" are required.',
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            lats = [float(x.strip()) for x in raw_lat.split(',') if x.strip()]
            lons = [float(x.strip()) for x in raw_lon.split(',') if x.strip()]
        except ValueError:
            return Response(
                {
                    'error': {
                        'code': 'validation_error',
                        'message': 'Coordinates "lat" and "lon" must be valid numbers.',
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not lats or len(lats) != len(lons) or any(
            not (-90 <= la <= 90 and -180 <= lo <= 180) for la, lo in zip(lats, lons)
        ):
            return Response(
                {
                    'error': {
                        'code': 'validation_error',
                        'message': 'Provide matching valid latitude [-90, 90] and longitude [-180, 180] lists.',
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if raw_ts:
            try:
                target_dt = datetime.fromisoformat(raw_ts.replace('Z', '+00:00'))
                if target_dt.tzinfo is None:
                    target_dt = target_dt.replace(tzinfo=timezone.utc)
                target_dt = target_dt.astimezone(timezone.utc)
            except ValueError:
                return Response(
                    {
                        'error': {
                            'code': 'validation_error',
                            'message': 'Invalid ISO-8601 timestamp.',
                        }
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            target_dt = datetime.now(timezone.utc)

        coords = list(zip(lats, lons))
        forecasts = get_forecasts_for_coordinates(coords)

        locations = []
        for lat, lon in coords:
            series = forecasts.get(coord_cache_key(lat, lon))
            sample = match_weather_at_time(series, target_dt)
            locations.append(
                {
                    'lat': lat,
                    'lon': lon,
                    'requested_timestamp': target_dt.isoformat(),
                    'horizon_start': series.horizon_start.isoformat() if series and series.horizon_start else None,
                    'horizon_end': series.horizon_end.isoformat() if series and series.horizon_end else None,
                    'weather': sample.to_dict(),
                }
            )

        return Response({'locations': locations})
