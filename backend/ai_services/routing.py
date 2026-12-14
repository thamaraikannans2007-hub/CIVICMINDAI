"""Automatic department routing.

Two learned signals are blended:

* the department classifier (trained on the same corpus, labels mapped through
  the published category -> department routing table), and
* the category classifier's probability distribution pushed through that table.

Blending keeps routing robust when the category is ambiguous. If the blended
confidence stays below the threshold the complaint falls back to the Municipal
Corporation and is flagged for manual routing.
"""

from __future__ import annotations

import logging

from django.conf import settings

from ai_services.classifier import DEPARTMENT_ARTIFACT, TextClassifier
from core.constants import CATEGORY_DEPARTMENT_MAP, DepartmentCode

logger = logging.getLogger("civicmind.ai")

#: Blend weights (documented, not a hidden constant): the department model reads
#: the raw text, the category prior adds the routing table's domain knowledge.
DEPARTMENT_MODEL_WEIGHT = 0.55
CATEGORY_PRIOR_WEIGHT = 0.45
FALLBACK_DEPARTMENT = DepartmentCode.MUNICIPAL_CORPORATION
ROUTING_MIN_CONFIDENCE = 0.40


class DepartmentRouterService:
    _instance: "DepartmentRouterService | None" = None

    def __init__(self):
        self.path = settings.AI_MODEL_DIR / DEPARTMENT_ARTIFACT
        self._model: TextClassifier | None = None
        if self.path.exists():
            try:
                self._model = TextClassifier.load(self.path)
                logger.info("Loaded department router %s", self._model.version)
            except Exception:  # noqa: BLE001
                logger.exception("Could not load department router artifact")

    @classmethod
    def instance(cls) -> "DepartmentRouterService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls):
        cls._instance = None

    @property
    def ready(self) -> bool:
        return self._model is not None

    def recommend(
        self,
        title: str,
        description: str,
        *,
        category: str,
        category_confidence: float = 0.0,
        category_probabilities: dict[str, float] | None = None,
    ) -> dict:
        if not self.ready:
            raise RuntimeError(
                "The department router is not trained yet. Run: python manage.py train_ai_models"
            )

        text = f"{title} {title} {description}"
        _label, model_confidence, model_probabilities = self._model.predict(text)

        prior: dict[str, float] = {code: 0.0 for code in DepartmentCode.values}
        probabilities = category_probabilities or {category: max(category_confidence, 1e-6)}
        for category_label, probability in probabilities.items():
            department = CATEGORY_DEPARTMENT_MAP.get(category_label)
            if department:
                prior[department] = prior.get(department, 0.0) + probability
        total_prior = sum(prior.values()) or 1.0
        prior = {code: value / total_prior for code, value in prior.items()}

        blended: dict[str, float] = {}
        for code in set(prior) | set(model_probabilities):
            blended[code] = (
                DEPARTMENT_MODEL_WEIGHT * model_probabilities.get(code, 0.0)
                + CATEGORY_PRIOR_WEIGHT * prior.get(code, 0.0)
            )
        total = sum(blended.values()) or 1.0
        blended = {code: value / total for code, value in blended.items()}

        ranked = sorted(blended.items(), key=lambda item: item[1], reverse=True)
        recommended_code, confidence = ranked[0]
        fallback = confidence < ROUTING_MIN_CONFIDENCE
        if fallback:
            recommended_code = FALLBACK_DEPARTMENT

        return {
            "recommended_department": recommended_code,
            "confidence": round(float(confidence), 4),
            "fallback": fallback,
            "fallback_reason": (
                f"Blended confidence {confidence:.2f} is below the routing threshold "
                f"{ROUTING_MIN_CONFIDENCE:.2f}; routed to {FALLBACK_DEPARTMENT} for manual review."
                if fallback
                else ""
            ),
            "ranking": [
                {"department": code, "confidence": round(float(score), 4)} for code, score in ranked[:4]
            ],
            "signals": {
                "department_model": {
                    "weight": DEPARTMENT_MODEL_WEIGHT,
                    "top": _label,
                    "confidence": round(model_confidence, 4),
                    "probabilities": {
                        code: round(value, 4)
                        for code, value in sorted(
                            model_probabilities.items(), key=lambda item: item[1], reverse=True
                        )[:4]
                    },
                },
                "category_prior": {
                    "weight": CATEGORY_PRIOR_WEIGHT,
                    "category": category,
                    "category_confidence": round(category_confidence, 4),
                    "distribution": {
                        code: round(value, 4)
                        for code, value in sorted(prior.items(), key=lambda item: item[1], reverse=True)[:4]
                    },
                },
            },
            "model_version": self._model.version,
            "algorithm": self._model.algorithm,
        }

    def metrics(self) -> dict:
        return self._model.metadata if self.ready else {}


def _label(probabilities_and_label) -> str:
    return str(probabilities_and_label)
