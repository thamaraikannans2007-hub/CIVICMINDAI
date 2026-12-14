"""Sentence embeddings for semantic duplicate detection.

Backends, in order of preference:

1. ``sentence-transformers`` (transformer embeddings) when the package and a
   model are available.
2. A TF-IDF (word + character n-gram) -> TruncatedSVD pipeline fitted on the
   civic corpus, persisted with the other model artifacts.

Both return L2-normalised vectors, so cosine similarity is a dot product.
"""

from __future__ import annotations

import logging
import threading

import joblib
import numpy as np
from django.conf import settings
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import Normalizer

from ai_services.text import canonicalise

logger = logging.getLogger("civicmind.ai")

EMBEDDING_ARTIFACT = "embeddings/embedding_pipeline.joblib"


def _build_tfidf_svd(dim: int) -> Pipeline:
    features = FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    min_df=1,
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
                    sublinear_tf=True,
                ),
            ),
        ]
    )
    return Pipeline(
        [
            ("features", features),
            ("svd", TruncatedSVD(n_components=dim, random_state=42, algorithm="randomized")),
            ("norm", Normalizer(copy=False)),
        ]
    )


class EmbeddingService:
    """Process-wide singleton that owns the embedding model."""

    _instance: "EmbeddingService | None" = None
    _lock = threading.Lock()

    def __init__(self):
        self.backend = "unfitted"
        self.dim = settings.AI_EMBEDDING_DIM
        self._pipeline = None
        self._transformer = None
        self._load()

    # ---- lifecycle -------------------------------------------------------- #
    @classmethod
    def instance(cls) -> "EmbeddingService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls):
        with cls._lock:
            cls._instance = None

    @property
    def artifact_path(self):
        return settings.AI_MODEL_DIR / EMBEDDING_ARTIFACT

    def _load(self):
        preferred = settings.AI_EMBEDDING_BACKEND
        if preferred in ("auto", "sentence-transformer"):
            if self._try_transformer():
                return
            if preferred == "sentence-transformer":
                logger.warning("sentence-transformers unavailable; using TF-IDF SVD embeddings")
        if self.artifact_path.exists():
            try:
                bundle = joblib.load(self.artifact_path)
                self._pipeline = bundle["pipeline"]
                self.backend = bundle.get("backend", "tfidf-svd")
                self.dim = bundle.get("dim", self.dim)
                logger.info("Loaded embedding pipeline backend=%s dim=%s", self.backend, self.dim)
                return
            except Exception:  # noqa: BLE001
                logger.exception("Failed to load embedding artifact; embeddings will be fitted on demand")
        self.backend = "unfitted"

    def _try_transformer(self) -> bool:
        try:
            from sentence_transformers import SentenceTransformer  # noqa: PLC0415
        except Exception:  # noqa: BLE001 - optional dependency
            return False
        model_name = getattr(settings, "AI_TRANSFORMER_MODEL", "all-MiniLM-L6-v2")
        try:
            self._transformer = SentenceTransformer(model_name)
            self.backend = f"sentence-transformer:{model_name}"
            self.dim = int(self._transformer.get_sentence_embedding_dimension())
            logger.info("Loaded sentence-transformer %s dim=%s", model_name, self.dim)
            return True
        except Exception:  # noqa: BLE001
            logger.warning("sentence-transformers present but model %s could not load", model_name)
            return False

    # ---- fitting / inference --------------------------------------------- #
    def fit(self, texts: list[str]) -> "EmbeddingService":
        """Fit the TF-IDF+SVD fallback on the supplied corpus and persist it."""
        corpus = [canonicalise(text) for text in texts if text and text.strip()]
        if len(corpus) < 10:
            raise ValueError("Need at least 10 documents to fit the embedding pipeline.")
        dim = min(self.dim, max(32, len(corpus) - 1))
        pipeline = _build_tfidf_svd(dim)
        pipeline.fit(corpus)
        self._pipeline = pipeline
        self.backend = "tfidf-svd"
        self.dim = dim
        self.artifact_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"pipeline": pipeline, "backend": self.backend, "dim": dim}, self.artifact_path)
        logger.info("Fitted TF-IDF/SVD embeddings on %s documents dim=%s", len(corpus), dim)
        return self

    def embed(self, texts: list[str]) -> np.ndarray:
        if isinstance(texts, str):
            texts = [texts]
        if self._transformer is not None:
            vectors = self._transformer.encode(texts, normalize_embeddings=True)
            return np.asarray(vectors, dtype=np.float32)
        if self._pipeline is None:
            if not self.artifact_path.exists():
                raise RuntimeError(
                    "Embedding model is not trained. Run: python manage.py train_ai_models"
                )
            self._load()
        vectors = self._pipeline.transform([canonicalise(text) for text in texts])
        return np.asarray(vectors, dtype=np.float32)

    def embed_one(self, text: str) -> list[float]:
        return [float(value) for value in self.embed([text])[0]]

    @property
    def ready(self) -> bool:
        return self._transformer is not None or self._pipeline is not None

    def describe(self) -> dict:
        return {"backend": self.backend, "dim": self.dim, "ready": self.ready}


def cosine_similarity(a, b) -> float:
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator == 0.0:
        return 0.0
    return float(np.dot(a, b) / denominator)
