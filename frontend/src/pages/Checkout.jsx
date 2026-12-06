import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  CreditCard,
  Printer,
  QrCode,
  ShoppingBag,
  Upload,
} from "lucide-react";
import { useCart } from "../context/CartContext";
import { useAuth } from "../context/AuthContext";
import "../styles/Checkout.css";

const DEFAULT_QRIS_IMAGE =
  "https://veqayuhmnslemxrserin.supabase.co/storage/v1/object/sign/qris/Screenshot_2026-12-03-01-27-17-94_6012fa4d4ddec268fc5c7112cbb265e7.jpg?token=eyJraWQiOiI4YTNkYWZkNi1jYWM3LTQxM2UtODU0Yi1kOTBkNTVlNTJkYzMiLCJhbGciOiJFUzI1NiJ9.eyJ1cmwiOiJxcmlzL1NjcmVlbnNob3RfMjAyNi0xMi0wMy0wMS0yNy0xNy05NF82MDEyZmE0ZDRkZGVjMjY4ZmM1YzcxMTJjYmIyNjVlNy5qcGciLCJzY29wZSI6ImRvd25sb2FkIiwiaWF0IjoxNzk2NTc0Njk3LCJleHAiOjIxMTE5MzQ2OTd9.UKKs0xG1Xb3anydmU9UNF6F5OacCbtcxjXf5dRFFiEhh9c8Eo_wGy2TcRliEwgr5oN1kcR2SU0WZqv4665zlSA";

const money = (value) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(Number(value) || 0);

const formatDate = (value) =>
  value
    ? new Intl.DateTimeFormat("id-ID", {
        dateStyle: "long",
        timeStyle: "short",
      }).format(new Date(value))
    : "";

const resolveQrisUrl = (method) => {
  const url = method?.qris_image_url || "";
  if (url && !url.includes("drive.google.com") && !url.includes("placeholder.com")) {
    return url;
  }
  return DEFAULT_QRIS_IMAGE;
};

export default function Checkout() {
  const { cartItems, totalItems, totalPrice, clearCart } = useCart();
  const { profile, authFetch } = useAuth();
  const navigate = useNavigate();

  const [payments, setPayments] = useState([]);
  const [shipping, setShipping] = useState([]);
  const [selectedPaymentId, setSelectedPaymentId] = useState("");
  const [selectedShippingId, setSelectedShippingId] = useState("");

  // step: "form" | "payment" | "invoice"
  const [step, setStep] = useState("form");
  const [invoice, setInvoice] = useState(null);
  const [paymentMethod, setPaymentMethod] = useState(null);

  const [proofFile, setProofFile] = useState(null);
  const [proofPreview, setProofPreview] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    authFetch("/api/checkout-options")
      .then(async (r) => {
        const d = await r.json();
        if (!r.ok) throw new Error(d.message);
        const payList = d.payment_methods || [];
        const shipList = d.shipping_methods || [];
        setPayments(payList);
        setShipping(shipList);
        if (payList.length) setSelectedPaymentId(payList[0].id);
        if (shipList.length) setSelectedShippingId(shipList[0].id);
      })
      .catch((e) => setError(e.message || "Opsi checkout gagal dimuat."));
  }, [authFetch]);

  useEffect(() => {
    return () => {
      if (proofPreview) URL.revokeObjectURL(proofPreview);
    };
  }, [proofPreview]);

  const activeShipping = useMemo(
    () => shipping.find((s) => s.id === selectedShippingId) || null,
    [shipping, selectedShippingId],
  );
  const shippingCost = Number(activeShipping?.ongkir || 0);
  const grandTotal = totalPrice + shippingCost;

  if (!cartItems.length && step === "form") {
    return <Navigate to="/produk" replace />;
  }

  const handleCreateOrder = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = Object.fromEntries(new FormData(event.currentTarget));
    try {
      const r = await authFetch("/api/orders", {
        method: "POST",
        body: JSON.stringify({
          items: cartItems.map((item) => ({
            product_id: item.id,
            qty: item.quantity,
          })),
          payment_method_id: form.payment_method_id,
          shipping_method_id: form.shipping_method_id,
          nama_penerima: form.nama_penerima,
          no_hp_penerima: form.no_hp_penerima,
          alamat_pengiriman: form.alamat_pengiriman,
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.message || "Pesanan gagal dibuat.");
      setInvoice(d.invoice);
      setPaymentMethod(
        d.payment_method ||
          payments.find((p) => p.id === form.payment_method_id) ||
          null,
      );
      clearCart();
      setStep("payment");
    } catch (e) {
      setError(e.message || "Pesanan gagal dibuat.");
    } finally {
      setBusy(false);
    }
  };

  const handleSelectProof = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (proofPreview) URL.revokeObjectURL(proofPreview);
    setProofFile(file);
    setProofPreview(URL.createObjectURL(file));
    setError("");
  };

  const handleUploadProof = async (event) => {
    event.preventDefault();
    if (!proofFile || !invoice?.id) {
      setError("Silakan pilih foto bukti pembayaran terlebih dahulu.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const formData = new FormData();
      formData.append("proof", proofFile);
      const r = await authFetch(`/api/orders/${invoice.id}/payment-proof`, {
        method: "POST",
        body: formData,
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.message || "Bukti pembayaran gagal diunggah.");
      setInvoice(d.invoice);
      setStep("invoice");
    } catch (e) {
      setError(e.message || "Bukti pembayaran gagal diunggah.");
    } finally {
      setBusy(false);
    }
  };

  const isQris =
    paymentMethod?.tipe === "qris" ||
    String(
      paymentMethod?.nama_metode || invoice?.nama_pembayaran_snapshot || "",
    )
      .toLowerCase()
      .includes("qris");

  return (
    <main className="checkout-page">
      <header className="checkout-header">
        <Link to="/produk" className="checkout-back">
          <ArrowLeft size={17} /> Kembali ke produk
        </Link>
        <Link to="/dashboard" className="checkout-brand">
          <img
            className="checkout-brand-logo"
            src="/rijema-logo-light.png"
            alt="Rijema Dira"
          />
        </Link>
      </header>

      {/* STEP INDICATOR */}
      <div className="checkout-steps">
        <span className={step === "form" ? "active" : "done"}>
          1. Pengiriman
        </span>
        <span className={step === "payment" ? "active" : step === "invoice" ? "done" : ""}>
          2. Pembayaran & Bukti
        </span>
        <span className={step === "invoice" ? "active" : ""}>
          3. Invoice
        </span>
      </div>

      {/* STEP 1: FORM PENGIRIMAN */}
      {step === "form" && (
        <div className="checkout-content">
          <section className="checkout-form-section">
            <span className="checkout-eyebrow">RIJEMA DIRA</span>
            <h1>Selesaikan Pesanan</h1>
            <form className="checkout-form" onSubmit={handleCreateOrder}>
              <h2>Informasi Pengiriman</h2>
              <label>
                Nama penerima
                <input
                  name="nama_penerima"
                  required
                  defaultValue={profile?.nama_lengkap || ""}
                />
              </label>
              <label>
                Nomor telepon
                <input
                  name="no_hp_penerima"
                  required
                  defaultValue={profile?.no_hp || ""}
                />
              </label>
              <label>
                Alamat lengkap
                <textarea
                  name="alamat_pengiriman"
                  rows="3"
                  required
                  defaultValue={profile?.alamat || ""}
                />
              </label>
              <label>
                Metode Pembayaran
                <select
                  name="payment_method_id"
                  required
                  value={selectedPaymentId}
                  onChange={(e) => setSelectedPaymentId(e.target.value)}
                >
                  {payments.length ? (
                    payments.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.nama_metode}
                      </option>
                    ))
                  ) : (
                    <option value="" disabled>
                      Opsi pembayaran belum tersedia
                    </option>
                  )}
                </select>
              </label>
              <label>
                Metode Pengiriman
                <select
                  name="shipping_method_id"
                  required
                  value={selectedShippingId}
                  onChange={(e) => setSelectedShippingId(e.target.value)}
                >
                  {shipping.length ? (
                    shipping.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.nama_kurir} ({s.estimasi_hari}) · {money(s.ongkir)}
                      </option>
                    ))
                  ) : (
                    <option value="" disabled>
                      Opsi pengiriman belum tersedia
                    </option>
                  )}
                </select>
              </label>

              {error && (
                <p className="checkout-error" role="alert">
                  {error}
                </p>
              )}

              <button
                className="checkout-submit"
                disabled={busy || !payments.length || !shipping.length}
              >
                {busy
                  ? "Menyiapkan pembayaran…"
                  : `Lanjut ke Pembayaran · ${money(grandTotal)}`}
              </button>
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
                      {item.quantity} × {money(item.price)}
                    </p>
                  </div>
                  <strong>{money(item.price * item.quantity)}</strong>
                </article>
              ))}
            </div>
            <div className="checkout-subtotal-row">
              <span>Subtotal produk</span>
              <span>{money(totalPrice)}</span>
            </div>
            <div className="checkout-subtotal-row">
              <span>Ongkos kirim</span>
              <span>{money(shippingCost)}</span>
            </div>
            <div className="checkout-total">
              <span>Total Bayar</span>
              <strong>{money(grandTotal)}</strong>
            </div>
          </aside>
        </div>
      )}

      {/* STEP 2: SESI PEMBAYARAN & UPLOAD BUKTI */}
      {step === "payment" && invoice && (
        <section className="payment-session-wrap">
          <div className="payment-card">
            <div className="payment-card-head">
              <div>
                <span className="checkout-eyebrow">SESI PEMBAYARAN</span>
                <h1>Selesaikan Pembayaran</h1>
                <p className="payment-inv-code">
                  Nomor Pesanan: <strong>{invoice.nomor_invoice}</strong>
                </p>
              </div>
              <div className="payment-total-pill">
                <span>Total yang harus dibayar</span>
                <strong>{money(invoice.total_bayar)}</strong>
              </div>
            </div>

            <div className="payment-grid">
              <div className="payment-instruction-box">
                <div className="payment-method-title">
                  {isQris ? <QrCode size={18} /> : <CreditCard size={18} />}
                  <h3>
                    {paymentMethod?.nama_metode ||
                      invoice.nama_pembayaran_snapshot}
                  </h3>
                </div>

                {isQris ? (
                  <div className="qris-frame">
                    <p className="qris-hint">
                      Scan kode QRIS di bawah ini menggunakan aplikasi e-wallet
                      atau mobile banking Anda sesuai nominal tepat{" "}
                      <strong>{money(invoice.total_bayar)}</strong>.
                    </p>
                    <img
                      src={resolveQrisUrl(paymentMethod)}
                      alt="QRIS Pembayaran Rijema Dira"
                      className="qris-image"
                    />
                    {paymentMethod?.atas_nama && (
                      <small>Atas nama: {paymentMethod.atas_nama}</small>
                    )}
                  </div>
                ) : (
                  <div className="bank-transfer-box">
                    <p>Silakan transfer tepat sebesar total tagihan ke rekening:</p>
                    <div className="bank-detail-row">
                      <span>Metode</span>
                      <strong>{paymentMethod?.nama_metode}</strong>
                    </div>
                    {paymentMethod?.nomor_tujuan && (
                      <div className="bank-detail-row">
                        <span>Nomor Rekening</span>
                        <strong>{paymentMethod.nomor_tujuan}</strong>
                      </div>
                    )}
                    {paymentMethod?.atas_nama && (
                      <div className="bank-detail-row">
                        <span>Atas Nama</span>
                        <strong>{paymentMethod.atas_nama}</strong>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <form className="proof-upload-box" onSubmit={handleUploadProof}>
                <h3>
                  <Upload size={17} /> Unggah Bukti Pembayaran
                </h3>
                <p className="proof-subtitle">
                  Setelah berhasil membayar, unggah tangkapan layar / foto struk
                  pembayaran agar penjual dapat segera memverifikasi pesanan
                  Anda.
                </p>

                <label className="proof-dropzone">
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={handleSelectProof}
                  />
                  {proofPreview ? (
                    <img
                      src={proofPreview}
                      alt="Pratinjau bukti pembayaran"
                      className="proof-preview-img"
                    />
                  ) : (
                    <div className="proof-placeholder">
                      <Upload size={26} />
                      <strong>Pilih foto bukti pembayaran</strong>
                      <span>Format JPG, PNG, atau WEBP (maks. 5 MB)</span>
                    </div>
                  )}
                </label>

                {proofFile && (
                  <p className="proof-filename">File dipilih: {proofFile.name}</p>
                )}

                {error && (
                  <p className="checkout-error" role="alert">
                    {error}
                  </p>
                )}

                <button
                  type="submit"
                  className="checkout-submit"
                  disabled={busy || !proofFile}
                >
                  {busy
                    ? "Mengunggah bukti pembayaran…"
                    : "Kirim Bukti Pembayaran & Lihat Invoice"}
                </button>
              </form>
            </div>
          </div>
        </section>
      )}

      {/* STEP 3: INVOICE RAPI & CANTIK */}
      {step === "invoice" && invoice && (
        <section className="invoice-wrap">
          <article className="invoice-card">
            <div className="invoice-banner">
              <div>
                <span className="invoice-eyebrow">BUKTI PEMESANAN RESMI</span>
                <h1>{invoice.nomor_invoice}</h1>
                <p className="invoice-date">{formatDate(invoice.created_at)}</p>
              </div>
              <div className="invoice-status-badge">
                <Clock size={15} />
                <span>Menunggu Konfirmasi Penjual</span>
              </div>
            </div>

            <div className="invoice-success-note">
              <CheckCircle2 size={18} />
              <span>
                Terima kasih! Bukti pembayaran Anda telah diterima dan sedang
                menunggu verifikasi dari penjual Rijema Dira.
              </span>
            </div>

            <div className="invoice-meta-grid">
              <div>
                <span>Penerima</span>
                <strong>{invoice.nama_penerima}</strong>
                <p>{invoice.no_hp_penerima}</p>
              </div>
              <div>
                <span>Alamat Pengiriman</span>
                <strong>{invoice.nama_kurir_snapshot}</strong>
                <p>{invoice.alamat_pengiriman}</p>
              </div>
              <div>
                <span>Metode Pembayaran</span>
                <strong>{invoice.nama_pembayaran_snapshot}</strong>
                <p>Status: Menunggu Konfirmasi Penjual</p>
              </div>
            </div>

            <div className="invoice-table-wrap">
              <table className="invoice-table">
                <thead>
                  <tr>
                    <th>Produk</th>
                    <th>Qty</th>
                    <th>Harga Satuan</th>
                    <th>Subtotal</th>
                  </tr>
                </thead>
                <tbody>
                  {(invoice.items || []).map((item, idx) => (
                    <tr key={item.id || idx}>
                      <td>{item.nama_produk_snapshot}</td>
                      <td>{item.qty}</td>
                      <td>{money(item.harga_satuan)}</td>
                      <td>
                        <strong>{money(item.subtotal)}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="invoice-bottom">
              <div className="invoice-proof-thumb">
                <span>Bukti Pembayaran Terunggah</span>
                {invoice.bukti_pembayaran_url ? (
                  <a
                    href={invoice.bukti_pembayaran_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <img
                      src={invoice.bukti_pembayaran_url}
                      alt="Bukti pembayaran"
                    />
                    <small>Klik untuk melihat ukuran penuh</small>
                  </a>
                ) : (
                  <p>Tersimpan di sistem</p>
                )}
              </div>

              <div className="invoice-totals">
                <div>
                  <span>Subtotal Produk</span>
                  <span>{money(invoice.subtotal_produk)}</span>
                </div>
                <div>
                  <span>Ongkos Kirim ({invoice.nama_kurir_snapshot})</span>
                  <span>{money(invoice.ongkir)}</span>
                </div>
                <div className="invoice-grand-total">
                  <span>Total Dibayar</span>
                  <strong>{money(invoice.total_bayar)}</strong>
                </div>
              </div>
            </div>

            <div className="invoice-actions">
              <button
                type="button"
                className="invoice-print-btn"
                onClick={() => window.print()}
              >
                <Printer size={16} /> Cetak / Simpan PDF
              </button>
              <button
                type="button"
                className="checkout-submit invoice-done-btn"
                onClick={() => navigate("/dashboard")}
              >
                Ke Dashboard
              </button>
            </div>
          </article>
        </section>
      )}
    </main>
  );
}
