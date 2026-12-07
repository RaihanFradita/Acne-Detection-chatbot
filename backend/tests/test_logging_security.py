import logging
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from app import create_app
from routes import auth_routes, chat_routes
from services import ollama_service
from tests.test_sprint1_conversation_persistence import MemoryRepository
from utils.logger import PipelineTrace


class LoggingSecurityTests(TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.repo = MemoryRepository()
        auth_routes._AUTH_CACHE.clear()
        patches = (
            patch.object(chat_routes, "repository", self.repo),
            patch.object(
                chat_routes,
                "_authenticated",
                return_value=(
                    SimpleNamespace(id="logging-security-user"),
                    {"id": "logging-security-user", "role": "pembeli"},
                    None,
                ),
            ),
        )
        for active_patch in patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)

    def test_pipeline_trace_redacts_secrets_recursively_and_keeps_diagnostics(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJkZW1vIn0.signaturesegment12345"
        gemini_key = "AIzaSyDUMMYKEY0123456789abcdefghijklmno"
        bearer = "bearer-token-dummy-123456"
        api_key = "api-assignment-dummy-123"
        access_token = "access-token-dummy-456"
        logger = logging.getLogger("tests.pipeline_trace.security")
        trace = PipelineTrace(request_id=f"request-{jwt}")
        trace.conversation_id = f"conversation refresh_token={access_token}"
        trace.resolved_context = "prior context kept for diagnostics"
        trace.set_message(
            f"ordinary diagnostic detail {jwt}\n{gemini_key}\n"
            f"Authorization: Bearer {bearer}\nBearer {bearer}\n"
            f"API_KEY={api_key}\naccess_token={access_token}"
        )
        trace.set_model_response(
            f"model response password={access_token} token={bearer}"
        )
        trace.validation_result = "passed"

        with self.assertLogs(logger, level="INFO") as captured:
            trace.emit(logger)

        output = "\n".join(captured.output)
        for secret in (jwt, gemini_key, bearer, api_key, access_token):
            self.assertNotIn(secret, output)
        self.assertIn("[REDACTED]", output)
        self.assertIn("ordinary diagnostic detail", output)
        self.assertIn("API_KEY=[REDACTED]", output)
        self.assertIn("access_token=[REDACTED]", output)
        self.assertIn("refresh_token=[REDACTED]", output)
        self.assertIn("password=[REDACTED]", output)
        self.assertIn("Bearer [REDACTED]", output)
        self.assertIn('"validation_result": "passed"', output)

    def test_gemini_model_discovery_exception_does_not_log_secret(self):
        secret = "AIzaSyDUMMYKEY0123456789abcdefghijklmno"
        client = SimpleNamespace(
            models=SimpleNamespace(
                list=Mock(side_effect=RuntimeError(f"API_KEY={secret}"))
            )
        )
        with patch.object(ollama_service, "_DISCOVERED_MODELS", []):
            with self.assertLogs("services.ollama_service", level="WARNING") as captured:
                models = ollama_service._get_candidate_models(client)

        output = "\n".join(captured.output)
        self.assertNotIn(secret, output)
        self.assertIn("error_type=RuntimeError", output)
        self.assertTrue(models)

    def test_ollama_debug_logs_summary_but_returns_unmodified_response(self):
        prompt_secret = "prompt-bearer-dummy-456"
        response_secret = "model-secret-dummy-789"
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "message": {"content": f"reply API_KEY={response_secret}"}
        }

        with (
            patch.object(ollama_service, "active_provider", return_value="ollama"),
            patch.object(ollama_service, "FLASK_DEBUG", True),
            patch.object(ollama_service, "OLLAMA_DEBUG_LOGS", True),
            patch.object(ollama_service, "OLLAMA_MODEL", "test-model"),
            patch.object(ollama_service.requests, "post", return_value=response),
            self.assertLogs("services.ollama_service", level="DEBUG") as captured,
        ):
            result = ollama_service.chat(
                [{"role": "user", "content": f"prompt Bearer {prompt_secret}"}]
            )

        output = "\n".join(captured.output)
        self.assertEqual(result, f"reply API_KEY={response_secret}")
        self.assertNotIn(prompt_secret, output)
        self.assertNotIn(response_secret, output)
        self.assertIn("Ollama debug summary", output)
        self.assertIn("input_chars=", output)
        self.assertIn("output_chars=", output)

    def test_route_exception_does_not_log_user_request_id_or_exception_secret(self):
        secret = "refresh-token-dummy-789"
        request_key = "request-AIzaSyDUMMYKEY0123456789abcdefghijklmno"
        with patch.object(
            chat_routes.chatbot_service,
            "process",
            side_effect=RuntimeError(f"refresh_token={secret}"),
        ):
            with self.assertLogs("routes.chat_routes", level="ERROR") as captured:
                response = self.client.post(
                    "/api/chat",
                    json={
                        "message": "Apa itu jerawat?",
                        "client_request_id": request_key,
                    },
                )

        output = "\n".join(captured.output)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(secret, output)
        self.assertNotIn(request_key, output)
        self.assertIn("error_type=RuntimeError", output)
        self.assertEqual(
            response.get_json()["message"],
            "Pesan belum dapat diproses. Coba lagi.",
        )

    def test_api_reply_and_trace_id_remain_unchanged_by_log_sanitization(self):
        reply_secret = "reply-secret-dummy-987"
        reply = f"Jawaban tetap utuh: API_KEY={reply_secret}"
        request_key = "request-AIzaSyDUMMYKEY0123456789abcdefghijklmno"
        with patch.object(
            chat_routes.chatbot_service, "process", return_value=reply
        ):
            with self.assertLogs("routes.chat_routes", level="INFO") as captured:
                response = self.client.post(
                    "/api/chat",
                    json={
                        "message": "Apa itu jerawat?",
                        "client_request_id": request_key,
                    },
                )

        output = "\n".join(captured.output)
        data = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["reply"], reply)
        self.assertEqual(data["trace_id"], request_key)
        self.assertNotIn(reply_secret, output)
        self.assertNotIn(request_key, output)
        self.assertIn("[REDACTED]", output)
