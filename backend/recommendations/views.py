from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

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
