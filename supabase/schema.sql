

create extension if not exists pgcrypto;

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  full_name text not null,
  email text unique not null,
  phone text,
  address text,
  skin_type text,
  role text not null default 'user' check (role in ('user', 'admin')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.orders (
  id uuid primary key default gen_random_uuid(),
  invoice_number text unique not null,
  user_id uuid not null references public.profiles(id) on delete cascade,
  items jsonb not null,
  subtotal integer not null,
  shipping_cost integer not null default 0,
  total_amount integer not null,
  payment_method text not null,
  payment_status text not null default 'paid',
  shipping_address text not null,
  recipient_name text not null,
  recipient_phone text not null,
  notes text,
  order_status text not null default 'menunggu_persetujuan' check (order_status in ('menunggu_persetujuan','dikemas','dikirim','selesai','dibatalkan')),
  approved_at timestamptz,
  shipped_at timestamptz,
  delivered_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.reviews (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references public.orders(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  product_id integer not null,
  product_name text not null,
  rating integer not null check (rating between 1 and 5),
  comment text not null,
  created_at timestamptz not null default now(),
  unique (order_id, product_id, user_id)
);

create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  recipient_id uuid references public.profiles(id) on delete cascade,
  target_role text not null check (target_role in ('user','admin')),
  order_id uuid references public.orders(id) on delete cascade,
  type text not null check (type in ('new_order','order_approved','order_shipped','order_delivered','new_review')),
  title text not null,
  message text not null,
  is_read boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists orders_user_id_idx on public.orders(user_id);
create index if not exists orders_order_status_idx on public.orders(order_status);
create index if not exists reviews_user_id_idx on public.reviews(user_id);
create index if not exists notifications_recipient_id_idx on public.notifications(recipient_id);
create index if not exists notifications_target_role_idx on public.notifications(target_role);

alter table public.profiles enable row level security;
alter table public.orders enable row level security;
alter table public.reviews enable row level security;
alter table public.notifications enable row level security;

drop policy if exists "Users read own profile" on public.profiles;
create policy "Users read own profile" on public.profiles for select to authenticated using (id = auth.uid());
drop policy if exists "Users update own profile" on public.profiles;
create policy "Users update own profile" on public.profiles for update to authenticated using (id = auth.uid()) with check (id = auth.uid());
drop policy if exists "Users read own orders" on public.orders;
create policy "Users read own orders" on public.orders for select to authenticated using (user_id = auth.uid());
drop policy if exists "Users read own reviews" on public.reviews;
create policy "Users read own reviews" on public.reviews for select to authenticated using (user_id = auth.uid());
drop policy if exists "Users read own notifications" on public.notifications;
create policy "Users read own notifications" on public.notifications for select to authenticated using (recipient_id = auth.uid());
