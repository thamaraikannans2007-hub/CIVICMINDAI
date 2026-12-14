"""Supervised complaint classification (category and department).

Candidate learners (Logistic Regression, Random Forest, Linear SVM, XGBoost)
are compared with stratified cross-validation on the *training* split only; the
winner is refit on the full training split and scored once on a held-out set of
unseen phrasings. The selected model plus its metrics are persisted.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

import joblib
import numpy as np
from django.conf import settings
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import LabelEncoder

from ai_services.data.corpus import augmentation_variants, build_classification_dataset
from ai_services.text import build_document, canonicalise

logger = logging.getLogger("civicmind.ai")

CLASSIFIER_ARTIFACT = "classifier/category_classifier.joblib"
DEPARTMENT_ARTIFACT = "classifier/department_classifier.joblib"


def _features() -> FeatureUnion:
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    min_df=1,
                    max_features=20000,
                    sublinear_tf=True,
                    token_pattern=r"[a-zA-Z][a-zA-Z\-]{1,}",
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=1,
                    max_features=30000,
                    sublinear_tf=True,
                ),
            ),
        ]
    )


def candidate_learners() -> dict[str, object]:
    """All candidate estimators. XGBoost is included only when importable."""
    candidates: dict[str, object] = {
        "logistic_regression": LogisticRegression(
            max_iter=3000, C=4.0, class_weight="balanced", solver="lbfgs", n_jobs=None
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=None,
            min_samples_leaf=1,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        ),
    }
    try:
        from sklearn.svm import LinearSVC

        candidates["linear_svm"] = CalibratedClassifierCV(LinearSVC(C=1.0, class_weight="balanced"), cv=3)
    except Exception:  # noqa: BLE001
        logger.warning("LinearSVC unavailable")
    try:
        from xgboost import XGBClassifier

        candidates["xgboost"] = XGBClassifier(
            n_estimators=150,
            max_depth=3,
            learning_rate=0.2,
            subsample=0.9,
            colsample_bytree=0.5,
            reg_lambda=1.0,
            objective="multi:softprob",
            tree_method="hist",
            n_jobs=-1,
            random_state=42,
        )
    except Exception:  # noqa: BLE001 - optional dependency
        logger.info("xgboost not installed; skipping that candidate")
    return candidates


class TextClassifier:
    """A fitted text classification artifact with metadata."""

    def __init__(self, pipeline, labels, metadata: dict):
        self.pipeline = pipeline
        self.labels = labels
        self.metadata = metadata

    @property
    def version(self) -> str:
        return self.metadata.get("version", "untrained")

    @property
    def algorithm(self) -> str:
        return self.metadata.get("algorithm", "unknown")

    def predict_proba(self, text: str) -> dict[str, float]:
        vector = self.pipeline.predict_proba([canonicalise(text)])[0]
        # The pipeline is fitted on label-encoded integers; map back to labels.
        return {
            str(self.labels[int(index)]): float(prob)
            for index, prob in zip(self.pipeline.classes_, vector)
        }

    def predict(self, text: str) -> tuple[str, float, dict[str, float]]:
        probabilities = self.predict_proba(text)
        label = max(probabilities, key=probabilities.get)
        return label, probabilities[label], probabilities

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {"pipeline": self.pipeline, "labels": self.labels, "metadata": self.metadata}, path
        )
        return path

    @classmethod
    def load(cls, path: Path) -> "TextClassifier":
        bundle = joblib.load(path)
        return cls(bundle["pipeline"], bundle["labels"], bundle["metadata"])


def train_text_classifier(
    rows: list[tuple[str, str]],
    *,
    name: str,
    artifact_path: Path,
    holdout: list[tuple[str, str]] | None = None,
    augment: bool = True,
    seed: int = 42,
    candidates: dict | None = None,
) -> tuple[TextClassifier, dict]:
    """Train, select and evaluate. Returns (classifier, metrics)."""
    started = time.time()
    texts = [build_document("", text) for text, _ in rows]
    labels = [label for _, label in rows]

    if augment:
        import random

        rng = random.Random(seed)
        augmented_texts, augmented_labels = [], []
        for text, label in zip(texts, labels):
            for variant in augmentation_variants(text, rng)[1:]:
                augmented_texts.append(variant)
                augmented_labels.append(label)
        texts = texts + augmented_texts
        labels = labels + augmented_labels

    texts = [canonicalise(text) for text in texts]
    labels = np.asarray(labels)
    encoder = LabelEncoder().fit(labels)
    y = encoder.transform(labels)

    folds = int(min(4, np.bincount(y).min()))
    folds = max(2, folds)
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)

    scores: dict[str, float] = {}
    fitted: dict[str, Pipeline] = {}
    for candidate_name, estimator in (candidates or candidate_learners()).items():
        pipeline = Pipeline([("features", _features()), ("model", estimator)])
        try:
            cv_scores = cross_val_score(
                pipeline, texts, y, cv=cv, scoring="f1_macro", n_jobs=-1, error_score=np.nan
            )
            score = float(np.nanmean(cv_scores))
            if np.isnan(score):
                raise ValueError("cross-validation produced NaN")
        except Exception:  # noqa: BLE001
            logger.exception("Candidate %s failed for %s", candidate_name, name)
            continue
        scores[candidate_name] = round(score, 4)
        pipeline.fit(texts, y)
        fitted[candidate_name] = pipeline
        logger.info("%s candidate %s cv_macro_f1=%.4f", name, candidate_name, score)

    if not fitted:
        raise RuntimeError(f"No candidate learner could be trained for {name}.")

    best_name = max(scores, key=scores.get)
    best_pipeline = fitted[best_name]

    metrics: dict = {
        "name": name,
        "algorithm": best_name,
        "candidate_cv_macro_f1": scores,
        "train_size": len(texts),
        "labels": list(encoder.classes_),
        "folds": folds,
        "trained_at": datetime.now(dt_timezone.utc).isoformat(),
        "training_seconds": round(time.time() - started, 2),
    }

    if holdout:
        holdout_texts = [canonicalise(build_document("", text)) for text, _ in holdout]
        holdout_truth = [label for _, label in holdout]
        known = set(encoder.classes_)
        usable = [(text, truth) for text, truth in zip(holdout_texts, holdout_truth) if truth in known]
        if usable:
            x_hold = [text for text, _ in usable]
            y_hold = [truth for _, truth in usable]
            predictions = encoder.inverse_transform(best_pipeline.predict(x_hold))
            report = classification_report(
                y_hold, predictions, output_dict=True, zero_division=0
            )
            metrics.update(
                {
                    "holdout_size": len(y_hold),
                    "holdout_accuracy": round(float(accuracy_score(y_hold, predictions)), 4),
                    "holdout_macro_f1": round(float(f1_score(y_hold, predictions, average="macro")), 4),
                    "holdout_report": report,
                    "confusion_matrix": confusion_matrix(y_hold, predictions).tolist(),
                    "holdout_labels": sorted(set(y_hold) | set(predictions)),
                }
            )

    version = f"{best_name}-{metrics['trained_at'][:10]}-{abs(hash(json.dumps(scores, sort_keys=True))) % 10000:04d}"
    metrics["version"] = version
    classifier = TextClassifier(best_pipeline, list(encoder.classes_), metrics)
    classifier.save(artifact_path)
    metrics_path = artifact_path.with_suffix(".metrics.json")
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    logger.info(
        "%s trained: algorithm=%s holdout_accuracy=%s macro_f1=%s",
        name,
        best_name,
        metrics.get("holdout_accuracy"),
        metrics.get("holdout_macro_f1"),
    )
    return classifier, metrics


def train_category_classifier(seed: int = 42) -> tuple[TextClassifier, dict]:
    train_rows, holdout_rows = build_classification_dataset(seed=seed)
    return train_text_classifier(
        train_rows,
        name="category_classifier",
        artifact_path=settings.AI_MODEL_DIR / CLASSIFIER_ARTIFACT,
        holdout=holdout_rows,
        seed=seed,
    )


def train_department_classifier(seed: int = 42) -> tuple[TextClassifier, dict]:
    """Department routing model: same corpus, labels mapped through the routing table."""
    from core.constants import CATEGORY_DEPARTMENT_MAP

    train_rows, holdout_rows = build_classification_dataset(seed=seed)
    mapped_train = [(text, CATEGORY_DEPARTMENT_MAP[category]) for text, category in train_rows]
    mapped_holdout = [(text, CATEGORY_DEPARTMENT_MAP[category]) for text, category in holdout_rows]
    return train_text_classifier(
        mapped_train,
        name="department_classifier",
        artifact_path=settings.AI_MODEL_DIR / DEPARTMENT_ARTIFACT,
        holdout=mapped_holdout,
        seed=seed,
    )


class CategoryClassifierService:
    """Lazy singleton wrapper around the persisted category model."""

    _instance: "CategoryClassifierService | None" = None
    _model: TextClassifier | None = None

    def __init__(self):
        self.path = settings.AI_MODEL_DIR / CLASSIFIER_ARTIFACT
        self._load()

    @classmethod
    def instance(cls) -> "CategoryClassifierService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls):
        cls._instance = None
        cls._model = None

    def _load(self):
        if self.path.exists():
            try:
                self._model = TextClassifier.load(self.path)
                logger.info("Loaded category classifier %s", self._model.version)
            except Exception:  # noqa: BLE001
                logger.exception("Could not load category classifier artifact")
                self._model = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def predict(self, title: str, description: str) -> dict:
        if not self.ready:
            raise RuntimeError(
                "The category classifier is not trained yet. Run: python manage.py train_ai_models"
            )
        text = build_document(title, description)
        label, confidence, probabilities = self._model.predict(text)
        threshold = settings.AI_CLASSIFIER_MIN_CONFIDENCE
        unknown = confidence < threshold
        ranked = sorted(probabilities.items(), key=lambda item: item[1], reverse=True)[:4]
        return {
            "category": "OTHER_CIVIC" if unknown else label,
            "model_category": label,
            "confidence": round(confidence, 4),
            "unknown": unknown,
            "threshold": threshold,
            "probabilities": {label: round(prob, 4) for label, prob in ranked},
            "model_version": self._model.version,
            "algorithm": self._model.algorithm,
        }

    def metrics(self) -> dict:
        return self._model.metadata if self.ready else {}
