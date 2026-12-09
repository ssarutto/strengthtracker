from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from build_public_demo import demo_workouts, snapshot


class ReplayThrottle(AnonRateThrottle):
    scope = "demo_replay"
    rate = "20/min"


class DemoWeights(serializers.Serializer):
    weights = serializers.ListField(min_length=24, max_length=24, child=serializers.ListField(
        min_length=1, max_length=5, child=serializers.FloatField(min_value=5, max_value=1000)))


class DemoReplay(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ReplayThrottle]

    @extend_schema(request=DemoWeights, responses={200: {"type": "array", "items": {"type": "object"}}})
    def post(self, request):
        form = DemoWeights(data=request.data)
        form.is_valid(raise_exception=True)
        workouts = demo_workouts()
        for workout, weights in zip(workouts, form.validated_data["weights"], strict=True):
            if len(workout.sets) != len(weights):
                raise serializers.ValidationError("Keep the sample session's set count.")
            for entry, weight in zip(workout.sets, weights):
                if not 5 <= weight <= 1000:
                    raise serializers.ValidationError("Enter a load from 5 to 1,000 lb.")
                entry.weight = weight
        return Response([snapshot(workouts[:-1]), snapshot(workouts)])
