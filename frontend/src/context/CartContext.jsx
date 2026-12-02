
import { createContext, useContext, useState } from 'react';

const CartContext = createContext();

export function CartProvider({ children }) {
  const [cartItems, setCartItems] = useState([]);
  const [lastOrder, setLastOrder] = useState(() => {
    try { return JSON.parse(localStorage.getItem('rijemaLastOrder')) || null; }
    catch { return null; }
  });
  const [orders, setOrders] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('rijemaOrders'));
      if (saved) return saved;
      const previousOrder = JSON.parse(localStorage.getItem('rijemaLastOrder'));
      return previousOrder ? [previousOrder] : [];
    }
    catch { return []; }
  });
  const [points, setPoints] = useState(() => Number(localStorage.getItem('rijemaPoints')) || 0);
  const [vouchers, setVouchers] = useState(() => Number(localStorage.getItem('rijemaVouchers')) || 0);
  const redeemPoints = () => {
    if (points < 150) return false;
    const nextPoints = points - 150;
    const nextVouchers = vouchers + 1;
    setPoints(nextPoints);
    setVouchers(nextVouchers);
    localStorage.setItem('rijemaPoints', String(nextPoints));
    localStorage.setItem('rijemaVouchers', String(nextVouchers));
    return true;
  };
  const saveOrders = (nextOrders) => {
    setOrders(nextOrders);
    localStorage.setItem('rijemaOrders', JSON.stringify(nextOrders));
    const latest = nextOrders.at(-1) || null;
    setLastOrder(latest);
    localStorage.setItem('rijemaLastOrder', JSON.stringify(latest));
  };
  const updateOrder = (id, updates) => saveOrders(orders.map((order) => order.id === id ? { ...order, ...updates } : order));
  const confirmQrisPayment = (id) => {
    const order = orders.find((item) => item.id === id);
    if (!order || order.status !== 'Menunggu pembayaran QRIS') return;
    const earnedPoints = order.items.reduce((sum, item) => sum + Number(item.quantity || 0) * 10, 0);
    const nextPoints = points + earnedPoints;
    setPoints(nextPoints);
    localStorage.setItem('rijemaPoints', String(nextPoints));
    updateOrder(id, { status: 'Dikemas', pointsAwarded: true, earnedPoints });
  };
  const confirmDelivery = (id, rating) => {
    const order = orders.find((item) => item.id === id);
    if (!order) return;
    if (!order.pointsAwarded) {
      const earnedPoints = order.items.reduce((sum, item) => sum + Number(item.quantity || 0) * 10, 0);
      const nextPoints = points + earnedPoints;
      setPoints(nextPoints);
      localStorage.setItem('rijemaPoints', String(nextPoints));
      updateOrder(id, { status: 'Sampai tujuan', rating, pointsAwarded: true, earnedPoints });
      return;
    }
    updateOrder(id, { status: 'Sampai tujuan', rating });
  };
  const placeOrder = (details) => {
    const courierNames = { jne: 'JNE', jnt: 'J&T Express', anteraja: 'AnterAja', sicepat: 'SiCepat', rijema: 'Kurir Rijema Dira' };
    const courierPrefixes = { jne: 'JNE', jnt: 'JNT', anteraja: 'ANT', sicepat: 'SCP', rijema: 'RD' };
    const subtotal = cartItems.reduce((sum, item) => sum + Number(item.price || 0) * item.quantity, 0);
    const discount = details.useVoucher === 'yes' && vouchers > 0 ? Math.min(5000, subtotal) : 0;
    const order = { ...details, discount, courierName: courierNames[details.courier] || details.courier, id: `RD${Date.now().toString().slice(-8)}`, trackingNumber: `${courierPrefixes[details.courier] || 'RD'}${Math.random().toString(36).slice(2, 10).toUpperCase()}`, items: cartItems.map((item) => ({ ...item })), subtotal, total: subtotal - discount, createdAt: new Date().toISOString(), status: details.payment === 'cod' ? 'Dikemas' : 'Menunggu pembayaran QRIS' };
    if (discount) {
      const nextVouchers = vouchers - 1;
      setVouchers(nextVouchers);
      localStorage.setItem('rijemaVouchers', String(nextVouchers));
    }
    saveOrders([...orders, order]);
    setCartItems([]);
    return order;
  };

  // Menambahkan produk ke keranjang
const addToCart = (product, quantity = 1) => {
  setCartItems((currentItems) => {
    const existing = currentItems.find(
      (item) => item.id === product.id
    );

    if (existing) {
      return currentItems.map((item) =>
        item.id === product.id
          ? { ...item, quantity: item.quantity + quantity }
          : item
      );
    }

    return [
      ...currentItems,
      { ...product, quantity }
    ];
  });
};

  // Menghapus produk
  const removeFromCart = (id) => {
    setCartItems((items) =>
      items.filter((item) => item.id !== id)
    );
  };

  // Mengubah jumlah produk
  const updateQuantity = (id, quantity) => {
    if (quantity <= 0) {
      removeFromCart(id);
      return;
    }

    setCartItems((items) =>
      items.map((item) =>
        item.id === id ? { ...item, quantity } : item
      )
    );
  };

  // Mengosongkan keranjang
  const clearCart = () => setCartItems([]);

  // Menghitung jumlah seluruh barang
  const totalItems = cartItems.reduce(
    (total, item) => total + item.quantity,
    0
  );

  // Menghitung total harga
  const totalPrice = cartItems.reduce(
    (total, item) => total + Number(item.price || 0) * item.quantity,
    0
  );

  return (
    <CartContext.Provider
      value={{
        cartItems,
        lastOrder,
        orders,
        points,
        vouchers,
        redeemPoints,
        updateOrder,
        confirmQrisPayment,
        confirmDelivery,
        placeOrder,
        addToCart,
        removeFromCart,
        updateQuantity,
        clearCart,
        totalItems,
        totalPrice,
      }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart() {
  const context = useContext(CartContext);

  if (!context) {
    throw new Error('useCart harus digunakan di dalam CartProvider');
  }

  return context;
}
