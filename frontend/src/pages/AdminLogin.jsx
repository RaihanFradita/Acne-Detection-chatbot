import { useState } from "react";
import { Link } from "react-router-dom";
import "../styles/admin-login.css";

function AdminLogin() {
  const [message, setMessage] = useState("");

  const handleSubmit = (event) => {
    event.preventDefault();
    event.currentTarget.reset();
    setMessage("Autentikasi admin belum tersedia. Buka pratinjau lokal untuk melihat halaman admin.");
  };

  return (
    <main className="admin-login-page">
      <Link className="admin-login-brand" to="/login" aria-label="Rijema Dira, kembali ke login customer">
        <span className="admin-login-mark">RD</span>
        <span>Rijema Dira</span>
      </Link>

      <section aria-labelledby="admin-login-title" className="admin-login-card">
        <p className="admin-login-eyebrow">Portal pengelola</p>
        <h1 id="admin-login-title">Masuk Admin</h1>
        <p className="admin-login-intro">Kelola pesanan dan katalog Rijema Dira.</p>

        <div className="admin-login-notice" role="note">
          Login belum terhubung ke layanan autentikasi. Jangan masukkan kata sandi asli.
        </div>

        <form className="admin-login-form" onSubmit={handleSubmit}>
          <label htmlFor="admin-email">Email admin</label>
          <input autoComplete="username" id="admin-email" name="email" placeholder="Email admin" required type="email" />

          <label htmlFor="admin-password">Kata sandi</label>
          <input autoComplete="current-password" id="admin-password" name="password" placeholder="Kata sandi" required type="password" />

          <button className="admin-login-submit" type="submit">Periksa akses</button>
        </form>

        {message && <p className="admin-login-feedback" role="status">{message}</p>}

        <Link className="admin-login-preview" to="/admin">Buka pratinjau admin lokal</Link>
        <Link className="admin-login-customer" to="/login">Kembali ke login customer</Link>
      </section>

      <p className="admin-login-footer">Rijema Dira · Akses demo tersimpan di browser ini</p>
    </main>
  );
}

export default AdminLogin;
