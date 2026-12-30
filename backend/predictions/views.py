from datetime import datetime

from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from predictions.service import UnknownAirport, available_airports, plan_trip


class AirportsView(APIView):
    """GET /api/airports/ lists airports that have wait-time data."""

    def get(self, request):
        return Response({"airports": available_airports()})


class PlanRequestSerializer(serializers.Serializer):
    airport = serializers.CharField(max_length=3)
    # Kept as text: DRF would read a naive time as UTC. Parsed in the view.
    departure = serializers.CharField(
        help_text="Local departure time, e.g. 2026-12-28T07:15. Naive times use the airport's zone."
    )
    has_precheck = serializers.BooleanField(default=False)
    checked_bag = serializers.BooleanField(default=False)
    international = serializers.BooleanField(default=False)
    flexible_time = serializers.BooleanField(default=False)
    drive_minutes = serializers.IntegerField(min_value=0, max_value=300, default=45)
    user_id = serializers.UUIDField(required=False)


class PlanView(APIView):
    """POST /api/plan/ returns wait predictions and ranked recommendations."""

    def post(self, request):
        serializer = PlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        airport = data["airport"].upper()
        try:
            departure = datetime.fromisoformat(data["departure"])
        except ValueError:
            raise serializers.ValidationError(
                {"departure": "Use ISO format, e.g. 2026-12-28T07:15."}
            )
        try:
            plan = plan_trip(
                airport=airport,
                departure_local=departure,
                has_precheck=data["has_precheck"],
                checked_bag=data["checked_bag"],
                international=data["international"],
                flexible_time=data["flexible_time"],
                drive_minutes=data["drive_minutes"],
                user_id=data.get("user_id"),
            )
        except UnknownAirport as exc:
            raise serializers.ValidationError({"airport": str(exc)}) from exc
        return Response(plan)
