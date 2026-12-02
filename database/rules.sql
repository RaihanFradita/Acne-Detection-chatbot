-- Aktifkan RLS pada semua tabel
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.shipping_methods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_methods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invoice_items ENABLE ROW LEVEL SECURITY;

-- Helper function cek apakah user adalah admin
CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS BOOLEAN AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role = 'admin'
  );
$$ LANGUAGE sql SECURITY DEFINER;

-- Produk, Kurir, & Metode Bayar: Semua orang bisa lihat, cuma Admin yang bisa tambah/edit/hapus
CREATE POLICY "Public read products" ON public.products FOR SELECT USING (true);
CREATE POLICY "Admin manage products" ON public.products FOR ALL USING (public.is_admin());

CREATE POLICY "Public read shipping" ON public.shipping_methods FOR SELECT USING (true);
CREATE POLICY "Admin manage shipping" ON public.shipping_methods FOR ALL USING (public.is_admin());

CREATE POLICY "Public read payment" ON public.payment_methods FOR SELECT USING (true);
CREATE POLICY "Admin manage payment" ON public.payment_methods FOR ALL USING (public.is_admin());

-- Invoices: Pembeli cuma bisa lihat & buat invoice miliknya, Admin bisa lihat & update semua
CREATE POLICY "Users view own invoices" ON public.invoices FOR SELECT USING (auth.uid() = user_id OR public.is_admin());
CREATE POLICY "Users create own invoices" ON public.invoices FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Users upload payment proof" ON public.invoices FOR UPDATE USING (auth.uid() = user_id OR public.is_admin());