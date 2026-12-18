-- Phase 4D: Add Household History PIN Lock column (run once in Supabase SQL Editor)
ALTER TABLE public.households
ADD COLUMN IF NOT EXISTS history_pin_hash TEXT DEFAULT NULL;
