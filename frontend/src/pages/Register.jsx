import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import "../styles/auth.css";
import { useAuth } from "../context/AuthContext";

function Register() {
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const { register } = useAuth();

  const handleRegister = async (e) => {
    e.preventDefault();

    const form = e.currentTarget;

    if (form.password.value !== form.confirmPassword.value) {
      setError("Password dan konfirmasi password tidak sama.");
      return;
    }

    setError("");
    setSubmitting(true);
    try {
      await register({
          nama_lengkap: form.fullName.value,
          email: form.email.value,
          password: form.password.value,
      });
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
            Every skin has its own story. Start your journey with us.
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
            <span className="eyebrow">CREATE ACCOUNT</span>
            <h2>Join Rijema Dira</h2>
            <p>Create your account to continue your skincare journey.</p>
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
