"""Smoke-test the AI services end to end (classification, routing, priority, summary, duplicates)."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

import json  # noqa: E402

from ai_services.classifier import CategoryClassifierService  # noqa: E402
from ai_services.priority import PriorityService  # noqa: E402
from ai_services.routing import DepartmentRouterService  # noqa: E402
from ai_services.summarizer import SummarizerService  # noqa: E402

cases = [
    ("There is a huge pothole near our school entrance.",
     "The pothole is deep and two children fell from a bicycle yesterday. Around 40 families use this road."),
    ("Garbage is piling up near the bus station.",
     "Large amounts of waste are lying near the bus station and the smell is terrible for 20 families."),
    ("Live wire hanging over the footpath",
     "A live electric wire is hanging low over the footpath near the school, children walk under it. Extremely dangerous."),
    ("No water supply since two days",
     "Our street has no water for two days, 25 families are affected and buying cans."),
]

classifier = CategoryClassifierService.instance()
router = DepartmentRouterService.instance()
priority = PriorityService.instance()

print("classifier ready:", classifier.ready, "| router ready:", router.ready, "| priority ready:", priority.ready)
for title, description in cases:
    classification = classifier.predict(title, description)
    routing = router.recommend(
        title,
        description,
        category=classification["category"],
        category_confidence=classification["confidence"],
        category_probabilities=classification["probabilities"],
    )
    urgency = priority.predict(title, description, classification["category"])
    summary = SummarizerService.summarize(title, description)
    print("\n---", title)
    print("category :", classification["category"], round(classification["confidence"], 3))
    print("dept     :", routing["recommended_department"], round(routing["confidence"], 3))
    print("priority :", urgency["priority"], round(urgency["confidence"], 3))
    print("drivers  :", [d["feature"] for d in urgency["explanation"]["top_drivers"]][:5])
    print("summary  :", summary["summary"])
    assert isinstance(routing["recommended_department"], str), routing["recommended_department"]
    assert classification["category"].isupper()

print("\nOK")
