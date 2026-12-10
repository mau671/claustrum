-- 0190_identity_seeds_grants_rls.sql
-- Multi-university final phase: seed the known Costa Rican public universities
-- catalog rows (ITCR already exists; UNA/UCR/UNED/UTN created only if absent,
-- resolved by short_name, never by hardcoded id), their email domains and
-- identity configs; RLS + grants on the new identity tables; ANALYZE; and a
-- whole-refactor verification sweep.
--
-- SEED MATRIX (approved):
--   ITCR  domains itcr.ac.cr (active), tec.ac.cr, estudiantec.cr (existing
--         allowlist); config label 'Carnet', pattern ^20[0-9]{2}[0-9]{6}$,
--         example '2020042209', confirmed=true, entry_year_mode='prefix4',
--         require_institutional_email=true.
--   UNA   domain est.una.ac.cr (active); label 'Cédula / ID institucional',
--         pattern ^[0-9]{9}$, example '101230456', confirmed=false,
--         entry_year_mode='explicit_only', require_institutional_email=true.
--   UCR   domain ucr.ac.cr (active); label 'Carné', pattern NULL (a documented
--         format at one UCR faculty is 2 alphanumeric + 4 digits; leave NULL
--         until confirmed — the API accepts a generic id while pattern IS NULL),
--         confirmed=false, example NULL, entry_year_mode='explicit_only',
--         require_institutional_email=true.
--   UNED  domain row present but is_active=false (no active domain yet);
--         config label 'Cédula', pattern ^[0-9]{10}$, confirmed=false,
--         entry_year_mode='explicit_only'.
--   UTN   catalog row only: NO domain row and NO config row yet (documented
--         absence, per approved design).
--
-- LOCK RISK: tiny INSERTs; ENABLE ROW LEVEL SECURITY brief ACCESS EXCLUSIVE on
-- the two new tables; ANALYZE = SHARE UPDATE EXCLUSIVE. No destructive DDL.
--
-- REVERSIBILITY: seeds use ON CONFLICT DO NOTHING (re-runnable); removing a
-- seed is a targeted DELETE/UPDATE on catalog rows.
--
-- POST-APPLICATION VERIFICATION QUERIES: see footer.

BEGIN;
SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. SEED catalog universities (ITCR exists; others only if absent)
-- ============================================================================
DO $$
DECLARE
  v_cr_id BIGINT;
BEGIN
  SELECT id INTO v_cr_id FROM public.country WHERE iso2_code = 'CR';
  IF v_cr_id IS NULL THEN
    RAISE NOTICE '0190: country CR not found; skipping catalog university seeds.';
    RETURN;
  END IF;

  INSERT INTO public.university (country_id, name, short_name, slug)
  VALUES
    (v_cr_id, 'Universidad Nacional', 'UNA', 'una'),
    (v_cr_id, 'Universidad de Costa Rica', 'UCR', 'ucr'),
    (v_cr_id, 'Universidad Estatal a Distancia', 'UNED', 'uned'),
    (v_cr_id, 'Universidad Tecnica Nacional', 'UTN', 'utn')
  ON CONFLICT (short_name) DO NOTHING;
END $$;

-- ============================================================================
-- 2. SEED email domains (one ACTIVE owner per domain enforced in 0186)
-- ============================================================================
DO $$
DECLARE
  v_id BIGINT;
  r RECORD;
BEGIN
  FOR r IN SELECT * FROM (VALUES
    ('ITCR', 'itcr.ac.cr', true),
    ('ITCR', 'tec.ac.cr', true),
    ('ITCR', 'estudiantec.cr', true),
    ('UNA', 'est.una.ac.cr', true),
    ('UCR', 'ucr.ac.cr', true),
    ('UNED', 'uned.ac.cr', false)  -- present but inactive: no active domain yet (approved)
  ) AS t(short_name, domain, is_active) LOOP
    SELECT id INTO v_id FROM public.university WHERE short_name = r.short_name;
    IF v_id IS NULL THEN
      RAISE NOTICE '0190: university % not found; skipping domain %', r.short_name, r.domain;
      CONTINUE;
    END IF;
    INSERT INTO public.university_email_domain (university_id, domain, is_active, deactivated_at)
    VALUES (v_id, r.domain, r.is_active, CASE WHEN r.is_active THEN NULL ELSE NOW() END)
    ON CONFLICT (university_id, domain) DO NOTHING;
  END LOOP;
  -- UTN: intentionally NO domain row yet (approved; documented absence).
END $$;

-- ============================================================================
-- 3. SEED identity configs (UTN: intentionally none yet)
-- ============================================================================
DO $$
DECLARE
  r RECORD;
  v_id BIGINT;
BEGIN
  FOR r IN SELECT * FROM (VALUES
    ('ITCR', 'Carnet', '^20[0-9]{2}[0-9]{6}$', '2020042209', true,  'prefix4',       true),
    ('UNA',  'Cédula / ID institucional', '^[0-9]{9}$', '101230456', false, 'explicit_only', true),
    ('UCR',  'Carné', NULL, NULL, false, 'explicit_only', true),
    ('UNED', 'Cédula', '^[0-9]{10}$', NULL, false, 'explicit_only', false)
  ) AS t(short_name, label, pattern, example, confirmed, entry_mode, require_inst) LOOP
    SELECT id INTO v_id FROM public.university WHERE short_name = r.short_name;
    IF v_id IS NULL THEN
      RAISE NOTICE '0190: university % not found; skipping identity config.', r.short_name;
      CONTINUE;
    END IF;
    INSERT INTO public.university_identity_config
      (university_id, student_id_label, student_id_pattern, student_id_example,
       student_id_confirmed, entry_year_mode, require_institutional_email)
    VALUES (v_id, r.label, r.pattern, r.example, r.confirmed, r.entry_mode, r.require_inst)
    ON CONFLICT (university_id) DO NOTHING;
  END LOOP;
END $$;

-- ============================================================================
-- 4. RLS on identity tables (professor_stats pattern from 0161): public read
--    for anon/authenticated; full access for hyperdrive/service roles.
--    user_university holds per-user carnets: authenticated users can read only
--    their own rows. anon gets NO policy on user_university (deny by default
--    under RLS for non-owner roles); hyperdrive/service get full access so the
--    API (which connects as hyperdrive) keeps working.
-- ============================================================================
ALTER TABLE public.university_email_domain ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.university_identity_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_university ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Public can read university email domains" ON public.university_email_domain;
CREATE POLICY "Public can read university email domains"
  ON public.university_email_domain FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "Public can read university identity config" ON public.university_identity_config;
CREATE POLICY "Public can read university identity config"
  ON public.university_identity_config FOR SELECT TO anon, authenticated USING (true);
DROP POLICY IF EXISTS "Users can read own university affiliations" ON public.user_university;
CREATE POLICY "Users can read own university affiliations"
  ON public.user_university FOR SELECT TO authenticated
  USING (user_id = auth.uid());
-- NOTE: auth.uid() follows the Supabase-era convention already used in 0133.
-- The app itself connects as hyperdrive_* (full-access policies below) and
-- enforces user scoping in its queries; 0189's profile RPC is SECURITY DEFINER.

DO $$
DECLARE
  v_role TEXT;
BEGIN
  FOREACH v_role IN ARRAY ARRAY['hyperdrive_role','hyperdrive_user','service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role) THEN
      EXECUTE format('DROP POLICY IF EXISTS "Full access %s" ON public.university_email_domain', v_role);
      EXECUTE format('CREATE POLICY "Full access %s" ON public.university_email_domain FOR ALL TO %I USING (true) WITH CHECK (true)', v_role, v_role);
      EXECUTE format('DROP POLICY IF EXISTS "Full access %s" ON public.university_identity_config', v_role);
      EXECUTE format('CREATE POLICY "Full access %s" ON public.university_identity_config FOR ALL TO %I USING (true) WITH CHECK (true)', v_role, v_role);
      EXECUTE format('DROP POLICY IF EXISTS "Full access %s" ON public.user_university', v_role);
      EXECUTE format('CREATE POLICY "Full access %s" ON public.user_university FOR ALL TO %I USING (true) WITH CHECK (true)', v_role, v_role);
    END IF;
  END LOOP;
END $$;

-- ============================================================================
-- 5. EXPLICIT GRANTS (guarded hyperdrive pattern)
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_university TO hyperdrive_role;
    GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.user_university_id_seq TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.university_email_domain TO hyperdrive_role;
    GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.university_email_domain_id_seq TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.university_identity_config TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.academic_modality TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor TO hyperdrive_role;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.schedule_equivalence_placeholder_course TO hyperdrive_role;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_university TO hyperdrive_user;
    GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.user_university_id_seq TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.university_email_domain TO hyperdrive_user;
    GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.university_email_domain_id_seq TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.university_identity_config TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.academic_modality TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.course TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.professor TO hyperdrive_user;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.schedule_equivalence_placeholder_course TO hyperdrive_user;
  END IF;
END $$;
GRANT SELECT ON public.university_email_domain, public.university_identity_config TO anon, authenticated;
GRANT SELECT ON public.user_university TO authenticated;

-- ============================================================================
-- 6. ANALYZE scoped tables (fresh university_id distributions)
-- ============================================================================
ANALYZE public.course;
ANALYZE public.professor;
ANALYZE public.academic_modality;
ANALYZE public.schedule_equivalence_placeholder_course;
ANALYZE public.user_university;
ANALYZE public.notifications;
ANALYZE public.campus;

-- ============================================================================
-- 7. VERIFICATION SWEEP (raises and rolls back if inconsistent)
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM public.course WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.professor WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.academic_modality WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.schedule_equivalence_placeholder_course WHERE university_id IS NULL)
     OR EXISTS (SELECT 1 FROM public.university WHERE slug IS NULL) THEN
    RAISE EXCEPTION '0190 VERIFY FAILED: NULLs remain in contract columns.';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname IN ('campus_code_key','academic_unit_code_key','course_code_key','professor_full_name_key','academic_modality_code_key','user_carnet_key','user_carnet_format_check','course_offering_group_code_range_check')) THEN
    RAISE EXCEPTION '0190 VERIFY FAILED: a retired legacy constraint still exists.';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'course_university_code_key')
     OR NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'professor_university_full_name_key')
     OR NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'campus_university_code_key') THEN
    RAISE EXCEPTION '0190 VERIFY FAILED: expected composite uniques missing.';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='user' AND column_name='carnet') THEN
    RAISE EXCEPTION '0190 VERIFY FAILED: public."user".carnet still exists.';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='course_offering_group' AND column_name='group_code') THEN
    RAISE EXCEPTION '0190 VERIFY FAILED: legacy group_code column still exists.';
  END IF;
END $$;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT u.short_name, d.domain, d.is_active FROM public.university_email_domain d
--     JOIN public.university u ON u.id = d.university_id ORDER BY 1, 2;
--   SELECT u.short_name, c.student_id_label, c.student_id_pattern, c.student_id_confirmed, c.entry_year_mode
--     FROM public.university_identity_config c JOIN public.university u ON u.id = c.university_id ORDER BY 1;
--   SELECT relname, relrowsecurity FROM pg_class
--     WHERE relname IN ('university_email_domain','university_identity_config','user_university');
--   SELECT count(*) FROM public.campus WHERE main;  -- ITCR mains expected (AL/CA/LM/SC/SJ if present)
-- ============================================================================
