"""Authenticated chat API and owner-scoped conversation endpoints."""

import logging
import uuid
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from models.schemas import ProductChatResult, chat_response, validate_chat_request
from routes.auth_routes import _authenticated, _error
from services import chatbot_service, conversation_repository as repository, supabase_service
from services.conversation_repository import ConversationConflict, ConversationNotFound
from services import conversation_state_machine as state_machine
from services.ollama_service import OllamaError
from utils.logger import PipelineTrace, exception_status_code, sanitize_log_text

logger = logging.getLogger(__name__)
chat_blueprint = Blueprint("chat", __name__)
_STATE_TO_INTERNAL = {"acne": "jerawat", "redness": "iritasi", "oiliness": "keminyakan", "dryness": "kekeringan"}
_FOLLOWUP_SAFETY_INTENTS = {"unsafe_medical_request", "safety_redirect"}
_FOLLOWUP_SIDE_QUESTION_INTENTS = {
    "skin_information",
    "skincare_advice",
    "general_skincare",
    "source_request",
    "product_recommendation",
    "product_search",
    "product_comparison",
}


def _conversation_view(row):
    return {key: row.get(key) for key in ("id", "title", "status", "state", "state_version", "created_at", "updated_at", "completed_at")}


def _conversation_summary(row):
    return {key: row.get(key) for key in ("id", "title", "status", "state_version", "created_at", "updated_at")}


def _quick_replies(status, state, assessment=None):
    if status == "asking_followup":
        unknown = state_machine.unknown_symptoms(state)
        if unknown:
            key = unknown[0]
            label = state_machine.LABELS.get(key, key).split("/")[0]
            return [
                {"label": f"Ya, ada {label}", "action": "correct_symptoms", "symptom_updates": {key: {"status": "present", "severity": None}}},
                {"label": f"Tidak ada {label}", "action": "correct_symptoms", "symptom_updates": {key: {"status": "absent"}}},
                {"label": "Belum tahu", "action": "correct_symptoms", "symptom_updates": {key: {"status": "unknown"}}},
            ]
    if status == "confirming_symptoms":
        return [
            {"label": "Ya, lanjut", "action": "confirm_symptoms"},
            {"label": "Saya ingin mengoreksi", "action": "correct_symptoms"},
        ]
    if status == "completed":
        category = (assessment or {}).get("result_category") or (
            (assessment or {}).get("fuzzy_breakdown") or {}
        ).get("tingkat_masalah")
        category_label = (
            f"Kenapa kondisi kulit saya masuk kategori {category}?"
            if category else "Kenapa kondisi kulit saya masuk kategori ini?"
        )
        return [
            {"label": "Bagaimana urutan pakai produk yang direkomendasikan?"},
            {"label": category_label},
            {"label": "Pantangan perawatan kulit apa yang perlu dihindari?"},
            {"label": "Mulai konsultasi baru", "action": "reset"},
        ]
    return []


def _state_reply(status, state):
    if status == "asking_followup":
        unknown = state_machine.unknown_symptoms(state)
        if unknown:
            symptom = state["symptoms"][unknown[0]]
            if symptom.get("source") == "user" and symptom.get("status") == "unknown":
                return (f"Aku catat {state_machine.LABELS[unknown[0]]} masih belum diketahui. "
                        "Supaya tidak menebak, jelaskan dengan kata-kata sendiri jika kamu bisa. "
                        "Analisis menunggu sampai semua gejala terjawab.")
            return state_machine.symptom_prompt(unknown[0])
        return state_machine.confirmation_prompt()
    if status == "confirming_symptoms":
        summary = ", ".join(
            f"{state_machine.LABELS[key]}: {'ada' if state['symptoms'][key]['status'] == 'present' else 'tidak ada'}"
            for key in state_machine.SYMPTOMS
        )
        return f"Ringkasan sementara: {summary}. {state_machine.confirmation_prompt()}"
    if status == "collecting_severity":
        return state_machine.severity_prompt()
    if status == "completed":
        return "Analisis selesai. Hasil ini hanya estimasi komputasi fuzzy, bukan persentase tingkat keparahan medis atau diagnosis."
    return "Ceritakan keluhan kulit yang ingin kamu bahas."


def _dynamic_state_reply(status, state, user_message=""):
    base = _state_reply(status, state)
    if status not in {"asking_followup", "confirming_symptoms"} or not isinstance(user_message, str) or not user_message.strip():
        return base
    dynamic_phrasing_enabled = current_app.config.get("ENABLE_DYNAMIC_PHRASING", False)
    if current_app.config.get("TESTING"):
        dynamic_phrasing_enabled = current_app.config.get("ENABLE_DYNAMIC_PHRASING_IN_TESTS", False)
    if not dynamic_phrasing_enabled:
        return base
    try:
        if current_app.config.get("TESTING") and not current_app.config.get("ENABLE_DYNAMIC_PHRASING_IN_TESTS"):
            return base
    except RuntimeError:
        pass
    intro = chatbot_service.phrase_followup_intro(user_message, status, state)
    return f"{intro}\n\n{base}" if intro else base


def _completed_assessment_context(assessment, messages):
    context = dict(assessment) if isinstance(assessment, dict) else {}
    product_ids = []
    for row in reversed(messages):
        metadata = row.get("metadata") or {}
        if row.get("sender") == "assistant" and metadata.get("products"):
            product_ids = [
                product["id"] for product in metadata["products"]
                if isinstance(product, dict) and isinstance(product.get("id"), int)
            ]
            if product_ids:
                break
    if product_ids:
        context["recommended_products"] = chatbot_service.product_catalog_service.product_catalog.get_by_ids(product_ids)
    return context or None


def _reply_payload(user_id, conversation, reply, *, quick_replies=None, products=None,
                   prompt_sliders=None, fuzzy_detail=None, assessment=None, message=None, trace_id=None,
                   is_fallback=False, fallback_reason=None):
    return jsonify(chat_response(
        True, reply, products=products, trace_id=trace_id,
        prompt_sliders=prompt_sliders, fuzzy_detail=fuzzy_detail,
        quick_replies=quick_replies, conversation=_conversation_view(conversation),
        message=message, assessment=assessment, is_fallback=is_fallback,
        fallback_reason=fallback_reason,
    ))


def _fallback_metadata(result, trace):
    result_reason = result.fallback_reason if isinstance(result, ProductChatResult) else None
    trace_reason = trace.fallback_reason
    if result_reason and trace_reason and result_reason != trace_reason:
        raise RuntimeError("Product result and pipeline fallback reasons do not match")
    if isinstance(result, ProductChatResult) and result.is_fallback and not result_reason:
        raise RuntimeError("Product fallback result is missing fallback_reason")

    reason = trace_reason or result_reason
    if reason:
        trace.fallback_reason = reason
        if isinstance(result, ProductChatResult):
            result.fallback_reason = reason
            result.is_fallback = True
    return trace.is_fallback, reason


def _existing_turn(messages, client_request_id):
    for message in reversed(messages):
        metadata = message.get("metadata") or {}
        if message.get("sender") == "assistant" and metadata.get("turn_request_id") == client_request_id:
            return message
    return None


def _persisted_history(rows, current_request_id, legacy_request_id=None):
    """Build trusted bounded context from this owned server-side transcript, excluding fallback turns."""
    if legacy_request_id is not None:
        rows = repository.get_messages(rows, current_request_id)
        current_request_id = legacy_request_id
    fallback_request_ids = {
        (row.get("metadata") or {}).get("turn_request_id")
        for row in rows
        if row.get("sender") == "assistant" and (row.get("metadata") or {}).get("is_fallback")
    }
    prior = [
        row for row in rows
        if row.get("client_request_id") != current_request_id
        and not (row.get("metadata") or {}).get("is_fallback")
        and row.get("client_request_id") not in fallback_request_ids
    ]
    result = []
    for row in prior[-6:]:
        metadata = row.get("metadata") or {}
        item = {"role": row.get("sender"), "content": row.get("content", "")[:1000]}
        if row.get("sender") == "assistant" and metadata.get("products"):
            item["product_ids"] = [product["id"] for product in metadata["products"]
                                   if isinstance(product, dict) and isinstance(product.get("id"), int)]
        result.append(item)
    return result


@chat_blueprint.get("/api/conversations")
def list_conversations():
    user, _, error = _authenticated()
    if error:
        return error
    return jsonify({"ok": True, "conversations": [_conversation_summary(row) for row in repository.list_conversations(user.id)]})


@chat_blueprint.post("/api/conversations")
def create_conversation():
    user, _, error = _authenticated()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    title = data.get("title") if isinstance(data, dict) else None
    if title is not None and (not isinstance(title, str) or len(title) > 200):
        return _error("Judul percakapan tidak valid.", 400)
    row = repository.create_conversation(user.id, title=title)
    return jsonify({"ok": True, "conversation": _conversation_view(row), "messages": [], "assessment": None}), 201


@chat_blueprint.get("/api/conversations/<uuid:conversation_id>")
def get_conversation(conversation_id):
    user, _, error = _authenticated()
    if error:
        return error
    try:
        conversation = repository.get_conversation_owned(user.id, conversation_id)
        messages = repository.get_messages(user.id, conversation_id, conversation_verified=True)
        assessment = repository.get_latest_assessment(user.id, conversation_id, conversation_verified=True)
    except ConversationNotFound:
        return _error("Percakapan tidak ditemukan.", 404)
    return jsonify({"ok": True, "conversation": _conversation_view(conversation), "messages": messages, "assessment": assessment})


@chat_blueprint.post("/api/conversations/<uuid:conversation_id>/reset")
def reset_conversation(conversation_id):
    user, _, error = _authenticated()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    expected_version = data.get("state_version") if isinstance(data, dict) else None
    try:
        row = repository.reset_conversation(user.id, conversation_id, expected_version)
    except ConversationNotFound:
        return _error("Percakapan tidak ditemukan.", 404)
    except ConversationConflict:
        return _error("Percakapan berubah. Muat ulang sebelum mencoba lagi.", 409)
    return jsonify({"ok": True, "conversation": _conversation_view(row)})


def _complete_assessment(user_id, conversation, state, trace):
    if not state.get("confirmed") or state_machine.unknown_symptoms(state):
        raise ValueError("Gejala harus lengkap dan dikonfirmasi sebelum analisis.")
    severities = {key: float(state["symptoms"][key]["severity"]) for key in state_machine.SYMPTOMS}
    sliders = {_STATE_TO_INTERNAL[key]: value for key, value in severities.items()}
    result = chatbot_service._run_slider_mamdani(sliders, trace=trace)
    score_detail = result.fuzzy_detail
    score = score_detail["skor_centroid"]
    category = score_detail["tingkat_masalah"]
    disclaimer = "Skor ini adalah nilai komputasi fuzzy, bukan persentase tingkat keparahan medis dan bukan diagnosis."
    reply = f"{result.reply}\n\n{disclaimer}"
    try:
        recommended_product_ids = supabase_service.product_uuids_by_name(
            [product.name for product in result.products]
        )
    except Exception as exc:
        logger.warning("Assessment product UUID lookup failed: %s", type(exc).__name__)
        recommended_product_ids = []
    assessment = repository.save_assessment(
        user_id, conversation["id"], severities, category, score, score_detail,
        recommended_product_ids=recommended_product_ids, engine_version="mamdani-v1",
    )
    return result, assessment, reply


@chat_blueprint.post("/api/chat")
def chat_endpoint():
    user, _, auth_error = _authenticated()
    if auth_error:
        return auth_error
    validated, error = validate_chat_request(request.get_json(silent=True))
    if error:
        return jsonify(chat_response(False, error, is_fallback=True, fallback_reason="invalid_request")), 400

    conversation_id = validated.get("conversation_id")
    try:
        conversation = (repository.get_conversation_owned(user.id, conversation_id)
                        if conversation_id else repository.create_conversation(user.id, title=validated["message"][:80]))
    except ConversationNotFound:
        return _error("Percakapan tidak ditemukan.", 404)

    request_key = validated.get("client_request_id") or str(uuid.uuid4())
    persisted_messages = repository.get_messages(user.id, conversation["id"])
    user_message, inserted = repository.append_message_idempotent(
        user.id, conversation["id"], "user", validated["message"],
        metadata={"action": validated.get("action")}, client_request_id=request_key,
    )
    if not inserted:
        existing = _existing_turn(persisted_messages, request_key)
        if existing:
            metadata = existing.get("metadata") or {}
            current = repository.get_conversation_owned(user.id, conversation["id"])
            return _reply_payload(user.id, current, existing.get("content", ""),
                                  quick_replies=metadata.get("quick_replies"),
                                  products=metadata.get("products"),
                                  prompt_sliders=metadata.get("prompt_sliders"),
                                  fuzzy_detail=metadata.get("fuzzy_detail"),
                                  assessment=repository.get_latest_assessment(user.id, conversation["id"]),
                                  message=existing, trace_id=request_key,
                                  is_fallback=bool(metadata.get("is_fallback")),
                                  fallback_reason=metadata.get("fallback_reason"))
        return _error("Permintaan ini sudah diterima dan sedang diproses.", 409)
    old_state = conversation.get("state") or state_machine.initial_state()
    state = old_state
    status = conversation.get("status", "idle")
    trace = PipelineTrace(request_id=request_key, conversation_id=str(conversation["id"]))
    trace.set_message(validated["message"])
    reply = ""
    quick_replies = []
    products = None
    prompt_sliders = None
    fuzzy_detail = None
    assessment = None
    should_save_state = False
    is_fallback = False
    fallback_reason = None

    action = validated.get("action")
    try:
        allowed_actions = {
            "idle": {None, "reset"},
            "collecting_symptoms": {None, "correct_symptoms", "reset"},
            "asking_followup": {None, "correct_symptoms", "reset"},
            "confirming_symptoms": {None, "confirm_symptoms", "correct_symptoms", "reset"},
            "collecting_severity": {None, "submit_severity", "reset"},
            "analyzing": {None, "reset"},
            "completed": {None, "reset"},
        }
        if action not in allowed_actions.get(status, {None}):
            raise ValueError("Aksi tersebut belum sesuai dengan tahap percakapan saat ini.")
        if action == "reset":
            conversation = repository.reset_conversation(user.id, conversation["id"], conversation.get("state_version"))
            state, status = conversation["state"], conversation["status"]
            reply = _state_reply(status, state)
        elif status in {"idle", "collecting_symptoms", "asking_followup", "confirming_symptoms"}:
            if action == "confirm_symptoms":
                if state_machine.unknown_symptoms(state):
                    reply = _dynamic_state_reply("asking_followup", state, validated["message"])
                    status = "asking_followup"
                else:
                    state = dict(state, confirmed=True)
                    status = "collecting_severity"
                    reply = state_machine.severity_prompt()
                    prompt_sliders = {"jerawat": 0, "iritasi": 0, "keminyakan": 0, "kekeringan": 0}
                    should_save_state = True
            elif action == "correct_symptoms" and validated.get("symptom_updates"):
                state = state_machine.apply_symptom_updates(state, validated["symptom_updates"])
                status = state_machine.next_status("collecting_symptoms", state)
                reply = _dynamic_state_reply(status, state, validated["message"])
                quick_replies = _quick_replies(status, state)
                should_save_state = True
            elif status in {"idle", "collecting_symptoms"}:
                intent = chatbot_service.scope_filter.classify_intent(validated["message"])
                if intent != "skin_analysis":
                    result = chatbot_service.process(
                        validated["message"], request_id=request_key,
                        history=_persisted_history(persisted_messages, request_key),
                        conversation_id=str(conversation["id"]),
                        trace=trace, sliders=validated.get("sliders"), interactive=validated.get("interactive", False),
                    )
                    if isinstance(result, ProductChatResult):
                        reply, products = result.reply, result.products
                        prompt_sliders, fuzzy_detail, quick_replies = result.prompt_sliders, result.fuzzy_detail, result.quick_replies or []
                    else:
                        reply = result
                    is_fallback, fallback_reason = _fallback_metadata(result, trace)
                else:
                    extracted = chatbot_service.symptom_extraction.extract(validated["message"])
                    state = state_machine.extract_candidates(state, extracted)
                    if status == "idle":
                        status = state_machine.next_status(status, state)
                        conversation = repository.update_state_optimistic(
                            user.id, conversation["id"], conversation["state_version"], status, state,
                        )
                    status = state_machine.next_status(status, state)
                    state["followup_queue"] = state_machine.unknown_symptoms(state)
                    reply = _dynamic_state_reply(status, state, validated["message"])
                    quick_replies = _quick_replies(status, state)
                    should_save_state = True
            elif status == "asking_followup":
                updates = validated.get("symptom_updates") if action == "correct_symptoms" else None
                followup_intent = chatbot_service.scope_filter.classify_intent(validated["message"])
                safety_intent = followup_intent in _FOLLOWUP_SAFETY_INTENTS
                side_question = not updates and followup_intent in _FOLLOWUP_SIDE_QUESTION_INTENTS
                if safety_intent or side_question:
                    result = chatbot_service.process(
                        validated["message"],
                        request_id=request_key,
                        history=_persisted_history(persisted_messages, request_key),
                        conversation_id=conversation["id"],
                        trace=trace,
                    )
                    if isinstance(result, ProductChatResult):
                        reply = result.reply
                        products = result.products or []
                        prompt_sliders = result.prompt_sliders
                        fuzzy_detail = result.fuzzy_detail
                    else:
                        reply = result
                    is_fallback, fallback_reason = _fallback_metadata(result, trace)
                    if not safety_intent:
                        reply = f"{reply}\n\n{_state_reply(status, state)}"
                    quick_replies = _quick_replies(status, state)
                elif updates:
                    state = state_machine.apply_symptom_updates(state, updates)
                    status = state_machine.next_status("collecting_symptoms", state)
                    state["followup_queue"] = state_machine.unknown_symptoms(state)
                    reply = _dynamic_state_reply(status, state, validated["message"])
                    quick_replies = _quick_replies(status, state)
                    should_save_state = True
                else:
                    extracted = chatbot_service.symptom_extraction.extract(validated["message"])
                    pending = (state.get("followup_queue") or state_machine.unknown_symptoms(state))
                    pending_key = pending[0] if pending else None
                    if pending_key and not any(extracted.get(_STATE_TO_INTERNAL[k]) is not None for k in state_machine.SYMPTOMS):
                        normalized = validated["message"].strip().lower()
                        if normalized in {"ya", "iya", "ada", "benar"}:
                            updates = {pending_key: {"status": "present", "severity": None}}
                        elif normalized in {"tidak", "nggak", "enggak", "tidak ada"}:
                            updates = {pending_key: {"status": "absent"}}
                        elif normalized in {"belum tahu", "tidak tahu", "nggak tahu"}:
                            updates = {pending_key: {"status": "unknown"}}
                    if not updates:
                        updates = {key: {"status": "absent" if extracted[_STATE_TO_INTERNAL[key]] == 0 else "present",
                                         "severity": min(5, max(1, round(extracted[_STATE_TO_INTERNAL[key]] / 2))) if extracted[_STATE_TO_INTERNAL[key]] else None}
                                   for key in state_machine.SYMPTOMS if extracted[_STATE_TO_INTERNAL[key]] is not None}
                    if not updates:
                        reply = "Aku belum menangkap jawaban yang jelas. Pilih Ya, Tidak, atau Belum tahu, atau jelaskan gejalanya dengan kata-kata sendiri."
                        quick_replies = _quick_replies(status, state)
                    else:
                        state = state_machine.apply_symptom_updates(state, updates)
                        status = state_machine.next_status("collecting_symptoms", state)
                        state["followup_queue"] = state_machine.unknown_symptoms(state)
                        reply = _dynamic_state_reply(status, state, validated["message"])
                        quick_replies = _quick_replies(status, state)
                        should_save_state = True
            elif status == "confirming_symptoms":
                if action == "correct_symptoms" or not action:
                    extracted = chatbot_service.symptom_extraction.extract(validated["message"])
                    updates = validated.get("symptom_updates") or {
                        key: {"status": "absent" if extracted[_STATE_TO_INTERNAL[key]] == 0 else "present",
                              "severity": min(5, max(1, round(extracted[_STATE_TO_INTERNAL[key]] / 2))) if extracted[_STATE_TO_INTERNAL[key]] else None}
                        for key in state_machine.SYMPTOMS if extracted[_STATE_TO_INTERNAL[key]] is not None
                    }
                    if updates:
                        state = state_machine.apply_symptom_updates(state, updates)
                        status = state_machine.next_status("collecting_symptoms", state)
                        state["followup_queue"] = state_machine.unknown_symptoms(state)
                        reply = _dynamic_state_reply(status, state, validated["message"])
                        quick_replies = _quick_replies(status, state)
                        should_save_state = True
                    else:
                        reply = _state_reply(status, state)
                        quick_replies = _quick_replies(status, state)
                else:
                    reply = _state_reply(status, state)
                    quick_replies = _quick_replies(status, state)
        elif status == "collecting_severity":
            if action != "submit_severity":
                reply = state_machine.severity_prompt()
                prompt_sliders = {"jerawat": 0, "iritasi": 0, "keminyakan": 0, "kekeringan": 0}
            else:
                state = state_machine.apply_severities(state, validated.get("severities"))
                status = "analyzing"
                should_save_state = True
        elif status == "completed":
            assessment = repository.get_latest_assessment(user.id, conversation["id"])
            assessment_context = _completed_assessment_context(assessment, persisted_messages)
            result = chatbot_service.process(
                validated["message"],
                request_id=request_key,
                history=_persisted_history(persisted_messages, request_key),
                conversation_id=str(conversation["id"]),
                trace=trace,
                assessment_context=assessment_context,
                is_completed=True,
            )
            if isinstance(result, ProductChatResult):
                reply, products = result.reply, result.products
                prompt_sliders, fuzzy_detail = result.prompt_sliders, result.fuzzy_detail
                quick_replies = result.quick_replies or []
            else:
                reply = result
            is_fallback, fallback_reason = _fallback_metadata(result, trace)
        else:
            reply = "Percakapan sedang diproses. Silakan muat ulang dan coba lagi."

        if should_save_state:
            conversation = repository.update_state_optimistic(
                user.id, conversation["id"], conversation["state_version"], status, state,
                completed_at=None,
            )
        if status == "analyzing":
            try:
                result, assessment, reply = _complete_assessment(user.id, conversation, state, trace)
                products, fuzzy_detail = result.products, result.fuzzy_detail
                status = "completed"
                conversation = repository.update_state_optimistic(
                    user.id, conversation["id"], conversation["state_version"], status, state,
                    completed_at=datetime.now(timezone.utc).isoformat(),
                )
            except Exception as exc:
                state["last_error"] = type(exc).__name__
                status = "collecting_severity"
                conversation = repository.update_state_optimistic(
                    user.id, conversation["id"], conversation["state_version"], status, state,
                )
                reply = "Analisis belum berhasil dijalankan. Jawabanmu tetap tersimpan; coba kirim skala sekali lagi."
                logger.error(
                    "Conversation assessment failed: request_id=%s error_type=%s status_code=%s",
                    sanitize_log_text(request_key, max_len=120),
                    type(exc).__name__,
                    exception_status_code(exc) or "unknown",
                )
        if status in {"asking_followup", "confirming_symptoms", "completed"}:
            if status == "completed" and assessment is None:
                assessment = repository.get_latest_assessment(user.id, conversation["id"])
            quick_replies = quick_replies or _quick_replies(status, state, assessment=assessment)
        if status == "collecting_severity" and prompt_sliders is None:
            prompt_sliders = {"jerawat": 0, "iritasi": 0, "keminyakan": 0, "kekeringan": 0}
    except ValueError as exc:
        reply = str(exc)
        status = conversation.get("status", status)
        state = conversation.get("state") or state_machine.initial_state()
        quick_replies = _quick_replies(status, state)
    except ConversationConflict:
        return _error("Percakapan berubah karena permintaan lain. Muat ulang lalu coba lagi.", 409)
    except ConversationNotFound:
        return _error("Percakapan tidak ditemukan.", 404)
    except OllamaError as exc:
        logger.warning(
            "LLM provider unavailable: request_id=%s status=%s error_type=%s",
            sanitize_log_text(request_key, max_len=120), status, type(exc).__name__,
        )
        trace.fallback_reason = "llm_provider_unavailable"
        is_fallback, fallback_reason = _fallback_metadata(None, trace)
        reply = "Layanan jawaban sedang tidak tersedia. Coba lagi sebentar."
        if status == "completed" and assessment is None:
            assessment = repository.get_latest_assessment(user.id, conversation["id"])
        quick_replies = _quick_replies(status, state, assessment=assessment)
    except Exception as exc:
        logger.error(
            "Chat request failed: request_id=%s error_type=%s status_code=%s",
            sanitize_log_text(request_key, max_len=120),
            type(exc).__name__,
            exception_status_code(exc) or "unknown",
        )
        return _error("Pesan belum dapat diproses. Coba lagi.", 500)

    conversation = repository.get_conversation_owned(user.id, conversation["id"])
    serialized_products = [product.model_dump(mode="json") for product in products or []]
    assistant_metadata = {
        "turn_request_id": request_key,
        "quick_replies": quick_replies,
        "products": serialized_products,
        "prompt_sliders": prompt_sliders,
        "fuzzy_detail": fuzzy_detail,
        "is_fallback": is_fallback,
    }
    if fallback_reason:
        assistant_metadata["fallback_reason"] = fallback_reason
    assistant_message, _ = repository.append_message_idempotent(
        user.id, conversation["id"], "assistant", reply,
        metadata=assistant_metadata,
        client_request_id=f"{request_key}:assistant",
    )
    trace.emit(logger)
    return _reply_payload(user.id, conversation, reply, quick_replies=quick_replies,
                          products=products if products is not None else None,
                          prompt_sliders=prompt_sliders, fuzzy_detail=fuzzy_detail,
                          assessment=assessment, message=assistant_message, trace_id=request_key,
                          is_fallback=is_fallback, fallback_reason=fallback_reason)
