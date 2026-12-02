import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import "../styles/auth.css";

function Login() {
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    const form = new FormData(e.currentTarget);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.message || "Login gagal.");
      localStorage.setItem("rijemaUser", JSON.stringify(result.user));
      navigate("/dashboard");
    } catch (requestError) {
      setError(requestError.message || "Tidak dapat terhubung ke server.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-decoration">
        <div className="brand-content">
          <img className="login-brand-logo" src="/rijema-logo-login.png" alt="Logo Rijema Dira" />

          <h1>Rijema Dira</h1>
          <p className="brand-tagline">Your Skin, Your Confidence.</p>

          <div className="brand-description">
            Discover the beauty of your skin with the right care and attention.
          </div>
        </div>

        <div className="decoration-circle circle-one"></div>
        <div className="decoration-circle circle-two"></div>
      </div>

      <div className="auth-form-section">
        <div className="auth-form-container">
          <div className="mobile-brand">
            <img className="login-mobile-logo" src="/rijema-logo-login.png" alt="" />
            <span>Rijema Dira</span>
          </div>

          <div className="auth-heading">
            <span className="eyebrow">WELCOME BACK</span>
            <h2>Welcome Back!</h2>
            <p>Sign in to continue your skincare journey.</p>
          </div>

          <form onSubmit={handleLogin}>
            {location.state?.message && <p className="auth-success" role="status">{location.state.message}</p>}
            <div className="form-group">
              <label>Email Address</label>
              <input type="email" name="email" placeholder="Enter your email" required />
            </div>

            <div className="form-group">
              <label>Password</label>

              <div className="password-wrapper">
                <input
                  type={showPassword ? "text" : "password"}
                  name="password"
                  placeholder="Enter your password"
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
                </button>
              </div>
            </div>

            <div className="form-options">
              <label className="remember-option">
                <input type="checkbox" />
                Remember me
              </label>

              <a href="#forgot">Forgot password?</a>
            </div>

            {error && <p className="auth-error" role="alert">{error}</p>}
            <button type="submit" className="auth-button" disabled={submitting}>
              {submitting ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <div className="auth-switch">
            Don't have an account?
            <Link to="/register"> Create Account</Link>
          </div>

          <div className="auth-admin-option">
            <p>Pengelola toko?</p>
            <Link to="/login-admin">Masuk sebagai admin</Link>
            <small>Mode lokal; akun admin belum diverifikasi.</small>
          </div>

          <div className="auth-footer">
            © 2026 Rijema Dira. All rights reserved.
          </div>
        </div>
      </div>
    </div>
  );
}

export default Login;
