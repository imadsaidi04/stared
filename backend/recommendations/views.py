from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from recommendations.models import Feedback, Trip
from recommendations.services import get_recommendations


class RecommendRequestSerializer(serializers.Serializer):
    trip_tags = serializers.ListField(
        child=serializers.CharField(max_length=40), allow_empty=True
    )
    top_k = serializers.IntegerField(min_value=1, max_value=50, default=5)


class RecommendView(APIView):
    """POST {"trip_tags": ["international", "liquids"], "top_k": 5}."""

    def post(self, request):
        serializer = RecommendRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        results = get_recommendations(data["trip_tags"], data["top_k"])
        return Response({"recommendations": results})


class UserSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()


class PendingTripsView(APIView):
    """GET /api/trips/?user_id=... lists flown trips that have no feedback yet."""

    def get(self, request):
        serializer = UserSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        trips = Trip.objects.filter(
            user_id=serializer.validated_data["user_id"],
            departure__lt=timezone.now(),
            feedback__isnull=True,
        )[:10]
        return Response({"trips": [
            {"id": t.id, "airport": t.airport, "local_date": t.local_date, "tips": t.tips}
            for t in trips
        ]})


def _mean(values):
    return round(sum(values) / len(values), 1) if values else None


class AccuracyView(APIView):
    """GET /api/accuracy/?user_id=... compares predictions with reported waits."""

    def get(self, request):
        serializer = UserSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        user_id = serializer.validated_data["user_id"]
        reports = list(
            Feedback.objects.exclude(actual_wait=None).select_related("trip").order_by("-id")
        )
        # Only trips that recorded what was shown can compare before and after learning.
        compared = [f for f in reports if f.trip.shown_typical is not None]
        planned = [f.trip.shown_planning or f.trip.base_planning for f in reports]
        return Response({
            "overall": {
                "reports": len(reports),
                "error_min": _mean([abs(f.actual_wait - (f.trip.shown_typical
                                   if f.trip.shown_typical is not None else f.trip.base_typical))
                                    for f in reports]),
                "within_planning_pct": round(
                    100 * sum(f.actual_wait <= p for f, p in zip(reports, planned)) / len(reports)
                ) if reports else None,
                "compared": len(compared),
                "error_without_learning_min": _mean([abs(f.actual_wait - f.trip.base_typical) for f in compared]),
                "error_with_learning_min": _mean([abs(f.actual_wait - f.trip.shown_typical) for f in compared]),
            },
            "mine": [
                {
                    "id": f.trip.id,
                    "airport": f.trip.airport,
                    "local_date": f.trip.local_date,
                    "predicted": round(f.trip.shown_typical if f.trip.shown_typical is not None
                                       else f.trip.base_typical),
                    "actual": f.actual_wait,
                }
                for f in reports if f.trip.user_id == user_id
            ][:10],
        })


class FeedbackSerializer(UserSerializer):
    trip_id = serializers.UUIDField()
    actual_wait = serializers.IntegerField(min_value=0, max_value=240, required=False, allow_null=True)
    helpful = serializers.DictField(child=serializers.BooleanField(), required=False, default=dict)


class FeedbackView(APIView):
    """POST optional feedback for a trip whose departure has passed."""

    def post(self, request):
        serializer = FeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        trip = Trip.objects.filter(id=data["trip_id"], user_id=data["user_id"]).first()
        if trip is None:
            raise serializers.ValidationError({"trip_id": "Trip not found."})
        if trip.departure >= timezone.now():
            raise serializers.ValidationError({"trip_id": "You can leave feedback after your flight departs."})
        helpful = {tip: liked for tip, liked in data["helpful"].items() if tip in trip.tips}
        actual = data.get("actual_wait")
        if actual is None and not helpful:
            raise serializers.ValidationError({"feedback": "Enter a wait time or rate a tip."})
        _, created = Feedback.objects.get_or_create(
            trip=trip, defaults={"actual_wait": actual, "helpful": helpful}
        )
        if not created:
            raise serializers.ValidationError({"trip_id": "You already gave feedback for this trip."})
        return Response({"saved": True}, status=201)
