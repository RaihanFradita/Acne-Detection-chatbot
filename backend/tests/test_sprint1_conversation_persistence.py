"""Sprint 1 API and state-machine coverage with an in-memory repository."""

import unittest
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from flask import jsonify

from app import create_app
from routes import auth_routes, chat_routes
from services import conversation_state_machine as machine
from services import conversation_repository as real_repository


class MemoryRepository:
    def __init__(self):
        self.conversations = {}
        self.messages = {}
        self.assessments = {}

    def create_conversation(self, user_id, title=None):
        row = {"id": str(uuid.uuid4()), "user_id": str(user_id), "title": title, "status": "idle",
               "state": machine.initial_state(), "state_version": 1,
               "created_at": datetime.now(timezone.utc).isoformat(), "updated_at": datetime.now(timezone.utc).isoformat(),
               "completed_at": None}
        self.conversations[row["id"]] = row
        self.messages[row["id"]] = []
        self.assessments[row["id"]] = []
        return deepcopy(row)

    def get_conversation_owned(self, user_id, conversation_id):
        row = self.conversations.get(str(conversation_id))
        if not row or row["user_id"] != str(user_id):
            raise real_repository.ConversationNotFound
        return deepcopy(row)

    def list_conversations(self, user_id, limit=20):
        rows = [row for row in self.conversations.values() if row["user_id"] == str(user_id)]
        return deepcopy(rows[-limit:][::-1])

    def get_messages(self, user_id, conversation_id, *, conversation_verified=False):
        if not conversation_verified:
            self.get_conversation_owned(user_id, conversation_id)
        return deepcopy(self.messages[str(conversation_id)])

    def get_latest_assessment(self, user_id, conversation_id, *, conversation_verified=False):
        if not conversation_verified:
            self.get_conversation_owned(user_id, conversation_id)
        rows = self.assessments[str(conversation_id)]
        return deepcopy(rows[-1]) if rows else None

    def append_message_idempotent(self, user_id, conversation_id, sender, content, metadata=None, client_request_id=None):
        self.get_conversation_owned(user_id, conversation_id)
        rows = self.messages[str(conversation_id)]
        for row in rows:
            if client_request_id and row.get("client_request_id") == client_request_id:
                return deepcopy(row), False
        row = {"id": str(uuid.uuid4()), "conversation_id": str(conversation_id), "sender": sender,
               "content": content, "metadata": metadata or {}, "client_request_id": client_request_id,
               "created_at": datetime.now(timezone.utc).isoformat()}
        rows.append(row)
        return deepcopy(row), True

    def update_state_optimistic(self, user_id, conversation_id, expected_version, status, state, title=None, completed_at=None):
        row = self.conversations.get(str(conversation_id))
        if not row or row["user_id"] != str(user_id):
            raise real_repository.ConversationNotFound
        if row["state_version"] != int(expected_version):
            raise chat_routes.repository.ConversationConflict
        row.update(status=status, state=deepcopy(state), state_version=row["state_version"] + 1,
                   updated_at=datetime.now(timezone.utc).isoformat(), completed_at=completed_at)
        if title is not None:
            row["title"] = title
        return deepcopy(row)

    def reset_conversation(self, user_id, conversation_id, expected_version=None):
        row = self.get_conversation_owned(user_id, conversation_id)
        return self.update_state_optimistic(user_id, conversation_id,
            expected_version if expected_version is not None else row["state_version"],
            "idle", machine.reset_state(), completed_at=None)

    def save_assessment(self, user_id, conversation_id, confirmed_inputs, result_category, result_score,
                        fuzzy_breakdown, recommended_product_ids=None, engine_version="mamdani-v1"):
        self.get_conversation_owned(user_id, conversation_id)
        row = {"id": str(uuid.uuid4()), "conversation_id": str(conversation_id), "user_id": str(user_id),
               "confirmed_inputs": confirmed_inputs, "result_category": result_category,
               "result_score": result_score, "fuzzy_breakdown": fuzzy_breakdown,
               "recommended_product_ids": recommended_product_ids or [], "engine_version": engine_version}
        self.assessments[str(conversation_id)].append(row)
        return deepcopy(row)


class Sprint1ConversationTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()
        self.repo = MemoryRepository()
        self.user_a = SimpleNamespace(id="user-a")
        self.user_b = SimpleNamespace(id="user-b")
        self.profile = {"id": "user-a", "role": "pembeli"}
        self.patches = [
            patch.object(chat_routes, "repository", self.repo),
            patch.object(chat_routes, "_authenticated", side_effect=self.authenticated),
        ]
        for mock_patch in self.patches:
            mock_patch.start()
            self.addCleanup(mock_patch.stop)

    def authenticated(self):
        token = self.client.application.test_request_context  # keep this method side-effect free for patched route calls
        del token
        # The test selects an identity from a header to exercise ownership at the route boundary.
        from flask import request
        identity = self.user_b if request.headers.get("X-Test-User") == "user-b" else self.user_a
        profile = {"id": identity.id, "role": "pembeli"}
        return identity, profile, None

    def post_chat(self, body, user="user-a"):
        return self.client.post("/api/chat", json=body, headers={"X-Test-User": user})

    def create_session(self, user="user-a"):
        response = self.client.post("/api/conversations", json={}, headers={"X-Test-User": user})
        self.assertEqual(response.status_code, 201)
        return response.get_json()["conversation"]

    def test_anonymous_invalid_and_expired_tokens_are_rejected(self):
        self.addCleanup(patch.stopall)
        patch.object(chat_routes, "_authenticated", return_value=(None, None, ("Unauthorized", 401))).start()
        self.assertEqual(self.client.post("/api/chat", json={"message": "jerawat"}).status_code, 401)
        with self.client.application.test_request_context("/api/auth/me", headers={"Authorization": "Bearer invalid"}):
            with patch.object(auth_routes.supabase_service, "get_user_from_token", side_effect=RuntimeError("invalid")):
                _, _, error = auth_routes._authenticated()
                self.assertEqual(error[1], 401)
        with self.client.application.test_request_context("/api/auth/me", headers={"Authorization": "Bearer expired"}):
            with patch.object(auth_routes.supabase_service, "get_user_from_token", side_effect=RuntimeError("expired")):
                _, _, error = auth_routes._authenticated()
                self.assertEqual(error[1], 401)

    def test_user_can_read_own_session_but_other_user_and_guessed_id_get_404(self):
        conversation = self.create_session()
        own = self.client.get(f"/api/conversations/{conversation['id']}", headers={"X-Test-User": "user-a"})
        other = self.client.get(f"/api/conversations/{conversation['id']}", headers={"X-Test-User": "user-b"})
        guessed = self.client.get(f"/api/conversations/{uuid.uuid4()}", headers={"X-Test-User": "user-a"})
        reset_other = self.client.post(f"/api/conversations/{conversation['id']}/reset", json={}, headers={"X-Test-User": "user-b"})
        update_other = self.post_chat({"message": "koreksi", "conversation_id": conversation["id"],
                                       "action": "correct_symptoms", "symptom_updates": {"acne": {"status": "absent"}}}, user="user-b")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 404)
        self.assertEqual(guessed.status_code, 404)
        self.assertEqual(reset_other.status_code, 404)
        self.assertEqual(update_other.status_code, 404)

    def test_conversation_and_both_messages_persist_and_restore(self):
        conversation = self.create_session()
        with patch.object(chat_routes.chatbot_service, "process", return_value="Balasan edukatif."):
            response = self.post_chat({"message": "Apa penyebab jerawat?", "conversation_id": conversation["id"], "client_request_id": "turn-1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["sender"] for row in self.repo.messages[conversation["id"]]], ["user", "assistant"])
        restored = self.client.get(f"/api/conversations/{conversation['id']}").get_json()
        self.assertEqual(len(restored["messages"]), 2)
        self.assertEqual(restored["conversation"]["id"], conversation["id"])

    def test_followup_invalid_answer_does_not_advance_and_unknown_is_not_zero(self):
        conversation = self.create_session()
        first = self.post_chat({"message": "Aku mengalami jerawat di pipi", "conversation_id": conversation["id"]}).get_json()
        self.assertEqual(first["conversation"]["status"], "asking_followup")
        self.assertIsNone(first["conversation"]["state"]["symptoms"]["redness"]["severity"])
        invalid = self.post_chat({"message": "mungkin", "conversation_id": conversation["id"]}).get_json()
        self.assertEqual(invalid["conversation"]["status"], "asking_followup")
        self.assertIsNone(invalid["conversation"]["state"]["symptoms"]["redness"]["severity"])

    def test_fuzzy_waits_for_complete_confirmed_severity_and_assessment_persists(self):
        conversation = self.create_session()
        with patch.object(chat_routes.chatbot_service, "_run_slider_mamdani") as fuzzy:
            initial = self.post_chat({"message": "Aku mengalami jerawat di pipi", "conversation_id": conversation["id"]}).get_json()
            self.assertEqual(initial["conversation"]["status"], "asking_followup")
            fuzzy.assert_not_called()
            completed_updates = {key: {"status": "present", "severity": 2} for key in machine.SYMPTOMS}
            complete = self.post_chat({"message": "Saya punya gejala tersebut", "conversation_id": conversation["id"],
                                       "action": "correct_symptoms", "symptom_updates": completed_updates}).get_json()
            self.assertEqual(complete["conversation"]["status"], "confirming_symptoms")
            confirmed = self.post_chat({"message": "Ya, lanjut", "conversation_id": conversation["id"],
                                        "action": "confirm_symptoms"}).get_json()
            self.assertEqual(confirmed["conversation"]["status"], "collecting_severity")
            fuzzy.assert_not_called()
            fuzzy.return_value = SimpleNamespace(
                fuzzy_detail={"skor_centroid": 41.0, "tingkat_masalah": "sedang", "inputs_10": {}, "aturan_aktif": []},
                products=[], reply="Estimasi fuzzy.")
            severities = {key: 2 for key in machine.SYMPTOMS}
            final_payload = {"message": "Skala gejala", "conversation_id": conversation["id"],
                             "client_request_id": "final-submit-1", "action": "submit_severity", "severities": severities}
            result = self.post_chat(final_payload).get_json()
            message_count = len(self.repo.messages[conversation["id"]])
            duplicate = self.post_chat(final_payload)
            fuzzy.assert_called_once()
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(len(self.repo.messages[conversation["id"]]), message_count)
        self.assertEqual(len(self.repo.assessments[conversation["id"]]), 1)
        self.assertEqual(result["conversation"]["status"], "completed")
        self.assertIn("bukan persentase tingkat keparahan medis", result["reply"])
        detail = self.client.get(f"/api/conversations/{conversation['id']}").get_json()
        self.assertEqual(detail["assessment"]["result_category"], "sedang")

    def test_duplicate_request_id_does_not_duplicate_messages_or_assessment(self):
        conversation = self.create_session()
        payload = {"message": "Apa penyebab jerawat?", "conversation_id": conversation["id"], "client_request_id": "repeat-1"}
        with patch.object(chat_routes.chatbot_service, "process", return_value="Balasan edukatif."):
            self.assertEqual(self.post_chat(payload).status_code, 200)
            duplicate = self.post_chat(payload)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(len(self.repo.messages[conversation["id"]]), 2)
        self.assertEqual(self.repo.assessments[conversation["id"]], [])

    def test_concurrent_stale_state_version_returns_conflict(self):
        conversation = self.create_session()
        self.repo.conversations[conversation["id"]]["state_version"] += 1
        with patch.object(chat_routes.repository, "update_state_optimistic", side_effect=real_repository.ConversationConflict):
            # A malformed action is still an invalid turn and leaves state untouched; explicitly exercise CAS via reset.
            response = self.client.post(f"/api/conversations/{conversation['id']}/reset", json={"state_version": 1})
        self.assertEqual(response.status_code, 409)

    def test_reset_clears_unknowns_and_advances_version(self):
        conversation = self.create_session()
        changed = self.repo.update_state_optimistic("user-a", conversation["id"], 1, "asking_followup", machine.initial_state())
        reset = self.client.post(f"/api/conversations/{conversation['id']}/reset", json={"state_version": changed["state_version"]})
        self.assertEqual(reset.status_code, 200)
        state = reset.get_json()["conversation"]["state"]
        self.assertFalse(state["confirmed"])
        self.assertTrue(all(item["status"] == "unknown" and item["severity"] is None for item in state["symptoms"].values()))

    def test_invalid_severity_does_not_reach_fuzzy(self):
        state = machine.initial_state()
        state["confirmed"] = True
        with self.assertRaises(ValueError):
            machine.apply_severities(state, {"acne": 0, "redness": 0, "oiliness": 8, "dryness": 0})

    def test_candidate_unknown_and_explicit_absence_remain_distinct(self):
        state = machine.extract_candidates(machine.initial_state(), {
            "jerawat": 0.0, "iritasi": None, "keminyakan": None, "kekeringan": None,
        })
        self.assertEqual(state["symptoms"]["acne"]["status"], "absent")
        self.assertEqual(state["symptoms"]["acne"]["severity"], 0)
        self.assertEqual(state["symptoms"]["redness"]["status"], "unknown")
        self.assertIsNone(state["symptoms"]["redness"]["severity"])

    def test_action_for_wrong_state_is_rejected_without_advancing(self):
        conversation = self.create_session()
        with patch.object(chat_routes.chatbot_service, "process", return_value="fallback"):
            response = self.post_chat({"message": "submit prematurely", "conversation_id": conversation["id"],
                                       "action": "submit_severity", "severities": {key: 1 for key in machine.SYMPTOMS}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["conversation"]["status"], "idle")
        self.assertEqual(self.repo.conversations[conversation["id"]]["state_version"], 1)


if __name__ == "__main__":
    unittest.main()
