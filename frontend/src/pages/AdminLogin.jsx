import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import "../styles/admin-login.css";

function AdminLogin() {
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const { login, logout } = useAuth();

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    const form = new FormData(event.currentTarget);
    try {
      const data = await login(form.get("email"), form.get("password"));
      if (data?.profile?.role !== "admin") {
        logout();
        setError("Akun ini bukan admin/penjual. Silakan login dengan akun admin.");
        return;
      }
      navigate("/admin");
    } catch (requestError) {
      setError(requestError.message || "Email atau kata sandi admin salah.");
    } finally {
      setSubmitting(false);
    }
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
        <p className="admin-login-intro">Kelola pesanan, cek bukti pembayaran, dan katalog Rijema Dira.</p>

        <form className="admin-login-form" onSubmit={handleSubmit}>
          <label htmlFor="admin-email">Email admin</label>
          <input autoComplete="username" id="admin-email" name="email" placeholder="Email admin" required type="email" />

          <label htmlFor="admin-password">Kata sandi</label>
          <input autoComplete="current-password" id="admin-password" name="password" placeholder="Kata sandi" required type="password" />

          <button className="admin-login-submit" disabled={submitting} type="submit">
            {submitting ? "Memeriksa akses..." : "Masuk sebagai Admin"}
          </button>
        </form>

        {error && <p className="admin-login-feedback" role="alert">{error}</p>}

        <Link className="admin-login-customer" to="/login">Kembali ke login customer</Link>
      </section>

      <p className="admin-login-footer">Rijema Dira · Portal verifikasi pembayaran & pesanan</p>
    </main>
  );
}

export default AdminLogin;
