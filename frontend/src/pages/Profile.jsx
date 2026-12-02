import { Link } from "react-router-dom";
import { ArrowLeft, PackageCheck, Star, Coins } from "lucide-react";
import { useState } from "react";
import { useCart } from "../context/CartContext";
import NavbarTools from "../components/NavbarTools";
import "../styles/Profile.css";

const money = (value) => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(value || 0);
const stages = ["Belum bayar", "Dikemas", "Dikirim", "Sampai tujuan"];

function Profile() {
  const { orders, points, vouchers, redeemPoints, confirmQrisPayment, confirmDelivery } = useCart();
  const [ratings, setRatings] = useState({});
  const [qrisImageAvailable, setQrisImageAvailable] = useState(true);
  let user = {};
  try { user = JSON.parse(localStorage.getItem("rijemaUser")) || {}; } catch { /* guest profile */ }
  const name = user.name || user.email?.split("@")[0] || "Pelanggan Rijema Dira";

  return (
    <div className="profile-page">
      <header className="profile-navbar">
        <Link to="/dashboard" className="products-brand"><img className="products-logo" src="/rijema-logo-light.png" alt="Rijema Dira" /></Link>
        <nav className="products-nav-links"><Link to="/dashboard">Beranda</Link><Link to="/produk">Produk</Link></nav>
        <NavbarTools />
      </header>
      <main className="profile-content">
        <Link to="/dashboard" className="profile-back"><ArrowLeft size={16} /> Kembali</Link>
        <section className="profile-welcome">
          <div><span className="profile-eyebrow">AKUN SAYA</span><h1>Halo, {name}</h1><p>Lacak pesanan dan kumpulkan poin belanja Rijema Dira.</p></div>
          <div className="profile-points"><Coins size={24} /><span>Poin kamu</span><strong>{points}</strong><small>{vouchers} voucher diskon Rp5.000 tersedia</small></div>
        </section>
        <section className="profile-rewards"><h2>Program poin</h2><p>Setiap produk yang dibeli memberikan <strong>10 poin</strong>. Tukarkan <strong>150 poin</strong> untuk diskon <strong>Rp5.000</strong>.</p><div className="points-progress"><span style={{ width: `${Math.min((points % 150) / 150 * 100, 100)}%` }} /></div><small>{points % 150} / 150 poin menuju voucher berikutnya</small><button className="redeem-points" type="button" disabled={points < 150} onClick={redeemPoints}>Tukar 150 poin jadi voucher Rp5.000</button></section>
        <section className="profile-orders">
          <h2><PackageCheck size={20} /> Pesanan saya</h2>
          {!orders.length ? <div className="profile-empty"><p>Belum ada pesanan. Pesananmu akan muncul di sini setelah checkout.</p><Link to="/produk">Mulai belanja</Link></div> : [...orders].reverse().map((order) => {
            const activeStage = order.status === "Menunggu pembayaran QRIS" ? 0 : order.status === "Dikemas" ? 1 : order.status === "Dikirim" ? 2 : order.status === "Sampai tujuan" ? 3 : 1;
            return <article className="profile-order" key={order.id}>
              <div className="profile-order-heading"><div><span>Pesanan {order.id}</span><small>{new Date(order.createdAt).toLocaleDateString("id-ID")}</small></div><strong>{money(order.total)}</strong></div>
              <div className="profile-order-meta"><span>{order.courierName || order.courier}</span><span>{order.trackingNumber}</span></div>
              <div className="order-progress">{stages.map((stage, index) => <div className={`order-stage ${index <= activeStage ? "active" : ""}`} key={stage}><i /> <span>{stage}</span></div>)}</div>
              {order.status === "Menunggu pembayaran QRIS" && <div className="profile-order-action"><p>QRIS belum dibayar. Scan kode berikut untuk melanjutkan pembayaran.</p>{qrisImageAvailable ? <img className="profile-qris" src="/qris-rijema.png" alt="QRIS Toko Rijema Dira" onError={() => setQrisImageAvailable(false)} /> : <span className="profile-qris-missing">QRIS toko belum tersedia. Tambahkan qris-rijema.png di folder public.</span>}<button type="button" onClick={() => confirmQrisPayment(order.id)}>Saya sudah membayar</button></div>}
              {order.status === "Dikirim" && <div className="profile-order-action"><p>Pesanan sudah dikirim. Konfirmasi setelah paket sampai.</p><select aria-label="Beri penilaian" value={ratings[order.id] || ""} onChange={(event) => setRatings({ ...ratings, [order.id]: event.target.value })}><option value="">Pilih penilaian</option>{[5, 4, 3, 2, 1].map((n) => <option value={n} key={n}>{n} bintang</option>)}</select><button type="button" disabled={!ratings[order.id]} onClick={() => confirmDelivery(order.id, Number(ratings[order.id]))}><Star size={15} /> Sampai tujuan & beri penilaian</button></div>}
              {order.status === "Sampai tujuan" && <p className="profile-delivered">Pesanan sampai tujuan · Penilaian {order.rating ? `${order.rating} / 5` : "belum diberikan"}</p>}
              <div className="profile-order-products">{order.items.map((item) => <span key={item.id}>{item.name} × {item.quantity}</span>)}</div>
            </article>;
          })}
        </section>
      </main>
    </div>
  );
}

export default Profile;
