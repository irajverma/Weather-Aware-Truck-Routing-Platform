"""Request validation serializers for routing endpoints."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers

from common.constants import SUPPORTED_SAMPLING_INTERVALS_MILES


class CoordinatesSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90.0, max_value=90.0)
    lon = serializers.FloatField(min_value=-180.0, max_value=180.0)
    label = serializers.CharField(required=False, allow_blank=True, max_length=255)


class RouteAnalyzeSerializer(serializers.Serializer):
    origin = serializers.CharField(min_length=2, max_length=255)
    destination = serializers.CharField(min_length=2, max_length=255)
    origin_coords = CoordinatesSerializer(required=False, allow_null=True)
    destination_coords = CoordinatesSerializer(required=False, allow_null=True)
    departure_date = serializers.DateField()
    departure_time = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'])
    departure_timezone = serializers.CharField(required=False, default='UTC', max_length=64)
    load_weight_lbs = serializers.FloatField(min_value=0.0, max_value=200000.0)
    sampling_interval_miles = serializers.IntegerField()

    def validate_sampling_interval_miles(self, value: int) -> int:
        if value not in SUPPORTED_SAMPLING_INTERVALS_MILES:
            raise serializers.ValidationError(
                f'Sampling interval must be one of {SUPPORTED_SAMPLING_INTERVALS_MILES} miles.'
            )
        return value

    def validate_departure_timezone(self, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise serializers.ValidationError(f'Unknown timezone: {value}') from exc
        return value

    def validate(self, attrs):
        tz = ZoneInfo(attrs.get('departure_timezone', 'UTC'))
        local_dt = datetime.combine(attrs['departure_date'], attrs['departure_time'], tzinfo=tz)
        attrs['departure_dt_utc'] = local_dt.astimezone(timezone.utc)
        if attrs['origin'].strip().lower() == attrs['destination'].strip().lower() and not (
            attrs.get('origin_coords') and attrs.get('destination_coords')
        ):
            raise serializers.ValidationError(
                'Origin and destination must be different locations.'
            )
        return attrs
