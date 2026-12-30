import uuid

from django.db import models


class CatalogItem(models.Model):
    """A tip the general recommender can rank."""

    key = models.CharField(max_length=40, unique=True)
    tags = models.JSONField(default=list)


class Trip(models.Model):
    """A planned trip, kept so the traveler can report back after the flight."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)  # anonymous id kept in the browser
    airport = models.CharField(max_length=3)
    queue = models.CharField(max_length=10)
    departure = models.DateTimeField()
    local_date = models.DateField()  # date and hour the traveler is in line
    security_hour = models.PositiveSmallIntegerField()
    # Predictions before any personal adjustment: what feedback is compared with.
    base_typical = models.FloatField()
    base_planning = models.FloatField()
    # What the traveler was actually shown, after learning from feedback.
    shown_typical = models.FloatField(null=True)
    shown_planning = models.FloatField(null=True)
    tips = models.JSONField(default=list)  # ids of the tips that were shown
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-departure"]
        constraints = [
            models.UniqueConstraint(fields=["user_id", "airport", "departure"], name="one_trip_per_flight")
        ]


class Feedback(models.Model):
    """Optional report from the traveler, accepted only after departure."""

    trip = models.OneToOneField(Trip, on_delete=models.CASCADE, related_name="feedback")
    actual_wait = models.PositiveSmallIntegerField(null=True, blank=True)
    helpful = models.JSONField(default=dict)  # {tip id: true or false}
    created_at = models.DateTimeField(auto_now_add=True)
