"""Supabase Auth and profile operations for the Flask API."""

from functools import lru_cache

from config import SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL
import json
import os
import secrets
from datetime import datetime, timezone

_PRODUCTS_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "shared", "products.json"))


def products_by_id():
    with open(_PRODUCTS_PATH, encoding="utf-8") as products_file:
        return {item["id"]: item for item in json.load(products_file)}


def product_uuids_by_name(names):
    """Resolve shared catalog names to live Supabase product UUIDs when present."""
    names = list(dict.fromkeys(name for name in names if isinstance(name, str) and name))
    if not names:
        return []
    rows = (db().table("products").select("id,nama_produk")
            .in_("nama_produk", names).execute().data or [])
    by_name = {row.get("nama_produk"): row.get("id") for row in rows}
    return [by_name[name] for name in names if name in by_name and by_name[name]]


def db():
    return _admin_client()


def create_invoice_number():
    return f"INV-{datetime.now(timezone.utc):%Y%m%d}-{secrets.token_hex(2).upper()}"


def create_notification(payload):
    return db().table("notifications").insert(payload).execute().data[0]


def fetch_order(order_id):
    rows = db().table("invoices").select("*").eq("id", order_id).limit(1).execute().data
    return rows[0] if rows else None


def invoice_items(invoice_id):
    return db().table("invoice_items").select("*").eq("invoice_id", invoice_id).execute().data or []


def invoice_detail(invoice):
    result = dict(invoice)
    result["items"] = invoice_items(invoice["id"])
    return result



class SupabaseNotConfigured(RuntimeError):
    pass


def _require_config():
    if not SUPABASE_URL or not (SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY):
        raise SupabaseNotConfigured("Supabase belum dikonfigurasi di backend/.env.")


@lru_cache(maxsize=1)
def _admin_client():
    _require_config()
    from supabase import create_client

    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY)


def _auth_client():
    _require_config()
    from supabase import create_client

    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY or SUPABASE_SERVICE_ROLE_KEY)


def register_user(email, password, profile):
    client = _admin_client()
    result = client.auth.admin.create_user({
        "email": email,
        "password": password,
        "email_confirm": True,
        "user_metadata": {"full_name": profile["nama_lengkap"]},
    })
    auth_user = result.user
    row = {"id": auth_user.id, **profile, "email": email, "role": "pembeli"}
    saved = client.table("profiles").upsert(row).execute()
    return auth_user, (saved.data or [row])[0]


def login_user(email, password):
    result = _auth_client().auth.sign_in_with_password({"email": email, "password": password})
    user = result.user
    profile = _admin_client().table("profiles").select("*").eq("id", user.id).single().execute().data
    return result, user, profile


def get_user_from_token(token):
    user = _auth_client().auth.get_user(token).user
    profile = _admin_client().table("profiles").select("*").eq("id", user.id).single().execute().data
    return user, profile


def update_profile(user_id, values):
    return _admin_client().table("profiles").update(values).eq("id", user_id).execute().data[0]
