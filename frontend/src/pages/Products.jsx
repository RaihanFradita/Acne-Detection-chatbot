import { useEffect, useState } from "react";
import { useCart } from "../context/CartContext";
import CartDrawer from "../components/CartDrawer";
import NavbarTools from "../components/NavbarTools";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Search,
  ShoppingCart,
  Star,
  X,
  Plus,
  Minus,
  MessageCircle,
  ArrowLeft,
  Check,
} from "lucide-react";

import "../styles/products.css";

import localProducts from "../../../backend/shared/products.json";

const formatList = (value) => Array.isArray(value) ? value.filter(Boolean).join(", ") : (value || "");
const normalizeName = (value) => String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
const localImageFor = (name) => {
  const normalized = normalizeName(name);
  if (!normalized) return "/product-placeholder.svg";
  const match = localProducts.find((product) => {
    const localName = normalizeName(product.name);
    return localName === normalized || localName.includes(normalized) || normalized.includes(localName);
  });
  return match?.image || "/product-placeholder.svg";
};
const imageSource = (value, name) => {
  if (!value) return localImageFor(name);
  if (/^(https?:|data:|blob:)/i.test(value)) return value;
  return `/${value.replace(/^[./\\]+/, "").replace(/\\/g, "/")}`;
};
const handleProductImageError = (event, product) => {
  const image = event.currentTarget;
  if (image.dataset.placeholderAttempted) return;
  if (!image.dataset.fallbackAttempted) {
    image.dataset.fallbackAttempted = "true";
    image.src = localImageFor(product.name);
  } else {
    image.dataset.placeholderAttempted = "true";
    image.src = "/product-placeholder.svg";
  }
};

const formatPrice = (price) => "Rp" + price.toLocaleString("id-ID");

function Products() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const productParam = searchParams.get("product");
  const [isCartOpen, setIsCartOpen] = useState(false);
  const { totalItems, addToCart: addProductToCart } = useCart();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("Semua");
  const [selectedProductState, setSelectedProductState] = useState(null);
  const [quantity, setQuantity] = useState(1);
  const [notification, setNotification] = useState("");
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  useEffect(() => {
    fetch("/api/products")
      .then(async (response) => {
        const raw = await response.text();
        let payload = null;
        try {
          payload = raw ? JSON.parse(raw) : null;
        } catch {
          payload = null;
        }
        if (!response.ok || !payload) {
          throw new Error(
            payload?.message ||
              "Server backend belum aktif (port 5000). Jalankan backend Flask terlebih dahulu.",
          );
        }
        setProducts((payload.products || []).map((item) => ({
          ...item,
          name: item.nama_produk,
          category: item.kategori,
          price: Number(item.harga || 0),
          image: imageSource(item.gambar_url, item.nama_produk),
          ingredients: Array.isArray(item.kandungan) ? item.kandungan : (item.kandungan ? String(item.kandungan).split(",").map((value) => value.trim()) : []),
          skin: formatList(item.target_keluhan),
          rating: Number(item.average_rating || 0),
        })));
      })
      .catch((error) => setLoadError(error.message || "Produk gagal dimuat."))
      .finally(() => setLoading(false));
  }, []);
  const productFromUrl = products.find((product) => product.id === productParam);
  const selectedProduct = productFromUrl || selectedProductState;

  const closeProductDetails = () => {
    setSelectedProductState(null);
    if (productParam) {
      const params = new URLSearchParams(searchParams);
      params.delete("product");
      setSearchParams(params, { replace: true });
    }
  };

  const categories = ["Semua", "Cleanser", "Moisturizer", "Serum", "Sunscreen"];

  const filteredProducts = products.filter((product) => {
    const matchSearch = product.name
      .toLowerCase()
      .includes(search.toLowerCase());
    const matchCategory = category === "Semua" || product.category === category;

    return matchSearch && matchCategory;
  });

  const handleAddToCart = () => {
    addProductToCart(selectedProduct, quantity);

    setNotification(
      `${selectedProduct.name} berhasil dimasukkan ke keranjang!`,
    );

    closeProductDetails();
    setQuantity(1);

    setTimeout(() => setNotification(""), 3000);
  };

  const openDetail = (product) => {
    setSelectedProductState(product);
    setQuantity(1);
  };

  return (
    <div className="products-page">
      <header className="products-navbar">
        <Link to="/dashboard" className="products-brand">
          <img className="products-logo" src="/rijema-logo-light.png" alt="Rijema Dira" />
        </Link>

        <nav className="products-nav-links">
          <Link to="/dashboard">Beranda</Link>
          <a href="#catalog">Produk</a>
          <Link to="/chatbot">Konsultasi</Link>
        </nav>

        <div className="products-nav-actions">
          <button className="cart-link" onClick={() => setIsCartOpen(true)}>
            <ShoppingCart size={19} />
            <span>Keranjang</span>
            <b>{totalItems}</b>
          </button>
          <NavbarTools hideCart />
        </div>
      </header>

      <main className="products-container">
        <div className="products-heading">
          <Link to="/dashboard" className="back-products">
            <ArrowLeft size={15} /> Kembali
          </Link>

          <span className="products-label">RIJEMA DIRA COLLECTION</span>
          <h1>Temukan Perawatan Terbaikmu</h1>
          <p>
            Pilih skincare yang sesuai dengan kebutuhan dan karakteristik
            kulitmu.
          </p>
        </div>

        <section className="catalog-section" id="catalog">
          <div className="catalog-toolbar">
            <div className="catalog-search">
              <Search size={18} />
              <input
                type="text"
                placeholder="Cari produk skincare..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            <span className="product-total">
              {filteredProducts.length} Produk ditemukan
            </span>
          </div>

          <div className="category-filters">
            {categories.map((item) => (
              <button
                key={item}
                className={category === item ? "category-active" : ""}
                onClick={() => setCategory(item)}
              >
                {item}
              </button>
            ))}
          </div>

          {loading && <p className="empty-products" role="status">Memuat produk...</p>}
          {loadError && <p className="empty-products" role="alert">{loadError}</p>}
          {!loading && !loadError && products.length === 0 && <p className="empty-products">Belum ada produk tersedia.</p>}
          <div className="products-grid">
            {filteredProducts.map((product) => (
              <article className="product-card" key={product.id}>
                <button
                  className="product-image-button"
                  onClick={() => openDetail(product)}
                  aria-label={`Lihat ${product.name}`}
                >
                  <img src={product.image} alt={product.name} onError={(event) => handleProductImageError(event, product)} />
                  <span className="product-category">{product.category}</span>
                </button>

                <div className="product-card-info">
                  <div className="product-rating">
                    <Star size={13} fill="currentColor" />
                    {product.rating}
                  </div>

                  <h3>{product.name}</h3>
                  <p className="product-skin">
                    {product.ingredients.slice(0, 2).join(", ")} ·{" "}
                    {product.skin}
                  </p>

                  <div className="product-card-bottom">
                    <strong>{formatPrice(product.price)}</strong>

                  <button disabled={product.stok !== null && product.stok <= 0} onClick={() => openDetail(product)}>
                      Lihat Detail
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>

          {filteredProducts.length === 0 && (
            <div className="empty-products">
              <Search size={35} />
              <h3>Produk tidak ditemukan</h3>
              <p>Coba gunakan kata pencarian atau kategori lain.</p>
            </div>
          )}
        </section>

        <section className="products-consultation">
          <div>
            <span>SKINCARE CONSULTATION</span>
            <h2>Masih bingung memilih skincare?</h2>
            <p>Konsultasikan kebutuhan kulitmu dengan asisten Rijema Dira.</p>
          </div>

          <Link to="/chatbot">
            <MessageCircle size={17} />
            Mulai Konsultasi
          </Link>
        </section>
      </main>

      {/* POPUP DETAIL PRODUK */}

      {selectedProduct && (
        <div className="product-modal-overlay" onClick={closeProductDetails}>
          <div className="product-modal" onClick={(e) => e.stopPropagation()}>
            <button
              className="modal-close"
              onClick={closeProductDetails}
              aria-label="Tutup detail"
            >
              <X size={20} />
            </button>

            <div className="modal-image">
              <img src={selectedProduct.image} alt={selectedProduct.name} onError={(event) => handleProductImageError(event, selectedProduct)} />
            </div>

            <div className="modal-details">
              <span className="modal-category">{selectedProduct.category}</span>

              <h2>{selectedProduct.name}</h2>

              <div className="modal-rating">
                <Star size={15} fill="currentColor" />
                {selectedProduct.rating} / 5
              </div>

              <h3 className="modal-price">
                {formatPrice(selectedProduct.price)}
              </h3>

              <div className="modal-description">
                <h4>Deskripsi Produk</h4>
                <p>{selectedProduct.description}</p>
              </div>

              <div className="modal-ingredients">
                <h4>Kandungan Utama</h4>

                <div className="ingredient-tags">
                  {selectedProduct.ingredients.map((item) => (
                    <span key={item}>{item}</span>
                  ))}
                </div>
              </div>

              <div className="modal-skin">
                <h4>Cocok untuk</h4>
                <p>{selectedProduct.skin}</p>
              </div>

              <p className="product-stock">Stok tersedia: {selectedProduct.stok ?? "Tersedia"}</p>

              <div className="modal-quantity">
                <span>Jumlah</span>

                <div>
                  <button
                    onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                    aria-label="Kurangi jumlah"
                  >
                    <Minus size={15} />
                  </button>

                  <strong>{quantity}</strong>

                  <button
                    onClick={() => setQuantity((q) => q + 1)}
                    aria-label="Tambah jumlah"
                  >
                    <Plus size={15} />
                  </button>
                </div>
              </div>

              <button className="add-cart-button" disabled={selectedProduct.stok !== null && quantity > selectedProduct.stok} onClick={handleAddToCart}>
                <ShoppingCart size={18} />
                Masukkan ke Keranjang
              </button>
              <p className="modal-total">
                Total: {formatPrice(selectedProduct.price * quantity)}
              </p>
            </div>
          </div>
        </div>
      )}

      {notification && (
        <div className="product-notification">
          <Check size={18} />
          {notification}
        </div>
      )}

      <CartDrawer
        isOpen={isCartOpen}
        onClose={() => setIsCartOpen(false)}
        onCheckout={() => {
          setIsCartOpen(false);
          navigate("/checkout");
        }}
      />
    </div>
  );
}

export default Products;
