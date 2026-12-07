import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  Check,
  CheckCircle2,
  ExternalLink,
  Eye,
  Package,
  PackageCheck,
  Printer,
  Truck,
  X,
  XCircle,
} from "lucide-react";
import NavbarTools from "../components/NavbarTools";
import { useAuth } from "../context/AuthContext";
import "../styles/Profile.css";

const money = (n) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(n || 0);

const formatDate = (value) =>
  value
    ? new Intl.DateTimeFormat("id-ID", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(value))
    : "-";

const shippingLabels = {
  menunggu_konfirmasi: "Menunggu Konfirmasi",
  proses: "Sedang Dikemas",
  terkirim: "Sedang Dikirim",
  selesai: "Selesai",
  dibatalkan: "Dibatalkan",
};

const paymentLabels = {
  menunggu_pembayaran: "Menunggu Pembayaran",
  menunggu_verifikasi: "Menunggu Konfirmasi Penjual",
  berhasil: "Pembayaran Berhasil",
  ditolak: "Pembayaran Ditolak",
  gagal: "Pembayaran Gagal",
};

const trackingSteps = [
  { status: "menunggu_konfirmasi", title: "Pesanan Dibuat & Menunggu Konfirmasi", description: "Pesanan sedang dicek oleh Admin", Icon: Check },
  { status: "proses", title: "Disetujui & Sedang Dikemas", description: "Admin telah menyetujui pesanan dan sedang menyiapkan paket", Icon: Package },
  { status: "terkirim", title: "Barang Sedang Dikirim", description: "Paket sedang dalam perjalanan", Icon: Truck },
  { status: "selesai", title: "Pesanan Selesai", description: "Barang telah diterima oleh pembeli", Icon: PackageCheck },
];

export default function Profile() {
  const { profile, authFetch, updateProfile, notifications, markAsRead, markAllAsRead } = useAuth();
  const isAdmin = profile?.role === "admin";
  const [orders, setOrders] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [tab, setTab] = useState(isAdmin ? "orders" : "account");
  const [invoice, setInvoice] = useState(null);
  const [trackingId, setTrackingId] = useState(null);
  const [message, setMessage] = useState("");
  const [modalBusy, setModalBusy] = useState(false);
  const [modalFeedback, setModalFeedback] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [resiInput, setResiInput] = useState("");
  const [params] = useSearchParams();

  const refresh = useCallback(async () => {
    const r = await authFetch("/api/orders");
    if (r.ok) {
      setOrders((await r.json()).orders || []);
    }
  }, [authFetch]);

  useEffect(() => {
    if (params.get("tab") === "notifications") setTab("notifications");
    refresh();
    if (isAdmin) {
      authFetch("/api/reviews")
        .then((r) => r.json())
        .then((d) => setReviews(d.reviews || []))
        .catch(() => {});
    }
  }, [authFetch, isAdmin, params, refresh]);

  useEffect(() => {
    if (!invoice) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") setInvoice(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [invoice]);

  const action = async (id, endpoint, body, closeModal = false) => {
    setModalBusy(true);
    setModalFeedback("");
    try {
      const r = await authFetch(`/api/orders/${id}/${endpoint}`, {
        method: endpoint === "reviews" ? "POST" : "PATCH",
        body: body ? JSON.stringify(body) : undefined,
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        const errText = d.message || "Permintaan gagal.";
        setMessage(errText);
        setModalFeedback(errText);
        return;
      }
      setMessage("Berhasil diperbarui.");
      await refresh();
      if (closeModal) {
        setInvoice(null);
      } else if (invoice?.id === id) {
        const invRes = await authFetch(`/api/orders/${id}/invoice`);
        if (invRes.ok) setInvoice((await invRes.json()).invoice);
      }
    } finally {
      setModalBusy(false);
    }
  };

  const showInvoice = async (order) => {
    setRejectReason("");
    setResiInput(order.nomor_resi || "");
    setModalFeedback("");
    setInvoice(order);
    try {
      const r = await authFetch(`/api/orders/${order.id}/invoice`);
      if (r.ok) setInvoice((await r.json()).invoice);
    } catch {
      /* keep order snapshot */
    }
  };

  const renderTracking = (order) => {
    if (order.status_pengiriman === "dibatalkan") {
      return (
        <div className="tracking-cancelled">
          <XCircle />
          <div>
            <strong>Pesanan Dibatalkan</strong>
            <p>{order.alasan_penolakan || "Pesanan ini telah dibatalkan."}</p>
          </div>
        </div>
      );
    }
    const current = trackingSteps.findIndex((step) => step.status === order.status_pengiriman);
    return (
      <div className="tracking-timeline" aria-label="Pelacakan pesanan">
        {trackingSteps.map((step, index) => {
          const Icon = step.Icon;
          const active = current >= index;
          return (
            <div
              className={`tracking-step ${active ? "is-active" : ""} ${current === index ? "is-current" : ""}`}
              key={step.status}
            >
              <span className="tracking-icon">
                <Icon size={17} />
              </span>
              <div>
                <strong>{step.title}</strong>
                <p>
                  {step.status === "terkirim"
                    ? `Paket dalam perjalanan melalui ${order.nama_kurir_snapshot || "kurir"}.`
                    : step.description}
                </p>
                {step.status === "terkirim" && order.nomor_resi && (
                  <span className="tracking-resi">No. Resi: {order.nomor_resi}</span>
                )}
                {current === index && (
                  <time>{new Date(index === 0 ? order.created_at : order.updated_at || order.created_at).toLocaleString("id-ID")}</time>
                )}
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div className="profile-page">
      <header className="profile-navbar">
        <Link to="/dashboard" className="products-brand">
          <img className="products-logo" src="/rijema-logo-light.png" alt="Rijema Dira" />
        </Link>
        <nav className="products-nav-links">
          <Link to="/dashboard">Beranda</Link>
          <Link to="/produk">Produk</Link>
        </nav>
        <NavbarTools />
      </header>

      <main className="profile-content">
        <Link to="/dashboard" className="profile-back">
          <ArrowLeft size={16} /> Kembali
        </Link>

        <section className="profile-welcome">
          <div>
            <span className="profile-eyebrow">AKUN RIJEMA DIRA</span>
            <h1>{isAdmin ? "Panel Admin" : "Profil Saya"}</h1>
            <p>
              {profile?.nama_lengkap} · {profile?.email}
            </p>
          </div>
        </section>

        <nav className="profile-tabs">
          {(isAdmin ? ["orders", "reviews", "notifications", "account"] : ["account", "orders", "notifications"]).map((t) => (
            <button className={tab === t ? "active" : ""} key={t} onClick={() => setTab(t)}>
              {{
                account: "Profil Saya",
                orders: isAdmin ? "Kelola Pesanan" : "Pesanan & Invoice",
                reviews: "Ulasan Pembeli",
                notifications: "Notifikasi",
              }[t]}
            </button>
          ))}
        </nav>

        {tab === "account" && (
          <section className="profile-orders">
            <h2>{isAdmin ? "Profil Admin" : "Profil Saya"}</h2>
            <form
              className="profile-form"
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await updateProfile(Object.fromEntries(new FormData(e.currentTarget)));
                  setMessage("Profil tersimpan.");
                } catch (err) {
                  setMessage(err.message);
                }
              }}
            >
              <label>
                Nama lengkap
                <input name="nama_lengkap" defaultValue={profile?.nama_lengkap || ""} />
              </label>
              <label>
                Email
                <input value={profile?.email || ""} readOnly />
              </label>
              <label>
                Nomor HP
                <input name="no_hp" defaultValue={profile?.no_hp || ""} />
              </label>
              <label>
                Alamat
                <textarea name="alamat" defaultValue={profile?.alamat || ""} />
              </label>
              <label>
                Jenis kulit
                <input name="jenis_kulit" defaultValue={profile?.jenis_kulit || ""} />
              </label>
              <button className="redeem-points">Simpan Profil</button>
              <span>{message}</span>
            </form>
          </section>
        )}

        {tab === "orders" && (
          <section className="profile-orders">
            <h2>{isAdmin ? "Kelola Pesanan Masuk" : "Pesanan & Invoice Saya"}</h2>
            {message && <p className="profile-feedback-banner">{message}</p>}
            {orders.map((o) => {
              const needsVerify = isAdmin && o.status_pembayaran === "menunggu_verifikasi";
              return (
                <article className="profile-order" key={o.id}>
                  <div className="profile-order-heading">
                    <div>
                      <span>{o.nomor_invoice}</span>
                      <small>
                        <span className={`order-status-pill status-${o.status_pengiriman}`}>
                          {shippingLabels[o.status_pengiriman] || "Status diperbarui"}
                        </span>{" "}
                        · {paymentLabels[o.status_pembayaran] || o.status_pembayaran}
                      </small>
                    </div>
                    <strong>{money(o.total_bayar)}</strong>
                  </div>
                  {o.buyer && (
                    <p className="profile-order-buyer">
                      {o.buyer.nama_lengkap} · {o.buyer.email}
                    </p>
                  )}
                  <div className="profile-order-products">
                    {o.items?.map((i, n) => (
                      <span key={n}>
                        {i.nama_produk_snapshot} × {i.qty}
                      </span>
                    ))}
                  </div>
                  <div className="profile-order-action">
                    <button onClick={() => showInvoice(o)} type="button">
                      <Eye size={14} />{" "}
                      {needsVerify ? "Cek Bukti & Setujui" : "Lihat Invoice & Bukti"}
                    </button>

                    {profile?.role === "pembeli" && (
                      <button
                        onClick={() => setTrackingId(trackingId === o.id ? null : o.id)}
                        type="button"
                      >
                        {trackingId === o.id ? "Tutup Pelacakan" : "Lacak Pesanan"}
                      </button>
                    )}

                    {isAdmin && o.status_pengiriman === "proses" && (
                      <button onClick={() => showInvoice(o)} type="button">
                        <Truck size={14} /> Kirim Barang
                      </button>
                    )}

                    {profile?.role === "pembeli" && o.status_pengiriman === "terkirim" && (
                      <button onClick={() => action(o.id, "deliver")} type="button">
                        Barang Telah Sampai
                      </button>
                    )}

                    {profile?.role === "pembeli" && o.status_pengiriman === "selesai" && (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          const f = Object.fromEntries(new FormData(e.currentTarget));
                          action(o.id, "reviews", {
                            product_id: f.product_id,
                            rating: f.rating,
                            ulasan: f.ulasan,
                          });
                        }}
                      >
                        <select name="product_id">
                          {o.items?.map((i, n) => (
                            <option key={n} value={i.product_id}>
                              {i.nama_produk_snapshot}
                            </option>
                          ))}
                        </select>
                        <select name="rating">
                          {[5, 4, 3, 2, 1].map((n) => (
                            <option key={n}>{n}</option>
                          ))}
                        </select>
                        <input name="ulasan" placeholder="Ulasan" required />
                        <button>Beri Rating & Ulasan</button>
                      </form>
                    )}
                  </div>
                  {trackingId === o.id && <div className="tracking-panel">{renderTracking(o)}</div>}
                </article>
              );
            })}
            {!orders.length && (
              <div className="profile-empty">Belum ada pesanan masuk saat ini.</div>
            )}
          </section>
        )}

        {tab === "reviews" && (
          <section className="profile-orders">
            <h2>Ulasan Pembeli</h2>
            {reviews.map((r) => (
              <article className="profile-order" key={r.id}>
                ★ {r.rating}/5 — {r.ulasan}
              </article>
            ))}
          </section>
        )}

        {tab === "notifications" && (
          <section className="profile-orders">
            <h2>Notifikasi</h2>
            <button className="redeem-points" onClick={markAllAsRead}>
              Tandai semua dibaca
            </button>
            {notifications.map((n) => (
              <article className="profile-order" key={n.id} onClick={() => markAsRead(n.id)}>
                <b>{n.judul}</b>
                <p>{n.pesan}</p>
                <small>{n.created_at}</small>
              </article>
            ))}
          </section>
        )}
      </main>

      {/* POP-UP DETAIL INVOICE & FOTO BUKTI PEMBAYARAN */}
      {invoice && (
        <div
          aria-modal="true"
          className="profile-modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setInvoice(null);
          }}
          role="dialog"
        >
          <section className="profile-modal profile-verify-modal">
            <header className="verify-modal-header">
              <div>
                <span className="profile-eyebrow">DETAIL INVOICE & BUKTI PEMBAYARAN</span>
                <h2>{invoice.nomor_invoice}</h2>
                <small className="verify-modal-date">{formatDate(invoice.created_at)}</small>
              </div>
              <div className="verify-modal-statuses">
                <span className={`verify-pill pay-${invoice.status_pembayaran}`}>
                  {paymentLabels[invoice.status_pembayaran] || invoice.status_pembayaran}
                </span>
                <span className="verify-pill">
                  {shippingLabels[invoice.status_pengiriman] || invoice.status_pengiriman}
                </span>
                <button
                  aria-label="Tutup pop-up"
                  className="verify-close-icon"
                  onClick={() => setInvoice(null)}
                  type="button"
                >
                  <X size={18} />
                </button>
              </div>
            </header>

            <div className="verify-modal-grid">
              <div className="verify-invoice-box">
                <h3>Rincian Pembayaran & Pengiriman</h3>
                <dl className="verify-facts">
                  <div><dt>Penerima</dt><dd>{invoice.nama_penerima}</dd></div>
                  <div><dt>No. HP</dt><dd>{invoice.no_hp_penerima || invoice.buyer?.no_hp || "-"}</dd></div>
                  <div><dt>Email</dt><dd>{invoice.buyer?.email || "-"}</dd></div>
                  <div><dt>Alamat</dt><dd>{invoice.alamat_pengiriman}</dd></div>
                  <div><dt>Kurir</dt><dd>{invoice.nama_kurir_snapshot}</dd></div>
                  <div><dt>Metode Bayar</dt><dd>{invoice.nama_pembayaran_snapshot}</dd></div>
                  {invoice.nomor_resi && <div><dt>No. Resi</dt><dd>{invoice.nomor_resi}</dd></div>}
                </dl>

                <div className="verify-items">
                  <h4>Produk Dipesan</h4>
                  {(invoice.items || []).map((i, n) => (
                    <div className="verify-item-row" key={n}>
                      <span>{i.nama_produk_snapshot} × {i.qty}</span>
                      <strong>{money(i.subtotal)}</strong>
                    </div>
                  ))}
                </div>

                <div className="verify-totals">
                  <div><span>Subtotal Produk</span><span>{money(invoice.subtotal_produk)}</span></div>
                  <div><span>Ongkos Kirim</span><span>{money(invoice.ongkir)}</span></div>
                  <div className="verify-grand-total">
                    <span>Total Bayar</span>
                    <strong>{money(invoice.total_bayar)}</strong>
                  </div>
                </div>
              </div>

              <div className="verify-proof-box">
                <h3>Foto Bukti Pembayaran Pembeli</h3>
                {invoice.bukti_pembayaran_url ? (
                  <div className="verify-proof-viewer">
                    <a href={invoice.bukti_pembayaran_url} rel="noreferrer" target="_blank">
                      <img src={invoice.bukti_pembayaran_url} alt={`Bukti bayar ${invoice.nomor_invoice}`} />
                    </a>
                    <a
                      className="verify-proof-link"
                      href={invoice.bukti_pembayaran_url}
                      rel="noreferrer"
                      target="_blank"
                    >
                      <ExternalLink size={14} /> Buka foto ukuran penuh
                    </a>
                  </div>
                ) : (
                  <div className="verify-proof-empty">
                    <p>Pembeli belum mengunggah foto bukti pembayaran.</p>
                  </div>
                )}

                {invoice.alasan_penolakan && (
                  <p className="verify-reject-note">
                    Alasan penolakan: {invoice.alasan_penolakan}
                  </p>
                )}
              </div>
            </div>

            {modalFeedback && <p className="verify-feedback" role="alert">{modalFeedback}</p>}

            <footer className="verify-modal-footer">
              {isAdmin && invoice.status_pembayaran === "menunggu_verifikasi" && (
                <div className="verify-admin-actions">
                  <input
                    className="verify-input"
                    onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="Alasan penolakan (opsional jika ditolak)"
                    type="text"
                    value={rejectReason}
                  />
                  <button
                    className="verify-btn-reject"
                    disabled={modalBusy}
                    onClick={() =>
                      action(invoice.id, "reject", { alasan_penolakan: rejectReason }, true)
                    }
                    type="button"
                  >
                    <XCircle size={15} /> Tolak Bukti
                  </button>
                  <button
                    className="verify-btn-approve"
                    disabled={modalBusy}
                    onClick={() => action(invoice.id, "approve", null, true)}
                    type="button"
                  >
                    <CheckCircle2 size={15} /> {modalBusy ? "Memproses…" : "Setujui & Kemas"}
                  </button>
                </div>
              )}

              {isAdmin && invoice.status_pengiriman === "proses" && (
                <div className="verify-admin-actions">
                  <input
                    className="verify-input"
                    onChange={(e) => setResiInput(e.target.value)}
                    placeholder="Masukkan nomor resi (opsional)"
                    type="text"
                    value={resiInput}
                  />
                  <button
                    className="verify-btn-approve"
                    disabled={modalBusy}
                    onClick={() =>
                      action(
                        invoice.id,
                        "ship",
                        resiInput.trim() ? { nomor_resi: resiInput.trim() } : {},
                        true,
                      )
                    }
                    type="button"
                  >
                    <Truck size={15} /> {modalBusy ? "Memproses…" : "Kirim Barang"}
                  </button>
                </div>
              )}

              <div className="verify-utility-actions">
                <button className="verify-btn-secondary" onClick={() => window.print()} type="button">
                  <Printer size={14} /> Cetak Invoice
                </button>
                <button className="verify-btn-secondary" onClick={() => setInvoice(null)} type="button">
                  Tutup
                </button>
              </div>
            </footer>
          </section>
        </div>
      )}
    </div>
  );
}
