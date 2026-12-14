"""Calibration of the resolution probability.

A logistic regression is fitted on measured image metrics (see
``vision.ComparisonMetrics``) using the procedurally generated, ground-truth
labelled scene pairs from ``synthetic.py``. Held-out metrics (accuracy, ROC AUC,
Brier score and a reliability table) are persisted so the confidence is a
*validated* probability rather than a hand tuned number.
"""

from __future__ import annotations

import logging
import tempfile
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

import joblib
import numpy as np
from django.conf import settings
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from image_verification import synthetic
from image_verification.vision import FEATURE_NAMES, compare, load_image

logger = logging.getLogger("civicmind.vision")

CALIBRATOR_ARTIFACT = "verification/verification_calibrator.joblib"
SAMPLES_PER_CATEGORY = 48
FEATURE_VERSION = "cv-visual-v3"
#: Graded removals. 1.0 = fully repaired (the positive class), everything else is a
#: partial repair that must NOT be reported as resolved.
PROGRESS_LEVELS = (0.0, 0.35, 0.7, 1.0)


def build_dataset(samples_per_category: int = SAMPLES_PER_CATEGORY, seed: int = 7):
    """Return (X, y) of measured metrics with known ground truth."""
    features: list[list[float]] = []
    labels: list[int] = []
    lighting_modes = list(synthetic.LIGHTING.keys())
    rng = np.random.default_rng(seed)

    with tempfile.TemporaryDirectory() as temp_dir:
        for category_index, category in enumerate(synthetic.CATEGORIES):
            for index in range(samples_per_category):
                progress = PROGRESS_LEVELS[index % len(PROGRESS_LEVELS)]
                resolved = progress >= 1.0
                before_lighting = lighting_modes[int(rng.integers(0, len(lighting_modes)))]
                after_lighting = lighting_modes[int(rng.integers(0, len(lighting_modes)))]
                before, after = synthetic.make_pair(
                    category,
                    resolved=resolved,
                    seed=seed + category_index * 1000 + index,
                    before_lighting=before_lighting,
                    after_lighting=after_lighting,
                    intensity=float(rng.uniform(0.7, 1.3)),
                    progress=progress,
                )
                before_path, after_path = synthetic.write_pair(
                    Path(temp_dir), f"{category}_{index}", before, after
                )
                metrics = compare(
                    load_image(before_path),
                    load_image(after_path),
                    category=category,
                )
                features.append(metrics.feature_vector())
                labels.append(1 if progress >= 1.0 else 0)
    return np.asarray(features, dtype=np.float64), np.asarray(labels, dtype=np.int64)


def train_calibrator(samples_per_category: int = SAMPLES_PER_CATEGORY, seed: int = 7):
    started = datetime.now(dt_timezone.utc)
    X, y = build_dataset(samples_per_category=samples_per_category, seed=seed)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.3, random_state=seed, stratify=y
    )

    pipeline = Pipeline(
        [
            ("scale", StandardScaler()),
            ("model", LogisticRegression(max_iter=2000, C=1.0, class_weight="balanced")),
        ]
    )
    pipeline.fit(X_train, y_train)

    probabilities = pipeline.predict_proba(X_test)[:, 1]
    predictions = (probabilities >= 0.5).astype(int)

    bins = []
    edges = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    for low, high in zip(edges[:-1], edges[1:]):
        mask = (probabilities >= low) & (probabilities < high if high < 1.0 else probabilities <= high)
        if mask.sum() == 0:
            continue
        bins.append(
            {
                "range": f"{low:.1f}-{high:.1f}",
                "count": int(mask.sum()),
                "mean_predicted": round(float(probabilities[mask].mean()), 3),
                "observed_resolved_rate": round(float(y_test[mask].mean()), 3),
            }
        )

    metrics = {
        "name": "verification_calibrator",
        "algorithm": "logistic_regression",
        "feature_names": FEATURE_NAMES,
        "coefficients": [round(float(value), 4) for value in pipeline.named_steps["model"].coef_[0]],
        "intercept": round(float(pipeline.named_steps["model"].intercept_[0]), 4),
        "train_size": int(len(y_train)),
        "holdout_size": int(len(y_test)),
        "holdout_accuracy": round(float(accuracy_score(y_test, predictions)), 4),
        "holdout_roc_auc": round(float(roc_auc_score(y_test, probabilities)), 4),
        "holdout_brier": round(float(brier_score_loss(y_test, probabilities)), 4),
        "holdout_log_loss": round(float(log_loss(y_test, probabilities)), 4),
        "reliability_table": bins,
        "positive_rate": round(float(y.mean()), 3),
        "trained_at": datetime.now(dt_timezone.utc).isoformat(),
        "duration_seconds": round((datetime.now(dt_timezone.utc) - started).total_seconds(), 2),
        "notes": (
            "Fitted on procedurally generated scene pairs with known ground truth; "
            "probabilities are validated on a held-out split."
        ),
    }
    metrics["version"] = f"logreg-{metrics['trained_at'][:10]}"
    metrics["feature_version"] = FEATURE_VERSION

    artifact_path = settings.AI_MODEL_DIR / CALIBRATOR_ARTIFACT
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipeline, "metadata": metrics}, artifact_path)
    logger.info(
        "Verification calibrator trained accuracy=%s auc=%s brier=%s",
        metrics["holdout_accuracy"],
        metrics["holdout_roc_auc"],
        metrics["holdout_brier"],
    )
    return metrics


class VerificationCalibrator:
    _instance: "VerificationCalibrator | None" = None

    def __init__(self):
        self.path = settings.AI_MODEL_DIR / CALIBRATOR_ARTIFACT
        self._pipeline = None
        self.metadata: dict = {}
        if self.path.exists():
            try:
                bundle = joblib.load(self.path)
                metadata = bundle.get("metadata", {})
                self._pipeline = bundle["pipeline"]
                self.metadata = metadata
                logger.info("Loaded verification calibrator %s", self.metadata.get("version"))
            except Exception:  # noqa: BLE001
                logger.exception("Could not load verification calibrator")

    @classmethod
    def instance(cls) -> "VerificationCalibrator":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls):
        cls._instance = None

    @property
    def ready(self) -> bool:
        return self._pipeline is not None

    def probability(self, features: list[float]) -> float:
        if not self.ready:
            raise RuntimeError(
                "The verification calibrator is not trained. Run: python manage.py train_ai_models"
            )
        return float(self._pipeline.predict_proba(np.asarray([features], dtype=np.float64))[0][1])
