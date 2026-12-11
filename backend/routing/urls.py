"""URL patterns for routing app."""

from django.urls import path

from routing.views import GeocodeView, RouteAnalyzeView

urlpatterns = [
    path('geocode/', GeocodeView.as_view(), name='route-geocode'),
    path('analyze/', RouteAnalyzeView.as_view(), name='route-analyze'),
]
