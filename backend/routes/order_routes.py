"""Checkout, invoice, and fulfillment endpoints for the live Supabase schema."""

from datetime import datetime, timezone
from uuid import UUID
from flask import Blueprint, jsonify, request
from routes.auth_routes import _authenticated, _error
from services import supabase_service as service

order_blueprint = Blueprint("orders", __name__)


@order_blueprint.get("/api/products")
def list_products():
    client = service.db()
    products = client.table("products").select(
        "id,nama_produk,kategori,deskripsi,harga,stok,gambar_url,kandungan,target_keluhan,tingkat_jerawat"
    ).eq("is_active", True).execute().data or []
    reviews = client.table("reviews").select("product_id,rating").execute().data or []
    ratings = {}
    for review in reviews:
        bucket = ratings.setdefault(str(review["product_id"]), [])
        bucket.append(review.get("rating", 0))
    for product in products:
        values = ratings.get(str(product["id"]), [])
        product["average_rating"] = round(sum(values) / len(values), 2) if values else 0
        product["review_count"] = len(values)
    return jsonify({"ok": True, "products": products})


def _notify(target_role, tipe, judul, pesan, invoice_id, user_id=None):
    service.create_notification({"target_role": target_role, "tipe": tipe, "judul": judul,
                                 "pesan": pesan, "invoice_id": invoice_id, "user_id": user_id})


@order_blueprint.get("/api/checkout-options")
def checkout_options():
    client = service.db()
    payments = client.table("payment_methods").select("*").eq("is_active", True).execute().data or []
    shipping = client.table("shipping_methods").select("*").eq("is_active", True).execute().data or []
    return jsonify({"ok": True, "payment_methods": payments, "shipping_methods": shipping})


def _resolve_live_product(client, product):
    rows = client.table("products").select("id,harga,stok,nama_produk").eq("nama_produk", product["name"]).limit(1).execute().data or []
    if rows:
        return rows[0]
    created = client.table("products").insert({
        "nama_produk": product["name"],
        "kategori": product.get("category", "Skincare"),
        "deskripsi": product.get("description", ""),
        "harga": product["price"],
        "stok": 50,
        "gambar_url": product.get("image"),
        "kandungan": product.get("ingredients") or [],
        "target_keluhan": [product.get("skin")] if product.get("skin") else [],
        "tingkat_jerawat": ["ringan", "sedang"],
    }).execute().data
    return created[0]


@order_blueprint.post("/api/orders")
def create_order():
    user, profile, error = _authenticated()
    if error: return error
    if profile.get("role") != "pembeli": return _error("Akses hanya untuk pembeli.", 403)
    data = request.get_json(silent=True) or {}
    items = data.get("items")
    if not isinstance(items, list) or not items: return _error("Keranjang pesanan kosong.", 400)
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in ("payment_method_id", "shipping_method_id", "alamat_pengiriman", "nama_penerima", "no_hp_penerima")):
        return _error("Metode pembayaran, pengiriman, dan data penerima wajib diisi.", 400)
    client = service.db()
    try:
        payment = client.table("payment_methods").select("*").eq("id", data["payment_method_id"]).eq("is_active", True).single().execute().data
        shipping = client.table("shipping_methods").select("*").eq("id", data["shipping_method_id"]).eq("is_active", True).single().execute().data
        quantities = {}
        for item in items:
            pid = str(UUID(str(item["product_id"])))
            qty = int(item["qty"])
            if qty < 1 or qty > 100 or quantities.get(pid, 0) + qty > 100: raise ValueError("qty")
            quantities[pid] = quantities.get(pid, 0) + qty
        normalized, subtotal = [], 0
        for item in items:
            pid, qty = int(item["product_id"]), int(item["qty"])
            product = products[pid]
            if qty < 1 or qty > 100: raise ValueError("qty")
            line = int(product["price"]) * qty
            subtotal += line
            normalized.append({"product_id": pid, "nama_produk_snapshot": product["name"], "qty": qty,
                               "harga_satuan": product["price"], "subtotal": line})
        invoice = client.table("invoices").insert({
            "nomor_invoice": service.create_invoice_number(), "user_id": user.id,
            "shipping_method_id": shipping["id"], "nama_kurir_snapshot": shipping["nama_kurir"],
            "ongkir": shipping["ongkir"], "alamat_pengiriman": data["alamat_pengiriman"],
            "nama_penerima": data["nama_penerima"], "no_hp_penerima": data["no_hp_penerima"],
            "payment_method_id": payment["id"], "nama_pembayaran_snapshot": payment["nama_metode"],
            "subtotal_produk": subtotal, "total_bayar": subtotal + int(shipping["ongkir"]),
            "status_pembayaran": "menunggu_verifikasi", "status_pengiriman": "menunggu_konfirmasi"
        }).execute().data[0]
        for row in normalized:
            # Live products use UUIDs; shared catalog IDs are only supported as fallback when product IDs are integers.
            product_rows = client.table("products").select("id,harga,stok,nama_produk").eq("id", str(row["product_id"])).execute().data or []
            product_id = product_rows[0]["id"] if product_rows else str(row["product_id"])
            client.table("invoice_items").insert({"invoice_id": invoice["id"], **{**row, "product_id": product_id}}).execute()
            if product_rows and product_rows[0].get("stok") is not None:
                client.table("products").update({"stok": max(0, product_rows[0]["stok"] - row["qty"])}).eq("id", product_id).execute()
        _notify("admin", "new_order", "Pesanan Baru Masuk", f"{profile.get('nama_lengkap','Pembeli')} membuat pesanan {invoice['nomor_invoice']}.", invoice["id"])
        invoice["items"] = service.invoice_items(invoice["id"])
        return jsonify({"ok": True, "invoice": invoice}), 201
    except (KeyError, TypeError, ValueError):
        return _error("Produk atau jumlah pesanan tidak valid.", 400)
    except Exception:
        return _error("Pesanan gagal disimpan.", 500)


@order_blueprint.get("/api/orders")
def list_orders():
    user, profile, error = _authenticated()
    if error: return error
    query = service.db().table("invoices").select("*").order("created_at", desc=True)
    if profile.get("role") == "pembeli": query = query.eq("user_id", user.id)
    invoices = query.execute().data or []
    return jsonify({"ok": True, "orders": [service.invoice_detail(inv) for inv in invoices]})


@order_blueprint.get("/api/orders/<invoice_id>/invoice")
def invoice_detail(invoice_id):
    user, profile, error = _authenticated()
    if error: return error
    invoice = service.fetch_order(invoice_id)
    if not invoice: return _error("Invoice tidak ditemukan.", 404)
    if profile.get("role") == "pembeli" and invoice["user_id"] != user.id: return _error("Akses ditolak.", 403)
    detail = service.invoice_detail(invoice)
    detail["buyer"] = service.db().table("profiles").select("nama_lengkap,email,no_hp").eq("id", invoice["user_id"]).limit(1).execute().data[0]
    return jsonify({"ok": True, "invoice": detail})


def _transition(invoice_id, role, from_status, updates, target, kind, title, message):
    user, profile, error = _authenticated()
    if error: return error
    if profile.get("role") != role: return _error("Akses ditolak.", 403)
    invoice = service.fetch_order(invoice_id)
    if not invoice: return _error("Invoice tidak ditemukan.", 404)
    if role == "pembeli" and invoice["user_id"] != user.id: return _error("Akses ditolak.", 403)
    field, expected = next(iter(from_status.items()))
    if invoice[field] != expected: return _error("Status invoice tidak mendukung tindakan ini.", 409)
    changes = {**updates, "updated_at": datetime.now(timezone.utc).isoformat()}
    updated = service.db().table("invoices").update(changes).eq("id", invoice_id).eq(field, expected).execute().data
    if not updated: return _error("Status invoice sudah berubah.", 409)
    _notify(target, kind, title, message(invoice, profile), invoice_id, invoice["user_id"] if target == "pembeli" else None)
    return jsonify({"ok": True, "invoice": updated[0]})


@order_blueprint.patch("/api/orders/<invoice_id>/approve")
def approve(invoice_id):
    return _transition(invoice_id, "admin", {"status_pembayaran":"menunggu_verifikasi"}, {"status_pembayaran":"berhasil","status_pengiriman":"proses"}, "pembeli", "order_approved", "Pembayaran Disetujui", lambda i,p:f"Pesanan {i['nomor_invoice']} telah disetujui admin dan sedang dikemas.")


@order_blueprint.patch("/api/orders/<invoice_id>/ship")
def ship(invoice_id):
    data = request.get_json(silent=True) or {}
    changes = {"status_pengiriman":"terkirim"}
    if isinstance(data.get("nomor_resi"), str): changes["nomor_resi"] = data["nomor_resi"].strip()
    return _transition(invoice_id, "admin", {"status_pengiriman":"proses"}, changes, "pembeli", "order_shipped", "Pesanan Dikirim", lambda i,p:f"Barang pesanan {i['nomor_invoice']} sedang dikirim!")


@order_blueprint.patch("/api/orders/<invoice_id>/deliver")
def deliver(invoice_id):
    return _transition(invoice_id, "pembeli", {"status_pengiriman":"terkirim"}, {"status_pengiriman":"selesai"}, "admin", "order_delivered", "Pesanan Diterima", lambda i,p:f"Pembeli {p.get('nama_lengkap','')} mengonfirmasi barang pesanan {i['nomor_invoice']} telah sampai.")
