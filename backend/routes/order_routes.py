"""Checkout, invoice, and fulfillment endpoints for the live Supabase schema."""

import re
from datetime import datetime, timezone
from uuid import UUID
from flask import Blueprint, jsonify, request
from routes.auth_routes import _authenticated, _error
from services import supabase_service as service

order_blueprint = Blueprint("orders", __name__)
ALLOWED_PROOF_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_PROOF_BYTES = 5 * 1024 * 1024


@order_blueprint.get("/api/products")
def list_products():
    try:
        client = service.db()
        products = client.table("products").select(
            "id,nama_produk,kategori,deskripsi,harga,stok,gambar_url,kandungan,target_keluhan,tingkat_jerawat"
        ).execute().data or []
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
    except Exception:
        return _error("Gagal memuat katalog produk dari database.", 500)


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


def _resolve_order_product(client, raw_pid, catalog_by_id):
    """Resolve either a live Supabase product UUID or a shared catalog integer ID."""
    try:
        uid = str(UUID(str(raw_pid)))
        rows = client.table("products").select("id,harga,stok,nama_produk").eq("id", uid).limit(1).execute().data or []
        if rows:
            return rows[0]
        raise KeyError(uid)
    except ValueError:
        pid = int(raw_pid)
        if pid not in catalog_by_id:
            raise KeyError(pid)
        return _resolve_live_product(client, catalog_by_id[pid])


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
        catalog_by_id = service.products_by_id()
        normalized, subtotal = [], 0
        for item in items:
            qty = int(item["qty"])
            if qty < 1 or qty > 100: raise ValueError("qty")
            live_product = _resolve_order_product(client, item["product_id"], catalog_by_id)
            unit_price = int(float(live_product["harga"]))
            line = unit_price * qty
            subtotal += line
            normalized.append({
                "product_id": live_product["id"],
                "live_stok": live_product.get("stok"),
                "nama_produk_snapshot": live_product["nama_produk"],
                "qty": qty,
                "harga_satuan": unit_price,
                "subtotal": line,
            })
        invoice = client.table("invoices").insert({
            "nomor_invoice": service.create_invoice_number(), "user_id": user.id,
            "shipping_method_id": shipping["id"], "nama_kurir_snapshot": shipping["nama_kurir"],
            "ongkir": shipping["ongkir"], "alamat_pengiriman": data["alamat_pengiriman"],
            "nama_penerima": data["nama_penerima"], "no_hp_penerima": data["no_hp_penerima"],
            "payment_method_id": payment["id"], "nama_pembayaran_snapshot": payment["nama_metode"],
            "subtotal_produk": subtotal, "total_bayar": subtotal + int(float(shipping["ongkir"])),
            "status_pembayaran": "menunggu_pembayaran", "status_pengiriman": "menunggu_konfirmasi"
        }).execute().data[0]
        for row in normalized:
            stok = row.pop("live_stok")
            client.table("invoice_items").insert({"invoice_id": invoice["id"], **row}).execute()
            if stok is not None:
                client.table("products").update({"stok": max(0, int(stok) - row["qty"])}).eq("id", row["product_id"]).execute()
        invoice["items"] = service.invoice_items(invoice["id"])
        return jsonify({"ok": True, "invoice": invoice, "payment_method": payment}), 201
    except (KeyError, TypeError, ValueError):
        return _error("Produk atau jumlah pesanan tidak valid.", 400)
    except Exception:
        return _error("Pesanan gagal disimpan.", 500)


@order_blueprint.post("/api/orders/<invoice_id>/payment-proof")
def upload_payment_proof(invoice_id):
    user, profile, error = _authenticated()
    if error: return error
    invoice = service.fetch_order(invoice_id)
    if not invoice: return _error("Invoice tidak ditemukan.", 404)
    if profile.get("role") == "pembeli" and invoice["user_id"] != user.id:
        return _error("Akses ditolak.", 403)
    if invoice["status_pembayaran"] not in ("menunggu_pembayaran", "ditolak"):
        return _error("Bukti pembayaran untuk invoice ini sudah dikirim.", 409)

    proof_file = request.files.get("proof")
    if not proof_file or not proof_file.filename:
        return _error("File bukti pembayaran wajib diunggah.", 400)
    filename = proof_file.filename.lower()
    ext = "." + filename.rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ALLOWED_PROOF_EXTS:
        return _error("Format file harus JPG, PNG, atau WEBP.", 400)
    raw = proof_file.read()
    if not raw or len(raw) > MAX_PROOF_BYTES:
        return _error("Ukuran file maksimal 5 MB.", 400)

    safe_name = re.sub(r"[^a-z0-9._-]+", "_", filename)
    storage_path = f"bukti-pembayaran/{invoice_id}_{int(datetime.now(timezone.utc).timestamp())}_{safe_name}"
    content_type = proof_file.mimetype or "image/jpeg"
    client = service.db()
    try:
        client.storage.from_("qris").upload(
            storage_path, raw, {"content-type": content_type, "upsert": "true"}
        )
        signed = client.storage.from_("qris").create_signed_url(storage_path, 31536000)
        proof_url = signed.get("signedURL") or signed.get("signedUrl") or ""
        if not proof_url:
            return _error("Gagal membuat tautan bukti pembayaran.", 500)
        updated = client.table("invoices").update({
            "bukti_pembayaran_url": proof_url,
            "status_pembayaran": "menunggu_verifikasi",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", invoice_id).execute().data[0]
        _notify(
            "admin",
            "new_order",
            "Bukti Pembayaran Masuk",
            f"{profile.get('nama_lengkap', 'Pembeli')} mengunggah bukti bayar untuk {invoice['nomor_invoice']}.",
            invoice_id,
        )
        updated["items"] = service.invoice_items(invoice_id)
        return jsonify({"ok": True, "invoice": updated}), 200
    except Exception:
        return _error("Gagal mengunggah bukti pembayaran. Coba lagi.", 500)


@order_blueprint.get("/api/orders")
def list_orders():
    user, profile, error = _authenticated()
    if error: return error
    query = service.db().table("invoices").select("*").order("created_at", desc=True)
    if profile.get("role") == "pembeli": query = query.eq("user_id", user.id)
    invoices = query.execute().data or []
    user_ids = list({inv["user_id"] for inv in invoices if inv.get("user_id")})
    buyers = {}
    if user_ids:
        rows = service.db().table("profiles").select("id,nama_lengkap,email,no_hp").in_("id", user_ids).execute().data or []
        buyers = {row["id"]: row for row in rows}
    orders = []
    for inv in invoices:
        detail = service.invoice_detail(inv)
        if inv.get("user_id") in buyers:
            detail["buyer"] = buyers[inv["user_id"]]
        orders.append(detail)
    return jsonify({"ok": True, "orders": orders})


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


@order_blueprint.patch("/api/orders/<invoice_id>/reject")
def reject(invoice_id):
    data = request.get_json(silent=True) or {}
    reason = data.get("alasan_penolakan", "").strip() if isinstance(data.get("alasan_penolakan"), str) else ""
    updates = {"status_pembayaran": "ditolak"}
    if reason:
        updates["alasan_penolakan"] = reason[:300]
    suffix = f" Alasan: {reason[:200]}" if reason else ""
    return _transition(
        invoice_id, "admin", {"status_pembayaran": "menunggu_verifikasi"}, updates,
        "pembeli", "order_rejected", "Pembayaran Ditolak",
        lambda i, p: f"Bukti pembayaran untuk {i['nomor_invoice']} ditolak admin.{suffix}",
    )


@order_blueprint.patch("/api/orders/<invoice_id>/ship")
def ship(invoice_id):
    data = request.get_json(silent=True) or {}
    changes = {"status_pengiriman":"terkirim"}
    if isinstance(data.get("nomor_resi"), str): changes["nomor_resi"] = data["nomor_resi"].strip()
    return _transition(invoice_id, "admin", {"status_pengiriman":"proses"}, changes, "pembeli", "order_shipped", "Pesanan Dikirim", lambda i,p:f"Barang pesanan {i['nomor_invoice']} sedang dikirim!")


@order_blueprint.patch("/api/orders/<invoice_id>/deliver")
def deliver(invoice_id):
    return _transition(invoice_id, "pembeli", {"status_pengiriman":"terkirim"}, {"status_pengiriman":"selesai"}, "admin", "order_delivered", "Pesanan Diterima", lambda i,p:f"Pembeli {p.get('nama_lengkap','')} mengonfirmasi barang pesanan {i['nomor_invoice']} telah sampai.")
