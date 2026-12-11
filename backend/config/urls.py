"""Root URL configuration for Weather-Aware Truck Routing Platform."""

from django.contrib import admin
from django.urls import include, path

from common.views import health_check

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', health_check, name='health-check'),
    path('api/routes/', include('routing.urls')),
    path('api/weather/', include('weather.urls')),
]
