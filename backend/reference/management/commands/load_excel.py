"""Load every non-empty row of every sheet in the TSA workbook into Postgres.

Usage (from the repository root):
    .venv/bin/python backend/manage.py load_excel [path/to/workbook.xlsx]

Re-running replaces the previously loaded rows, so the database always
matches the workbook.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from openpyxl import load_workbook

from reference.models import ExcelRow

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_WORKBOOK = REPO_ROOT / "Method_TSA_Tables.xlsx"


class Command(BaseCommand):
    help = "Load the Excel workbook's sheets into the ExcelRow table."

    def add_arguments(self, parser):
        parser.add_argument(
            "path",
            nargs="?",
            default=str(DEFAULT_WORKBOOK),
            help="Path to the .xlsx file (default: Method_TSA_Tables.xlsx).",
        )

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.is_file():
            raise CommandError(f"Workbook not found: {path}")

        workbook = load_workbook(path, read_only=True, data_only=True)
        rows_to_insert = []
        for sheet in workbook.worksheets:
            for row_number, row in enumerate(sheet.iter_rows(), start=1):
                cells = {}
                for cell in row:
                    if cell.value is None:
                        continue
                    value = str(cell.value).strip()
                    if value:
                        cells[cell.column_letter] = value
                if cells:
                    rows_to_insert.append(
                        ExcelRow(
                            sheet_name=sheet.title,
                            row_number=row_number,
                            cells=cells,
                        )
                    )

        with transaction.atomic():
            ExcelRow.objects.all().delete()
            ExcelRow.objects.bulk_create(rows_to_insert, batch_size=500)

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(rows_to_insert)} rows from "
                f"{len(workbook.worksheets)} sheets in {path.name}."
            )
        )
