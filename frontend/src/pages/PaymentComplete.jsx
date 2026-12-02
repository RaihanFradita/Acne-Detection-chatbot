import { Link, Navigate } from "react-router-dom";
import { CheckCircle2, PackageCheck } from "lucide-react";
import { useCart } from "../context/CartContext";
import "../styles/PaymentComplete.css";

const formatPrice = (price) => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(price);

function PaymentComplete() {
  const { lastOrder } = useCart();
  if (!lastOrder) return <Navigate to="/produk" replace />;
  const paymentNames = { qris: "QRIS", cod: "Bayar di tempat (COD)" };
  return (
    <main className="payment-complete-page">
      <header className="checkout-header"><Link to="/dashboard" className="checkout-brand"><img className="checkout-brand-logo" src="/rijema-logo-light.png" alt="Rijema Dira" /></Link></header>
      <section className="receipt-card">
        <div className="receipt-success-icon"><CheckCircle2 size={34} /></div>
        <span className="checkout-eyebrow">PESANAN DITERIMA</span>
        <h1>{lastOrder.payment === "cod" ? "Pesanan berhasil dibuat!" : "Pesanan menunggu pembayaran"}</h1>
        <p className="receipt-subtitle">Terima kasih, {lastOrder.name}. Rincian pesananmu tersimpan di bawah ini.</p>
        <div className="receipt-order-number"><span>Nomor pesanan</span><strong>{lastOrder.id}</strong></div>

        <section className="receipt-section">
          <h2><PackageCheck size={19} /> Informasi pengiriman</h2>
          <dl className="receipt-details">
            <div><dt>Penerima</dt><dd>{lastOrder.name}</dd></div>
            <div><dt>Telepon</dt><dd>{lastOrder.phone}</dd></div>
            <div><dt>Alamat</dt><dd>{lastOrder.address}, {lastOrder.city} {lastOrder.postalCode}</dd></div>
            <div><dt>Nomor pengiriman</dt><dd>{lastOrder.trackingNumber}</dd></div>
            <div><dt>Ekspedisi</dt><dd>{lastOrder.courierName || lastOrder.courier || "—"}</dd></div>
            <div><dt>Status</dt><dd><span className="receipt-status">{lastOrder.status}</span></dd></div>
          </dl>
        </section>

        <section className="receipt-section">
          <h2>Rincian pembayaran</h2>
          <div className="receipt-details"><div><span>Metode pembayaran</span><strong>{paymentNames[lastOrder.payment] || lastOrder.payment}</strong></div></div>
          <div className="receipt-items">
            {lastOrder.items.map((item) => <div className="receipt-item" key={item.id}><span>{item.name} <small>× {item.quantity}</small></span><strong>{formatPrice(Number(item.price || 0) * item.quantity)}</strong></div>)}
          </div>
          {lastOrder.discount > 0 && <div className="receipt-item"><span>Diskon voucher</span><strong>− {formatPrice(lastOrder.discount)}</strong></div>}
          <div className="receipt-total"><span>Total pembayaran</span><strong>{formatPrice(lastOrder.total)}</strong></div>
        </section>
        <Link className="receipt-continue" to="/produk">Lanjut belanja</Link>
      </section>
    </main>
  );
}

export default PaymentComplete;
