"""Retrain only the verification calibrator and report held-out quality."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from image_verification.calibration import (  # noqa: E402
    SAMPLES_PER_CATEGORY,
    VerificationCalibrator,
    train_calibrator,
)

metrics = train_calibrator(samples_per_category=SAMPLES_PER_CATEGORY)
VerificationCalibrator.reset()

print("version        :", metrics["version"])
print("train / holdout:", metrics["train_size"], "/", metrics["holdout_size"])
print("holdout acc    :", metrics["holdout_accuracy"])
print("holdout roc auc:", metrics["holdout_roc_auc"])
print("holdout brier  :", metrics["holdout_brier"])
print("coefficients   :", dict(zip(metrics["feature_names"], metrics["coefficients"])))
print("intercept      :", metrics["intercept"])
print("reliability    :")
for row in metrics["reliability_table"]:
    print("   ", row)
