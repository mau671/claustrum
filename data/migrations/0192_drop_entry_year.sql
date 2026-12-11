-- 0192_drop_entry_year.sql
-- Removes the entry-year concept entirely (product decision: it is neither
-- stored nor shown):
--   * public.user_study_plan.entry_year (NOT NULL since 0001)  -> DROP COLUMN
--   * public.university_identity_config.entry_year_mode        -> DROP COLUMN
--     (its CHECK university_identity_config_entry_year_mode_check goes with it)
--   * public.get_user_profile_with_context (0189 version) is DROPped and
--     recreated with the same (uuid) signature and the same column order,
--     minus entry_year. default_university_id / main_university_slug stay
--     as last columns (0189). carnet still comes from user_university(main).
--
-- Dependency audit (post-0191 catalog): the ONLY live object referencing
-- entry_year is get_user_profile_with_context(uuid) -- the 0004/0126/0127/0157
-- versions were superseded by 0186 (interim) and 0189 (final). No view
-- references either column. Hence DROP FUNCTION first, drop columns, recreate.
--
-- LOCK RISK: DROP FUNCTION/CREATE FUNCTION touch only the function object;
-- DROP COLUMN takes ACCESS EXCLUSIVE briefly, metadata-only (no rewrite);
-- the table COMMENT update is metadata. No data changes, no rewrites.
--
-- REVERSIBILITY: forward-only by design (the concept is gone); re-adding the
-- columns would be a new migration with its own defaults/backfill decisions.
--
-- POST-APPLICATION VERIFICATION QUERIES: see footer.

BEGIN;
SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. DROP the dependent function (RETURNS changes require drop + recreate)
-- ============================================================================
DROP FUNCTION IF EXISTS public.get_user_profile_with_context(UUID);

-- ============================================================================
-- 2. DROP the columns
-- ============================================================================
ALTER TABLE public.user_study_plan
  DROP COLUMN entry_year;

ALTER TABLE public.university_identity_config
  DROP COLUMN entry_year_mode;

COMMENT ON TABLE public.university_identity_config IS 'Per-university identity policy: student-id label/pattern/example, whether the pattern is confirmed, and whether signup requires an institutional email domain. Seeded in 0190. (Entry-year derivation removed in 0192: entry year is not stored.)';

-- ============================================================================
-- 3. RECREATE get_user_profile_with_context WITHOUT entry_year
--    (0189 version verbatim minus the entry_year column; deterministic
--     active-plan pick since 0186/0189 preserved)
-- ============================================================================
CREATE FUNCTION public.get_user_profile_with_context(p_user_id uuid)
RETURNS TABLE(
  user_id uuid,
  carnet text,
  university_id bigint,
  university_name text,
  campus_id bigint,
  campus_name text,
  academic_unit_id bigint,
  academic_unit_name text,
  study_plan_id bigint,
  study_plan_name text,
  user_study_plan_id bigint,
  term_id bigint,
  default_university_id bigint,
  main_university_slug text
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  RETURN QUERY
  SELECT
    u.id AS user_id,
    uu_main.carnet,
    ctx.university_id,
    univ.name AS university_name,
    ctx.campus_id,
    c.name AS campus_name,
    ctx.academic_unit_id,
    au.name AS academic_unit_name,
    ctx.study_plan_id,
    sp.name AS study_plan_name,
    usp.id AS user_study_plan_id,
    public.get_suggested_academic_term(usp.study_plan_id) AS term_id,
    uu_main.university_id AS default_university_id,
    univ_main.slug AS main_university_slug
  FROM public."user" u
  LEFT JOIN public.user_university uu_main
    ON uu_main.user_id = u.id AND uu_main.main = true
  -- Several active study plans per user are allowed since 0186; the profile
  -- context deterministically prefers a plan at a campus of the main
  -- affiliation university, then the most recent plan.
  LEFT JOIN LATERAL (
    SELECT usp2.*
    FROM public.user_study_plan usp2
    LEFT JOIN public.campus cp2 ON cp2.id = usp2.campus_id
    WHERE usp2.user_id = u.id AND usp2.is_active = true
    ORDER BY (cp2.university_id = uu_main.university_id) DESC NULLS LAST,
             usp2.created_at DESC, usp2.id DESC
    LIMIT 1
  ) usp ON true
  LEFT JOIN LATERAL public.derive_user_context_from_study_plan(
    usp.study_plan_id,
    usp.campus_id
  ) ctx ON true
  LEFT JOIN public.university univ ON ctx.university_id = univ.id
  LEFT JOIN public.university univ_main ON univ_main.id = uu_main.university_id
  LEFT JOIN public.campus c ON ctx.campus_id = c.id
  LEFT JOIN public.academic_unit au ON ctx.academic_unit_id = au.id
  LEFT JOIN public.study_plan sp ON ctx.study_plan_id = sp.id
  WHERE u.id = p_user_id;
END;
$$;

COMMENT ON FUNCTION public.get_user_profile_with_context(UUID) IS 'User profile with derived context. carnet + default_university_id + main_university_slug come from user_university(main). entry_year removed in 0192 (concept retired).';

-- ============================================================================
-- 4. GRANTS (same grants the 0189 signature carried)
-- ============================================================================
GRANT EXECUTE ON FUNCTION public.get_user_profile_with_context(UUID) TO anon, authenticated;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT EXECUTE ON FUNCTION public.get_user_profile_with_context(UUID) TO hyperdrive_role;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT EXECUTE ON FUNCTION public.get_user_profile_with_context(UUID) TO hyperdrive_user;
  END IF;
END $$;

-- ============================================================================
-- 5. VERIFY
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='user_study_plan' AND column_name='entry_year') THEN
    RAISE EXCEPTION '0192 VERIFY FAILED: user_study_plan.entry_year still exists.';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='university_identity_config' AND column_name='entry_year_mode') THEN
    RAISE EXCEPTION '0192 VERIFY FAILED: university_identity_config.entry_year_mode still exists.';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
             WHERE n.nspname='public' AND p.prokind='f' AND p.proname NOT LIKE '\_%'
               AND pg_get_functiondef(p.oid) ILIKE '%entry_year%') THEN
    RAISE EXCEPTION '0192 VERIFY FAILED: a live function still references entry_year.';
  END IF;
END $$;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT column_name FROM information_schema.columns
--     WHERE table_schema='public' AND table_name IN ('user_study_plan','university_identity_config')
--       AND column_name LIKE 'entry_year%';  -- expect 0 rows
--   SELECT pg_get_function_result(oid) FROM pg_proc
--     WHERE proname='get_user_profile_with_context' AND pronamespace='public'::regnamespace;
--     -- expect NO entry_year in the RETURNS TABLE
--   SELECT * FROM public.get_user_profile_with_context('<user uuid>');
-- ============================================================================
