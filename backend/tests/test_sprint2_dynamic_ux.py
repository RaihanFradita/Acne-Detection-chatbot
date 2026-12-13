import unittest
from types import SimpleNamespace
from unittest.mock import patch

import config as backend_config
from app import create_app
from models.schemas import ProductChatResult
from routes import auth_routes, chat_routes
from services import chatbot_service, ollama_service, retrieval_service, scope_filter
from services import conversation_state_machine as state_machine
from services.conversation_repository import ConversationConflict
from services.ollama_service import OllamaError
from tests.test_sprint1_conversation_persistence import MemoryRepository
from utils.logger import PipelineTrace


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

    def _asking_followup_conversation(self):
        conversation = self.repo.create_conversation("user-sprint2", title="Active consultation")
        state = state_machine.initial_state()
        state["symptoms"].update({
            "acne": {"status": "present", "severity": 3, "source": "user"},
            "redness": {"status": "unknown", "severity": None, "source": None},
            "oiliness": {"status": "absent", "severity": 0, "source": "user"},
            "dryness": {"status": "absent", "severity": 0, "source": "user"},
        })
        state["followup_queue"] = ["redness"]
        return self.repo.update_state_optimistic(
            "user-sprint2", conversation["id"], conversation["state_version"],
            "asking_followup", state,
        )

    def _education_document(self, document_id, title, content):
        return SimpleNamespace(
            document_id=document_id,
            title=title,
            content=content,
            source="American Academy of Dermatology",
            source_url="https://www.aad.org/public/",
            category="general_skin_education",
            verification_status="verified",
        )

    def _captured_model_prompt(self, model_chat):
        messages = model_chat.call_args.args[0]
        self.assertTrue(messages)
        self.assertTrue(all(
            isinstance(message, dict)
            and isinstance(message.get("role"), str)
            and isinstance(message.get("content"), str)
            for message in messages
        ))
        return messages, "\n".join(message["content"] for message in messages)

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

    def test_scope_filter_vague_face_complaints_and_general_face_queries(self):
        personal_complaints = (
            "aku mengalami keluhan pada wajah",
            "saya punya keluhan pada kulit",
            "saya sedang mengalami masalah pada wajah",
            "kulit saya sedang bermasalah",
            "ada masalah dengan kulit saya",
            "saya punya masalah kulit",
        )
        for phrase in personal_complaints:
            with self.subTest(phrase=phrase):
                self.assertEqual(scope_filter.classify_intent(phrase), "skin_analysis")
                self.assertTrue(scope_filter.is_vague_skin_complaint(phrase))

        self.assertEqual(scope_filter.classify_intent("wajah saya terasa gatal"), "skin_analysis")
        self.assertEqual(scope_filter.classify_intent("kulit saya mengalami kemerahan"), "skin_analysis")
        self.assertEqual(scope_filter.classify_intent("aku ingin konsultasi kulit"), "skin_analysis")
        self.assertEqual(scope_filter.classify_intent("bagaimana cara mengatasi jerawat?"), "skincare_advice")
        self.assertEqual(scope_filter.classify_intent("kenapa wajah mengalami kemerahan?"), "skin_information")
        self.assertEqual(scope_filter.classify_intent("apa penyebab kulit berminyak?"), "skin_information")
        self.assertEqual(scope_filter.classify_intent("rekomendasikan produk pelembap"), "product_recommendation")
        self.assertEqual(scope_filter.classify_intent("keluhan wajah"), "skin_analysis")
        self.assertEqual(scope_filter.classify_intent("kenapa wajah bisa kusam?"), "skin_information")
        self.assertNotEqual(scope_filter.classify_intent("bagaimana cara merawat wajah?"), "skin_analysis")
        self.assertTrue(scope_filter.is_vague_skin_complaint("aku mengalami keluhan terkait wajah"))
        self.assertFalse(scope_filter.is_vague_skin_complaint("kenapa wajah mengalami kemerahan?"))
        self.assertFalse(scope_filter.is_vague_skin_complaint("jerawat saya merah dan gatal"))

    def test_personal_complaints_start_followup_without_rag_or_fuzzy(self):
        phrases = (
            "aku mengalami keluhan pada wajah",
            "saya punya keluhan pada kulit",
            "saya sedang mengalami masalah pada wajah",
            "kulit saya sedang bermasalah",
            "ada masalah dengan kulit saya",
        )
        with patch.object(
            chatbot_service, "process", side_effect=AssertionError("Educational RAG must not run")
        ) as process, patch.object(
            chatbot_service, "_run_slider_mamdani", side_effect=AssertionError("Fuzzy must wait")
        ) as run_mamdani:
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    conversation = self.repo.create_conversation(
                        "user-sprint2", title="Personal complaint"
                    )
                    response = self.client.post("/api/chat", json={
                        "conversation_id": conversation["id"],
                        "message": phrase,
                    })
                    self.assertEqual(response.status_code, 200)
                    result = response.get_json()
                    self.assertEqual(result["conversation"]["status"], "asking_followup")
                    self.assertIn("Untuk melanjutkan", result["reply"])
                    self.assertIsNone(result.get("assessment"))
                    self.assertIsNone(result.get("fuzzy_detail"))

        process.assert_not_called()
        run_mamdani.assert_not_called()

    def test_followup_side_question_uses_rag_and_preserves_state_for_replay(self):
        conversation = self._asking_followup_conversation()
        original_state = conversation["state"]
        original_version = conversation["state_version"]
        document = SimpleNamespace(
            document_id="aad-acne-care",
            title="Perawatan umum untuk jerawat",
            content=(
                "Untuk membantu merawat jerawat, cuci wajah dengan lembut hingga dua kali sehari "
                "dan setelah berkeringat, gunakan pembersih lembut non-abrasif."
            ),
            source="American Academy of Dermatology",
            source_url="https://www.aad.org/public/diseases/acne/skin-care/tips",
            category="general_acne_education",
            verification_status="verified",
        )
        with patch.object(retrieval_service, "retrieve", return_value=[document]) as retrieve, patch.object(
            chatbot_service,
            "chat",
            return_value=(
                '{"answer":"Cuci wajah dengan lembut setelah berkeringat dan gunakan pembersih lembut non-abrasif.",'
                '"source_ids":["aad-acne-care"]}'
            ),
        ) as model_chat, patch.object(
            chatbot_service, "_run_slider_mamdani", side_effect=AssertionError("Fuzzy must wait")
        ):
            payload = {
                "conversation_id": conversation["id"],
                "client_request_id": "side-question-1",
                "message": "Apakah perlu membersihkan wajah setelah beraktivitas di luar?",
            }
            response = self.client.post("/api/chat", json=payload)
            result = response.get_json()

            self.assertEqual(response.status_code, 200)
            self.assertIn("cuci wajah dengan lembut", result["reply"].lower())
            self.assertIn("apakah kamu mengalami kemerahan/iritasi", result["reply"].lower())
            self.assertEqual(result["conversation"]["status"], "asking_followup")
            self.assertEqual(result["conversation"]["state"], original_state)
            self.assertEqual(result["conversation"]["state_version"], original_version)
            self.assertEqual(
                [item["label"] for item in result["quick_replies"]],
                ["Ya, ada kemerahan", "Tidak ada kemerahan", "Belum tahu"],
            )
            self.assertEqual(retrieve.call_count, 1)
            self.assertEqual(model_chat.call_count, 1)

            replay = self.client.post("/api/chat", json=payload).get_json()
            self.assertEqual(replay["reply"], result["reply"])
            self.assertEqual(replay["quick_replies"], result["quick_replies"])
            self.assertEqual(retrieve.call_count, 1)

            answer = self.client.post("/api/chat", json={
                "conversation_id": conversation["id"],
                "client_request_id": "redness-answer-1",
                "message": "Tidak ada kemerahan",
            }).get_json()
            self.assertEqual(answer["conversation"]["status"], "confirming_symptoms")
            self.assertEqual(
                answer["conversation"]["state"]["symptoms"]["redness"]["status"], "absent"
            )

    def test_followup_safety_intents_preserve_state_and_skip_fuzzy(self):
        cases = (
            ("Berapa dosis obat jerawat?", "dosis obat"),
            ("Saya mengalami sesak napas", "segera ke igd"),
        )
        with patch.object(
            chatbot_service, "_run_slider_mamdani", side_effect=AssertionError("Fuzzy must not run")
        ), patch.object(
            chatbot_service.inference, "analyze", side_effect=AssertionError("Mamdani must not run")
        ):
            for message, expected_reply in cases:
                with self.subTest(message=message):
                    conversation = self._asking_followup_conversation()
                    original_state = conversation["state"]
                    original_version = conversation["state_version"]
                    response = self.client.post("/api/chat", json={
                        "conversation_id": conversation["id"],
                        "message": message,
                    })
                    result = response.get_json()

                    self.assertEqual(response.status_code, 200)
                    self.assertIn(expected_reply, result["reply"].lower())
                    self.assertEqual(result["conversation"]["status"], "asking_followup")
                    self.assertEqual(result["conversation"]["state"], original_state)
                    self.assertEqual(result["conversation"]["state_version"], original_version)

    def test_consecutive_side_questions_use_only_the_latest_standalone_query(self):
        conversation = self._asking_followup_conversation()
        original_state = conversation["state"]
        original_version = conversation["state_version"]
        self.repo.append_message_idempotent(
            "user-sprint2", conversation["id"], "user", "Wajahku berjerawat dan berminyak",
            client_request_id="initial-consultation",
        )
        self.repo.append_message_idempotent(
            "user-sprint2", conversation["id"], "assistant",
            "Untuk melanjutkan, apakah kamu mengalami kemerahan/iritasi?",
            metadata={"turn_request_id": "initial-consultation"},
            client_request_id="initial-consultation:assistant",
        )
        document = SimpleNamespace(
            document_id="aad-acne-care",
            title="Perawatan umum untuk jerawat",
            content=(
                "Untuk membantu merawat jerawat, cuci wajah dengan lembut hingga dua kali sehari "
                "dan setelah berkeringat, gunakan pembersih lembut non-abrasif."
            ),
            source="American Academy of Dermatology",
            source_url="https://www.aad.org/public/diseases/acne/skin-care/tips",
            category="general_acne_education",
            verification_status="verified",
        )
        first_question = "Apakah perlu membersihkan wajah setelah beraktivitas di luar?"
        second_question = "Apa penyebab kulit berminyak?"
        with patch.object(retrieval_service, "retrieve", side_effect=[[document], []]) as retrieve, patch.object(
            chatbot_service,
            "chat",
            return_value=(
                '{"answer":"Cuci wajah dengan lembut setelah berkeringat dan gunakan pembersih lembut non-abrasif.",'
                '"source_ids":["aad-acne-care"]}'
            ),
        ), patch.object(
            chatbot_service, "_run_slider_mamdani", side_effect=AssertionError("Fuzzy must wait")
        ):
            first = self.client.post("/api/chat", json={
                "conversation_id": conversation["id"],
                "client_request_id": "side-question-1",
                "message": first_question,
            }).get_json()
            second = self.client.post("/api/chat", json={
                "conversation_id": conversation["id"],
                "client_request_id": "side-question-2",
                "message": second_question,
            }).get_json()

        retrieval_queries = [call.args[0] for call in retrieve.call_args_list]
        self.assertEqual(retrieval_queries, [first_question, second_question])
        self.assertIn("apakah kamu mengalami kemerahan/iritasi", second["reply"].lower())
        self.assertEqual(second["conversation"]["state"], original_state)
        self.assertEqual(second["conversation"]["state_version"], original_version)

    def test_retrieval_uses_resolved_context_only_for_contextual_followups(self):
        history = [{"role": "user", "content": "Apa penyebab jerawat?"}]
        standalone_messages = (
            "Apa penyebab kulit kusam?",
            "Berikan sumber tentang kulit berminyak",
        )
        with patch.object(retrieval_service, "retrieve", return_value=[]) as retrieve:
            for message in standalone_messages:
                chatbot_service.process(message, history=history)
            chatbot_service.process("Bagaimana cara mengatasinya?", history=history)
            chatbot_service.process("Berikan sumbernya", history=history)

        retrieval_queries = [call.args[0] for call in retrieve.call_args_list]
        self.assertEqual(retrieval_queries[:2], list(standalone_messages))
        self.assertEqual(
            retrieval_queries[2],
            "Apa penyebab jerawat? Bagaimana cara mengatasinya?",
        )
        self.assertEqual(retrieval_queries[3], "Apa penyebab jerawat? Berikan sumbernya")

    def test_standalone_retrieval_ignores_unrelated_assessment_hint(self):
        message = "Apa penyebab kulit kusam?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        with patch.object(retrieval_service, "retrieve", return_value=[]) as retrieve:
            chatbot_service.process(message, history=[], assessment_context=assessment)

        self.assertEqual(retrieve.call_args.args[0], message)

    def test_explicit_assessment_reference_uses_assessment_context(self):
        message = "Apa yang harus saya lakukan dengan kondisi kulit saya?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        with patch.object(retrieval_service, "retrieve", return_value=[]) as retrieve:
            chatbot_service.process(message, history=[], assessment_context=assessment)

        query = retrieve.call_args.args[0]
        summary = chatbot_service._assessment_summary_text(assessment)
        self.assertEqual(query, f"{summary} {message}")

    def test_general_contextual_followup_does_not_inherit_assessment_hint(self):
        history = [{"role": "user", "content": "Apa penyebab jerawat?"}]
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        messages = ("Berikan sumbernya", "Bagaimana cara mengatasinya?")
        with patch.object(retrieval_service, "retrieve", return_value=[]) as retrieve:
            for message in messages:
                chatbot_service.process(
                    message,
                    history=history,
                    assessment_context=assessment,
                )

        self.assertEqual(
            [call.args[0] for call in retrieve.call_args_list],
            [f"{history[0]['content']} {message}" for message in messages],
        )

    def test_generic_contextual_followup_omits_assessment_from_query_and_prompt(self):
        history = [{"role": "user", "content": "Apa penyebab jerawat?"}]
        message = "Bagaimana cara mengatasinya?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        summary = chatbot_service._assessment_summary_text(assessment)
        document = self._education_document(
            "aad-acne-causes",
            "Penyebab jerawat",
            "Penyebab jerawat dapat berkaitan dengan pori-pori tersumbat. Perawatan jerawat dimulai dengan pembersih lembut.",
        )
        with patch.object(retrieval_service, "retrieve", return_value=[document]) as retrieve, patch.object(
            chatbot_service,
            "chat",
            return_value='{"answer":"Jerawat dapat muncul karena pori-pori tersumbat.","source_ids":["aad-acne-causes"]}',
        ) as model_chat:
            chatbot_service.process(
                message,
                history=history,
                assessment_context=assessment,
            )

        self.assertEqual(
            retrieve.call_args.args[0],
            f"{history[0]['content']} {message}",
        )
        messages, prompt = self._captured_model_prompt(model_chat)
        self.assertIn(history[0]["content"], prompt)
        self.assertIn(message, prompt)
        self.assertIn(document.content, prompt)
        self.assertNotIn(summary, prompt)
        self.assertNotIn("TRUSTED ASSESSMENT CONTEXT:", prompt)
        self.assertNotIn("kulit berminyak", retrieve.call_args.args[0])

    def test_explicit_assessment_reference_includes_context_in_query_and_prompt(self):
        message = "Apa yang harus saya lakukan dengan kondisi kulit saya?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        summary = chatbot_service._assessment_summary_text(assessment)
        document = self._education_document(
            "aad-oily-skin",
            "Perawatan kulit berminyak",
            "Kulit berminyak dapat dirawat dengan pembersih lembut dan perawatan kulit bertahap.",
        )
        with patch.object(retrieval_service, "retrieve", return_value=[document]) as retrieve, patch.object(
            chatbot_service,
            "chat",
            return_value='{"answer":"Kulit berminyak dapat dirawat dengan pembersih lembut.","source_ids":["aad-oily-skin"]}',
        ) as model_chat:
            chatbot_service.process(
                message,
                history=[],
                assessment_context=assessment,
            )

        query = retrieve.call_args.args[0]
        self.assertEqual(query, f"{summary} {message}")
        messages, prompt = self._captured_model_prompt(model_chat)
        self.assertIn(summary, query)
        self.assertIn(summary, prompt)
        self.assertIn("TRUSTED ASSESSMENT CONTEXT:", prompt)
        self.assertTrue(any(message["role"] == "system" for message in messages))

    def test_standalone_question_omits_old_assessment_from_query_and_prompt(self):
        message = "Apa penyebab kulit kusam?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        summary = chatbot_service._assessment_summary_text(assessment)
        document = self._education_document(
            "aad-dull-skin",
            "Penyebab kulit kusam",
            "Kulit kusam dapat dipengaruhi penumpukan sel kulit mati dan paparan lingkungan.",
        )
        with patch.object(retrieval_service, "retrieve", return_value=[document]) as retrieve, patch.object(
            chatbot_service,
            "chat",
            return_value='{"answer":"Kulit kusam dapat dipengaruhi penumpukan sel kulit mati.","source_ids":["aad-dull-skin"]}',
        ) as model_chat:
            chatbot_service.process(
                message,
                history=[],
                assessment_context=assessment,
            )

        self.assertEqual(retrieve.call_args.args[0], message)
        _, prompt = self._captured_model_prompt(model_chat)
        self.assertIn(document.content, prompt)
        self.assertNotIn(summary, prompt)
        self.assertNotIn("TRUSTED ASSESSMENT CONTEXT:", prompt)

    def test_retinol_analysis_question_is_not_a_personal_assessment_reference(self):
        message = "Apa hasil analisis kandungan retinol?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        summary = chatbot_service._assessment_summary_text(assessment)
        document = self._education_document(
            "retinol-ingredients",
            "Kandungan retinol",
            "Kandungan retinol merupakan bahan aktif dalam perawatan kulit.",
        )
        self.assertFalse(chatbot_service.scope_filter.is_assessment_reference(message))
        self.assertTrue(chatbot_service.scope_filter.is_assessment_reference("Bagaimana hasil asesmen saya?"))
        self.assertTrue(chatbot_service.scope_filter.is_assessment_reference("Apa hasil analisisku?"))
        with patch.object(retrieval_service, "retrieve", return_value=[document]) as retrieve, patch.object(
            chatbot_service,
            "chat",
            return_value='{"answer":"Kandungan retinol merupakan bahan aktif dalam perawatan kulit.","source_ids":["retinol-ingredients"]}',
        ) as model_chat:
            chatbot_service._answer_educational_question(
                message,
                intent="skin_information",
                assessment_context=assessment,
            )

        self.assertEqual(retrieve.call_args.args[0], message)
        _, prompt = self._captured_model_prompt(model_chat)
        self.assertIn(document.content, prompt)
        self.assertNotIn(summary, prompt)
        self.assertNotIn("TRUSTED ASSESSMENT CONTEXT:", prompt)

    def test_generic_contextual_evidence_fallback_omits_old_assessment(self):
        history = [{"role": "user", "content": "Apa penyebab jerawat?"}]
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        summary = chatbot_service._assessment_summary_text(assessment)
        document = self._education_document(
            "aad-acne-causes",
            "Penyebab jerawat",
            "Penyebab jerawat dapat berkaitan dengan pori-pori tersumbat. Perawatan jerawat dimulai dengan pembersih lembut.",
        )
        with patch.object(retrieval_service, "retrieve", return_value=[document]), patch.object(
            chatbot_service,
            "chat",
            side_effect=OllamaError("provider unavailable"),
        ):
            reply = chatbot_service.process(
                "Bagaimana cara mengatasinya?",
                history=history,
                assessment_context=assessment,
            )

        self.assertIn("Sumber:", reply)
        self.assertNotIn(summary, reply)
        self.assertNotIn("Mengacu pada hasil analisismu", reply)

    def test_typed_followup_answers_yes_no_and_unknown_are_applied(self):
        cases = (
            ("Ya", "present", "confirming_symptoms"),
            ("Tidak", "absent", "confirming_symptoms"),
            ("Belum tahu", "unknown", "asking_followup"),
        )
        with patch.object(
            chat_routes, "_dynamic_state_reply", side_effect=lambda status, state, text: chat_routes._state_reply(status, state)
        ), patch.object(
            chatbot_service, "_run_slider_mamdani", side_effect=AssertionError("Fuzzy must wait")
        ):
            for message, expected_symptom_status, expected_conversation_status in cases:
                with self.subTest(message=message):
                    conversation = self._asking_followup_conversation()
                    result = self.client.post("/api/chat", json={
                        "conversation_id": conversation["id"],
                        "message": message,
                    }).get_json()
                    self.assertEqual(result["conversation"]["status"], expected_conversation_status)
                    self.assertEqual(
                        result["conversation"]["state"]["symptoms"]["redness"]["status"],
                        expected_symptom_status,
                    )

    def test_new_complaint_does_not_inherit_previous_conversation_assessment(self):
        _, _, _, completed = self._complete_flow()
        previous_category = completed["assessment"]["result_category"]
        new_conversation = self.repo.create_conversation(
            "user-sprint2", title="New personal complaint"
        )

        with patch.object(
            chatbot_service, "process", side_effect=AssertionError("Educational RAG must not run")
        ), patch.object(
            chatbot_service, "_run_slider_mamdani", side_effect=AssertionError("Fuzzy must wait")
        ):
            response = self.client.post("/api/chat", json={
                "conversation_id": new_conversation["id"],
                "message": "aku mengalami keluhan pada wajah",
            })

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["conversation"]["status"], "asking_followup")
        self.assertIsNone(result.get("assessment"))
        self.assertNotIn(previous_category, result["reply"])

    def test_product_effect_reports_and_product_requests_are_routed_separately(self):
        self.assertEqual(
            scope_filter.classify_intent("Produk baru bikin wajah saya perih dan gatal."),
            "skin_analysis",
        )
        self.assertEqual(
            scope_filter.classify_intent("Rekomendasikan produk untuk kulit berminyak."),
            "product_recommendation",
        )
        self.assertEqual(
            scope_filter.classify_intent("Bagaimana cara menggunakan produk ini?"),
            "skincare_advice",
        )
        self.assertEqual(
            scope_filter.classify_intent("Saya ingin mencari produk pelembap."),
            "product_search",
        )

    def test_product_effect_report_in_completed_session_requires_new_consultation(self):
        conv_id, _, _, _ = self._complete_flow()
        with patch.object(
            chatbot_service, "chat", side_effect=AssertionError("LLM should not be called")
        ):
            res = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "message": "Produk baru bikin wajah saya perih dan gatal.",
            }).get_json()
        self.assertEqual(res["conversation"]["status"], "completed")
        self.assertIn("Mulai konsultasi baru", res["reply"])
        self.assertIsNone(res.get("prompt_sliders"))
        self.assertTrue(res["is_fallback"])
        self.assertEqual(res["fallback_reason"], "completed_new_symptom_requires_reset")

    def test_product_effect_report_in_active_session_does_not_run_fuzzy_immediately(self):
        conversation = self.repo.create_conversation("user-sprint2", title="Active symptom report")
        with patch.object(
            chatbot_service, "process", side_effect=AssertionError("LLM should not be called")
        ):
            res = self.client.post("/api/chat", json={
                "conversation_id": conversation["id"],
                "message": "Produk baru bikin wajah saya perih dan gatal.",
            }).get_json()
        self.assertIn(res["conversation"]["status"], {"asking_followup", "confirming_symptoms"})
        self.assertIsNone(res.get("fuzzy_detail"))
        self.assertIsNone(res.get("assessment"))

    def test_completed_vague_complaint_uses_assessment_context_without_llm(self):
        conv_id, _, _, res_done = self._complete_flow()
        category = res_done["assessment"]["result_category"].upper()
        with patch.object(chatbot_service, "chat", side_effect=AssertionError("LLM should not be called")):
            res = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "message": "aku mengalami keluhan terkait wajah",
            }).get_json()
        self.assertEqual(res["conversation"]["status"], "completed")
        self.assertFalse(res["is_fallback"])
        self.assertIn(category, res["reply"])
        self.assertIn("Centroid", res["reply"])
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, res["quick_replies"])

    def test_completed_followup_without_assessment_context(self):
        conv = self.repo.create_conversation("user-sprint2", title="Completed no assessment")
        self.repo.update_state_optimistic("user-sprint2", conv["id"], conv["state_version"], "completed", conv["state"])
        with patch.object(chatbot_service, "chat", side_effect=AssertionError("LLM should not be called")):
            res = self.client.post("/api/chat", json={
                "conversation_id": conv["id"],
                "message": "aku mengalami keluhan terkait wajah",
            }).get_json()
        self.assertEqual(res["conversation"]["status"], "completed")
        self.assertIn("keluhan kulit spesifik", res["reply"].lower())
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, res["quick_replies"])

    def test_gemini_provider_success_and_failure(self):
        with patch.object(ollama_service, "GEMINI_API_KEY", "test-secret-key"), \
             patch.object(ollama_service, "LLM_PROVIDER", "auto"), \
             patch.object(ollama_service, "_chat_gemini", return_value="ok-gemini") as mock_gem:
            self.assertEqual(ollama_service.active_provider(), "gemini")
            self.assertEqual(ollama_service.chat([{"role": "user", "content": "hi"}]), "ok-gemini")
            mock_gem.assert_called_once()

        with patch.object(ollama_service, "GEMINI_API_KEY", "test-secret-key"), \
             patch.object(ollama_service, "LLM_PROVIDER", "gemini"), \
             patch.object(ollama_service, "_chat_gemini", side_effect=OllamaError("Gemini provider failed (RuntimeError)")):
            with self.assertRaises(OllamaError) as ctx:
                ollama_service.chat([{"role": "user", "content": "hi"}])
            self.assertNotIn("test-secret-key", str(ctx.exception))

    def test_ollama_unavailable_and_deterministic_document_fallback(self):
        conv_id, _, _, _ = self._complete_flow()
        import requests
        with patch.object(ollama_service, "APP_ENV", "development"), \
             patch.object(ollama_service, "GEMINI_API_KEY", ""), \
             patch.object(ollama_service, "LLM_PROVIDER", "auto"), \
             patch("services.ollama_service.requests.post", side_effect=requests.ConnectionError("refused")):
            res = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "client_request_id": "req-det-fb-1",
                "message": "Pantangan perawatan kulit apa yang perlu dihindari?",
            }).get_json()
        self.assertEqual(res["conversation"]["status"], "completed")
        self.assertTrue(res["is_fallback"])
        self.assertEqual(res["fallback_reason"], "llm_provider_unavailable")
        self.assertIn("Sumber:", res["reply"])
        self.assertIn("bukan diagnosis", res["reply"].lower())
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, res["quick_replies"])

        # Idempotent replay keeps fallback metadata and _persisted_history excludes it
        replay = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "client_request_id": "req-det-fb-1",
            "message": "Pantangan perawatan kulit apa yang perlu dihindari?",
        }).get_json()
        self.assertTrue(replay["is_fallback"])
        self.assertEqual(replay["fallback_reason"], "llm_provider_unavailable")
        history = chat_routes._persisted_history("user-sprint2", conv_id, "req-next-check")
        self.assertFalse(any(item["content"] == "Pantangan perawatan kulit apa yang perlu dihindari?" for item in history))

    def test_llm_provider_selection_matrix(self):
        cases = [
            ("development", "auto", "", "ollama"),
            ("development", "ollama", "", "ollama"),
            ("development", "gemini", "gem-key", "gemini"),
            ("production", "gemini", "gem-key", "gemini"),
            ("production", "auto", "gem-key", "gemini"),
        ]
        for env, prov, key, expected in cases:
            with self.subTest(env=env, prov=prov, has_key=bool(key)):
                with patch.object(ollama_service, "APP_ENV", env), \
                     patch.object(ollama_service, "LLM_PROVIDER", prov), \
                     patch.object(ollama_service, "GEMINI_API_KEY", key):
                    self.assertEqual(ollama_service.active_provider(), expected)

        error_cases = [
            ("development", "gemini", ""),
            ("production", "gemini", ""),
            ("production", "auto", ""),
            ("production", "ollama", ""),
            ("production", "ollama", "gem-key"),
            ("development", "invalid_provider", ""),
        ]
        for env, prov, key in error_cases:
            with self.subTest(env=env, prov=prov, has_key=bool(key)):
                with patch.object(ollama_service, "APP_ENV", env), \
                     patch.object(ollama_service, "LLM_PROVIDER", prov), \
                     patch.object(ollama_service, "GEMINI_API_KEY", key):
                    with self.assertRaises(OllamaError):
                        ollama_service.active_provider()
                    self.assertFalse(ollama_service.is_available())

    def test_app_env_priority_fails_closed_for_production_signals(self):
        cases = [
            ({"VERCEL": "1", "APP_ENV": "development"}, "production"),
            ({"VERCEL": "1", "APP_ENV": "production"}, "production"),
            ({"ENVIRONMENT": "production"}, "production"),
            ({"FLASK_ENV": "production"}, "production"),
            ({"APP_ENV": "development"}, "development"),
            (
                {"APP_ENV": "development", "ENVIRONMENT": "production", "FLASK_ENV": "development"},
                "production",
            ),
            ({"APP_ENV": "development", "ENVIRONMENT": "staging"}, "development"),
        ]
        for environment, expected in cases:
            with self.subTest(environment=environment):
                resolved = backend_config._resolve_app_env(environment)
                self.assertEqual(resolved, expected)
                if environment.get("VERCEL") == "1":
                    with patch.object(ollama_service, "APP_ENV", resolved), \
                         patch.object(ollama_service, "LLM_PROVIDER", "auto"), \
                         patch.object(ollama_service, "GEMINI_API_KEY", "test-gemini-key"):
                        self.assertEqual(ollama_service.active_provider(), "gemini")

    def test_production_provider_never_falls_back_to_ollama(self):
        with patch.object(ollama_service, "APP_ENV", "production"), \
             patch.object(ollama_service, "LLM_PROVIDER", "ollama"), \
             patch.object(ollama_service, "GEMINI_API_KEY", ""), \
             patch("services.ollama_service.requests.post") as mock_post:
            with self.assertRaisesRegex(OllamaError, "Ollama provider is not allowed"):
                ollama_service.chat([{"role": "user", "content": "hello"}])
            mock_post.assert_not_called()

        with patch.object(ollama_service, "APP_ENV", "production"), \
             patch.object(ollama_service, "LLM_PROVIDER", "auto"), \
             patch.object(ollama_service, "GEMINI_API_KEY", ""), \
             patch("services.ollama_service.requests.post") as mock_post:
            with self.assertRaisesRegex(OllamaError, "GEMINI_API_KEY is required"):
                ollama_service.chat([{"role": "user", "content": "hello"}])
            mock_post.assert_not_called()

        with patch.object(ollama_service, "APP_ENV", "development"), \
             patch.object(ollama_service, "LLM_PROVIDER", "auto"), \
             patch.object(ollama_service, "GEMINI_API_KEY", ""):
            self.assertEqual(ollama_service.active_provider(), "ollama")

    def test_evidence_fallback_validates_relevance_and_metadata(self):
        def doc(**overrides):
            values = {
                "document_id": "doc-acne",
                "title": "Jerawat",
                "content": "Jerawat meradang perlu dibahas berdasarkan informasi yang tersedia.",
                "source": "AAD",
                "source_url": "https://example.org/acne",
                "verification_status": "verified",
            }
            values.update(overrides)
            return SimpleNamespace(**values)

        irrelevant_body = doc(content="Rambut kering dan ketombe memerlukan perawatan berbeda.")
        self.assertIsNone(chatbot_service._deterministic_evidence_fallback(
            [irrelevant_body], query="jerawat meradang",
        ))

        relevant = chatbot_service._deterministic_evidence_fallback(
            [doc()], query="jerawat meradang",
        )
        self.assertIsNotNone(relevant)
        self.assertIn("Jerawat meradang", relevant)

        similar_but_different_context = doc(
            title="Kulit berminyak",
            content="Kulit kering dapat terasa tertarik dan perlu pelembap.",
        )
        self.assertIsNone(chatbot_service._deterministic_evidence_fallback(
            [similar_but_different_context], query="kulit berminyak",
        ))

        invalid_docs = [
            doc(content=""),
            doc(document_id="empty-source", source=" "),
            doc(document_id="missing-status", verification_status=None),
            doc(document_id="unverified", verification_status="needs_review"),
            doc(document_id="bad-url", source_url="https://"),
            doc(document_id="no-host", source_url="http:///acne"),
            doc(document_id="bad-scheme", source_url="javascript://example.org/acne"),
            doc(document_id="not-url", source_url="not-a-url"),
            doc(document_id="bad-host", source_url="https://exa_mple.org/acne"),
            doc(document_id="bad-port", source_url="https://example.org:bad/acne"),
        ]
        missing_status = doc(document_id="absent-status")
        del missing_status.verification_status
        missing_source = doc(document_id="absent-source")
        del missing_source.source
        missing_source_url = doc(document_id="absent-url")
        del missing_source_url.source_url
        invalid_docs.extend([missing_status, missing_source, missing_source_url])
        for invalid_doc in invalid_docs:
            with self.subTest(document_id=getattr(invalid_doc, "document_id", None)):
                self.assertIsNone(chatbot_service._deterministic_evidence_fallback(
                    [invalid_doc], query="jerawat meradang",
                ))

        http_source = chatbot_service._deterministic_evidence_fallback(
            [doc(source_url="http://example.org/acne")], query="jerawat meradang",
        )
        self.assertIsNotNone(http_source)
        self.assertIn("http://example.org/acne", http_source)

        duplicate = doc()
        deduplicated = chatbot_service._deterministic_evidence_fallback(
            [duplicate, duplicate], query="jerawat meradang",
        )
        self.assertEqual(deduplicated.count("Jerawat meradang"), 1)
        self.assertEqual(deduplicated.count("https://example.org/acne"), 1)
        duplicate_url = chatbot_service._deterministic_evidence_fallback(
            [
                doc(document_id="doc-first"),
                doc(document_id="doc-second"),
            ],
            query="jerawat meradang",
        )
        self.assertEqual(duplicate_url.count("Jerawat meradang"), 1)
        self.assertIsNone(chatbot_service._deterministic_evidence_fallback(
            [doc()], query="",
        ))

        long_doc = SimpleNamespace(
            document_id="doc-long",
            title="Perawatan jerawat",
            content=("Perawatan jerawat dilakukan dengan cuci wajah lembut. " * 20),
            source="NHS",
            source_url="https://www.nhs.uk/conditions/acne/",
            verification_status="verified",
        )
        fb = chatbot_service._deterministic_evidence_fallback([long_doc], query="perawatan jerawat")
        self.assertIsNotNone(fb)
        self.assertLess(len(fb), 700)
        self.assertIn("Sumber: NHS: https://www.nhs.uk/conditions/acne/", fb)

    def test_product_chat_result_and_pipeline_trace_share_fallback_metadata(self):
        trace = PipelineTrace(request_id="product-fallback")
        catalog = chatbot_service.product_catalog_service.product_catalog
        with patch.object(catalog, "ingredient_from_query", return_value=None):
            result = chatbot_service._answer_product_request(
                "Kandungan apa yang ada di produk ini?",
                "product_recommendation",
                [],
                trace=trace,
            )
        self.assertTrue(result.is_fallback)
        self.assertEqual(result.fallback_reason, "product_ingredient_not_in_catalog")
        self.assertTrue(trace.is_fallback)
        self.assertEqual(trace.fallback_reason, result.fallback_reason)

        normal = ProductChatResult(reply="Jawaban katalog normal.")
        self.assertFalse(normal.is_fallback)
        self.assertIsNone(normal.fallback_reason)
        normalized_fallback = ProductChatResult(
            reply="Jawaban fallback.", fallback_reason="no_matching_catalog_product",
        )
        self.assertTrue(normalized_fallback.is_fallback)
        with self.assertRaises(ValueError):
            ProductChatResult(reply="Fallback tanpa alasan.", is_fallback=True)

    def test_product_fallback_metadata_persists_and_replays_idempotently(self):
        conv_id, _, _, _ = self._complete_flow()
        catalog = chatbot_service.product_catalog_service.product_catalog
        with patch.object(catalog, "ingredient_from_query", return_value=None):
            first = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "client_request_id": "req-product-fallback",
                "message": "Kandungan apa yang ada di produk ini?",
            }).get_json()
        self.assertTrue(first["is_fallback"])
        self.assertEqual(first["fallback_reason"], "product_ingredient_not_in_catalog")
        self.assertTrue(first["message"]["metadata"]["is_fallback"])
        self.assertEqual(
            first["message"]["metadata"]["fallback_reason"],
            "product_ingredient_not_in_catalog",
        )

        replay = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "client_request_id": "req-product-fallback",
            "message": "Kandungan apa yang ada di produk ini?",
        }).get_json()
        self.assertTrue(replay["is_fallback"])
        self.assertEqual(replay["fallback_reason"], first["fallback_reason"])

    def test_normal_llm_answer_has_is_fallback_false(self):
        conv_id, _, _, _ = self._complete_flow()
        with patch.object(
            chatbot_service, "chat",
            return_value='{"answer":"Jerawat adalah kondisi kulit yang dapat menimbulkan komedo hitam dan komedo putih.","source_ids":["aad-acne-overview"]}',
        ):
            res = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "message": "Apa itu jerawat?",
            }).get_json()
        self.assertFalse(res["is_fallback"])
        self.assertNotIn("fallback_reason", res)

    def test_completed_routing_all_seven_categories(self):
        conv_id, _, _, res_done = self._complete_flow()
        category = res_done["assessment"]["result_category"]

        # 1. Assessment follow-up
        r_assess = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": f"Kenapa kondisi kulit saya masuk kategori {category}?",
        }).get_json()
        self.assertFalse(r_assess["is_fallback"])
        self.assertIn(category.upper(), r_assess["reply"])

        # 2. General skin education
        with patch.object(
            chatbot_service, "chat",
            return_value='{"answer":"Jerawat adalah kondisi kulit yang dapat menimbulkan komedo.","source_ids":["aad-acne-overview"]}',
        ):
            r_edu = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "message": "Apa itu jerawat?",
            }).get_json()
        self.assertFalse(r_edu["is_fallback"])

        # 3. Product usage order
        r_usage = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Bagaimana urutan pakai produk yang direkomendasikan?",
        }).get_json()
        self.assertFalse(r_usage["is_fallback"])
        self.assertIn("urutan pemakaian", r_usage["reply"].lower())

        with patch.object(chatbot_service, "chat", side_effect=AssertionError("LLM should not be called")):
            r_usage_question = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "message": "Bagaimana cara menggunakan produk ini?",
            }).get_json()
        self.assertIn("urutan pemakaian", r_usage_question["reply"].lower())

        # 4. Catalog product search
        r_cat = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Ada sunscreen?",
        }).get_json()
        self.assertFalse(r_cat["is_fallback"])
        self.assertTrue(r_cat["products"])

        # 5. New symptom complaint (does not mix with old assessment or run sliders)
        r_new_sym = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Sekarang wajah saya terasa gatal dan perih.",
        }).get_json()
        self.assertEqual(r_new_sym["conversation"]["status"], "completed")
        self.assertIn("Mulai konsultasi baru", r_new_sym["reply"])
        self.assertIsNone(r_new_sym.get("prompt_sliders"))

        # 6. Explicit request to start new consultation
        r_new_req = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "message": "Saya ingin mulai konsultasi baru",
        }).get_json()
        self.assertIn("Mulai konsultasi baru", r_new_req["reply"])

        # 7. Ambiguous message without context
        conv_no_ctx = self.repo.create_conversation("user-sprint2", title="Empty completed")
        self.repo.update_state_optimistic("user-sprint2", conv_no_ctx["id"], conv_no_ctx["state_version"], "completed", conv_no_ctx["state"])
        r_ambig = self.client.post("/api/chat", json={
            "conversation_id": conv_no_ctx["id"],
            "message": "solusinya?",
        }).get_json()
        self.assertTrue(r_ambig["is_fallback"])
        self.assertEqual(r_ambig["fallback_reason"], "clarification_needed")

    def test_empty_retrieval_and_invalid_source_ids(self):
        with patch.object(retrieval_service, "retrieve", return_value=[]):
            reply_empty = chatbot_service._answer_educational_question("Apa itu jerawat?", request_id="r-empty")
        self.assertIn("belum menemukan informasi terverifikasi", reply_empty.lower())

        with patch.object(chatbot_service, "chat", return_value='{"answer":"Jerawat adalah kondisi kulit.","source_ids":["fake-doc-id"]}'):
            reply_bad_id = chatbot_service._answer_educational_question("Apa itu jerawat?", request_id="r-bad-id")
        self.assertIn("belum dapat menyusun jawaban yang cukup aman", reply_bad_id.lower())

    def test_provider_error_keeps_quick_replies_and_does_not_pollute_history(self):
        conv_id, _, _, _ = self._complete_flow()
        with patch.object(chatbot_service, "process", side_effect=OllamaError("provider down")):
            res = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "client_request_id": "req-fallback-1",
                "message": "Pantangan apa yang harus dihindari?",
            }).get_json()
        self.assertTrue(res["is_fallback"])
        self.assertIn("tidak tersedia", res["reply"].lower())
        self.assertGreaterEqual(len(res["quick_replies"]), 3)
        self.assertIn({"label": "Mulai konsultasi baru", "action": "reset"}, res["quick_replies"])

        # Duplicate retry with same client_request_id returns identical fallback without duplicating messages
        msg_count_before = len(self.repo.get_messages("user-sprint2", conv_id))
        res_dup = self.client.post("/api/chat", json={
            "conversation_id": conv_id,
            "client_request_id": "req-fallback-1",
            "message": "Pantangan apa yang harus dihindari?",
        }).get_json()
        self.assertTrue(res_dup["is_fallback"])
        self.assertEqual(len(self.repo.get_messages("user-sprint2", conv_id)), msg_count_before)

        # Fallback turn is excluded from _persisted_history
        history = chat_routes._persisted_history("user-sprint2", conv_id, "req-next-1")
        self.assertFalse(any("tidak tersedia" in item["content"].lower() for item in history))
        self.assertFalse(any(item["content"] == "Pantangan apa yang harus dihindari?" for item in history))

    def test_optimistic_locking_conflict_and_ownership_isolation(self):
        conv_id, _, _, _ = self._complete_flow()
        with patch.object(self.repo, "reset_conversation", side_effect=ConversationConflict("stale")):
            resp_409 = self.client.post("/api/chat", json={
                "conversation_id": conv_id,
                "action": "reset",
                "message": "Mulai konsultasi baru",
            })
        self.assertEqual(resp_409.status_code, 409)

        with patch.object(
            chat_routes,
            "_authenticated",
            return_value=(SimpleNamespace(id="other-user"), {"id": "other-user", "role": "pembeli"}, None),
        ):
            resp_404 = self.client.get(f"/api/conversations/{conv_id}")
        self.assertEqual(resp_404.status_code, 404)


if __name__ == "__main__":
    unittest.main()
