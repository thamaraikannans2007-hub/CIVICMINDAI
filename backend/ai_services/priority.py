"""Priority (urgency) prediction with explainable output.

Features
--------
* TF-IDF of the complaint text (word 1-2 grams + character 3-5 grams)
* Engineered severity signals parsed from the text (affected people, duration,
  safety vocabulary, vulnerable population, infrastructure damage, urgency)
* Complaint category (one-hot)

The label is learned from a human annotated corpus; the module contains no
priority rules. Explanations are produced from the fitted model's own feature
importances/coefficients, never invented.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone as dt_timezone

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder

from ai_services.data.priority_corpus import priority_rows
from ai_services.text import canonicalise, extract_signals

logger = logging.getLogger("civicmind.ai")

PRIORITY_ARTIFACT = "priority/priority_classifier.joblib"
SIGNAL_KEYS = [
    "affected_people",
    "duration_hours",
    "safety_term_count",
    "vulnerable_term_count",
    "damage_term_count",
    "urgency_term_count",
    "word_count",
]
PRIORITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class SignalTransformer(BaseEstimator, TransformerMixin):
    """Turns raw text into the numeric severity signal matrix."""

    def _as_list(self, X):
        if isinstance(X, pd.DataFrame):
            return X.iloc[:, 0].astype(str).tolist()
        if isinstance(X, pd.Series):
            return X.astype(str).tolist()
        return [str(item) for item in X]

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        rows = []
        for text in self._as_list(X):
            signals = extract_signals(text)
            rows.append([float(signals[key]) for key in SIGNAL_KEYS])
        return np.asarray(rows, dtype=np.float64)

    def get_feature_names_out(self, input_features=None):
        return np.asarray([f"signal:{key}" for key in SIGNAL_KEYS], dtype=object)


class PriorityClassifier:
    def __init__(self, pipeline, classes: list[str], metadata: dict):
        self.pipeline = pipeline
        self.classes = classes
        self.metadata = metadata

    @property
    def version(self) -> str:
        return self.metadata.get("version", "untrained")

    @property
    def algorithm(self) -> str:
        return self.metadata.get("algorithm", "unknown")

    @staticmethod
    def _frame(texts: list[str], categories: list[str]) -> pd.DataFrame:
        return pd.DataFrame(
            {"text": [canonicalise(text) for text in texts], "category": categories}
        )

    def predict(self, title: str, description: str, category: str) -> dict:
        text = f"{title} {title} {description}"
        frame = self._frame([text], [category])
        probabilities = self.pipeline.predict_proba(frame)[0]
        mapping = {
            str(self.classes[int(index)]): float(prob)
            for index, prob in zip(self.pipeline.classes_, probabilities)
        }
        label = max(mapping, key=mapping.get)
        confidence = mapping[label]
        threshold = settings.AI_PRIORITY_MIN_CONFIDENCE
        signals = extract_signals(text)
        return {
            "priority": label,
            "confidence": round(confidence, 4),
            "probabilities": {key: round(mapping.get(key, 0.0), 4) for key in PRIORITY_ORDER},
            "low_confidence": confidence < threshold,
            "threshold": threshold,
            "signals": signals,
            "explanation": self.explain(frame, label, signals),
            "model_version": self.version,
            "algorithm": self.algorithm,
        }

    def explain(self, frame: pd.DataFrame, label: str, signals: dict) -> dict:
        """Feature contributions from the fitted model for the predicted class."""
        try:
            feature_pipeline = self.pipeline[:-1]
            model = self.pipeline[-1]
            names = np.asarray(feature_pipeline.get_feature_names_out(), dtype=object)
            matrix = feature_pipeline.transform(frame)
            row = matrix[0].toarray().ravel() if hasattr(matrix, "toarray") else np.asarray(matrix)[0]

            class_index = self.classes.index(label) if label in self.classes else 0
            if hasattr(model, "coef_"):
                weights = model.coef_[class_index] if model.coef_.ndim > 1 else model.coef_[0]
            elif hasattr(model, "feature_importances_"):
                weights = model.feature_importances_
            else:
                weights = np.zeros_like(row)

            contributions = row * np.asarray(weights).ravel()
            order = np.argsort(contributions)[::-1][:8]
            drivers = []
            for index in order:
                if contributions[index] <= 0:
                    continue
                drivers.append(
                    {
                        "feature": _readable(str(names[index])),
                        "weight": round(float(contributions[index]), 5),
                    }
                )
        except Exception:  # noqa: BLE001 - explanation must never break a prediction
            logger.exception("Could not compute priority explanation")
            drivers = []

        return {
            "top_drivers": drivers,
            "signals": {
                "affected_people": signals["affected_people"],
                "duration_hours": signals["duration_hours"],
                "safety_terms": signals["safety_terms"],
                "vulnerable_terms": signals["vulnerable_terms"],
                "damage_terms": signals["damage_terms"],
            },
            "method": "feature_contribution",
        }

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {"pipeline": self.pipeline, "classes": self.classes, "metadata": self.metadata}, path
        )
        return path

    @classmethod
    def load(cls, path):
        bundle = joblib.load(path)
        return cls(bundle["pipeline"], bundle["classes"], bundle["metadata"])


def _build_pipeline(estimator) -> Pipeline:
    features = ColumnTransformer(
        transformers=[
            (
                "text",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    min_df=1,
                    max_features=6000,
                    sublinear_tf=True,
                    token_pattern=r"[a-zA-Z][a-zA-Z\-]{1,}",
                ),
                "text",
            ),
            ("signals", SignalTransformer(), "text"),
            ("category", OneHotEncoder(handle_unknown="ignore"), ["category"]),
        ],
        remainder="drop",
    )
    return Pipeline([("features", features), ("model", estimator)])


def _candidates() -> dict:
    candidates = {
        "logistic_regression": LogisticRegression(
            max_iter=4000, C=3.0, class_weight="balanced"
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
        from xgboost import XGBClassifier

        candidates["xgboost"] = XGBClassifier(
            n_estimators=150,
            max_depth=3,
            learning_rate=0.2,
            subsample=0.9,
            colsample_bytree=0.5,
            objective="multi:softprob",
            tree_method="hist",
            n_jobs=-1,
            random_state=42,
        )
    except Exception:  # noqa: BLE001
        logger.info("xgboost not installed; priority model will use sklearn learners only")
    return candidates


def train_priority_classifier(seed: int = 42) -> tuple[PriorityClassifier, dict]:
    started = time.time()
    rows = priority_rows()

    # Group-aware split: 20% of rows per class held out, the rest used for fitting.
    import random

    rng = random.Random(seed)
    by_class: dict[str, list[tuple[str, str]]] = {}
    for text, category, priority in rows:
        by_class.setdefault(priority, []).append((text, category))
    train, holdout = [], []
    for priority, items in by_class.items():
        items = items[:]
        rng.shuffle(items)
        cut = max(3, int(len(items) * 0.8))
        train.extend([(text, category, priority) for text, category in items[:cut]])
        holdout.extend([(text, category, priority) for text, category in items[cut:]])

    # Label-preserving paraphrase augmentation: neutral framing only, so the
    # severity of every example is unchanged.
    neutral_prefixes = ["", "Sir, ", "Please note: ", "This is to inform you that ", "Regarding the following: "]
    neutral_suffixes = ["", " Kindly note.", " It is in our locality.", " This is on our street.", " Thank you."]
    augmented = list(train)
    for text, category, priority in train:
        for _ in range(2):
            augmented.append(
                (
                    f"{rng.choice(neutral_prefixes)}{text}{rng.choice(neutral_suffixes)}",
                    category,
                    priority,
                )
            )
    train = augmented

    train_frame = PriorityClassifier._frame(
        [f"{text} {text}" for text, _, _ in train], [category for _, category, _ in train]
    )
    y_train = np.asarray([priority for _, _, priority in train])
    encoder = LabelEncoder().fit(y_train)
    y_encoded = encoder.transform(y_train)

    folds = max(2, min(5, int(np.bincount(y_encoded).min())))
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)

    scores: dict[str, float] = {}
    fitted: dict[str, Pipeline] = {}
    for name, estimator in _candidates().items():
        pipeline = _build_pipeline(estimator)
        try:
            cv_scores = cross_val_score(
                pipeline, train_frame, y_encoded, cv=cv, scoring="f1_macro", error_score=np.nan
            )
            score = float(np.nanmean(cv_scores))
            if np.isnan(score):
                raise ValueError("NaN cross-validation score")
        except Exception:  # noqa: BLE001
            logger.exception("Priority candidate %s failed", name)
            continue
        scores[name] = round(score, 4)
        pipeline.fit(train_frame, y_encoded)
        fitted[name] = pipeline
        logger.info("priority candidate %s cv_macro_f1=%.4f", name, score)

    if not fitted:
        raise RuntimeError("No priority model could be trained.")

    best = max(scores, key=scores.get)
    pipeline = fitted[best]

    holdout_frame = PriorityClassifier._frame(
        [f"{text} {text}" for text, _, _ in holdout], [category for _, category, _ in holdout]
    )
    y_hold = np.asarray([priority for _, _, priority in holdout])
    predicted = encoder.inverse_transform(pipeline.predict(holdout_frame))
    report = classification_report(y_hold, predicted, output_dict=True, zero_division=0)

    metrics = {
        "name": "priority_classifier",
        "algorithm": best,
        "candidate_cv_macro_f1": scores,
        "train_size": int(len(train_frame)),
        "holdout_size": int(len(y_hold)),
        "holdout_accuracy": round(float(accuracy_score(y_hold, predicted)), 4),
        "holdout_macro_f1": round(float(f1_score(y_hold, predicted, average="macro")), 4),
        "holdout_report": report,
        "labels": list(encoder.classes_),
        "trained_at": datetime.now(dt_timezone.utc).isoformat(),
        "training_seconds": round(time.time() - started, 2),
    }
    metrics["version"] = f"{best}-{metrics['trained_at'][:10]}-{abs(hash(str(scores))) % 10000:04d}"

    classifier = PriorityClassifier(pipeline, list(encoder.classes_), metrics)
    classifier.save(settings.AI_MODEL_DIR / PRIORITY_ARTIFACT)
    (settings.AI_MODEL_DIR / PRIORITY_ARTIFACT).with_suffix(".metrics.json").write_text(
        __import__("json").dumps(metrics, indent=2), encoding="utf-8"
    )
    logger.info(
        "priority model trained algorithm=%s holdout_accuracy=%s macro_f1=%s",
        best,
        metrics["holdout_accuracy"],
        metrics["holdout_macro_f1"],
    )
    return classifier, metrics


class PriorityService:
    _instance: "PriorityService | None" = None

    def __init__(self):
        self.path = settings.AI_MODEL_DIR / PRIORITY_ARTIFACT
        self._model: PriorityClassifier | None = None
        if self.path.exists():
            try:
                self._model = PriorityClassifier.load(self.path)
                logger.info("Loaded priority classifier %s", self._model.version)
            except Exception:  # noqa: BLE001
                logger.exception("Could not load priority classifier")

    @classmethod
    def instance(cls) -> "PriorityService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls):
        cls._instance = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def predict(self, title: str, description: str, category: str) -> dict:
        if not self.ready:
            raise RuntimeError(
                "The priority model is not trained yet. Run: python manage.py train_ai_models"
            )
        return self._model.predict(title, description, category)

    def metrics(self) -> dict:
        return self._model.metadata if self.ready else {}


def _readable(feature_name: str) -> str:
    """Turn ``text__word__broken drain`` into ``broken drain``."""
    for prefix in ("text__word__", "text__char__", "text__", "category__", "signals__"):
        if feature_name.startswith(prefix):
            feature_name = feature_name[len(prefix) :]
            break
    return feature_name.replace("_", " ").strip()
