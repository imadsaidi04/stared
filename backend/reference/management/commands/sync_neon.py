"""Upload the local wait history and trained models to the database.

    .venv/bin/python backend/manage.py sync_neon

Safe to re-run: the history is replaced and model files are updated by name.
"""

import hashlib
from pathlib import Path

import pandas as pd
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from reference.models import HourlyWait, ModelArtifact

REPO_ROOT = Path(__file__).resolve().parents[4]
COLUMNS = ["airport", "terminal", "queue_type", "date", "hour_of_day", "day_of_week",
           "avg_wait", "p50_wait", "p75_wait", "p95_wait", "max_wait", "n_samples"]


class Command(BaseCommand):
    help = "Upload wait history and model files to the database."

    def handle(self, *args, **options):
        source = REPO_ROOT / "data" / "hourly.parquet"
        if source.exists():
            df = pd.read_parquet(source)
            df["date"] = pd.to_datetime(df["hour_et"]).dt.date
            with transaction.atomic(), connection.cursor() as cursor:
                HourlyWait.objects.all().delete()
                with cursor.copy(f"copy {HourlyWait._meta.db_table} ({', '.join(COLUMNS)}) from stdin") as copy:
                    for row in df[COLUMNS].itertuples(index=False, name=None):
                        copy.write_row(row)
            self.stdout.write(f"wait history: {HourlyWait.objects.count():,} rows")

        for path in sorted((REPO_ROOT / "ml" / "models").glob("*")):
            content = path.read_bytes()
            ModelArtifact.objects.update_or_create(
                name=path.name,
                defaults={"content": content, "sha256": hashlib.sha256(content).hexdigest()},
            )
            self.stdout.write(f"model file: {path.name} ({len(content) / 1e6:.1f} MB)")
