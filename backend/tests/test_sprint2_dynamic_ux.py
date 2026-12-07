import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import create_app
from routes import auth_routes, chat_routes
from services import chatbot_service, retrieval_service
from services import conversation_state_machine as state_machine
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

    def test_followup_safety_intents_return_no_quick_replies(self):
        conversation = self._asking_followup_conversation()
        result = self.client.post("/api/chat", json={
            "conversation_id": conversation["id"],
            "message": "Berapa dosis obat jerawat?",
        }).get_json()

        self.assertIn("dosis obat", result["reply"].lower())
        self.assertEqual(result["conversation"]["status"], "asking_followup")
        self.assertEqual(result["quick_replies"], [])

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
        with patch.object(retrieval_service, "retrieve", return_value=[]) as retrieve, patch.object(
            chatbot_service, "chat", side_effect=AssertionError("LLM must not be called")
        ) as model_chat:
            chatbot_service.process(message, history=[], assessment_context=assessment)

        self.assertEqual(retrieve.call_args.args[0], message)
        model_chat.assert_not_called()

    def test_assessment_dependent_question_includes_assessment_context(self):
        message = "Apa yang harus saya lakukan dengan kondisi kulit saya?"
        assessment = {
            "result_category": "ringan",
            "result_score": 20,
            "fuzzy_breakdown": {"gejala_dominan": "keminyakan"},
        }
        with patch.object(retrieval_service, "retrieve", return_value=[]) as retrieve, patch.object(
            chatbot_service, "chat", side_effect=AssertionError("LLM must not be called")
        ) as model_chat:
            chatbot_service.process(message, history=[], assessment_context=assessment)

        query = retrieve.call_args.args[0]
        summary = chatbot_service._assessment_summary_text(assessment)
        self.assertEqual(query, f"{summary} {message}")
        model_chat.assert_not_called()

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


if __name__ == "__main__":
    unittest.main()
