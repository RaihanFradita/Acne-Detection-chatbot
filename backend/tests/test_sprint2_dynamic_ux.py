import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import create_app
from routes import auth_routes, chat_routes
from tests.test_sprint1_conversation_persistence import MemoryRepository


class Sprint2DynamicUxTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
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

    def test_followup_and_completed_quick_replies_are_contextual(self):
        res1 = self.client.post("/api/chat", json={"message": "Wajahku berjerawat dan berminyak"}).get_json()
        labels1 = [item["label"] for item in res1["quick_replies"]]
        self.assertTrue(any("kemerahan" in lbl or "kulit kering" in lbl for lbl in labels1))

        conv_id = res1["conversation"]["id"]
        self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "action": "correct_symptoms",
            "message": "Lengkapi gejala",
            "symptom_updates": {
                "acne": {"status": "present", "severity": 3},
                "redness": {"status": "absent"},
                "oiliness": {"status": "present", "severity": 3},
                "dryness": {"status": "absent"},
            },
        })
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

        self.assertEqual(res_done["conversation"]["status"], "completed")
        self.assertEqual(res_done["quick_replies"], [{"label": "Mulai konsultasi baru", "action": "reset"}])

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
