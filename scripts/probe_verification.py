"""Probe: what does the verification model actually output for before/after pairs?"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from image_verification import synthetic  # noqa: E402
from image_verification.calibration import VerificationCalibrator  # noqa: E402
from image_verification.pipeline import BLOCKING_FLAGS, VerificationService  # noqa: E402
from image_verification.vision import compare, load_image  # noqa: E402

calibrator = VerificationCalibrator.instance()
print("calibrator ready :", calibrator.ready)
print("calibrator meta  :", {k: calibrator.metadata.get(k) for k in ("version", "holdout_accuracy", "holdout_roc_auc", "holdout_brier", "positive_rate")})
print("coefficients     :", calibrator.metadata.get("coefficients"))
print()

rows = []
for category in ("ROAD_AND_POTHOLE", "GARBAGE_MANAGEMENT"):
    for resolved in (True, False):
        for lighting in ("normal", "dim", "bright"):
            before, after = synthetic.make_pair(
                category,
                resolved=resolved,
                seed=4242,
                before_lighting=lighting,
                after_lighting=lighting,
            )
            with tempfile.TemporaryDirectory() as temp_dir:
                before_path, after_path = synthetic.write_pair(Path(temp_dir), "pair", before, after)
                metrics = compare(load_image(before_path), load_image(after_path))
            probability = calibrator.probability(metrics.feature_vector())
            blocking = sorted(set(metrics.quality_flags) & BLOCKING_FLAGS)
            status, _review, _rationale = VerificationService._decide(metrics, probability, blocking)
            rows.append((category, resolved, lighting, probability, status))
            print(
                f"{category:22s} resolved={str(resolved):5s} light={lighting:6s} "
                f"p={probability:.3f} status={status:18s} "
                f"ssim={metrics.ssim:.3f} clutter={metrics.clutter_before:.3f}->{metrics.clutter_after:.3f} "
                f"change={metrics.change_magnitude:.3f} align={metrics.alignment_inliers} flags={metrics.quality_flags}"
            )

print()
correct = 0
for category, resolved, lighting, probability, status in rows:
    if resolved:
        correct += status in ("VERIFIED_RESOLVED", "LIKELY_RESOLVED")
    else:
        correct += status in ("NOT_RESOLVED", "INCONCLUSIVE", "REQUIRES_REVIEW")
print(f"directional accuracy on this probe: {correct}/{len(rows)}")
