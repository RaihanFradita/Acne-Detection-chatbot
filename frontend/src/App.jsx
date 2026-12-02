import { Routes, Route, Navigate } from "react-router-dom";

import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import Products from "./pages/Products";
import Chatbot from "./pages/Chatbot";
import Checkout from "./pages/Checkout";
import PaymentComplete from "./pages/PaymentComplete";
import Profile from "./pages/Profile";

import { CartProvider } from "./context/CartContext";

function App() {
  return (
    <CartProvider>
      <Routes>
        <Route path="/" element={<Navigate to="/login" replace />} />

        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/chatbot" element={<Chatbot />} />
        <Route path="/produk" element={<Products />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/pembayaran-selesai" element={<PaymentComplete />} />
        <Route path="/profil" element={<Profile />} />
      </Routes>
    </CartProvider>
  );
}

export default App;
