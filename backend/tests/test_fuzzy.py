import unittest
from pydantic import ValidationError

from fuzzy.inference import analyze, explain_mamdani, recommend
from fuzzy.membership_functions import iritasi
from services.product_catalog_service import product_catalog


class FuzzyTests(unittest.TestCase):
    def test_membership_functions_keep_existing_parameters(self):
        self.assertAlmostEqual(float(iritasi["tinggi"].mf[-1]), 1.0)
        self.assertAlmostEqual(float(iritasi["rendah"].mf[0]), 1.0)

    def test_inference_returns_existing_severity_labels(self):
        score, label = analyze(1, 0, 0, 1)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)
        self.assertEqual(label, "ringan")
        self.assertEqual(analyze(2, 1, 9, 3)[1], "berat")

    def test_recommendation_selects_dominant_symptom(self):
        dominant, recommendation = recommend(2, 8, 1, 1)
        self.assertEqual(dominant, "jerawat")
        self.assertTrue(recommendation)

    def test_invalid_input_is_rejected_instead_of_clipped(self):
        with self.assertRaises(ValidationError):
            analyze(11, 1, 1, 1)

    def test_slider_steps_produce_increasing_scores_and_severe_reaches_berat(self):
        acne_scores = [round(analyze(0, s * 2, 0, 0)[0], 1) for s in range(6)]
        self.assertEqual(len(set(acne_scores)), 6)
        self.assertEqual(acne_scores, sorted(acne_scores))

        all_max_score, all_max_label = analyze(10, 10, 10, 10)
        self.assertEqual(all_max_label, "berat")
        self.assertGreaterEqual(all_max_score, 80.0)
        self.assertEqual(recommend(10, 10, 10, 10)[0], "iritasi")

    def test_fuzzy_product_recommendations_vary_by_symptom_profile(self):
        profiles = {
            "acne": explain_mamdani(4, 8, 0, 0),
            "dry": explain_mamdani(0, 0, 0, 8),
            "irritated": explain_mamdani(0, 0, 8, 2),
            "oily": explain_mamdani(8, 0, 0, 0),
        }
        top_ids = {
            name: [
                p.id for p in product_catalog.recommend_by_fuzzy(
                    res["fuzzifikasi"], res["tingkat_masalah"], dominant=res["gejala_dominan"]
                )
            ]
            for name, res in profiles.items()
        }
        self.assertEqual(top_ids["dry"][0], 2)       # Hanasui Ceramide Moisturizer
        self.assertEqual(top_ids["irritated"][0], 5) # Glad2Glow Centella Soothing
        self.assertIn(6, top_ids["acne"])            # Azarine Peeling allowed when irritation=0
        self.assertNotIn(6, top_ids["irritated"])    # Azarine Peeling excluded when irritated
        self.assertEqual(top_ids["oily"][0], 1)      # Barber Daily Oil-Control Cleanser
        self.assertEqual(len({tuple(v) for v in top_ids.values()}), 4)


if __name__ == "__main__":
    unittest.main()
