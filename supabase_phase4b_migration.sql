-- ============================================================================
-- AI SmartHome - Phase 4B Migration: Item Lifecycle & DB-Backed AI Quotas
-- วิธีใช้: เปิด Supabase Dashboard -> SQL Editor -> New Query -> วางทั้งหมดแล้วกด Run
-- ============================================================================

-- 1) เพิ่มคอลัมน์วันหมดอายุ (expires_at) และวันที่ใช้งานล่าสุด (last_used_at) ใน items
ALTER TABLE public.items
  ADD COLUMN IF NOT EXISTS expires_at DATE,
  ADD COLUMN IF NOT EXISTS last_used_at TIMESTAMPTZ DEFAULT now();

UPDATE public.items
SET last_used_at = COALESCE(last_used_at, updated_at, created_at, now())
WHERE last_used_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_items_expires_at
  ON public.items(household_id, expires_at)
  WHERE deleted_at IS NULL AND expires_at IS NOT NULL;

-- 2) ตารางนับโควตา AI รายวันต่อบ้าน (คงอยู่แม้รีสตาร์ทเซิร์ฟเวอร์)
CREATE TABLE IF NOT EXISTS public.ai_usage_daily (
  household_id UUID NOT NULL REFERENCES public.households(id) ON DELETE CASCADE,
  usage_date DATE NOT NULL DEFAULT CURRENT_DATE,
  vision_calls INTEGER NOT NULL DEFAULT 0,
  makeover_calls INTEGER NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (household_id, usage_date)
);

ALTER TABLE public.ai_usage_daily ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "ai_usage_household_isolation" ON public.ai_usage_daily;
CREATE POLICY "ai_usage_household_isolation"
  ON public.ai_usage_daily FOR ALL
  USING (public.is_household_member(household_id))
  WITH CHECK (public.is_household_member(household_id));
