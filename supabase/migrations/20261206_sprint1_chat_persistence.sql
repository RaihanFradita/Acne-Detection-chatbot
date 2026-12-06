-- Canonical Sprint 1 conversation persistence schema.
-- This migration was reported as already applied in the live Supabase project.
-- Keep this file as schema history; do not replay it against that project.

create table if not exists public.chat_conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  title text,
  status text not null default 'idle' check (status in (
    'idle', 'collecting_symptoms', 'asking_followup', 'confirming_symptoms',
    'collecting_severity', 'analyzing', 'completed'
  )),
  state jsonb not null default '{"symptoms":{"acne":{"status":"unknown","severity":null,"source":null},"redness":{"status":"unknown","severity":null,"source":null},"oiliness":{"status":"unknown","severity":null,"source":null},"dryness":{"status":"unknown","severity":null,"source":null}},"confirmed":false,"followup_queue":[],"last_error":null}'::jsonb,
  state_version integer not null default 1,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);

create index if not exists chat_conversations_user_updated_idx
  on public.chat_conversations(user_id, updated_at desc);

create table if not exists public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.chat_conversations(id) on delete cascade,
  sender text not null check (sender in ('user', 'assistant')),
  content text not null,
  metadata jsonb not null default '{}'::jsonb,
  client_request_id text,
  created_at timestamptz not null default now(),
  unique (conversation_id, client_request_id)
);

create index if not exists chat_messages_conversation_created_idx
  on public.chat_messages(conversation_id, created_at);

create table if not exists public.chat_assessments (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.chat_conversations(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  confirmed_inputs jsonb not null,
  result_category text not null,
  result_score numeric not null,
  fuzzy_breakdown jsonb not null default '{}'::jsonb,
  recommended_product_ids uuid[] not null default '{}',
  engine_version text not null default 'mamdani-v1',
  created_at timestamptz not null default now()
);

alter table public.chat_conversations enable row level security;
alter table public.chat_messages enable row level security;
alter table public.chat_assessments enable row level security;
alter table public.chat_logs enable row level security;

drop policy if exists "Users manage own chat conversations" on public.chat_conversations;
drop policy if exists "Users read own chat conversations" on public.chat_conversations;
create policy "Users read own chat conversations" on public.chat_conversations
  for select to authenticated using (user_id = auth.uid());

drop policy if exists "Users access own chat messages" on public.chat_messages;
drop policy if exists "Users read own chat messages" on public.chat_messages;
create policy "Users read own chat messages" on public.chat_messages
  for select to authenticated using (
    exists (select 1 from public.chat_conversations c where c.id = chat_messages.conversation_id and c.user_id = auth.uid())
  );

drop policy if exists "Users read own chat assessments" on public.chat_assessments;
create policy "Users read own chat assessments" on public.chat_assessments
  for select to authenticated using (user_id = auth.uid());

drop policy if exists "Users read own chat logs" on public.chat_logs;
create policy "Users read own chat logs" on public.chat_logs
  for select to authenticated using (user_id = auth.uid());
