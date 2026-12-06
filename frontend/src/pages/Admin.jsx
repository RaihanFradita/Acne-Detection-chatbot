import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useCart } from "../context/CartContext";
import { useAuth } from "../context/AuthContext";
import fallbackProducts from "../../../shared/products.json";
import "../styles/admin.css";

const money = (value) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(Number(value) || 0);

const date = (value) =>
  value
    ? new Intl.DateTimeFormat("id-ID", { dateStyle: "medium" }).format(new Date(value))
    : "Tanggal tidak tersedia";

const PAYMENT_STATUS_LABEL = {
  menunggu_pembayaran: "Menunggu Pembayaran",
  menunggu_verifikasi: "Menunggu Konfirmasi Penjual",
  berhasil: "Pembayaran Disetujui",
  ditolak: "Pembayaran Ditolak",
  gagal: "Gagal",
};

const normalizeApiOrder = (inv) => ({
  id: inv.nomor_invoice || inv.id,
  dbId: inv.id,
  isRemote: true,
  name: inv.nama_penerima || "Pembeli",
  phone: inv.no_hp_penerima || "",
  email: inv.buyer?.email || "",
  createdAt: inv.created_at,
  total: Number(inv.total_bayar || 0),
  payment: inv.nama_pembayaran_snapshot || "",
  courierName: inv.nama_kurir_snapshot || "",
  trackingNumber: inv.nomor_resi || "",
  address: inv.alamat_pengiriman || "",
  paymentStatus: inv.status_pembayaran || "",
  shippingStatus: inv.status_pengiriman || "",
  status: PAYMENT_STATUS_LABEL[inv.status_pembayaran] || inv.status_pengiriman || "Menunggu",
  proofUrl: inv.bukti_pembayaran_url || "",
  items: (inv.items || []).map((item) => ({
    id: item.id,
    name: item.nama_produk_snapshot,
    quantity: item.qty,
    price: item.harga_satuan,
  })),
});

const navigation = [
  ["overview", "Ringkasan"],
  ["orders", "Pesanan"],
  ["customers", "Pelanggan"],
  ["products", "Produk"],
];

function Admin() {
  const { orders: localOrders, updateOrder } = useCart();
  const { token, profile, authFetch } = useAuth();
  const [remoteOrders, setRemoteOrders] = useState([]);
  const [products, setProducts] = useState(fallbackProducts);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState("");
  const [section, setSection] = useState("overview");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("Semua status");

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
  const [selectedOrderId, setSelectedOrderId] = useState("");

  useEffect(() => {
    if (!selectedOrderId && orders.length) {
      setSelectedOrderId(orders[0].id);
    }
  }, [orders, selectedOrderId]);

  const handleRemoteAction = async (order, endpoint, body = null) => {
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
    } catch (err) {
      setActionMsg(err.message || "Gagal memperbarui pesanan.");
    } finally {
      setActionBusy(false);
    }
  };

  const sortedOrders = useMemo(
    () => [...orders].sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt)),
    [orders],
  );
  const selectedOrder = sortedOrders.find((order) => order.id === selectedOrderId);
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
                <button
                  className="admin-row-action"
                  onClick={() => {
                    setSelectedOrderId(order.id);
                    if (compact) changeSection("orders");
                  }}
                  type="button"
                >
                  {compact ? "Kelola pesanan" : "Lihat detail"}
                </button>
              </td>
            </tr>
          ))}
          {!visibleOrders.length && (
            <tr><td className="admin-empty-row" colSpan="6">Belum ada pesanan yang cocok. Pesanan dari checkout tersimpan di browser ini.</td></tr>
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
          <strong>Data lokal</strong>
          <p>Admin ini membaca pesanan dari browser yang sedang dipakai.</p>
        </div>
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
          <div className="admin-local-notice" role="note">
            <strong>Mode lokal.</strong> Data pesanan hanya tersedia di browser ini. Halaman belum memakai akun atau akses admin yang terlindungi.
          </div>

          {section === "overview" && (
            <>
              <section className="admin-page-heading">
                <div><p className="admin-eyebrow">Rijema Dira / Admin</p><h1>Ringkasan toko</h1><p>Pesanan yang tersimpan pada browser ini dan katalog produk toko.</p></div>
              </section>
              <section aria-label="Jumlah data lokal" className="admin-summary">
                <article><span>Pesanan tersimpan</span><strong>{orders.length}</strong><small>Dari browser ini</small></article>
                <article><span>Pelanggan tercatat</span><strong>{customers.length}</strong><small>Dikelompokkan dari pesanan</small></article>
                <article><span>Produk katalog</span><strong>{products.length}</strong><small>Dari katalog toko</small></article>
              </section>
              <section className="admin-panel">
                <div className="admin-panel-heading"><div><h2>Pesanan terbaru</h2><p>Urut berdasarkan tanggal checkout.</p></div><button className="admin-text-button" onClick={() => changeSection("orders")} type="button">Lihat semua pesanan</button></div>
                {renderOrders(true)}
              </section>
            </>
          )}

          {section === "orders" && (
            <>
              <section className="admin-page-heading">
                <div><p className="admin-eyebrow">Transaksi toko</p><h1>Pesanan</h1><p>Kelola status kirim untuk pesanan yang dibuat dari browser ini.</p></div>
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
                        <div><dt>Email</dt><dd>{selectedOrder.email || "Tidak tersedia"}</dd></div>
                        <div><dt>Tanggal</dt><dd>{date(selectedOrder.createdAt)}</dd></div>
                        <div><dt>Pembayaran</dt><dd>{selectedOrder.payment === "qris" ? "QRIS" : selectedOrder.payment === "cod" ? "Bayar di tempat" : selectedOrder.payment || "Tidak tersedia"}</dd></div>
                        <div><dt>Kurir</dt><dd>{selectedOrder.courierName || selectedOrder.courier || "Tidak tersedia"}</dd></div>
                        <div><dt>Nomor resi</dt><dd>{selectedOrder.trackingNumber || "Tidak tersedia"}</dd></div>
                        <div><dt>Alamat</dt><dd>{[selectedOrder.address, selectedOrder.city, selectedOrder.postalCode].filter(Boolean).join(", ") || "Tidak tersedia"}</dd></div>
                      </dl>
                      <div className="admin-order-items"><h3>Produk</h3>{(selectedOrder.items || []).map((item) => <div key={item.id}><span>{item.name} × {item.quantity}</span><strong>{money((Number(item.price) || 0) * (Number(item.quantity) || 0))}</strong></div>)}</div>
                      <div className="admin-order-total"><span>Total pesanan</span><strong>{money(selectedOrder.total)}</strong></div>

                      {selectedOrder.proofUrl && (
                        <div style={{ marginTop: "14px", padding: "12px", border: "1px solid #eedfd8", borderRadius: "10px", background: "#fdf9f7" }}>
                          <strong style={{ display: "block", fontSize: "12px", marginBottom: "8px" }}>Bukti Pembayaran</strong>
                          <a href={selectedOrder.proofUrl} target="_blank" rel="noreferrer">
                            <img
                              src={selectedOrder.proofUrl}
                              alt="Bukti pembayaran"
                              style={{ width: "100%", maxHeight: "220px", objectFit: "contain", borderRadius: "8px", border: "1px solid #e6d4cd" }}
                            />
                            <small style={{ display: "block", marginTop: "6px", color: "#a45e58" }}>Klik gambar untuk buka ukuran penuh</small>
                          </a>
                        </div>
                      )}

                      {actionMsg && <p className="admin-inline-note">{actionMsg}</p>}

                      {selectedOrder.isRemote ? (
                        <>
                          {profile?.role === "admin" && selectedOrder.paymentStatus === "menunggu_verifikasi" && (
                            <button
                              className="admin-primary-button"
                              disabled={actionBusy}
                              onClick={() => handleRemoteAction(selectedOrder, "approve")}
                              type="button"
                            >
                              {actionBusy ? "Memproses…" : "Setujui Pembayaran"}
                            </button>
                          )}
                          {profile?.role === "admin" && selectedOrder.shippingStatus === "proses" && (
                            <button
                              className="admin-primary-button"
                              disabled={actionBusy}
                              onClick={() => handleRemoteAction(selectedOrder, "ship")}
                              type="button"
                            >
                              {actionBusy ? "Memproses…" : "Tandai Pesanan Dikirim"}
                            </button>
                          )}
                          {profile?.role !== "admin" && (
                            <p className="admin-inline-note">Masuk menggunakan akun ber-role <strong>admin</strong> di Supabase untuk menyetujui pembayaran atau mengirim pesanan.</p>
                          )}
                        </>
                      ) : (
                        <>
                          {selectedOrder.status === "Dikemas" && <button className="admin-primary-button" onClick={() => updateOrder(selectedOrder.id, { status: "Dikirim" })} type="button">Tandai pesanan dikirim</button>}
                          {selectedOrder.status === "Dikirim" && <p className="admin-inline-note">Status dikirim tersimpan di browser ini. Pelanggan tidak menerima notifikasi otomatis.</p>}
                        </>
                      )}
                    </>
                  ) : <p className="admin-empty-state">Belum ada pesanan di browser ini. Pesanan baru akan muncul setelah checkout.</p>}
                </aside>
              </div>
            </>
          )}

          {section === "customers" && (
            <>
              <section className="admin-page-heading"><div><p className="admin-eyebrow">Data dari checkout</p><h1>Pelanggan</h1><p>Daftar ini hanya merangkum pelanggan yang pernah checkout pada browser ini.</p></div></section>
              <section className="admin-panel"><div className="admin-panel-heading"><div><h2>Pelanggan dari pesanan</h2><p>{visibleCustomers.length} pelanggan ditemukan.</p></div></div>
                <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Nama</th><th>Email</th><th>Jumlah pesanan</th><th>Total belanja</th><th>Pesanan terakhir</th></tr></thead><tbody>
                  {visibleCustomers.map((customer) => <tr key={customer.email || customer.name}><td data-label="Nama"><strong>{customer.name}</strong></td><td data-label="Email">{customer.email || "Tidak tersedia"}</td><td data-label="Jumlah pesanan">{customer.orders}</td><td data-label="Total belanja">{money(customer.total)}</td><td data-label="Pesanan terakhir">{date(customer.latest)}</td></tr>)}
                  {!visibleCustomers.length && <tr><td className="admin-empty-row" colSpan="5">Belum ada data pelanggan. Data akan tercatat setelah checkout di browser ini.</td></tr>}
                </tbody></table></div>
              </section>
            </>
          )}

          {section === "products" && (
            <>
              <section className="admin-page-heading"><div><p className="admin-eyebrow">Katalog toko</p><h1>Produk</h1><p>Informasi produk dibaca dari katalog bersama. Stok dan perubahan produk belum tersedia.</p></div></section>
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
    </div>
  );
}

export default Admin;
