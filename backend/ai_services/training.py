"""Training orchestration: fit every model, evaluate it, and record a model card."""

from __future__ import annotations

import logging
from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone

from ai_services.classifier import (
    CLASSIFIER_ARTIFACT,
    DEPARTMENT_ARTIFACT,
    train_category_classifier,
    train_department_classifier,
)
from ai_services.data.corpus import build_classification_dataset
from ai_services.data.priority_corpus import priority_rows
from ai_services.embeddings import EmbeddingService
from ai_services.models import ModelArtifactRecord
from ai_services.priority import PRIORITY_ARTIFACT, train_priority_classifier
from ai_services.summarizer import SummarizerService, rouge_l

logger = logging.getLogger("civicmind.ai")


def _record(name, metrics, path, notes=""):
    ModelArtifactRecord.objects.update_or_create(
        name=name,
        defaults={
            "version": metrics.get("version", "unknown"),
            "algorithm": metrics.get("algorithm", ""),
            "metrics": metrics,
            "training_size": int(metrics.get("train_size", 0)),
            "holdout_size": int(metrics.get("holdout_size", 0)),
            "notes": notes,
            "trained_at": timezone.now(),
            "artifact_path": str(path),
        },
    )


def _summarisation_report() -> dict:
    """Measure the extractive summariser on the corpus (objective proxies only)."""
    train_rows, holdout_rows = build_classification_dataset()
    samples = holdout_rows[:60]
    faithfulness, compression, lengths, rouge_scores = [], [], [], []
    for index in range(0, min(len(samples), 60) - 2, 3):
        # Long, multi-sentence descriptions force the summariser to select.
        text = " ".join(sample[0] for sample in samples[index : index + 3])
        result = SummarizerService.summarize("Civic complaint", text)
        quality = SummarizerService.estimate_quality(text, result["summary"])
        faithfulness.append(quality["faithfulness"])
        compression.append(quality["compression"])
        lengths.append(result["summary_chars"])
        # A summary must be reconstructible from the source (extractive guarantee).
        rouge_scores.append(rouge_l(text, result["summary"]))
    count = max(1, len(faithfulness))
    return {
        "name": "summarizer",
        "version": "extractive-textrank-1.0",
        "algorithm": "textrank-extractive",
        "train_size": 0,
        "holdout_size": len(samples),
        "mean_faithfulness": round(sum(faithfulness) / count, 3),
        "mean_compression": round(sum(compression) / count, 3),
        "mean_summary_chars": round(sum(lengths) / count, 1),
        "mean_rouge_l_vs_source": round(sum(rouge_scores) / count, 3),
        "notes": "Extractive only: every summary token comes from the source text.",
    }


def train_all(*, seed: int = 42, only: set[str] | None = None) -> dict:
    """Train embeddings, category, department and priority models.

    ``only`` restricts the run to a subset of artifacts (used when retraining a
    single model), e.g. ``only={"priority_classifier"}``.
    """
    started = datetime.now(dt_timezone.utc)
    settings.AI_MODEL_DIR.mkdir(parents=True, exist_ok=True)

    def selected(name: str) -> bool:
        return only is None or name in only

    train_rows, holdout_rows = build_classification_dataset(seed=seed)
    corpus_texts = [text for text, _ in train_rows + holdout_rows]
    corpus_texts += [text for text, _category, _priority in priority_rows()]

    embedding_metrics: dict = {}
    if selected("embeddings"):
        logger.info("Fitting embeddings on %s documents", len(corpus_texts))
        EmbeddingService.reset()
        embedding_service = EmbeddingService.instance()
        embedding_service.fit(corpus_texts)
        embedding_metrics = {
            "name": "embeddings",
            "version": f"{embedding_service.backend}-dim{embedding_service.dim}",
            "algorithm": embedding_service.backend,
            "train_size": len(corpus_texts),
            "dim": embedding_service.dim,
        }
        _record(
            "embeddings",
            embedding_metrics,
            embedding_service.artifact_path,
            "TF-IDF (word 1-2 + char 3-5) projected to a dense space via TruncatedSVD, L2 normalised.",
        )

    category_metrics: dict = {}
    if selected("category_classifier"):
        logger.info("Training category classifier")
        _classifier, category_metrics = train_category_classifier(seed=seed)
        _record(
            "category_classifier",
            category_metrics,
            settings.AI_MODEL_DIR / CLASSIFIER_ARTIFACT,
            "Multi-class civic category classifier; candidate selection by stratified CV macro-F1.",
        )

    department_metrics: dict = {}
    if selected("department_classifier"):
        logger.info("Training department router")
        _router, department_metrics = train_department_classifier(seed=seed)
        _record(
            "department_classifier",
            department_metrics,
            settings.AI_MODEL_DIR / DEPARTMENT_ARTIFACT,
            "Department routing model trained on the corpus mapped through the routing table.",
        )

    priority_metrics: dict = {}
    if selected("priority_classifier"):
        logger.info("Training priority model")
        _priority, priority_metrics = train_priority_classifier(seed=seed)
        _record(
            "priority_classifier",
            priority_metrics,
            settings.AI_MODEL_DIR / PRIORITY_ARTIFACT,
            "Urgency model on TF-IDF + severity signals + category, with feature-contribution explanations.",
        )

    summary_metrics: dict = {}
    if selected("summarizer"):
        summary_metrics = _summarisation_report()
        _record("summarizer", summary_metrics, settings.AI_MODEL_DIR, summary_metrics["notes"])


    report = {
        "trained_at": started.isoformat(),
        "duration_seconds": round((datetime.now(dt_timezone.utc) - started).total_seconds(), 2),
        "models": {
            "embeddings": embedding_metrics,
            "category_classifier": {
                key: category_metrics.get(key)
                for key in (
                    "algorithm",
                    "version",
                    "candidate_cv_macro_f1",
                    "holdout_accuracy",
                    "holdout_macro_f1",
                    "train_size",
                    "holdout_size",
                )
            },
            "department_classifier": {
                key: department_metrics.get(key)
                for key in (
                    "algorithm",
                    "version",
                    "candidate_cv_macro_f1",
                    "holdout_accuracy",
                    "holdout_macro_f1",
                    "train_size",
                    "holdout_size",
                )
            },
            "priority_classifier": {
                key: priority_metrics.get(key)
                for key in (
                    "algorithm",
                    "version",
                    "candidate_cv_macro_f1",
                    "holdout_accuracy",
                    "holdout_macro_f1",
                    "train_size",
                    "holdout_size",
                )
            },
            "summarizer": summary_metrics,
        },
    }
    logger.info("Training complete: %s", report["models"])
    return report
