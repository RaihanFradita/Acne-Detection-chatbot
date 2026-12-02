"""Authenticated notification listing and read-state endpoints."""

from flask import Blueprint, jsonify

from routes.auth_routes import _authenticated, _error
from services import supabase_service as service

notification_blueprint = Blueprint("notifications", __name__)


def _query(user, profile):
    query = service.db().table("notifications").select("*").order("created_at", desc=True)
    if profile.get("role") == "admin": query = query.eq("target_role", "admin")
    else: query = query.eq("user_id", user.id).eq("target_role", "pembeli")
    return query


@notification_blueprint.get("/api/notifications")
def list_notifications():
    user, profile, error = _authenticated()
    if error: return error
    rows = _query(user, profile).execute().data or []
    return jsonify({"ok": True, "notifications": rows, "unread_count": sum(not row["is_read"] for row in rows)})


@notification_blueprint.patch("/api/notifications/read-all")
def read_all():
    user, profile, error = _authenticated()
    if error: return error
    query = service.db().table("notifications").update({"is_read": True}).eq("is_read", False)
    if profile.get("role") == "admin": query.eq("target_role", "admin")
    else: query.eq("user_id", user.id).eq("target_role", "pembeli")
    query.execute()
    return jsonify({"ok": True})


@notification_blueprint.patch("/api/notifications/<notification_id>/read")
def read_one(notification_id):
    user, profile, error = _authenticated()
    if error: return error
    query = service.db().table("notifications").update({"is_read": True}).eq("id", notification_id)
    if profile.get("role") == "admin": query.eq("target_role", "admin")
    else: query.eq("user_id", user.id).eq("target_role", "pembeli")
    rows = query.execute().data
    if not rows: return _error("Notifikasi tidak ditemukan.", 404)
    return jsonify({"ok": True, "notification": rows[0]})
