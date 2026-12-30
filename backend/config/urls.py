from django.contrib import admin
from django.urls import path

from predictions.views import AirportsView, PlanView
from recommendations.views import AccuracyView, FeedbackView, PendingTripsView, RecommendView
from reference.views import ExcelRowListView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/reference/rows/", ExcelRowListView.as_view(), name="reference-rows"),
    path("api/recommendations/", RecommendView.as_view(), name="recommendations"),
    path("api/airports/", AirportsView.as_view(), name="airports"),
    path("api/plan/", PlanView.as_view(), name="plan"),
    path("api/trips/", PendingTripsView.as_view(), name="pending-trips"),
    path("api/feedback/", FeedbackView.as_view(), name="feedback"),
    path("api/accuracy/", AccuracyView.as_view(), name="accuracy"),
]
