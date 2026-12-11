"""URL patterns for routing app."""

from django.urls import path

from routing.views import DemoRouteAnalyzeView, GeocodeView, RouteAnalyzeView

urlpatterns = [
    path('geocode/', GeocodeView.as_view(), name='route-geocode'),
    path('analyze/', RouteAnalyzeView.as_view(), name='route-analyze'),
    path('demo/', DemoRouteAnalyzeView.as_view(), name='route-demo'),
]
