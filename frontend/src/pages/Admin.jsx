import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CheckCircle2, ExternalLink, Eye, PackageCheck, X, XCircle } from "lucide-react";
import { useCart } from "../context/CartContext";
import { useAuth } from "../context/AuthContext";
import fallbackProducts from "../../../backend/shared/products.json";
import "../styles/admin.css";

const money = (value) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(Number(value) || 0);

const date = (value) =>
  value
    ? new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value))
    : "Tanggal tidak tersedia";

const PAYMENT_STATUS_LABEL = {
  menunggu_pembayaran: "Menunggu Pembayaran",
  menunggu_verifikasi: "Menunggu Konfirmasi Penjual",
  berhasil: "Pembayaran Disetujui",
  ditolak: "Pembayaran Ditolak",
  gagal: "Gagal",
};

const SHIPPING_STATUS_LABEL = {
  menunggu_konfirmasi: "Menunggu Konfirmasi",
  proses: "Sedang Dikemas",
  terkirim: "Dikirim",
  selesai: "Selesai",
  dibatalkan: "Dibatalkan",
};

const normalizeApiOrder = (inv) => ({
  id: inv.nomor_invoice || inv.id,
  dbId: inv.id,
  isRemote: true,
  name: inv.nama_penerima || inv.buyer?.nama_lengkap || "Pembeli",
  phone: inv.no_hp_penerima || inv.buyer?.no_hp || "",
  email: inv.buyer?.email || "",
  createdAt: inv.created_at,
  subtotal: Number(inv.subtotal_produk || 0),
  shippingCost: Number(inv.ongkir || 0),
  total: Number(inv.total_bayar || 0),
  payment: inv.nama_pembayaran_snapshot || "",
  courierName: inv.nama_kurir_snapshot || "",
  trackingNumber: inv.nomor_resi || "",
  address: inv.alamat_pengiriman || "",
  paymentStatus: inv.status_pembayaran || "",
  shippingStatus: inv.status_pengiriman || "",
  rejectionReason: inv.alasan_penolakan || "",
  status: PAYMENT_STATUS_LABEL[inv.status_pembayaran] || inv.status_pengiriman || "Menunggu",
  proofUrl: inv.bukti_pembayaran_url || "",
  items: (inv.items || []).map((item) => ({
    id: item.id,
    name: item.nama_produk_snapshot,
    quantity: item.qty,
    price: Number(item.harga_satuan || 0),
    subtotal: Number(item.subtotal || (Number(item.harga_satuan || 0) * Number(item.qty || 0))),
  })),
});

const navigation = [
  ["overview", "Ringkasan"],
  ["orders", "Pesanan"],
  ["customers", "Pelanggan"],
  ["products", "Produk"],
];

function Admin() {
  const navigate = useNavigate();
  const { orders: localOrders, updateOrder } = useCart();
  const { token, profile, authFetch, logout } = useAuth();
  const [remoteOrders, setRemoteOrders] = useState([]);
  const [products, setProducts] = useState(fallbackProducts);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState("");
  const [section, setSection] = useState("overview");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("Semua status");
  const [selectedOrderId, setSelectedOrderId] = useState("");
  const [reviewOrderId, setReviewOrderId] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [trackingInput, setTrackingInput] = useState("");

  const isAdmin = Boolean(token && profile?.role === "admin");

  const loadOrders = useCallback(async () => {
    if (!token) return;
    try {
      const r = await authFetch("/api/orders");
      if (r.ok) {
        const d = await r.json();
        setRemoteOrders((d.orders || []).map(normalizeApiOrder));
      }
    } catch {
      /* keep fallback */
    }
  }, [token, authFetch]);

  useEffect(() => {
    loadOrders();
    fetch("/api/products")
      .then(async (r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.products?.length) {
          setProducts(
            d.products.map((p) => ({
              id: p.id,
              name: p.nama_produk,
              category: p.kategori,
              price: Number(p.harga || 0),
              description: p.deskripsi || "",
              image: p.gambar_url || "/product-placeholder.svg",
              skin: Array.isArray(p.target_keluhan) ? p.target_keluhan.join(", ") : "",
            })),
          );
        }
      })
      .catch(() => {});
  }, [loadOrders]);

  const orders = token ? remoteOrders : localOrders;

  useEffect(() => {
    if (!selectedOrderId && orders.length) {
      setSelectedOrderId(orders[0].id);
    }
  }, [orders, selectedOrderId]);

  const sortedOrders = useMemo(
    () => [...orders].sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt)),
    [orders],
  );
  const selectedOrder = sortedOrders.find((order) => order.id === selectedOrderId);
  const reviewOrder = sortedOrders.find((order) => order.id === reviewOrderId);

  useEffect(() => {
    if (!reviewOrderId) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") setReviewOrderId("");
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [reviewOrderId]);

  const openVerificationModal = (order) => {
    setSelectedOrderId(order.id);
    setReviewOrderId(order.id);
    setRejectReason("");
    setTrackingInput(order.trackingNumber || "");
    setActionMsg("");
  };

  const handleRemoteAction = async (order, endpoint, body = null, closeAfter = false) => {
    setActionBusy(true);
    setActionMsg("");
    try {
      const r = await authFetch(`/api/orders/${order.dbId}/${endpoint}`, {
        method: "PATCH",
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.message || "Tindakan gagal.");
      setActionMsg("Status pesanan berhasil diperbarui.");
      await loadOrders();
      if (closeAfter) setReviewOrderId("");
    } catch (err) {
      setActionMsg(err.message || "Gagal memperbarui pesanan.");
    } finally {
      setActionBusy(false);
    }
  };

  const visibleOrders = sortedOrders.filter((order) => {
    const haystack = `${order.id} ${order.name} ${order.email}`.toLowerCase();
    return (
      haystack.includes(query.toLowerCase()) &&
      (status === "Semua status" || order.status === status)
    );
  });

  const customers = useMemo(() => {
    const byEmail = new Map();
    for (const order of orders) {
      const key = String(order.email || order.name || order.id).trim().toLowerCase();
      const customer = byEmail.get(key) || {
        name: order.name || "Nama tidak tersedia",
        email: order.email || "",
        orders: 0,
        total: 0,
        latest: order.createdAt,
      };
      customer.orders += 1;
      customer.total += Number(order.total) || 0;
      if (new Date(order.createdAt) > new Date(customer.latest)) customer.latest = order.createdAt;
      byEmail.set(key, customer);
    }
    return [...byEmail.values()].sort((a, b) => new Date(b.latest) - new Date(a.latest));
  }, [orders]);

  const visibleCustomers = customers.filter((customer) =>
    `${customer.name} ${customer.email}`.toLowerCase().includes(query.toLowerCase()),
  );
  const visibleProducts = products.filter((product) =>
    `${product.name} ${product.category}`.toLowerCase().includes(query.toLowerCase()),
  );
  const pendingVerificationCount = sortedOrders.filter(
    (order) => order.paymentStatus === "menunggu_verifikasi",
  ).length;

  const changeSection = (nextSection) => {
    setSection(nextSection);
    setQuery("");
    setStatus("Semua status");
  };

  const renderOrders = (compact = false) => (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th>Pesanan</th>
            <th>Pelanggan</th>
            <th>Tanggal</th>
            <th>Total</th>
            <th>Status</th>
            <th>Aksi</th>
          </tr>
        </thead>
        <tbody>
          {visibleOrders.map((order) => (
            <tr
              className={selectedOrderId === order.id ? "is-selected" : ""}
              key={order.id}
            >
              <td data-label="Pesanan"><strong>{order.id}</strong></td>
              <td data-label="Pelanggan">{order.name || "Nama tidak tersedia"}</td>
              <td data-label="Tanggal">{date(order.createdAt)}</td>
              <td data-label="Total">{money(order.total)}</td>
              <td data-label="Status"><span className="admin-status">{order.status || "Status tidak tersedia"}</span></td>
              <td data-label="Aksi">
                <div className="admin-row-actions">
                  <button
                    className="admin-row-action"
                    onClick={() => {
                      setSelectedOrderId(order.id);
                      if (compact) changeSection("orders");
                    }}
                    type="button"
                  >
                    {compact ? "Kelola" : "Detail"}
                  </button>
                  {order.isRemote && (
                    <button
                      className="admin-row-action admin-row-verify"
                      onClick={() => openVerificationModal(order)}
                      type="button"
                    >
                      <Eye size={13} />
                      {order.paymentStatus === "menunggu_verifikasi" ? "Cek Bukti" : "Invoice"}
                    </button>
                  )}
                </div>
              </td>
            </tr>
          ))}
          {!visibleOrders.length && (
            <tr><td className="admin-empty-row" colSpan="6">Belum ada pesanan yang cocok.</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className="admin-shell">
      <aside className="admin-sidebar">
        <Link className="admin-brand" to="/admin" onClick={() => changeSection("overview")}>
          <span className="admin-brand-mark">RD</span>
          <span><strong>Rijema Dira</strong><small>Admin toko</small></span>
        </Link>

        <p className="admin-nav-label">Pengelolaan</p>
        <nav aria-label="Navigasi admin" className="admin-nav">
          {navigation.map(([id, label]) => (
            <button
              aria-current={section === id ? "page" : undefined}
              className={section === id ? "active" : ""}
              key={id}
              onClick={() => changeSection(id)}
              type="button"
            >
              {label}
              {id === "orders" && orders.length > 0 && <span>{orders.length}</span>}
            </button>
          ))}
        </nav>

        <div className="admin-sidebar-note">
          <strong>{isAdmin ? profile?.nama_lengkap || "Admin Terhubung" : "Belum login admin"}</strong>
          <p>
            {isAdmin
              ? `Terhubung ke Supabase (${profile?.email || "role: admin"}).`
              : "Masuk dengan akun ber-role admin untuk memverifikasi bukti bayar."}
          </p>
        </div>
        {token ? (
          <button
            className="admin-store-link admin-logout-btn"
            onClick={() => {
              logout();
              navigate("/login-admin");
            }}
            type="button"
          >
            Keluar akun admin
          </button>
        ) : (
          <Link className="admin-store-link" to="/login-admin">Masuk sebagai admin</Link>
        )}
        <Link className="admin-store-link" to="/dashboard">Kembali ke halaman toko</Link>
      </aside>

      <main className="admin-main">
        <header className="admin-topbar">
          <div><span>Rijema Dira</span><strong>Ruang admin</strong></div>
          <label className="admin-search">
            <span className="sr-only">Cari {section === "products" ? "produk" : section === "customers" ? "pelanggan" : "pesanan"}</span>
            <input
              onChange={(event) => setQuery(event.target.value)}
              placeholder={section === "products" ? "Cari nama atau kategori produk" : section === "customers" ? "Cari nama atau email pelanggan" : "Cari nomor pesanan atau pelanggan"}
              value={query}
            />
          </label>
        </header>

        <div className="admin-content">
          {!isAdmin && (
            <div className="admin-local-notice" role="note">
              <strong>{token ? "Akses terbatas." : "Belum login admin."}</strong>{" "}
              {token
                ? "Akun yang sedang login bukan role admin. Login melalui halaman Masuk Admin dengan akun role admin di Supabase agar bisa menyetujui bukti pembayaran."
                : "Silakan masuk lewat halaman Masuk Admin untuk melihat pesanan dan bukti pembayaran dari Supabase."}
            </div>
          )}

          {section === "overview" && (
            <>
              <section className="admin-page-heading">
                <div><p className="admin-eyebrow">Rijema Dira / Admin</p><h1>Ringkasan toko</h1><p>Pantau pesanan masuk, verifikasi bukti pembayaran pembeli, dan katalog produk.</p></div>
              </section>
              <section aria-label="Ringkasan toko" className="admin-summary">
                <article><span>Total pesanan</span><strong>{orders.length}</strong><small>{pendingVerificationCount} menunggu konfirmasi bukti</small></article>
                <article><span>Pelanggan tercatat</span><strong>{customers.length}</strong><small>Dikelompokkan dari pesanan</small></article>
                <article><span>Produk katalog</span><strong>{products.length}</strong><small>Dari katalog toko</small></article>
              </section>
              <section className="admin-panel">
                <div className="admin-panel-heading"><div><h2>Pesanan terbaru</h2><p>Klik Cek Bukti untuk memeriksa invoice dan foto pembayaran sebelum menyetujui.</p></div><button className="admin-text-button" onClick={() => changeSection("orders")} type="button">Lihat semua pesanan</button></div>
                {renderOrders(true)}
              </section>
            </>
          )}

          {section === "orders" && (
            <>
              <section className="admin-page-heading">
                <div><p className="admin-eyebrow">Transaksi toko</p><h1>Pesanan</h1><p>Periksa detail invoice dan foto bukti bayar pembeli sebelum menyetujui dan mengemas pesanan.</p></div>
                <label className="admin-status-filter">Filter status
                  <select onChange={(event) => setStatus(event.target.value)} value={status}>
                    <option>Semua status</option>
                    {[...new Set(orders.map((order) => order.status).filter(Boolean))].map((item) => <option key={item}>{item}</option>)}
                  </select>
                </label>
              </section>
              <div className="admin-order-layout">
                <section className="admin-panel"><div className="admin-panel-heading"><div><h2>Daftar pesanan</h2><p>{visibleOrders.length} pesanan ditemukan.</p></div></div>{renderOrders()}</section>
                <aside className="admin-panel admin-order-detail">
                  <div className="admin-panel-heading"><div><h2>Detail pesanan</h2><p>{selectedOrder?.id || "Pilih pesanan dari daftar"}</p></div></div>
                  {selectedOrder ? (
                    <>
                      <dl className="admin-order-facts">
                        <div><dt>Penerima</dt><dd>{selectedOrder.name || "Nama tidak tersedia"}</dd></div>
                        <div><dt>No. HP</dt><dd>{selectedOrder.phone || "Tidak tersedia"}</dd></div>
                        <div><dt>Email</dt><dd>{selectedOrder.email || "Tidak tersedia"}</dd></div>
                        <div><dt>Tanggal</dt><dd>{date(selectedOrder.createdAt)}</dd></div>
                        <div><dt>Pembayaran</dt><dd>{selectedOrder.payment || "Tidak tersedia"}</dd></div>
                        <div><dt>Kurir</dt><dd>{selectedOrder.courierName || "Tidak tersedia"}</dd></div>
                        <div><dt>Nomor resi</dt><dd>{selectedOrder.trackingNumber || "Belum ada"}</dd></div>
                        <div><dt>Alamat</dt><dd>{selectedOrder.address || "Tidak tersedia"}</dd></div>
                      </dl>
                      <div className="admin-order-items"><h3>Produk</h3>{(selectedOrder.items || []).map((item) => <div key={item.id}><span>{item.name} × {item.quantity}</span><strong>{money(item.subtotal)}</strong></div>)}</div>
                      <div className="admin-order-total"><span>Total pesanan</span><strong>{money(selectedOrder.total)}</strong></div>

                      {actionMsg && !reviewOrder && <p className="admin-inline-note">{actionMsg}</p>}

                      {selectedOrder.isRemote ? (
                        <button
                          className="admin-primary-button"
                          onClick={() => openVerificationModal(selectedOrder)}
                          type="button"
                        >
                          {selectedOrder.paymentStatus === "menunggu_verifikasi"
                            ? "Cek Bukti Pembayaran & Setujui"
                            : "Lihat Pop-up Invoice & Bukti"}
                        </button>
                      ) : (
                        <>
                          {selectedOrder.status === "Dikemas" && <button className="admin-primary-button" onClick={() => updateOrder(selectedOrder.id, { status: "Dikirim" })} type="button">Tandai pesanan dikirim</button>}
                          {selectedOrder.status === "Dikirim" && <p className="admin-inline-note">Status dikirim tersimpan di browser ini.</p>}
                        </>
                      )}
                    </>
                  ) : <p className="admin-empty-state">Pilih pesanan dari daftar untuk melihat detail dan memeriksa bukti pembayaran.</p>}
                </aside>
              </div>
            </>
          )}

          {section === "customers" && (
            <>
              <section className="admin-page-heading"><div><p className="admin-eyebrow">Data dari checkout</p><h1>Pelanggan</h1><p>Daftar pelanggan yang pernah melakukan pemesanan.</p></div></section>
              <section className="admin-panel"><div className="admin-panel-heading"><div><h2>Pelanggan dari pesanan</h2><p>{visibleCustomers.length} pelanggan ditemukan.</p></div></div>
                <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Nama</th><th>Email</th><th>Jumlah pesanan</th><th>Total belanja</th><th>Pesanan terakhir</th></tr></thead><tbody>
                  {visibleCustomers.map((customer) => <tr key={customer.email || customer.name}><td data-label="Nama"><strong>{customer.name}</strong></td><td data-label="Email">{customer.email || "Tidak tersedia"}</td><td data-label="Jumlah pesanan">{customer.orders}</td><td data-label="Total belanja">{money(customer.total)}</td><td data-label="Pesanan terakhir">{date(customer.latest)}</td></tr>)}
                  {!visibleCustomers.length && <tr><td className="admin-empty-row" colSpan="5">Belum ada data pelanggan.</td></tr>}
                </tbody></table></div>
              </section>
            </>
          )}

          {section === "products" && (
            <>
              <section className="admin-page-heading"><div><p className="admin-eyebrow">Katalog toko</p><h1>Produk</h1><p>Daftar produk dari database Supabase.</p></div></section>
              <section aria-label="Katalog produk" className="admin-product-list">
                {visibleProducts.map((product) => (
                  <article className="admin-product" key={product.id}>
                    <img alt={product.name} height="96" loading="lazy" src={product.image} width="96" />
                    <div><span>{product.category}</span><h2>{product.name}</h2><p>{product.description}</p><small>{product.skin}</small></div>
                    <strong>{money(product.price)}</strong>
                  </article>
                ))}
                {!visibleProducts.length && <p className="admin-empty-state">Produk tidak ditemukan di katalog.</p>}
              </section>
            </>
          )}
        </div>
      </main>

      {/* POP-UP VERIFIKASI BUKTI PEMBAYARAN & INVOICE */}
      {reviewOrder && (
        <div
          aria-labelledby="verify-modal-title"
          aria-modal="true"
          className="admin-modal-backdrop"
          onClick={(event) => {
            if (event.target === event.currentTarget) setReviewOrderId("");
          }}
          role="dialog"
        >
          <div className="admin-modal">
            <header className="admin-modal-header">
              <div>
                <span className="admin-eyebrow">Verifikasi Pembayaran & Invoice</span>
                <h2 id="verify-modal-title">{reviewOrder.id}</h2>
                <p className="admin-modal-date">{date(reviewOrder.createdAt)}</p>
              </div>
              <div className="admin-modal-badges">
                <span className={`admin-badge pay-${reviewOrder.paymentStatus}`}>
                  {PAYMENT_STATUS_LABEL[reviewOrder.paymentStatus] || reviewOrder.paymentStatus}
                </span>
                <span className={`admin-badge ship-${reviewOrder.shippingStatus}`}>
                  {SHIPPING_STATUS_LABEL[reviewOrder.shippingStatus] || reviewOrder.shippingStatus}
                </span>
                <button
                  aria-label="Tutup pop-up"
                  className="admin-modal-close"
                  onClick={() => setReviewOrderId("")}
                  type="button"
                >
                  <X size={18} />
                </button>
              </div>
            </header>

            <div className="admin-modal-body">
              <section className="admin-modal-invoice">
                <h3>Detail Pembayaran & Invoice</h3>
                <dl className="admin-modal-facts">
                  <div><dt>Pembeli</dt><dd>{reviewOrder.name}</dd></div>
                  <div><dt>No. HP</dt><dd>{reviewOrder.phone || "Tidak tersedia"}</dd></div>
                  <div><dt>Email</dt><dd>{reviewOrder.email || "Tidak tersedia"}</dd></div>
                  <div><dt>Alamat</dt><dd>{reviewOrder.address}</dd></div>
                  <div><dt>Kurir</dt><dd>{reviewOrder.courierName}</dd></div>
                  <div><dt>Metode Bayar</dt><dd>{reviewOrder.payment}</dd></div>
                </dl>

                <div className="admin-modal-items">
                  <h4>Rincian Produk</h4>
                  {(reviewOrder.items || []).map((item) => (
                    <div className="admin-modal-item-row" key={item.id}>
                      <span>{item.name} × {item.quantity}</span>
                      <strong>{money(item.subtotal)}</strong>
                    </div>
                  ))}
                </div>

                <div className="admin-modal-totals">
                  <div><span>Subtotal Produk</span><span>{money(reviewOrder.subtotal)}</span></div>
                  <div><span>Ongkos Kirim</span><span>{money(reviewOrder.shippingCost)}</span></div>
                  <div className="admin-modal-grand">
                    <span>Total Harus Dibayar</span>
                    <strong>{money(reviewOrder.total)}</strong>
                  </div>
                </div>
              </section>

              <section className="admin-modal-proof">
                <h3>Foto Bukti Pembayaran Pembeli</h3>
                {reviewOrder.proofUrl ? (
                  <div className="admin-proof-viewer">
                    <a href={reviewOrder.proofUrl} rel="noreferrer" target="_blank">
                      <img alt={`Bukti pembayaran ${reviewOrder.id}`} src={reviewOrder.proofUrl} />
                    </a>
                    <a
                      className="admin-proof-open-link"
                      href={reviewOrder.proofUrl}
                      rel="noreferrer"
                      target="_blank"
                    >
                      <ExternalLink size={14} /> Buka foto ukuran penuh di tab baru
                    </a>
                  </div>
                ) : (
                  <div className="admin-proof-empty">
                    <p>Pembeli belum mengunggah foto bukti pembayaran.</p>
                  </div>
                )}

                {reviewOrder.rejectionReason && (
                  <p className="admin-modal-reject-note">
                    Alasan penolakan terakhir: {reviewOrder.rejectionReason}
                  </p>
                )}
              </section>
            </div>

            {actionMsg && <p className="admin-modal-feedback" role="status">{actionMsg}</p>}

            <footer className="admin-modal-footer">
              {isAdmin && reviewOrder.paymentStatus === "menunggu_verifikasi" && (
                <div className="admin-modal-decision">
                  <input
                    aria-label="Alasan penolakan (opsional jika menolak)"
                    className="admin-modal-input"
                    onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="Alasan penolakan (isi jika bukti tidak sesuai)"
                    type="text"
                    value={rejectReason}
                  />
                  <div className="admin-modal-action-btns">
                    <button
                      className="admin-btn-reject"
                      disabled={actionBusy}
                      onClick={() =>
                        handleRemoteAction(
                          reviewOrder,
                          "reject",
                          { alasan_penolakan: rejectReason },
                          true,
                        )
                      }
                      type="button"
                    >
                      <XCircle size={15} /> Tolak Bukti
                    </button>
                    <button
                      className="admin-btn-approve"
                      disabled={actionBusy}
                      onClick={() => handleRemoteAction(reviewOrder, "approve", null, true)}
                      type="button"
                    >
                      <CheckCircle2 size={15} />{" "}
                      {actionBusy ? "Memproses…" : "Setujui & Kemas Pesanan"}
                    </button>
                  </div>
                </div>
              )}

              {isAdmin && reviewOrder.shippingStatus === "proses" && (
                <div className="admin-modal-decision">
                  <input
                    aria-label="Nomor resi pengiriman (opsional)"
                    className="admin-modal-input"
                    onChange={(e) => setTrackingInput(e.target.value)}
                    placeholder="Masukkan nomor resi pengiriman (opsional)"
                    type="text"
                    value={trackingInput}
                  />
                  <button
                    className="admin-btn-approve"
                    disabled={actionBusy}
                    onClick={() =>
                      handleRemoteAction(
                        reviewOrder,
                        "ship",
                        trackingInput.trim() ? { nomor_resi: trackingInput.trim() } : null,
                        true,
                      )
                    }
                    type="button"
                  >
                    <PackageCheck size={15} />{" "}
                    {actionBusy ? "Memproses…" : "Tandai Pesanan Dikirim"}
                  </button>
                </div>
              )}

              {!isAdmin && (
                <p className="admin-inline-note" style={{ margin: 0 }}>
                  Login sebagai akun role <strong>admin</strong> untuk menyetujui atau menolak bukti pembayaran.
                </p>
              )}

              <button
                className="admin-btn-close"
                onClick={() => setReviewOrderId("")}
                type="button"
              >
                Tutup
              </button>
            </footer>
          </div>
        </div>
      )}
    </div>
  );
}

export default Admin;
