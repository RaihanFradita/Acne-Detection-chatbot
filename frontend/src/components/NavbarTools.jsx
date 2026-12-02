import { Link } from "react-router-dom";
import { Bell, LogOut, MessageCircle, ShoppingCart, UserRound } from "lucide-react";
import { useCart } from "../context/CartContext";
import { useState } from "react";
import { useAuth } from "../context/AuthContext";

function NavbarTools({ hideCart = false }) {
  const { totalItems } = useCart();
  const { profile, notifications, unreadCount, markAsRead, markAllAsRead, logout } = useAuth();
  const [open, setOpen] = useState(false);
  let name = "Profil";
  try {
    const user = JSON.parse(localStorage.getItem("rijemaUser"));
    name = profile?.nama_lengkap || user?.name || user?.email?.split("@")[0] || name;
  } catch { /* use the default profile label */ }

  return (
    <div className="navbar-tools">
      {!hideCart && <Link to="/produk" className="navbar-tool" aria-label={`Keranjang, ${totalItems} produk`}>
        <ShoppingCart size={17} /><span>Keranjang</span><b>{totalItems}</b>
      </Link>}
      <Link to="/chatbot" className="navbar-tool" aria-label="Buka chatbot">
        <MessageCircle size={17} /><span>Chatbot</span>
      </Link>
      <Link to="/profile" className="navbar-tool navbar-profile-link">
        <UserRound size={17} /><span>{name}</span>
      </Link>
      <div className="navbar-notification-wrap"><button className="navbar-tool navbar-notification" aria-label="Notifikasi" onClick={()=>setOpen(v=>!v)}><Bell size={17}/>{unreadCount>0&&<b>{unreadCount}</b>}</button>{open&&<div className="navbar-notification-menu"><header><strong>Notifikasi</strong><button onClick={markAllAsRead}>Tandai semua dibaca</button></header>{notifications.length?notifications.map(n=><button className="navbar-notification-item" key={n.id} onClick={()=>markAsRead(n.id)}><b>{n.judul}</b><span>{n.pesan}</span><small>{n.created_at}</small></button>):<p>Belum ada notifikasi.</p>}</div>}</div>
      <button className="navbar-tool navbar-logout" onClick={logout}><LogOut size={16}/><span>Keluar</span></button>
    </div>
  );
}

export default NavbarTools;
