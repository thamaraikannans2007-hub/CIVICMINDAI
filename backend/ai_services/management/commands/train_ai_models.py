"""Train every Civic Mind AI model and print the evaluation report."""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from ai_services.training import train_all
from image_verification.calibration import train_calibrator


class Command(BaseCommand):
    help = "Train the category, department, priority, embedding and image-verification models."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible training.")
        parser.add_argument(
            "--skip-verification",
            action="store_true",
            help="Skip the (slower) image verification calibrator.",
        )
        parser.add_argument(
            "--only",
            nargs="*",
            default=None,
            choices=["embeddings", "category_classifier", "department_classifier", "priority_classifier", "summarizer"],
            help="Retrain only the named artifacts.",
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("Training Civic Mind AI models"))
        only = set(options["only"]) if options["only"] else None
        report = train_all(seed=options["seed"], only=only)
        self.stdout.write(json.dumps(report["models"], indent=2, default=str))

        if not options["skip_verification"]:
            self.stdout.write(self.style.MIGRATE_HEADING("Calibrating image verification"))
            metrics = train_calibrator(seed=options["seed"])
            self.stdout.write(
                json.dumps(
                    {
                        key: metrics[key]
                        for key in (
                            "version",
                            "holdout_accuracy",
                            "holdout_roc_auc",
                            "holdout_brier",
                            "train_size",
                            "holdout_size",
                            "reliability_table",
                        )
                    },
                    indent=2,
                )
            )

        self.stdout.write(self.style.SUCCESS("All models trained and artifacts persisted."))
