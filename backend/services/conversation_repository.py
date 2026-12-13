"""User-owned Supabase persistence for chat conversations."""

from datetime import datetime, timezone

from . import supabase_service
from .conversation_state_machine import initial_state


class ConversationNotFound(LookupError):
    pass


class ConversationConflict(RuntimeError):
    pass


def _data(response):
    return getattr(response, "data", None) or []


def _owned_query(user_id, conversation_id):
    return (supabase_service.db().table("chat_conversations").select("*")
            .eq("id", str(conversation_id)).eq("user_id", str(user_id)))


def get_conversation_owned(user_id, conversation_id):
    rows = _data(_owned_query(user_id, conversation_id).limit(1).execute())
    if not rows:
        raise ConversationNotFound
    return rows[0]


def create_conversation(user_id, title=None):
    payload = {"user_id": str(user_id), "title": title, "status": "idle", "state": initial_state(), "state_version": 1}
    rows = _data(supabase_service.db().table("chat_conversations").insert(payload).execute())
    if not rows:
        raise RuntimeError("Conversation insert returned no row")
    return rows[0]


def list_conversations(user_id, limit=20):
    rows = _data(supabase_service.db().table("chat_conversations").select(
        "id,title,status,updated_at,created_at,state_version"
    )
                 .eq("user_id", str(user_id)).order("updated_at", desc=True).limit(max(1, min(int(limit), 100))).execute())
    return rows


def get_messages(user_id, conversation_id, *, conversation_verified=False):
    if not conversation_verified:
        get_conversation_owned(user_id, conversation_id)
    return _data(supabase_service.db().table("chat_messages").select("*")
                 .eq("conversation_id", str(conversation_id)).order("created_at").execute())


def get_latest_assessment(user_id, conversation_id, *, conversation_verified=False):
    if not conversation_verified:
        get_conversation_owned(user_id, conversation_id)
    rows = _data(supabase_service.db().table("chat_assessments").select("*")
                 .eq("conversation_id", str(conversation_id)).eq("user_id", str(user_id))
                 .order("created_at", desc=True).limit(1).execute())
    return rows[0] if rows else None


def append_message_idempotent(user_id, conversation_id, sender, content, metadata=None, client_request_id=None):
    get_conversation_owned(user_id, conversation_id)
    table = supabase_service.db().table("chat_messages")
    if client_request_id:
        existing = _data(table.select("*").eq("conversation_id", str(conversation_id))
                         .eq("client_request_id", client_request_id).limit(1).execute())
        if existing:
            return existing[0], False
    payload = {"conversation_id": str(conversation_id), "sender": sender, "content": content,
               "metadata": metadata or {}, "client_request_id": client_request_id}
    try:
        rows = _data(supabase_service.db().table("chat_messages").insert(payload).execute())
    except Exception:
        if client_request_id:
            existing = _data(supabase_service.db().table("chat_messages").select("*")
                             .eq("conversation_id", str(conversation_id))
                             .eq("client_request_id", client_request_id).limit(1).execute())
            if existing:
                return existing[0], False
        raise
    if not rows:
        raise RuntimeError("Message insert returned no row")
    return rows[0], True


def update_state_optimistic(user_id, conversation_id, expected_version, status, state, title=None, completed_at=None):
    get_conversation_owned(user_id, conversation_id)
    payload = {"status": status, "state": state, "updated_at": datetime.now(timezone.utc).isoformat(),
               "state_version": int(expected_version) + 1}
    if title is not None:
        payload["title"] = title
    if completed_at is not None:
        payload["completed_at"] = completed_at
    rows = _data(supabase_service.db().table("chat_conversations").update(payload)
                 .eq("id", str(conversation_id)).eq("user_id", str(user_id))
                 .eq("state_version", int(expected_version)).execute())
    if not rows:
        raise ConversationConflict("Conversation state changed; reload and retry")
    return rows[0]


def save_assessment(user_id, conversation_id, confirmed_inputs, result_category, result_score,
                    fuzzy_breakdown, recommended_product_ids=None, engine_version="mamdani-v1"):
    get_conversation_owned(user_id, conversation_id)
    payload = {"conversation_id": str(conversation_id), "user_id": str(user_id),
               "confirmed_inputs": confirmed_inputs, "result_category": result_category,
               "result_score": result_score, "fuzzy_breakdown": fuzzy_breakdown,
               "recommended_product_ids": recommended_product_ids or [], "engine_version": engine_version}
    rows = _data(supabase_service.db().table("chat_assessments").insert(payload).execute())
    if not rows:
        raise RuntimeError("Assessment insert returned no row")
    return rows[0]


def reset_conversation(user_id, conversation_id, expected_version=None):
    conversation = get_conversation_owned(user_id, conversation_id)
    version = expected_version if expected_version is not None else conversation.get("state_version", 1)
    payload = {"status": "idle", "state": initial_state(), "updated_at": datetime.now(timezone.utc).isoformat(),
               "completed_at": None, "state_version": int(version) + 1}
    rows = _data(supabase_service.db().table("chat_conversations").update(payload)
                 .eq("id", str(conversation_id)).eq("user_id", str(user_id))
                 .eq("state_version", int(version)).execute())
    if not rows:
        raise ConversationConflict("Conversation state changed; reload and retry")
    return rows[0]
