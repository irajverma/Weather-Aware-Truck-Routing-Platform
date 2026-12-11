"""URL patterns for weather app."""

from django.urls import path

from weather.views import WeatherForecastView

urlpatterns = [
    path('forecast/', WeatherForecastView.as_view(), name='weather-forecast'),
]
