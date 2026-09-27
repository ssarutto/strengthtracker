from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from rest_framework import serializers
from . import models as db
from .domain import model as domain

class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = db.User
        fields = ["id", "username", "display_unit", "timezone", "pool_opt_in", "data_version"]
        read_only_fields = ["id", "username", "data_version"]
    def validate_display_unit(self, value):
        if value not in ("lb", "kg"):
            raise serializers.ValidationError("Choose lb or kg.")
        return value
    def validate_timezone(self, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Use an IANA timezone, e.g. America/New_York.")
        return value

class LiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = db.Lift
        fields = ["id", "name", "pool_group"]
    def validate_name(self, value):
        return domain.clean_name(value)

class SetSerializer(serializers.Serializer):
    weight = serializers.FloatField(min_value=0, max_value=10000)
    reps = serializers.IntegerField(min_value=1, max_value=100)
    rir = serializers.FloatField(min_value=0, max_value=10, allow_null=True, default=None)
    set_number = serializers.IntegerField(read_only=True)
    set_type = serializers.ChoiceField(choices=["work", "warmup"], default="work")
    include_in_estimate = serializers.BooleanField(default=True)

class WorkoutInputSerializer(serializers.Serializer):
    lift_id = serializers.IntegerField(min_value=1)
    performed_at = serializers.CharField(max_length=80)
    session_tag = serializers.CharField(max_length=160, default="daily")
    notes = serializers.CharField(max_length=10000, default="", allow_blank=True)
    unit = serializers.ChoiceField(choices=["lb", "kg"], default="lb")
    sets = SetSerializer(many=True, allow_empty=False, max_length=1000)
    version = serializers.IntegerField(min_value=1, required=False)

class WorkoutSerializer(serializers.ModelSerializer):
    lift_name = serializers.CharField(source="lift.name", read_only=True)
    sets = SetSerializer(many=True, read_only=True)
    unit = serializers.SerializerMethodField()
    class Meta:
        model = db.Workout
        fields = ["id", "lift_id", "lift_name", "performed_at", "local_date", "session_tag", "notes", "source", "version", "sets", "unit"]
        read_only_fields = fields
    def get_unit(self, obj) -> str:
        return "lb"

class JobSerializer(serializers.ModelSerializer):
    lift_id = serializers.SerializerMethodField()
    def get_lift_id(self, obj) -> int | None:
        return obj.payload.get("lift_id")
    class Meta:
        model = db.Job
        fields = ["id", "kind", "lift_id", "status", "progress", "result", "error", "created_at", "started_at", "finished_at"]
        read_only_fields = fields

class ForecastSerializer(serializers.ModelSerializer):
    class Meta:
        model = db.Forecast
        fields = ["id", "lift_id", "issued_at", "target_at", "snapshot"]
        read_only_fields = fields
