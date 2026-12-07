import { Routes, Route, Navigate } from "react-router-dom";

import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import Products from "./pages/Products";
import Chatbot from "./pages/Chatbot";
import Checkout from "./pages/Checkout";
import PaymentComplete from "./pages/PaymentComplete";
import Profile from "./pages/Profile";
import Admin from "./pages/Admin";
import AdminLogin from "./pages/AdminLogin";

import { CartProvider } from "./context/CartContext";
import { AuthProvider, useAuth } from "./context/AuthContext";

function Protected({ children }) {
  const { token } = useAuth();
  return token ? children : <Navigate to="/login" replace />;
}

function App() {
  return (
    <AuthProvider><CartProvider>
      <Routes>
        <Route path="/" element={<Navigate to="/login" replace />} />

        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
        <Route path="/chatbot" element={<Protected><Chatbot /></Protected>} />
        <Route path="/produk" element={<Products />} />
        <Route path="/checkout" element={<Protected><Checkout /></Protected>} />
        <Route path="/pembayaran-selesai" element={<PaymentComplete />} />
        <Route path="/profile" element={<Protected><Profile /></Protected>} />
        <Route path="/profil" element={<Navigate to="/profile" replace />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="/login-admin" element={<AdminLogin />} />
      </Routes>
    </CartProvider></AuthProvider>
  );
}

export default App;
