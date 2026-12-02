import { Link, Navigate, useNavigate } from "react-router-dom";
import { useState } from "react";
import { ArrowLeft, ShoppingBag, X } from "lucide-react";
import { useCart } from "../context/CartContext";
import "../styles/Checkout.css";

const formatPrice = (price) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(price);

function Checkout() {
  const { cartItems, totalItems, totalPrice, vouchers, placeOrder } = useCart();
  const navigate = useNavigate();
  const [submitted, setSubmitted] = useState(false);
  const [qrisOrder, setQrisOrder] = useState(null);
  const [qrisImageFailed, setQrisImageFailed] = useState(false);
  const [useVoucher, setUseVoucher] = useState(false);
  const discount = useVoucher && vouchers > 0 ? Math.min(5000, totalPrice) : 0;
  const checkoutTotal = totalPrice - discount;

  // Keep checkout mounted while the successful submit navigates to the invoice.
  if (!cartItems.length && !submitted) return <Navigate to="/produk" replace />;

  return (
    <main className="checkout-page">
      <header className="checkout-header">
        <Link to="/produk" className="checkout-back">
          <ArrowLeft size={17} /> Kembali ke produk
        </Link>
        <Link to="/dashboard" className="checkout-brand">
          <img className="checkout-brand-logo" src="/rijema-logo-light.png" alt="Rijema Dira" />
        </Link>
      </header>

      <div className="checkout-content">
        <section className="checkout-form-section">
          <span className="checkout-eyebrow">RIJEMA DIRA</span>
          <h1>Selesaikan Pesanan</h1>
          <p className="checkout-intro">
            Isi alamat pengiriman untuk melanjutkan pesananmu.
          </p>

          <form
            className="checkout-form"
            onSubmit={(event) => {
              event.preventDefault();
              const details = Object.fromEntries(new FormData(event.currentTarget));
              const order = placeOrder(details);
              setSubmitted(true);
              if (details.payment === "qris") setQrisOrder(order);
              else navigate("/pembayaran-selesai");
            }}
          >
            <h2>Informasi Pengiriman</h2>
            <label>
              Nama penerima
              <input
                name="name"
                autoComplete="name"
                required
                placeholder="Nama lengkap"
              />
            </label>
            <label>
              Email
              <input
                name="email"
                type="email"
                autoComplete="email"
                required
                placeholder="nama@email.com"
              />
            </label>
            <label>
              Nomor telepon
              <input
                name="phone"
                type="tel"
                autoComplete="tel"
                required
                placeholder="08xxxxxxxxxx"
              />
            </label>
            <label>
              Alamat lengkap
              <textarea
                name="address"
                autoComplete="street-address"
                required
                rows="3"
                placeholder="Jalan, nomor rumah, RT/RW"
              />
            </label>
            <div className="checkout-location-fields">
              <label>
                Kota
                <input name="city" autoComplete="address-level2" required />
              </label>
              <label>
                Kode pos
                <input name="postalCode" autoComplete="postal-code" required />
              </label>
            </div>
            <label>
              Metode pembayaran
              <select name="payment" defaultValue="qris">
                <option value="qris">QRIS</option>
                <option value="cod">Bayar di tempat (COD)</option>
              </select>
            </label>
            {vouchers > 0 && <label className="checkout-voucher"><input type="checkbox" checked={useVoucher} onChange={(event) => setUseVoucher(event.target.checked)} /> Gunakan voucher diskon Rp5.000 ({vouchers} tersedia)<input type="hidden" name="useVoucher" value={useVoucher ? "yes" : "no"} /></label>}
            <label>
              Ekspedisi
              <select name="courier" defaultValue="jne">
                <option value="jne">JNE</option>
                <option value="jnt">J&amp;T Express</option>
                <option value="anteraja">AnterAja</option>
                <option value="sicepat">SiCepat</option>
                <option value="rijema">Kurir Rijema Dira</option>
              </select>
            </label>
            <button className="checkout-submit" type="submit">
              Buat Pesanan · {formatPrice(checkoutTotal)}
            </button>
            <p className="checkout-note">
              Pembayaran QRIS dikonfirmasi setelah kamu mengirim bukti pembayaran kepada admin.
            </p>
          </form>
        </section>

        <aside className="checkout-summary">
          <h2>
            <ShoppingBag size={19} /> Ringkasan Pesanan
          </h2>
          <p className="checkout-count">{totalItems} produk</p>
          <div className="checkout-items">
            {cartItems.map((item) => (
              <article className="checkout-item" key={item.id}>
                <img src={item.image} alt={item.name} />
                <div>
                  <h3>{item.name}</h3>
                  <p>
                    {item.quantity} × {formatPrice(Number(item.price || 0))}
                  </p>
                </div>
                <strong>
                  {formatPrice(Number(item.price || 0) * item.quantity)}
                </strong>
              </article>
            ))}
          </div>
          <div className="checkout-total">
            <span>Subtotal</span>
            <strong>{formatPrice(totalPrice)}</strong>
          </div>
          {discount > 0 && <div className="checkout-total"><span>Diskon voucher</span><strong>− {formatPrice(discount)}</strong></div>}
          <div className="checkout-total"><span>Total pembayaran</span><strong>{formatPrice(checkoutTotal)}</strong></div>
        </aside>
      </div>
      {qrisOrder && (
        <div className="qris-overlay" role="presentation" onClick={() => navigate("/pembayaran-selesai")}>
          <section className="qris-dialog" role="dialog" aria-modal="true" aria-labelledby="qris-title" onClick={(event) => event.stopPropagation()}>
            <button className="qris-close" type="button" aria-label="Tutup" onClick={() => navigate("/pembayaran-selesai")}><X size={20} /></button>
            <span className="checkout-eyebrow">PEMBAYARAN QRIS</span>
            <h2 id="qris-title">Scan untuk membayar</h2>
            <p>Pesanan <strong>{qrisOrder.id}</strong> · {formatPrice(qrisOrder.total)}</p>
            {qrisImageFailed ? (
              <div className="qris-missing">QRIS belum tersedia. Tambahkan gambar QRIS toko dengan nama <code>qris-rijema.png</code> di folder <code>public</code>.</div>
            ) : (
              <img className="qris-image" src="/qris-rijema.png" alt="QRIS Toko Rijema Dira" onError={() => setQrisImageFailed(true)} />
            )}
            <p className="qris-hint">Scan QRIS Toko Rijema Dira melalui aplikasi pembayaranmu. Simpan bukti pembayaran untuk konfirmasi.</p>
            <button className="checkout-submit" type="button" onClick={() => navigate("/pembayaran-selesai")}>Lihat invoice</button>
          </section>
        </div>
      )}
    </main>
  );
}

export default Checkout;
