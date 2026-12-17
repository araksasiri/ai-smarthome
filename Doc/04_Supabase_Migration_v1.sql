-- Smart Home Organization Web App (v3.0 Web-First)
-- Supabase PostgreSQL Migration v1.0

create extension if not exists pg_trgm;

-- 1. Households & Members (Multi-tenant Isolation)
create table public.households (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'บ้านของฉัน',
  created_by uuid references auth.users(id) not null,
  created_at timestamptz not null default now()
);

create table public.household_members (
  household_id uuid references public.households(id) on delete cascade,
  user_id uuid references auth.users(id) on delete cascade,
  role text not null default 'member' check (role in ('owner', 'admin', 'member')),
  joined_at timestamptz not null default now(),
  primary key (household_id, user_id)
);

-- 2. Relational Location Hierarchy: Room -> Zone -> Container
create table public.rooms (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  name text not null,
  floorplan_config jsonb default '{}'::jsonb,
  sort_order int not null default 0,
  created_at timestamptz not null default now()
);

create table public.zones (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  room_id uuid references public.rooms(id) on delete cascade not null,
  name text not null,
  pos_x numeric,
  pos_y numeric,
  width numeric,
  height numeric,
  created_at timestamptz not null default now()
);

create table public.containers (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  zone_id uuid references public.zones(id) on delete cascade not null,
  name text not null,
  short_code text,
  qr_token uuid not null unique default gen_random_uuid(),
  created_at timestamptz not null default now(),
  unique (household_id, short_code)
);

-- 3. Items
create table public.items (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  room_id uuid references public.rooms(id) on delete set null,
  zone_id uuid references public.zones(id) on delete set null,
  container_id uuid references public.containers(id) on delete set null,
  name text not null,
  category text not null default 'ของใช้ทั่วไป',
  frequency text not null default 'ใช้สัปดาห์ละครั้ง'
    check (frequency in ('ใช้ประจำทุกวัน', 'ใช้สัปดาห์ละครั้ง', 'ใช้นานๆ ครั้ง', 'ตามฤดูกาล / สำรอง')),
  space_method text,
  note text,
  quantity int not null default 1,
  image_path text,
  expiry_date date,
  warranty_until date,
  last_verified_at timestamptz not null default now(),
  status text not null default 'stored'
    check (status in ('stored', 'borrowed', 'donate', 'sell', 'discarded')),
  borrowed_by uuid references auth.users(id) on delete set null,
  borrowed_at timestamptz,
  deleted_at timestamptz,
  created_by uuid references auth.users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 4. AI Upload Queue (Bulk Drag-and-Drop + Mobile Web Quick-Capture)
create table public.ai_upload_queue (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  uploaded_by uuid references auth.users(id),
  source_channel text not null default 'web_bulk'
    check (source_channel in ('web_bulk', 'mobile_web_capture', 'batch_box')),
  target_container_id uuid references public.containers(id) on delete set null,
  image_path text not null,
  status text not null default 'pending'
    check (status in ('pending', 'processing', 'ready_for_review', 'imported', 'failed')),
  ai_model_used text,
  ai_extracted_items jsonb not null default '[]'::jsonb,
  error_message text,
  created_at timestamptz not null default now()
);

-- 5. 3-Angle Room Analyses
create table public.room_analyses (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  room_id uuid references public.rooms(id) on delete set null,
  image_paths jsonb not null default '[]'::jsonb,
  clutter_score int check (clutter_score between 0 and 100),
  clutter_status text,
  summary text,
  hotspots jsonb not null default '[]'::jsonb,
  action_plan jsonb not null default '[]'::jsonb,
  extracted_items jsonb not null default '[]'::jsonb,
  created_by uuid references auth.users(id),
  created_at timestamptz not null default now()
);

-- Indexes
create index idx_items_household_active on public.items(household_id) where deleted_at is null;
create index idx_items_name_trgm on public.items using gin (name gin_trgm_ops);
create index idx_items_container on public.items(container_id) where deleted_at is null;
create index idx_items_expiry on public.items(household_id, expiry_date) where expiry_date is not null and deleted_at is null;
create index idx_queue_household_status on public.ai_upload_queue(household_id, status);

-- RLS Helper & Policies
create or replace function public.is_household_member(hid uuid)
returns boolean language sql security definer stable as $$
  select exists (
    select 1 from public.household_members
    where household_id = hid and user_id = auth.uid()
  );
$$;

alter table public.households enable row level security;
alter table public.household_members enable row level security;
alter table public.rooms enable row level security;
alter table public.zones enable row level security;
alter table public.containers enable row level security;
alter table public.items enable row level security;
alter table public.ai_upload_queue enable row level security;
alter table public.room_analyses enable row level security;

create policy "Members view household" on public.households
  for select using (public.is_household_member(id));
create policy "Users create household" on public.households
  for insert with check (auth.uid() = created_by);

create policy "Members manage memberships" on public.household_members
  for select using (public.is_household_member(household_id));

create policy "Members manage rooms" on public.rooms
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));

create policy "Members manage zones" on public.zones
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));

create policy "Members manage containers" on public.containers
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));

create policy "Members manage items" on public.items
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));

create policy "Members manage ai queue" on public.ai_upload_queue
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));

create policy "Members manage room analyses" on public.room_analyses
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));
