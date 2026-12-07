import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import create_app
from routes import auth_routes, chat_routes
from services import chatbot_service
from services.ollama_service import OllamaError
from tests.test_sprint1_conversation_persistence import MemoryRepository


class Sprint2DynamicUxTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
        self.app = app
        self.client = app.test_client()
        self.repo = MemoryRepository()
        auth_routes._AUTH_CACHE.clear()
        self.patches = [
            patch.object(chat_routes, "repository", self.repo),
            patch.object(
                chat_routes,
                "_authenticated",
                return_value=(SimpleNamespace(id="user-sprint2"), {"id": "user-sprint2", "role": "pembeli"}, None),
            ),
        ]
        for p in self.patches:
            p.start()
        self.addCleanup(patch.stopall)

    def _complete_flow(self):
        res1 = self.client.post("/api/chat", json={"message": "Wajahku berjerawat dan berminyak"}).get_json()
        conv_id = res1["conversation"]["id"]
        res2 = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "action": "correct_symptoms",
            "message": "Lengkapi gejala",
            "symptom_updates": {
                "acne": {"status": "present", "severity": 3},
                "redness": {"status": "absent"},
                "oiliness": {"status": "present", "severity": 3},
                "dryness": {"status": "absent"},
            },
        }).get_json()
        self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "action": "confirm_symptoms",
            "message": "Ya, lanjut",
        })
        res_done = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "action": "submit_severity",
            "message": "Skala selesai",
            "severities": {"acne": 3, "redness": 0, "oiliness": 3, "dryness": 0},
        }).get_json()
        return conv_id, res1, res2, res_done

    def test_followup_and_completed_quick_replies_are_contextual(self):
        _, res1, res2, res_done = self._complete_flow()
        labels1 = [item["label"] for item in res1["quick_replies"]]
        self.assertTrue(any("kemerahan" in lbl or "kulit kering" in lbl for lbl in labels1))
        self.assertEqual(
            [item["action"] for item in res2["quick_replies"]],
            ["confirm_symptoms", "correct_symptoms"],
        )

        self.assertEqual(res_done["conversation"]["status"], "completed")
        done_chips = res_done["quick_replies"]
        self.assertGreaterEqual(len(done_chips), 3)
        self.assertTrue(any("urutan pakai produk" in item["label"].lower() for item in done_chips))
        self.assertTrue(any("kategori" in item["label"].lower() for item in done_chips))
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, done_chips)

    def test_completed_followup_uses_assessment_context_and_keeps_guardrails(self):
        conv_id, _, _, res_done = self._complete_flow()
        category = res_done["assessment"]["result_category"]

        res_cat = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": f"Kenapa kondisi kulit saya masuk kategori {category}?",
        }).get_json()
        self.assertEqual(res_cat["conversation"]["status"], "completed")
        self.assertIn(category.upper(), res_cat["reply"])
        self.assertIn("Centroid", res_cat["reply"])
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, res_cat["quick_replies"])

        res_order = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Bagaimana urutan pakai produk yang direkomendasikan?",
        }).get_json()
        self.assertEqual(res_order["conversation"]["status"], "completed")
        self.assertIn("urutan pemakaian", res_order["reply"].lower())
        self.assertTrue(res_order["products"])
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, res_order["quick_replies"])

        res_oos = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Siapa presiden Indonesia?",
        }).get_json()
        self.assertIn("skincare", res_oos["reply"].lower())

        res_unsafe = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Berapa dosis obat jerawat?",
        }).get_json()
        self.assertIn("tidak bisa memberi diagnosis pasti, resep, atau dosis", res_unsafe["reply"].lower())

        res_reset = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "action": "reset",
            "message": "Mulai konsultasi baru",
        }).get_json()
        self.assertEqual(res_reset["conversation"]["status"], "idle")

    def test_dynamic_phrasing_and_safe_fallback(self):
        self.app.config["ENABLE_DYNAMIC_PHRASING_IN_TESTS"] = True
        with patch.object(chatbot_service, "chat", return_value="Aku paham keluhan jerawatmu terasa mengganggu."):
            res_dyn = self.client.post("/api/chat", json={"message": "Wajahku berjerawat dan berminyak"}).get_json()
        self.assertIn("Aku paham keluhan jerawatmu terasa mengganggu.", res_dyn["reply"])
        self.assertIn("Apakah kamu mengalami", res_dyn["reply"].replace("Untuk melanjutkan, apakah kamu mengalami", "Apakah kamu mengalami"))

        with patch.object(chatbot_service, "chat", side_effect=OllamaError("timeout")):
            res_fb = self.client.post("/api/chat", json={"message": "Wajahku berjerawat dan berminyak"}).get_json()
        self.assertTrue(res_fb["reply"].startswith("Untuk melanjutkan, apakah kamu mengalami"))

    def test_auth_cache_avoids_repeated_supabase_calls(self):
        user = SimpleNamespace(id="cached-user")
        profile = {"id": "cached-user", "role": "pembeli"}
        with patch.object(auth_routes.supabase_service, "get_user_from_token", return_value=(user, profile)) as mock_get:
            with self.client.application.test_request_context("/api/auth/me", headers={"Authorization": "Bearer tok-123"}):
                u1, _, err1 = auth_routes._authenticated()
                u2, _, err2 = auth_routes._authenticated()
                self.assertIsNone(err1)
                self.assertIsNone(err2)
                self.assertEqual(u1.id, "cached-user")
                self.assertEqual(u2.id, "cached-user")
                self.assertEqual(mock_get.call_count, 1)


if __name__ == "__main__":
    unittest.main()
