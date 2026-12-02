"""Order, invoice, and fulfillment endpoints."""

from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from routes.auth_routes import _authenticated, _error
from services import supabase_service as service

order_blueprint = Blueprint("orders", __name__)
PAYMENT_METHODS = {"Transfer Bank", "QRIS", "E-Wallet", "COD"}


def _notification(target_role, kind, title, message, order_id, recipient_id=None):
    service.create_notification({"target_role": target_role, "type": kind, "title": title,
                                 "message": message, "order_id": order_id,
                                 "recipient_id": recipient_id})


def _invoice(order, profile):
    return {"store": "Rijema Dira", "invoice_number": order["invoice_number"],
            "date": order["created_at"], "buyer": profile, "payment_method": order["payment_method"],
            "items": order["items"], "subtotal": order["subtotal"],
            "shipping_cost": order["shipping_cost"], "total_amount": order["total_amount"],
            "order_status": order["order_status"]}


@order_blueprint.post("/api/orders")
def create_order():
    user, profile, error = _authenticated()
    if error: return error
    if profile.get("role") != "user": return _error("Akses hanya untuk pembeli.", 403)
    data = request.get_json(silent=True) or {}
    required = ("payment_method", "shipping_address", "recipient_name", "recipient_phone")
    if any(not isinstance(data.get(field), str) or not data[field].strip() for field in required):
        return _error("Metode pembayaran dan data penerima wajib diisi.", 400)
    if data["payment_method"] not in PAYMENT_METHODS: return _error("Metode pembayaran tidak valid.", 400)
    products = service.products_by_id()
    items = data.get("items")
    if not isinstance(items, list) or not items: return _error("Keranjang pesanan kosong.", 400)
    normalized, subtotal = [], 0
    for item in items:
        try:
            pid, quantity = int(item["product_id"]), int(item["quantity"])
            product = products[pid]
        except (TypeError, ValueError, KeyError):
            return _error("Produk pesanan tidak valid.", 400)
        if quantity < 1 or quantity > 100: return _error("Jumlah produk tidak valid.", 400)
        line = product["price"] * quantity
        subtotal += line
        normalized.append({"product_id": pid, "name": product["name"], "category": product["category"],
                           "price": product["price"], "quantity": quantity, "subtotal": line,
                           "image": product["image"]})
    invoice_no = service.create_invoice_number()
    payload = {"invoice_number": invoice_no, "user_id": user.id, "items": normalized,
               "subtotal": subtotal, "shipping_cost": 0, "total_amount": subtotal,
               "payment_method": data["payment_method"], "payment_status": "pending",
               "shipping_address": data["shipping_address"].strip(),
               "recipient_name": data["recipient_name"].strip(), "recipient_phone": data["recipient_phone"].strip(),
               "notes": data.get("notes"), "order_status": "menunggu_persetujuan"}
    try:
        order = service.db().table("orders").insert(payload).execute().data[0]
        name = profile.get("full_name", "Pembeli")
        _notification("admin", "new_order", "Pesanan Baru Masuk",
                      f"{name} membuat pesanan {invoice_no}.", order["id"])
        return jsonify({"ok": True, "order": order, "invoice": _invoice(order, profile)}), 201
    except Exception: return _error("Pesanan gagal disimpan.", 500)


@order_blueprint.get("/api/orders")
def list_orders():
    user, profile, error = _authenticated()
    if error: return error
    query = service.db().table("orders").select("*").order("created_at", desc=True)
    if profile.get("role") != "admin": query = query.eq("user_id", user.id)
    orders = query.execute().data or []
    if profile.get("role") == "admin":
        for order in orders:
            rows = service.db().table("profiles").select("full_name,email,phone").eq("id", order["user_id"]).limit(1).execute().data
            order["buyer"] = rows[0] if rows else None
    return jsonify({"ok": True, "orders": orders})


@order_blueprint.get("/api/orders/<order_id>/invoice")
def get_invoice(order_id):
    user, profile, error = _authenticated()
    if error: return error
    order = service.fetch_order(order_id)
    if not order: return _error("Pesanan tidak ditemukan.", 404)
    if profile.get("role") != "admin" and order["user_id"] != user.id: return _error("Akses ditolak.", 403)
    rows = service.db().table("profiles").select("*").eq("id", order["user_id"]).limit(1).execute().data
    return jsonify({"ok": True, "invoice": _invoice(order, rows[0] if rows else {})})


def _transition(order_id, role, before, after, timestamp, notification_type, title, message_fn):
    user, profile, error = _authenticated()
    if error: return error
    if profile.get("role") != role: return _error("Akses ditolak.", 403)
    order = service.fetch_order(order_id)
    if not order: return _error("Pesanan tidak ditemukan.", 404)
    if role == "user" and order["user_id"] != user.id: return _error("Akses ditolak.", 403)
    if order["order_status"] != before: return _error("Status pesanan tidak mendukung tindakan ini.", 409)
    updated = service.db().table("orders").update({"order_status": after, timestamp: datetime.now(timezone.utc).isoformat()}).eq("id", order_id).eq("order_status", before).execute().data
    if not updated: return _error("Status pesanan sudah berubah.", 409)
    target = "admin" if role == "user" else "user"
    recipient = None if target == "admin" else order["user_id"]
    _notification(target, notification_type, title, message_fn(order, profile), order_id, recipient)
    return jsonify({"ok": True, "order": updated[0]})


@order_blueprint.patch("/api/orders/<order_id>/approve")
def approve(order_id):
    return _transition(order_id, "admin", "menunggu_persetujuan", "dikemas", "approved_at", "order_approved", "Pesanan Disetujui", lambda o,p: f"Pesanan {o['invoice_number']} telah disetujui admin dan sedang dikemas.")


@order_blueprint.patch("/api/orders/<order_id>/ship")
def ship(order_id):
    return _transition(order_id, "admin", "dikemas", "dikirim", "shipped_at", "order_shipped", "Pesanan Dikirim", lambda o,p: f"Barang pesanan {o['invoice_number']} sedang dikirim!")


@order_blueprint.patch("/api/orders/<order_id>/deliver")
def deliver(order_id):
    return _transition(order_id, "user", "dikirim", "selesai", "delivered_at", "order_delivered", "Pesanan Telah Sampai", lambda o,p: f"Pembeli {p.get('full_name','')} mengonfirmasi barang pesanan {o['invoice_number']} telah sampai.")
