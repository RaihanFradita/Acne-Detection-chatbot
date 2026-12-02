"""Product rating and review endpoints."""

from flask import Blueprint, jsonify, request

from routes.auth_routes import _authenticated, _error
from routes.order_routes import _notification
from services import supabase_service as service

review_blueprint = Blueprint("reviews", __name__)


@review_blueprint.post("/api/orders/<order_id>/reviews")
def create_review(order_id):
    user, profile, error = _authenticated()
    if error: return error
    if profile.get("role") != "user": return _error("Akses hanya untuk pembeli.", 403)
    order = service.fetch_order(order_id)
    if not order: return _error("Pesanan tidak ditemukan.", 404)
    if order["user_id"] != user.id: return _error("Akses ditolak.", 403)
    if order["order_status"] != "selesai": return _error("Ulasan hanya tersedia setelah pesanan selesai.", 409)
    data = request.get_json(silent=True) or {}
    try:
        product_id, rating = int(data.get("product_id")), int(data.get("rating"))
    except (ValueError, TypeError): return _error("Produk atau rating tidak valid.", 400)
    item = next((entry for entry in order["items"] if entry["product_id"] == product_id), None)
    comment = data.get("comment")
    if not item or not 1 <= rating <= 5 or not isinstance(comment, str) or not comment.strip():
        return _error("Produk, rating 1–5, dan komentar wajib valid.", 400)
    payload = {"order_id": order_id, "user_id": user.id, "product_id": product_id,
               "product_name": item["name"], "rating": rating, "comment": comment.strip()}
    try:
        review = service.db().table("reviews").insert(payload).execute().data[0]
        _notification("admin", "new_review", "Ulasan Baru Diterima",
                      f"Ulasan baru (★{rating}/5) dari {profile.get('full_name','')} untuk {item['name']}: {comment.strip()}", order_id)
        return jsonify({"ok": True, "review": review}), 201
    except Exception: return _error("Ulasan gagal disimpan atau produk sudah diulas.", 409)


def _reviews_query(product_id=None):
    query = service.db().table("reviews").select("*").order("created_at", desc=True)
    if product_id is not None: query = query.eq("product_id", product_id)
    rows = query.execute().data or []
    average = round(sum(row["rating"] for row in rows) / len(rows), 2) if rows else 0
    return jsonify({"ok": True, "reviews": rows, "average_rating": average, "count": len(rows)})


@review_blueprint.get("/api/reviews")
def list_reviews(): return _reviews_query()


@review_blueprint.get("/api/products/<int:product_id>/reviews")
def list_product_reviews(product_id): return _reviews_query(product_id)
