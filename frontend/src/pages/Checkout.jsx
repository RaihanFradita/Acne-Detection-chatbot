import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, ShoppingBag } from "lucide-react";
import { useCart } from "../context/CartContext";
import { useAuth } from "../context/AuthContext";
import "../styles/Checkout.css";

const money = value => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(value || 0);

export default function Checkout() {
  const { cartItems, totalItems, totalPrice, clearCart } = useCart();
  const { profile, authFetch } = useAuth();
  const navigate = useNavigate();
  const [payments, setPayments] = useState([]); const [shipping, setShipping] = useState([]);
  const [invoice, setInvoice] = useState(null); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { authFetch("/api/checkout-options").then(async r => { const d = await r.json(); if (!r.ok) throw new Error(d.message); setPayments(d.payment_methods || []); setShipping(d.shipping_methods || []); }).catch(e => setError(e.message || "Opsi checkout gagal dimuat.")); }, [authFetch]);
  if (!cartItems.length && !invoice) return <Navigate to="/produk" replace />;
  const submit = async event => {
    event.preventDefault(); setBusy(true); setError("");
    const form = Object.fromEntries(new FormData(event.currentTarget));
    try { const r = await authFetch("/api/orders", { method:"POST", body:JSON.stringify({ items:cartItems.map(item=>({product_id:item.id,qty:item.quantity})), payment_method_id:form.payment_method_id, shipping_method_id:form.shipping_method_id, nama_penerima:form.nama_penerima, no_hp_penerima:form.no_hp_penerima, alamat_pengiriman:form.alamat_pengiriman }) }); const d=await r.json(); if(!r.ok)throw new Error(d.message||"Pesanan gagal dibuat."); setInvoice(d.invoice); clearCart(); } catch(e) { setError(e.message); } finally { setBusy(false); }
  };
  return <main className="checkout-page"><header className="checkout-header"><Link to="/produk" className="checkout-back"><ArrowLeft size={17}/> Kembali ke produk</Link><Link to="/dashboard" className="checkout-brand"><img className="checkout-brand-logo" src="/rijema-logo-light.png" alt="Rijema Dira"/></Link></header>
    {invoice ? <section className="checkout-content"><div className="checkout-form-section"><span className="checkout-eyebrow">INVOICE</span><h1>{invoice.nomor_invoice}</h1><p>Status: Menunggu Konfirmasi Admin</p>{(invoice.items||[]).map((item,i)=><p key={i}>{item.nama_produk_snapshot} × {item.qty} — {money(item.subtotal)}</p>)}<p>Subtotal {money(invoice.subtotal_produk)} · Ongkir {money(invoice.ongkir)} · Total {money(invoice.total_bayar)}</p><p>{invoice.nama_pembayaran_snapshot}</p><button className="checkout-submit" onClick={()=>navigate("/dashboard")}>Ke Dashboard</button></div></section> : <div className="checkout-content"><section className="checkout-form-section"><span className="checkout-eyebrow">RIJEMA DIRA</span><h1>Selesaikan Pesanan</h1><form className="checkout-form" onSubmit={submit}><h2>Informasi Pengiriman</h2><label>Nama penerima<input name="nama_penerima" required defaultValue={profile?.nama_lengkap||""}/></label><label>Nomor telepon<input name="no_hp_penerima" required defaultValue={profile?.no_hp||""}/></label><label>Alamat lengkap<textarea name="alamat_pengiriman" rows="3" required defaultValue={profile?.alamat||""}/></label><label>Metode Pembayaran<select name="payment_method_id" required defaultValue="">{payments.length ? payments.map(p=><option key={p.id} value={p.id}>{p.nama_metode}</option>) : <option value="" disabled>Opsi pembayaran belum tersedia</option>}</select></label><label>Metode Pengiriman<select name="shipping_method_id" required defaultValue="">{shipping.length ? shipping.map(s=><option key={s.id} value={s.id}>{s.nama_kurir} · {money(s.ongkir)}</option>) : <option value="" disabled>Opsi pengiriman belum tersedia</option>}</select></label>{error&&<p role="alert">{error}</p>}<button className="checkout-submit" disabled={busy||!payments.length||!shipping.length}>{busy?"Memproses…":"Buat Pesanan · "+money(totalPrice)}</button></form></section><aside className="checkout-summary"><h2><ShoppingBag size={19}/> Ringkasan Pesanan</h2><p className="checkout-count">{totalItems} produk</p>{cartItems.map(item=><article className="checkout-item" key={item.id}><img src={item.image} alt={item.name}/><div><h3>{item.name}</h3><p>{item.quantity} × {money(item.price)}</p></div><strong>{money(item.price*item.quantity)}</strong></article>)}<div className="checkout-total"><span>Total</span><strong>{money(totalPrice)}</strong></div></aside></div>}</main>;
}
