-- Seed Jasa Kirim
INSERT INTO public.shipping_methods (nama_kurir, estimasi_hari, ongkir) VALUES
('JNE Reguler', '2-3 Hari', 15000),
('J&T Express', '1-2 Hari', 18000),
('SiCepat REG', '2-3 Hari', 14000);

-- Seed Metode Pembayaran
INSERT INTO public.payment_methods (nama_metode, tipe, nomor_tujuan, atas_nama, qris_image_url) VALUES
('QRIS All Payment', 'qris', NULL, 'AcneCare Store', 'https://placeholder.com/qris-toko.png'),
('Transfer Bank BCA', 'bank_transfer', '1234567890', 'AcneCare Store', NULL);

-- Seed Produk Skincare (Terhubung ke kandungan & tingkat jerawat)
INSERT INTO public.products (nama_produk, kategori, deskripsi, harga, stok, kandungan, target_keluhan, tingkat_jerawat) VALUES
(
  'Acne Calm Salicylic Cleanser', 
  'Facial Wash', 
  'Pembersih wajah lembut untuk mengangkat sebum berlebih dan membersihkan pori tersumbat.',
  65000, 50,
  ARRAY['Salicylic Acid', 'Centella Asiatica', 'Tea Tree'],
  ARRAY['komedo', 'kulit berminyak', 'jerawat ringan'],
  ARRAY['ringan', 'sedang']
),
(
  'ClearSkin Niacinamide + Zinc Serum', 
  'Serum', 
  'Serum untuk meredakan kemerahan jerawat meradang dan memudarkan bekas jerawat.',
  89000, 35,
  ARRAY['Niacinamide', 'Zinc PCA', 'Panthenol'],
  ARRAY['jerawat meradang', 'bekas jerawat', 'kemerahan'],
  ARRAY['sedang', 'parah']
),
(
  'Cica Barrier Repair Moisturizer', 
  'Moisturizer', 
  'Pelembap ringan non-comedogenic untuk menenangkan skin barrier yang iritasi.',
  75000, 40,
  ARRAY['Centella Asiatica', 'Ceramide', 'Hyaluronic Acid'],
  ARRAY['kulit iritasi', 'kemerahan', 'skin barrier rusak'],
  ARRAY['ringan', 'sedang', 'parah']
);