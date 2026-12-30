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
