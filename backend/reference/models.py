from django.db import models


class ExcelRow(models.Model):
    """One row of one sheet from Method_TSA_Tables.xlsx.

    Stored generically for now: `cells` maps column letters to values, e.g.
    {"A": "Air transportation", "B": "481", "C": "Scheduled ..."}.
    Typed tables can replace this once the specifics are decided.
    """

    sheet_name = models.CharField(max_length=64)
    row_number = models.PositiveIntegerField()
    cells = models.JSONField()

    class Meta:
        ordering = ["sheet_name", "row_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["sheet_name", "row_number"], name="unique_sheet_row"
            )
        ]

    def __str__(self) -> str:
        return f"{self.sheet_name}!row {self.row_number}"


class HourlyWait(models.Model):
    """One lane-hour of posted waits (dataset digitalhen/us-airport-wait-times, CC BY 4.0).

    The hour is stored as a US/Eastern date plus hour_of_day, so no time zone
    conversion can shift it.
    """

    airport = models.CharField(max_length=3)
    terminal = models.CharField(max_length=80)
    queue_type = models.CharField(max_length=10)
    date = models.DateField()
    hour_of_day = models.SmallIntegerField()
    day_of_week = models.SmallIntegerField()  # 0 = Sunday
    avg_wait = models.FloatField()
    p50_wait = models.SmallIntegerField()
    p75_wait = models.SmallIntegerField()
    p95_wait = models.SmallIntegerField()
    max_wait = models.SmallIntegerField()
    n_samples = models.IntegerField()

    class Meta:
        indexes = [models.Index(fields=["airport", "date"])]


class ModelArtifact(models.Model):
    """A copy of a trained model or its scores. The app loads the local files."""

    name = models.CharField(max_length=80, unique=True)
    content = models.BinaryField()
    sha256 = models.CharField(max_length=64)
    updated_at = models.DateTimeField(auto_now=True)
