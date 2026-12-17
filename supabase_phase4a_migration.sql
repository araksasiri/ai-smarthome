-- ============================================================================
-- AI SmartHome - Phase 4A Migration: Households, Members & Row Level Security
-- วิธีใช้: เปิด Supabase Dashboard -> SQL Editor -> New Query -> วางทั้งหมดแล้วกด Run
-- ============================================================================

-- 1) ตาราง households (บ้าน / ครอบครัว)
CREATE TABLE IF NOT EXISTS public.households (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL DEFAULT 'บ้านของฉัน',
  invite_code TEXT UNIQUE NOT NULL,
  created_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2) ตาราง household_members (สมาชิกในบ้าน)
CREATE TABLE IF NOT EXISTS public.household_members (
  household_id UUID NOT NULL REFERENCES public.households(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('owner', 'member')),
  email TEXT NOT NULL DEFAULT '',
  joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (household_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_household_members_user_id
  ON public.household_members(user_id);


-- 2.1) เพิ่มคอลัมน์ที่อาจขาดกรณีมีตาราง households / household_members อยู่แล้วจาก Phase 1
ALTER TABLE public.households
  ADD COLUMN IF NOT EXISTS name TEXT NOT NULL DEFAULT 'บ้านของฉัน',
  ADD COLUMN IF NOT EXISTS invite_code TEXT,
  ADD COLUMN IF NOT EXISTS created_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

UPDATE public.households
SET invite_code = upper(substr(md5(id::text || random()::text), 1, 6))
WHERE invite_code IS NULL OR invite_code = '';

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'households_invite_code_key'
  ) THEN
    ALTER TABLE public.households ADD CONSTRAINT households_invite_code_key UNIQUE (invite_code);
  END IF;
END $$;

ALTER TABLE public.household_members
  ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'member',
  ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS joined_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- 3) ฟังก์ชันช่วยตรวจสิทธิ์สมาชิกในบ้านสำหรับ RLS
CREATE OR REPLACE FUNCTION public.is_household_member(hid UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.household_members hm
    WHERE hm.household_id = hid
      AND hm.user_id = auth.uid()
  );
$$;

-- 4) เปิด Row Level Security (RLS) บนทุกตาราง
ALTER TABLE public.households ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.household_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.rooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.containers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.room_analyses ENABLE ROW LEVEL SECURITY;

-- 5) ลบ Policy เก่า (ถ้ามี) เพื่อไม่ให้ซ้ำซ้อนเวลา Run ซ้ำ
DROP POLICY IF EXISTS "households_select_member" ON public.households;
DROP POLICY IF EXISTS "households_insert_auth" ON public.households;
DROP POLICY IF EXISTS "households_update_owner" ON public.households;

DROP POLICY IF EXISTS "household_members_select" ON public.household_members;
DROP POLICY IF EXISTS "household_members_insert_self" ON public.household_members;
DROP POLICY IF EXISTS "household_members_delete_self" ON public.household_members;

DROP POLICY IF EXISTS "rooms_household_isolation" ON public.rooms;
DROP POLICY IF EXISTS "zones_household_isolation" ON public.zones;
DROP POLICY IF EXISTS "containers_household_isolation" ON public.containers;
DROP POLICY IF EXISTS "items_household_isolation" ON public.items;
DROP POLICY IF EXISTS "room_analyses_household_isolation" ON public.room_analyses;

-- 6) Policies สำหรับตาราง households และ household_members
CREATE POLICY "households_select_member"
  ON public.households FOR SELECT
  USING (public.is_household_member(id));

CREATE POLICY "households_insert_auth"
  ON public.households FOR INSERT
  WITH CHECK (auth.uid() IS NOT NULL);

CREATE POLICY "households_update_owner"
  ON public.households FOR UPDATE
  USING (
    EXISTS (
      SELECT 1 FROM public.household_members hm
      WHERE hm.household_id = id
        AND hm.user_id = auth.uid()
        AND hm.role = 'owner'
    )
  );

CREATE POLICY "household_members_select"
  ON public.household_members FOR SELECT
  USING (user_id = auth.uid() OR public.is_household_member(household_id));

CREATE POLICY "household_members_insert_self"
  ON public.household_members FOR INSERT
  WITH CHECK (user_id = auth.uid());

CREATE POLICY "household_members_delete_self"
  ON public.household_members FOR DELETE
  USING (user_id = auth.uid());

-- 7) Policies แยกข้อมูลตามบ้าน (Tenant Isolation) สำหรับทุกตารางข้อมูล
CREATE POLICY "rooms_household_isolation"
  ON public.rooms FOR ALL
  USING (public.is_household_member(household_id))
  WITH CHECK (public.is_household_member(household_id));

CREATE POLICY "zones_household_isolation"
  ON public.zones FOR ALL
  USING (public.is_household_member(household_id))
  WITH CHECK (public.is_household_member(household_id));

CREATE POLICY "containers_household_isolation"
  ON public.containers FOR ALL
  USING (public.is_household_member(household_id))
  WITH CHECK (public.is_household_member(household_id));

CREATE POLICY "items_household_isolation"
  ON public.items FOR ALL
  USING (public.is_household_member(household_id))
  WITH CHECK (public.is_household_member(household_id));

CREATE POLICY "room_analyses_household_isolation"
  ON public.room_analyses FOR ALL
  USING (public.is_household_member(household_id))
  WITH CHECK (public.is_household_member(household_id));
