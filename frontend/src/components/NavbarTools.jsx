import { Link } from "react-router-dom";
import { MessageCircle, ShoppingCart, UserRound } from "lucide-react";
import { useCart } from "../context/CartContext";

function NavbarTools({ hideCart = false }) {
  const { totalItems } = useCart();
  let name = "Profil";
  try {
    const user = JSON.parse(localStorage.getItem("rijemaUser"));
    name = user?.name || user?.email?.split("@")[0] || name;
  } catch { /* use the default profile label */ }

  return (
    <div className="navbar-tools">
      {!hideCart && <Link to="/produk" className="navbar-tool" aria-label={`Keranjang, ${totalItems} produk`}>
        <ShoppingCart size={17} /><span>Keranjang</span><b>{totalItems}</b>
      </Link>}
      <Link to="/chatbot" className="navbar-tool" aria-label="Buka chatbot">
        <MessageCircle size={17} /><span>Chatbot</span>
      </Link>
      <Link to="/profil" className="navbar-tool navbar-profile-link">
        <UserRound size={17} /><span>{name}</span>
      </Link>
    </div>
  );
}

export default NavbarTools;
