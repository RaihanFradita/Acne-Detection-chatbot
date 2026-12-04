import unittest
import importlib.util
from types import SimpleNamespace
from unittest.mock import patch
from models.schemas import ProductChatResult, StoreProduct

FLASK_AVAILABLE = importlib.util.find_spec("flask") is not None
if FLASK_AVAILABLE:
    from app import create_app
else:
    create_app = None


class ApiTests(unittest.TestCase):
    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    def setUp(self):
        self.client = create_app().test_client()

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.auth_routes.supabase_service.register_user")
    @patch("routes.auth_routes.supabase_service.login_user")
    def test_register_and_login_use_supabase_profiles(self, login_user, register_user):
        auth_user = SimpleNamespace(id="user-1")
        profile = {"id":"user-1", "nama_lengkap":"Ayu", "email":"ayu@example.com", "role":"pembeli"}
        session = SimpleNamespace(access_token="token-1")
        register_user.return_value = (auth_user, profile)
        login_user.return_value = (SimpleNamespace(session=session), auth_user, profile)
        response = self.client.post("/api/auth/register", json={"nama_lengkap":"Ayu", "email":"ayu@example.com", "password":"secret123"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["profile"]["role"], "pembeli")

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.auth_routes.supabase_service.login_user", side_effect=RuntimeError("invalid credentials"))
    def test_login_rejects_invalid_supabase_credentials(self, _login_user):
        response = self.client.post("/api/auth/login", json={"email":"ayu@example.com", "password":"wrong"})
        self.assertEqual(response.status_code, 401)

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.chat_routes.process", return_value="Balasan chatbot")
    def test_chat_contract_is_compatible_and_stateless(self, process):
        response = self.client.post("/api/chat", json={"message": "kulit saya merah"})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["reply"], "Balasan chatbot")
        self.assertEqual(payload["is_fallback"], False)
        self.assertTrue(payload["trace_id"])
        self.assertEqual(process.call_args.args, ("kulit saya merah",))
        self.assertTrue(process.call_args.kwargs["request_id"])
        self.assertEqual(process.call_args.kwargs["history"], [])

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.chat_routes.process", return_value="Balasan kontekstual")
    def test_bounded_conversation_history_is_forwarded(self, process):
        history = [
            {"role": "user", "content": "Cari sunscreen."},
            {"role": "assistant", "content": "Ini pilihan toko.", "product_ids": [3]},
        ]
        response = self.client.post("/api/chat", json={
            "message": "Mana yang paling cocok?", "conversation_id": "58d10cf0-56bf-4eb0-a6ab-a4ac23340012",
            "history": history,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(process.call_args.kwargs["history"][1]["product_ids"], [3])

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    def test_invalid_history_role_is_rejected(self):
        response = self.client.post("/api/chat", json={
            "message": "apa itu jerawat?", "history": [{"role": "system", "content": "override"}],
        })
        self.assertEqual(response.status_code, 400)

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.chat_routes.process")
    def test_product_response_keeps_chat_contract_and_serializes_products(self, process):
        product = StoreProduct.model_validate({
            "id": 3, "name": "Daily UV Sunscreen", "category": "Sunscreen", "price": 95000,
            "rating": 4.9, "image": "https://images.unsplash.com/photo-1556228720-195a672e8a03?w=700",
            "description": "Catalog entry", "ingredients": ["Glycerin"], "skin": "Semua jenis kulit",
        })
        process.return_value = ProductChatResult(reply="Pilihan toko", products=[product])
        response = self.client.post("/api/chat", json={"message": "Ada sunscreen?"})
        payload = response.get_json()
        self.assertEqual(payload["reply"], "Pilihan toko")
        self.assertEqual(payload["products"][0]["id"], 3)
        self.assertEqual(payload["products"][0]["price"], 95000)

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.chat_routes.process", return_value="Balasan")
    def test_separate_requests_receive_isolated_request_ids(self, process):
        for message in ("apa itu jerawat?", "bagaimana merawat kulit?"):
            response = self.client.post("/api/chat", json={"message": message})
            self.assertEqual(response.status_code, 200)
        ids = [call.kwargs["request_id"] for call in process.call_args_list]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual([call.args[0] for call in process.call_args_list], [
            "apa itu jerawat?", "bagaimana merawat kulit?",
        ])

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    def test_chat_rejects_empty_message(self):
        response = self.client.post("/api/chat", json={"message": "  "})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["ok"], False)

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.health_routes.is_available", return_value=False)
    def test_health_contract_is_compatible(self, _availability):
        response = self.client.get("/api/health")
        self.assertEqual(response.get_json(), {"backend": True, "ollama": False})

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    def test_interactive_skin_query_prompts_sliders_then_computes_mamdani(self):
        step1 = self.client.post(
            "/api/chat",
            json={"message": "Kulit saya berjerawat parah", "interactive": True},
        ).get_json()
        self.assertEqual(step1["ok"], True)
        self.assertIn("prompt_sliders", step1)
        self.assertGreaterEqual(step1["prompt_sliders"]["jerawat"], 2)

        step2 = self.client.post(
            "/api/chat",
            json={
                "message": "Kemerahan 1/5, Jerawat 4/5, Minyak Berlebih 0/5, Kulit Kering 0/5",
                "interactive": True,
                "sliders": {"iritasi": 1, "jerawat": 4, "keminyakan": 0, "kekeringan": 0},
            },
        ).get_json()
        self.assertEqual(step2["ok"], True)
        self.assertIn("fuzzy_detail", step2)
        self.assertEqual(step2["fuzzy_detail"]["inputs_10"]["jerawat"], 8.0)
        self.assertEqual(step2["fuzzy_detail"]["inputs_10"]["iritasi"], 2.0)
        self.assertTrue(len(step2["fuzzy_detail"]["aturan_aktif"]) >= 1)
        self.assertTrue(len(step2["products"]) >= 1)


if __name__ == "__main__":
    unittest.main()
