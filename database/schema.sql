-- ==========================================
-- 1. ENUM TYPES
-- ==========================================
CREATE TYPE user_role AS ENUM ('admin', 'pembeli');

CREATE TYPE payment_status AS ENUM (
  'menunggu_pembayaran', 
  'menunggu_verifikasi', 
  'berhasil',            
  'ditolak',             
  'gagal'                
);

CREATE TYPE tracking_status AS ENUM (
  'menunggu_konfirmasi', 
  'proses',              
  'terkirim',            
  'selesai',             
  'dibatalkan'
);

-- ==========================================
-- 2. TABEL PROFILES (Terhubung ke Supabase Auth)
-- ==========================================
CREATE TABLE public.profiles (
  id UUID REFERENCES auth.users(id) ON DELETE CASCADE PRIMARY KEY,
  nama_lengkap TEXT NOT NULL,
  email TEXT NOT NULL,
  no_hp TEXT,
  alamat TEXT,
  role user_role DEFAULT 'pembeli' NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
  INSERT INTO public.profiles (id, nama_lengkap, email, role)
  VALUES (
    NEW.id,
    COALESCE(NEW.raw_user_meta_data->>'nama_lengkap', 'User'),
    NEW.email,
    COALESCE((NEW.raw_user_meta_data->>'role')::user_role, 'pembeli')
  );
  RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW EXECUTE PROCEDURE public.handle_new_user();

-- ==========================================
-- 3. MASTER JASA KIRIM & METODE PEMBAYARAN
-- ==========================================
CREATE TABLE public.shipping_methods (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  nama_kurir TEXT NOT NULL,
  estimasi_hari TEXT NOT NULL,
  ongkir NUMERIC(12, 2) NOT NULL,
  is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE public.payment_methods (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  nama_metode TEXT NOT NULL,
  tipe TEXT NOT NULL,              -- 'qris' atau 'bank_transfer'
  nomor_tujuan TEXT,
  atas_nama TEXT,
  qris_image_url TEXT,
  is_active BOOLEAN DEFAULT TRUE
);

-- ==========================================
-- 4. TABEL PRODUK SKINCARE (Integrasi Chatbot)
-- ==========================================
CREATE TABLE public.products (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  nama_produk TEXT NOT NULL,
  kategori TEXT NOT NULL,
  deskripsi TEXT,
  harga NUMERIC(12, 2) NOT NULL,
  stok INT NOT NULL DEFAULT 0,
  gambar_url TEXT,
  kandungan TEXT[] NOT NULL,       -- contoh: ARRAY['Salicylic Acid', 'Niacinamide']
  target_keluhan TEXT[] NOT NULL,  -- contoh: ARRAY['komedo', 'jerawat meradang']
  tingkat_jerawat TEXT[] NOT NULL, -- contoh: ARRAY['ringan', 'sedang', 'parah']
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_products_kandungan ON public.products USING GIN (kandungan);
CREATE INDEX idx_products_keluhan ON public.products USING GIN (target_keluhan);

-- ==========================================
-- 5. TABEL INVOICES & INVOICE ITEMS
-- ==========================================
CREATE TABLE public.invoices (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  nomor_invoice TEXT UNIQUE NOT NULL,
  user_id UUID REFERENCES public.profiles(id) ON DELETE RESTRICT NOT NULL,
  
  shipping_method_id UUID REFERENCES public.shipping_methods(id),
  nama_kurir_snapshot TEXT NOT NULL,
  ongkir NUMERIC(12, 2) NOT NULL,
  alamat_pengiriman TEXT NOT NULL,
  
  payment_method_id UUID REFERENCES public.payment_methods(id),
  nama_pembayaran_snapshot TEXT NOT NULL,
  
  subtotal_produk NUMERIC(12, 2) NOT NULL,
  total_bayar NUMERIC(12, 2) NOT NULL,
  bukti_pembayaran_url TEXT,
  
  status_pembayaran payment_status DEFAULT 'menunggu_pembayaran' NOT NULL,
  status_pengiriman tracking_status DEFAULT 'menunggu_konfirmasi' NOT NULL,
  nomor_resi TEXT,
  alasan_penolakan TEXT,
  
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE public.invoice_items (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  invoice_id UUID REFERENCES public.invoices(id) ON DELETE CASCADE NOT NULL,
  product_id UUID REFERENCES public.products(id) ON DELETE RESTRICT NOT NULL,
  nama_produk_snapshot TEXT NOT NULL,
  qty INT NOT NULL CHECK (qty > 0),
  harga_satuan NUMERIC(12, 2) NOT NULL,
  subtotal NUMERIC(12, 2) NOT NULL
);

-- ==========================================
-- 6. LOG CHATBOT & DETEKSI JERAWAT
-- ==========================================
CREATE TABLE public.chat_logs (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id UUID REFERENCES public.profiles(id) ON DELETE CASCADE,
  hasil_deteksi_jerawat TEXT,
  keluhan_user TEXT,
  respon_bot TEXT,
  produk_direkomendasikan UUID[],
  created_at TIMESTAMPTZ DEFAULT NOW()
);