"""Review endpoints for Supabase invoice products."""

from flask import Blueprint, jsonify, request
from routes.auth_routes import _authenticated, _error
from routes.order_routes import _notify
from services import supabase_service as service

review_blueprint = Blueprint("reviews", __name__)


@review_blueprint.post("/api/orders/<invoice_id>/reviews")
def create_review(invoice_id):
    user, profile, error = _authenticated()
    if error: return error
    if profile.get("role") != "pembeli": return _error("Akses ditolak.", 403)
    invoice = service.fetch_order(invoice_id)
    if not invoice or invoice["user_id"] != user.id: return _error("Invoice tidak ditemukan.", 404)
    if invoice["status_pengiriman"] != "selesai": return _error("Ulasan dapat diberikan setelah pesanan selesai.", 409)
    data = request.get_json(silent=True) or {}
    try: rating, product_id = int(data.get("rating")), data.get("product_id")
    except (ValueError, TypeError): return _error("Rating atau produk tidak valid.", 400)
    items = service.invoice_items(invoice_id)
    item = next((entry for entry in items if str(entry["product_id"]) == str(product_id)), None)
    ulasan = data.get("ulasan", data.get("comment", ""))
    if not item or rating not in range(1, 6) or not isinstance(ulasan, str) or not ulasan.strip():
        return _error("Produk, rating 1–5, dan ulasan wajib diisi.", 400)
    try:
        review = service.db().table("reviews").insert({"invoice_id": invoice_id, "product_id": product_id,
            "user_id": user.id, "rating": rating, "ulasan": ulasan.strip()}).execute().data[0]
        _notify("admin", "new_review", "Ulasan Baru", f"Ulasan baru (★{rating}/5) dari {profile.get('nama_lengkap','')} untuk {item['nama_produk_snapshot']}: {ulasan.strip()}", invoice_id)
        return jsonify({"ok": True, "review": review}), 201
    except Exception: return _error("Ulasan gagal disimpan atau sudah pernah diberikan.", 409)


def _list(product_id=None):
    query = service.db().table("reviews").select("*").order("created_at", desc=True)
    if product_id is not None: query = query.eq("product_id", product_id)
    rows = query.execute().data or []
    return jsonify({"ok": True, "reviews": rows, "average_rating": round(sum(r["rating"] for r in rows)/len(rows), 2) if rows else 0, "count": len(rows)})


@review_blueprint.get("/api/reviews")
def list_reviews(): return _list()


@review_blueprint.get("/api/products/<product_id>/reviews")
def product_reviews(product_id): return _list(product_id)
