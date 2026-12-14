"""AI service tests: real inference, routing, priority, duplicates and summarisation."""

from django.test import TestCase

from ai_services.classifier import CategoryClassifierService
from ai_services.duplicates import DuplicateService
from ai_services.embeddings import EmbeddingService
from ai_services.models import DuplicateSuggestion
from ai_services.priority import PriorityService
from ai_services.routing import DepartmentRouterService
from ai_services.summarizer import SummarizerService, rouge_l
from complaints.models import Complaint
from core.constants import ComplaintCategory, DepartmentCode, Priority, Role
from accounts.models import User


class ModelArtifactTests(TestCase):
    def test_all_models_are_trained(self):
        self.assertTrue(CategoryClassifierService.instance().ready, "category model missing")
        self.assertTrue(DepartmentRouterService.instance().ready, "routing model missing")
        self.assertTrue(PriorityService.instance().ready, "priority model missing")
        self.assertTrue(EmbeddingService.instance().ready, "embedding model missing")

    def test_classification_accuracy_on_unseen_sentences(self):
        classifier = CategoryClassifierService.instance()
        cases = [
            ("Huge pothole on the main road", "The road surface is broken and vehicles are swerving to avoid it.", ComplaintCategory.ROAD_AND_POTHOLE),
            ("Garbage bins overflowing", "The dustbin near the market has not been emptied and rubbish is on the road.", ComplaintCategory.GARBAGE_MANAGEMENT),
            ("No water in the tap", "There is no water supply since yesterday and pressure is very low.", ComplaintCategory.WATER_SUPPLY),
            ("Drain blocked and sewage on road", "Sewage water is overflowing from the choked drain outside our house.", ComplaintCategory.DRAINAGE_AND_SEWAGE),
            ("Streetlight not working", "The street lamp in our lane is dark for two weeks at night.", ComplaintCategory.STREETLIGHT),
            ("Live wire on the street", "An electric cable is hanging low and sparking near the pole.", ComplaintCategory.ELECTRICITY_INFRASTRUCTURE),
            ("Park bench broken", "The public bench and play equipment in the park are damaged.", ComplaintCategory.PUBLIC_PROPERTY_DAMAGE),
            ("Truck dumping waste at night", "Construction debris is being dumped illegally on the empty plot.", ComplaintCategory.ILLEGAL_DUMPING),
        ]
        correct = 0
        for title, description, expected in cases:
            result = classifier.predict(title, description)
            if result["category"] == expected:
                correct += 1
        self.assertGreaterEqual(correct / len(cases), 0.75, "classifier accuracy below 75% on unseen sentences")

    def test_classifier_returns_probabilities_summing_to_one(self):
        result = CategoryClassifierService.instance().predict(
            "Garbage pile", "Waste is lying near the bus stop and smells."
        )
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0, places=2)
        self.assertGreater(result["confidence"], 0.0)

    def test_unknown_text_is_flagged(self):
        result = CategoryClassifierService.instance().predict(
            "Completely unrelated text", "Lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod."
        )
        self.assertIn(result["category"], ComplaintCategory.values)
        self.assertIn("unknown", result)


class RoutingTests(TestCase):
    def test_routing_returns_a_known_department(self):
        classifier = CategoryClassifierService.instance()
        classification = classifier.predict(
            "Deep pothole near school", "There is a huge pothole and children fall while crossing."
        )
        routing = DepartmentRouterService.instance().recommend(
            "Deep pothole near school",
            "There is a huge pothole and children fall while crossing.",
            category=classification["category"],
            category_confidence=classification["confidence"],
            category_probabilities=classification["probabilities"],
        )
        self.assertIn(routing["recommended_department"], DepartmentCode.values)
        self.assertIsInstance(routing["recommended_department"], str)
        self.assertGreaterEqual(routing["confidence"], 0.0)
        self.assertLessEqual(routing["confidence"], 1.0)
        self.assertEqual(routing["recommended_department"], DepartmentCode.ROAD_MAINTENANCE)

    def test_routing_has_documented_fallback(self):
        routing = DepartmentRouterService.instance().recommend(
            "Something", "Completely ambiguous civic note.", category="OTHER_CIVIC", category_confidence=0.0
        )
        self.assertIn(routing["recommended_department"], DepartmentCode.values)
        self.assertIn("fallback", routing)


class PriorityTests(TestCase):
    def test_priority_orders_severity(self):
        service = PriorityService.instance()
        critical = service.predict(
            "Live wire on the footpath",
            "A live electric wire fell near the school and a child was shocked, 100 residents at risk.",
            ComplaintCategory.ELECTRICITY_INFRASTRUCTURE,
        )
        low = service.predict(
            "Please repaint the bench",
            "The park bench paint is faded and could be refreshed when convenient, no urgency.",
            ComplaintCategory.PUBLIC_PROPERTY_DAMAGE,
        )
        order = [Priority.LOW, Priority.MEDIUM, Priority.HIGH, Priority.CRITICAL]
        self.assertIn(critical["priority"], Priority.values)
        self.assertIn(low["priority"], Priority.values)
        self.assertGreaterEqual(order.index(critical["priority"]), order.index(low["priority"]))

    def test_priority_explanation_is_present(self):
        result = PriorityService.instance().predict(
            "Sewage overflow near hospital",
            "Sewage is overflowing and 40 patients are affected; the smell is unbearable.",
            ComplaintCategory.DRAINAGE_AND_SEWAGE,
        )
        self.assertTrue(result["explanation"]["top_drivers"], "explanation must list contributing features")
        self.assertIn("signals", result["explanation"])
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0, places=2)


class SummarisationTests(TestCase):
    def test_summary_is_extractive_and_shorter(self):
        description = (
            "Garbage has been piling up near the residential area for five days. "
            "The smell is unbearable and children are falling sick. "
            "Stray dogs are tearing the bags and waste is spread on the footpath. "
            "Residents have complained twice but no action has been taken. "
            "Please arrange municipal cleaning immediately."
        )
        result = SummarizerService.summarize("Garbage near residential area", description)
        self.assertTrue(result["extractive"])
        self.assertLess(len(result["summary"]), len(description))
        self.assertLessEqual(result["summary_chars"], 400)
        # No invented facts: every word of the summary appears in the source.
        source_words = set(description.lower().split())
        summary_words = set(result["summary"].lower().split())
        self.assertTrue(summary_words.issubset(source_words), summary_words - source_words)
        self.assertGreater(rouge_l(description, result["summary"]), 0.3)

    def test_short_description_is_returned_whole(self):
        result = SummarizerService.summarize("Short", "Pothole in front of my house.")
        self.assertIn("Pothole", result["summary"])


class DuplicateDetectionTests(TestCase):
    def setUp(self):
        self.citizen = User.objects.create_citizen(
            email="dup-citizen@example.com", password="StrongPass!234", full_name="Dup Citizen"
        )

    def _complaint(self, title, description, category, latitude=None, longitude=None):
        complaint = Complaint.objects.create(
            citizen=self.citizen,
            title=title,
            description=description,
            category=category,
            location_text="Bus stop",
            address="Main road",
            latitude=latitude,
            longitude=longitude,
        )
        complaint.record_status("SUBMITTED", actor=self.citizen)
        return complaint

    def test_paraphrased_complaints_are_linked(self):
        first = self._complaint(
            "Garbage accumulated near the bus stop",
            "Garbage has accumulated near the main bus stop and it smells.",
            ComplaintCategory.GARBAGE_MANAGEMENT,
            latitude=13.08,
            longitude=80.27,
        )
        second = self._complaint(
            "Large amount of waste near the bus station",
            "Large amounts of waste are lying near the bus station and nobody has cleared it.",
            ComplaintCategory.GARBAGE_MANAGEMENT,
            latitude=13.0802,
            longitude=80.2703,
        )
        service = DuplicateService()
        service.index(first)
        service.index(second)

        candidates = service.candidates(second)
        self.assertTrue(candidates, "expected at least one duplicate candidate")
        top = candidates[0]
        self.assertEqual(top["pk"], first.pk)
        self.assertGreater(top["similarity"], 0.4)
        self.assertTrue(top["category_match"])
        self.assertIsNotNone(top["distance_m"])
        self.assertLess(top["distance_m"], 100)

        suggestions = service.detect_and_store(second, threshold=0.3)
        self.assertTrue(suggestions)
        self.assertTrue(DuplicateSuggestion.objects.filter(complaint=second, candidate=first).exists())

    def test_unrelated_complaint_is_not_flagged(self):
        first = self._complaint(
            "Garbage near bus stop",
            "Garbage is piled near the bus stop.",
            ComplaintCategory.GARBAGE_MANAGEMENT,
        )
        second = self._complaint(
            "Streetlight not working",
            "The streetlight near the temple is not working for two weeks and the lane is dark.",
            ComplaintCategory.STREETLIGHT,
        )
        service = DuplicateService()
        service.index(first)
        service.index(second)
        suggestions = service.detect_and_store(second, threshold=0.9)
        self.assertEqual(suggestions, [])
