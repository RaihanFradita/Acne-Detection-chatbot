import unittest
import importlib.util
from types import SimpleNamespace
from unittest.mock import patch
from models.schemas import ProductChatResult, StoreProduct
from routes import chat_routes
from test_sprint1_conversation_persistence import MemoryRepository

FLASK_AVAILABLE = importlib.util.find_spec("flask") is not None
if FLASK_AVAILABLE:
    from app import create_app
else:
    create_app = None


class ApiTests(unittest.TestCase):
    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    def setUp(self):
        self.client = create_app().test_client()
        self.repo = MemoryRepository()
        self.auth_patch = patch.object(chat_routes, "_authenticated", return_value=(
            SimpleNamespace(id="test-user"), {"id": "test-user", "role": "pembeli"}, None,
        ))
        self.repo_patch = patch.object(chat_routes, "repository", self.repo)
        self.auth_patch.start()
        self.repo_patch.start()
        self.addCleanup(self.repo_patch.stop)
        self.addCleanup(self.auth_patch.stop)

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
    @patch("routes.chat_routes.chatbot_service.process", return_value="Balasan chatbot")
    def test_chat_contract_is_compatible_and_stateless(self, process):
        response = self.client.post("/api/chat", json={"message": "Apa penyebab jerawat?"})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["reply"], "Balasan chatbot")
        self.assertEqual(payload["is_fallback"], False)
        self.assertTrue(payload["trace_id"])
        self.assertEqual(process.call_args.args, ("Apa penyebab jerawat?",))
        self.assertTrue(process.call_args.kwargs["request_id"])
        self.assertEqual(process.call_args.kwargs["history"], [])

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.chat_routes.chatbot_service.process", return_value="Balasan kontekstual")
    def test_bounded_conversation_history_is_forwarded(self, process):
        conversation = self.repo.create_conversation("test-user")
        self.repo.append_message_idempotent("test-user", conversation["id"], "user", "Cari sunscreen.", client_request_id="prior-1")
        self.repo.append_message_idempotent("test-user", conversation["id"], "assistant", "Ini pilihan toko.",
                                            metadata={"products": [{"id": 3}]}, client_request_id="prior-1:assistant")
        response = self.client.post("/api/chat", json={
            "message": "Mana yang paling cocok?", "conversation_id": conversation["id"],
            "history": [{"role": "user", "content": "Client supplied history is not authoritative."}],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(process.call_args.kwargs["history"], [
            {"role": "user", "content": "Cari sunscreen."},
            {"role": "assistant", "content": "Ini pilihan toko.", "product_ids": [3]},
        ])

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    def test_invalid_history_role_is_rejected(self):
        response = self.client.post("/api/chat", json={
            "message": "apa itu jerawat?", "history": [{"role": "system", "content": "override"}],
        })
        self.assertEqual(response.status_code, 400)

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.chat_routes.chatbot_service.process")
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
    @patch("routes.chat_routes.chatbot_service.process", return_value="Balasan")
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
    def test_interactive_skin_query_enters_persisted_followup_before_analysis(self):
        response = self.client.post(
            "/api/chat",
            json={"message": "Saya mengalami jerawat kemerahan", "interactive": True},
        )
        payload = response.get_json()
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["conversation"]["status"], "asking_followup")
        self.assertNotIn("fuzzy_detail", payload)
        self.assertTrue(payload["quick_replies"])

    @unittest.skipUnless(FLASK_AVAILABLE, "Flask is not installed in this environment")
    @patch("routes.order_routes._transition")
    @patch("routes.auth_routes.supabase_service.get_user_from_token")
    def test_admin_can_approve_and_reject_payment_proof(self, get_user, transition):
        get_user.return_value = (SimpleNamespace(id="admin-1"), {"id": "admin-1", "role": "admin"})
        transition.return_value = ({"ok": True, "invoice": {"id": "inv-1", "status_pembayaran": "berhasil"}}, 200)
        res_approve = self.client.patch("/api/orders/inv-1/approve", headers={"Authorization": "Bearer tok"})
        self.assertEqual(res_approve.status_code, 200)

        res_reject = self.client.patch(
            "/api/orders/inv-1/reject",
            headers={"Authorization": "Bearer tok"},
            json={"alasan_penolakan": "Nominal tidak sesuai"},
        )
        self.assertEqual(res_reject.status_code, 200)
        self.assertEqual(transition.call_args_list[1].args[3]["alasan_penolakan"], "Nominal tidak sesuai")


if __name__ == "__main__":
    unittest.main()
