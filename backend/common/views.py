"""Health check endpoint."""

from datetime import datetime, timezone

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.db.utils import OperationalError
from rest_framework.decorators import api_view
from rest_framework.response import Response


@api_view(['GET'])
def health_check(request):
    """Return backend operational health, database, cache, and provider config."""
    db_ok = True
    try:
        connections['default'].cursor()
    except OperationalError:
        db_ok = False

    cache_ok = True
    try:
        cache.set('health_probe', 'ok', timeout=5)
        cache_ok = cache.get('health_probe') == 'ok'
    except Exception:
        cache_ok = False

    status_label = 'healthy' if (db_ok and cache_ok) else 'degraded'
    return Response(
        {
            'status': status_label,
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'services': {
                'database': 'ok' if db_ok else 'error',
                'cache': 'ok' if cache_ok else 'error',
            },
            'providers': {
                'routing': 'osrm',
                'geocoding': 'photon+nominatim',
                'weather': 'open-meteo',
                'weather_cache_ttl_seconds': settings.WEATHER_CACHE_TTL_SECONDS,
            },
        }
    )
