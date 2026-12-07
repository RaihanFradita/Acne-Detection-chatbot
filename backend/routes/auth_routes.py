"""Supabase backed registration, login, and profile endpoints."""

import re

from flask import Blueprint, jsonify, request

from services import supabase_service

auth_blueprint = Blueprint("auth", __name__)
PROFILE_FIELDS = ("nama_lengkap", "no_hp", "alamat", "jenis_kulit")


def _error(message, status):
    return jsonify({"ok": False, "message": message}), status


def _profile_payload(profile):
    return dict(profile) if isinstance(profile, dict) else profile


def _bearer_token():
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


_AUTH_CACHE = {}
_AUTH_CACHE_TTL_SEC = 45.0


def _authenticated():
    import time
    token = _bearer_token()
    if not token:
        return None, None, _error("Token autentikasi diperlukan.", 401)
    now = time.monotonic()
    cache_key = (id(supabase_service.get_user_from_token), token)
    cached = _AUTH_CACHE.get(cache_key)
    if cached and cached[0] > now:
        return cached[1], cached[2], None
    try:
        user, profile = supabase_service.get_user_from_token(token)
        if len(_AUTH_CACHE) > 256:
            _AUTH_CACHE.clear()
        _AUTH_CACHE[cache_key] = (now + _AUTH_CACHE_TTL_SEC, user, profile)
        return user, profile, None
    except Exception:
        _AUTH_CACHE.pop(cache_key, None)
        return None, None, _error("Sesi tidak valid atau sudah berakhir.", 401)


@auth_blueprint.post("/api/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    full_name = data.get("nama_lengkap", data.get("full_name", "")).strip() if isinstance(data.get("nama_lengkap", data.get("full_name")), str) else ""
    email = data.get("email", "").strip().lower() if isinstance(data.get("email"), str) else ""
    password = data.get("password")
    if not full_name or len(full_name) > 120:
        return _error("Nama lengkap wajib diisi (maksimal 120 karakter).", 400)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return _error("Alamat email tidak valid.", 400)
    if not isinstance(password, str) or not 6 <= len(password) <= 128:
        return _error("Password harus terdiri dari 6–128 karakter.", 400)
    profile = {key: data.get(key) for key in PROFILE_FIELDS}
    profile["nama_lengkap"] = full_name
    for key in ("no_hp", "alamat", "jenis_kulit"):
        if profile[key] is not None and not isinstance(profile[key], str):
            return _error(f"Field {key} harus berupa teks.", 400)
    try:
        auth_user, saved_profile = supabase_service.register_user(email, password, profile)
        # Supabase admin user creation does not return a session; sign in to issue a token.
        result, _, _ = supabase_service.login_user(email, password)
        return jsonify({"ok": True, "access_token": result.session.access_token,
                        "user": {"id": auth_user.id, "email": email},
                        "profile": _profile_payload(saved_profile)}), 201
    except Exception as exc:
        message = str(exc)
        status = 409 if "already" in message.lower() or "duplicate" in message.lower() else 400
        return _error("Email sudah terdaftar." if status == 409 else "Pendaftaran gagal. Periksa konfigurasi Supabase dan data.", status)


@auth_blueprint.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip().lower() if isinstance(data.get("email"), str) else ""
    password = data.get("password")
    if not email or not isinstance(password, str):
        return _error("Email dan password wajib diisi.", 400)
    try:
        result, user, profile = supabase_service.login_user(email, password)
        return jsonify({"ok": True, "access_token": result.session.access_token,
                        "user": {"id": user.id, "email": user.email},
                        "profile": _profile_payload(profile)})
    except Exception:
        return _error("Email atau password salah.", 401)


@auth_blueprint.get("/api/auth/me")
def me():
    user, profile, error = _authenticated()
    if error:
        return error
    return jsonify({"ok": True, "user": {"id": user.id, "email": user.email},
                    "profile": _profile_payload(profile)})


@auth_blueprint.put("/api/auth/profile")
def update_profile():
    user, _, error = _authenticated()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    values = {key: data[key] for key in PROFILE_FIELDS if key in data}
    if not values or any(not isinstance(value, str) for value in values.values()):
        return _error("Profil tidak valid atau tidak ada perubahan.", 400)
    if "nama_lengkap" in values and not values["nama_lengkap"].strip():
        return _error("Nama lengkap wajib diisi.", 400)
    try:
        profile = supabase_service.update_profile(user.id, values)
        return jsonify({"ok": True, "profile": _profile_payload(profile)})
    except Exception:
        return _error("Profil gagal diperbarui.", 500)
