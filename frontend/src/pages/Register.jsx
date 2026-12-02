import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import "../styles/auth.css";

function Register() {
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();

  const handleRegister = async (e) => {
    e.preventDefault();

    const form = e.currentTarget;

    if (form.password.value !== form.confirmPassword.value) {
      alert("Password dan konfirmasi password tidak sama!");
      return;
    }

    setError("");
    setSubmitting(true);
    try {
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: form.fullName.value,
          email: form.email.value,
          password: form.password.value,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.message || "Pendaftaran gagal.");
      navigate("/login", { state: { message: "Pendaftaran berhasil. Silakan masuk." } });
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
          <img className="register-brand-logo" src="/rijema-logo-color.png" alt="Logo Rijema Dira" />

          <p className="brand-tagline">Your Skin, Your Confidence.</p>

          <div className="brand-description">
            Every skin has its own story. Start your journey with us.
          </div>
        </div>

        <div className="decoration-circle circle-one"></div>
        <div className="decoration-circle circle-two"></div>
      </div>

      <div className="auth-form-section">
        <div className="auth-form-container">
          <div className="mobile-brand">
            <img src="/rijema-logo-light.png" alt="" />
          </div>

          <div className="auth-heading">
            <span className="eyebrow">JOIN OUR COMMUNITY</span>
            <h2>Create Account</h2>
            <p>Create your account and discover your skin's needs.</p>
          </div>

          <form onSubmit={handleRegister}>
            <div className="form-group">
              <label>Full Name</label>
              <input
                type="text"
                name="fullName"
                placeholder="Enter your full name"
                required
              />
            </div>

            <div className="form-group">
              <label>Email Address</label>
              <input
                type="email"
                name="email"
                placeholder="Enter your email"
                required
              />
            </div>

            <div className="form-group">
              <label>Password</label>

              <div className="password-wrapper">
                <input
                  type={showPassword ? "text" : "password"}
                  name="password"
                  placeholder="Create a password"
                  minLength="6"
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

            <div className="form-group">
              <label>Confirm Password</label>

              <div className="password-wrapper">
                <input
                  type={showConfirm ? "text" : "password"}
                  name="confirmPassword"
                  placeholder="Confirm your password"
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowConfirm(!showConfirm)}
                >
                  {showConfirm ? <EyeOff size={19} /> : <Eye size={19} />}
                </button>
              </div>
            </div>

            {error && <p className="auth-error" role="alert">{error}</p>}
            <button type="submit" className="auth-button" disabled={submitting}>
              {submitting ? "Creating account..." : "Create Account"}
            </button>
          </form>

          <div className="auth-switch">
            Already have an account?
            <Link to="/login"> Sign In</Link>
          </div>

          <div className="auth-footer">
            © 2026 Rijema Dira. All rights reserved.
          </div>
        </div>
      </div>
    </div>
  );
}

export default Register;
