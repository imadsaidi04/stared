import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from recommendations.models import Feedback, Trip


class FeedbackLoopTests(TestCase):
    def setUp(self):
        self.user = str(uuid.uuid4())

    def plan(self, departure, user=None):
        return self.client.post("/api/plan/", {
            "airport": "JFK", "departure": departure, "user_id": user or self.user,
        }, content_type="application/json").json()

    def report(self, trip_id, user=None, **body):
        return self.client.post("/api/feedback/", {
            "user_id": user or self.user, "trip_id": trip_id, **body,
        }, content_type="application/json")

    def past(self, days):
        return (timezone.localtime() - timedelta(days=days)).strftime("%Y-%m-%dT09:00")

    def test_future_date_predicts_but_takes_no_feedback_yet(self):
        later = (timezone.now() + timedelta(days=200)).strftime("%Y-%m-%dT09:00")
        plan = self.plan(later)
        self.assertGreaterEqual(plan["forecast"]["bad_day_min"], plan["forecast"]["typical_min"])
        self.assertEqual(self.report(plan["trip_id"], actual_wait=20).status_code, 400)

    def test_feedback_is_private_once_only_and_validated(self):
        trip = self.plan(self.past(2))["trip_id"]
        self.assertEqual(self.report(trip, user=str(uuid.uuid4()), actual_wait=20).status_code, 400)
        self.assertEqual(self.report(trip).status_code, 400)
        self.assertEqual(self.report(trip, actual_wait=999).status_code, 400)
        self.assertEqual(self.report(trip, actual_wait=20).status_code, 201)
        self.assertEqual(self.report(trip, actual_wait=20).status_code, 400)
        self.assertEqual(Feedback.objects.count(), 1)

    def test_reports_of_long_waits_raise_later_predictions(self):
        later = (timezone.now() + timedelta(days=30)).strftime("%Y-%m-%dT09:00")
        before = self.plan(later)["forecast"]
        for week in range(1, 7):
            trip = self.plan(self.past(7 * week))
            actual = round(trip["forecast"]["typical_min"]) + 20
            self.assertEqual(self.report(trip["trip_id"], actual_wait=actual).status_code, 201)
        after = self.plan(later)
        self.assertEqual(after["learning"]["reports"], 6)
        self.assertGreater(after["forecast"]["typical_min"], before["typical_min"] + 3)
        self.assertGreater(after["forecast"]["planning_min"], before["planning_min"] + 3)

    def test_pending_list_shows_only_flown_unreported_trips(self):
        self.plan(self.past(1))
        self.plan((timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT09:00"))
        trips = self.client.get("/api/trips/", {"user_id": self.user}).json()["trips"]
        self.assertEqual(len(trips), 1)
        self.assertEqual(Trip.objects.count(), 2)

    def test_accuracy_compares_predictions_with_reports(self):
        empty = self.client.get("/api/accuracy/", {"user_id": self.user}).json()
        self.assertEqual(empty["overall"]["reports"], 0)
        trip = self.plan(self.past(3))
        self.report(trip["trip_id"], actual_wait=30)
        data = self.client.get("/api/accuracy/", {"user_id": self.user}).json()
        self.assertEqual(data["overall"]["reports"], 1)
        self.assertEqual(data["mine"][0]["actual"], 30)
        self.assertAlmostEqual(
            data["overall"]["error_min"], abs(30 - trip["forecast"]["typical_min"]), delta=0.2)
        other = self.client.get("/api/accuracy/", {"user_id": str(uuid.uuid4())}).json()
        self.assertEqual(other["mine"], [])
