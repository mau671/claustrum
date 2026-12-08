-- 0169_academic_term_natural_key.sql
-- Replaces the upstream-sourced `academic_term.external_key` with a natural
-- key: (academic_modality_id, year, period_number). Term-returning functions
-- now expose the modality code instead of the opaque external key.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. DROP FUNCTIONS THAT RETURN external_key
-- ============================================================================
-- RETURNS TABLE changes require dropping the exact identity signature first.

DROP FUNCTION IF EXISTS public.get_active_academic_terms();
DROP FUNCTION IF EXISTS public.get_academic_terms_by_plan(BIGINT, BIGINT);
DROP FUNCTION IF EXISTS public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT);
DROP FUNCTION IF EXISTS public.get_professor_offering_terms(TEXT, INTEGER);

-- ============================================================================
-- 2. REPLACE external_key WITH A NATURAL UNIQUE KEY
-- ============================================================================

ALTER TABLE public.academic_term
  DROP CONSTRAINT IF EXISTS academic_term_external_key_key;

ALTER TABLE public.academic_term
  DROP COLUMN IF EXISTS external_key;

ALTER TABLE public.academic_term
  ADD CONSTRAINT academic_term_modality_year_period_key
  UNIQUE (academic_modality_id, year, period_number);

COMMENT ON CONSTRAINT academic_term_modality_year_period_key ON public.academic_term
  IS 'Natural key of an academic term: modality + calendar year + period number.';

-- ============================================================================
-- 3. RECREATE TERM FUNCTIONS
-- ============================================================================

CREATE OR REPLACE FUNCTION public.get_active_academic_terms()
RETURNS TABLE (
  id BIGINT,
  academic_modality_id BIGINT,
  year INTEGER,
  period_number INTEGER,
  modality TEXT,
  display_name TEXT
)
LANGUAGE plpgsql
SET search_path = public
SECURITY INVOKER
AS $$
BEGIN
  RETURN QUERY
  SELECT DISTINCT
    at.id,
    at.academic_modality_id,
    at.year,
    at.period_number,
    am.code AS modality,
    at.display_name
  FROM public.academic_term at
  JOIN public.academic_modality am ON am.id = at.academic_modality_id
  JOIN public.course_offering co ON co.academic_term_id = at.id
  WHERE at.is_active = true
    AND co.is_active = true
  ORDER BY at.year DESC, at.period_number DESC;
END;
$$;

CREATE OR REPLACE FUNCTION public.get_academic_terms_by_plan(
  p_study_plan_id BIGINT,
  p_campus_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  id BIGINT,
  academic_modality_id BIGINT,
  year INTEGER,
  period_number INTEGER,
  modality TEXT,
  display_name TEXT
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
WITH plan_courses AS (
  SELECT DISTINCT splc.course_id
  FROM public.study_plan_level spl
  JOIN public.study_plan_level_course splc ON splc.study_plan_level_id = spl.id
  WHERE spl.study_plan_id = p_study_plan_id
),
plan_related_courses AS (
  SELECT course_id FROM plan_courses
  UNION
  SELECT cr.to_course_id
  FROM public.course_relation cr
  JOIN public.course c ON c.id = cr.to_course_id
  WHERE cr.study_plan_id = p_study_plan_id
    AND cr.relation_type = 'EQUIVALENT'
    AND cr.from_course_id IN (SELECT course_id FROM plan_courses)
    AND c.name <> c.code
  UNION
  SELECT cr.from_course_id
  FROM public.course_relation cr
  JOIN public.course c ON c.id = cr.from_course_id
  WHERE cr.study_plan_id = p_study_plan_id
    AND cr.relation_type = 'EQUIVALENT'
    AND cr.to_course_id IN (SELECT course_id FROM plan_courses)
    AND c.name <> c.code
),
plan_modalities AS (
  SELECT DISTINCT at.academic_modality_id
  FROM public.course_offering co
  JOIN public.academic_term at ON at.id = co.academic_term_id
  WHERE co.course_id IN (SELECT course_id FROM plan_related_courses)
    AND co.is_active = TRUE
    AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
)
SELECT DISTINCT
  at.id,
  at.academic_modality_id,
  at.year,
  at.period_number,
  am.code AS modality,
  at.display_name
FROM public.academic_term at
JOIN public.academic_modality am ON am.id = at.academic_modality_id
WHERE EXISTS (
    SELECT 1 FROM plan_modalities pm
    WHERE pm.academic_modality_id = at.academic_modality_id
  )
  AND EXISTS (
    SELECT 1 FROM public.course_offering co
    WHERE co.academic_term_id = at.id
      AND co.is_active = TRUE
      AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
      AND co.course_id IN (SELECT course_id FROM plan_related_courses)
  )
ORDER BY at.year DESC, at.period_number DESC;
$$;

CREATE OR REPLACE FUNCTION public.get_course_offering_terms(
  p_course_id BIGINT,
  p_campus_id BIGINT DEFAULT NULL,
  p_academic_unit_id BIGINT DEFAULT NULL,
  p_study_plan_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  id BIGINT,
  academic_modality_id BIGINT,
  year INTEGER,
  period_number INTEGER,
  modality TEXT,
  display_name TEXT
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
WITH placeholder_course AS (
  SELECT c.id AS course_id
  FROM public.course c
  JOIN public.schedule_equivalence_placeholder_course sep
    ON sep.is_active = TRUE
   AND (sep.study_plan_id IS NULL OR sep.study_plan_id = p_study_plan_id)
   AND (
     (sep.course_code IS NOT NULL AND sep.course_code = c.code)
     OR (
       sep.course_name_ilike_pattern IS NOT NULL
       AND c.name ILIKE sep.course_name_ilike_pattern
     )
   )
  WHERE c.id = p_course_id
  LIMIT 1
),
related_courses AS (
  SELECT p_course_id AS course_id
  UNION
  SELECT cr.to_course_id
  FROM public.course_relation cr
  WHERE p_study_plan_id IS NOT NULL
    AND EXISTS (SELECT 1 FROM placeholder_course)
    AND cr.study_plan_id = p_study_plan_id
    AND cr.relation_type = 'EQUIVALENT'
    AND cr.from_course_id = p_course_id
)
SELECT DISTINCT
  at.id,
  at.academic_modality_id,
  at.year,
  at.period_number,
  am.code AS modality,
  at.display_name
FROM public.course_offering co
JOIN public.academic_term at ON at.id = co.academic_term_id
JOIN public.academic_modality am ON am.id = at.academic_modality_id
WHERE co.course_id IN (SELECT course_id FROM related_courses)
  AND co.is_active = TRUE
  AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
  AND (p_academic_unit_id IS NULL OR co.academic_unit_id = p_academic_unit_id)
  AND EXISTS (
    SELECT 1
    FROM public.course_offering_group cog
    WHERE cog.course_offering_id = co.id
  )
ORDER BY at.year DESC, at.period_number DESC, at.id DESC;
$$;

CREATE OR REPLACE FUNCTION public.get_professor_offering_terms(
  p_professor_id TEXT,
  p_limit INTEGER DEFAULT 200
)
RETURNS TABLE (
  id BIGINT,
  academic_modality_id BIGINT,
  year INTEGER,
  period_number INTEGER,
  modality TEXT,
  display_name TEXT
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
  SELECT DISTINCT
    at.id,
    at.academic_modality_id,
    at.year,
    at.period_number,
    am.code AS modality,
    at.display_name
  FROM public.academic_term at
  JOIN public.academic_modality am ON am.id = at.academic_modality_id
  JOIN public.course_offering co ON co.academic_term_id = at.id
  JOIN public.course_offering_group cog ON cog.course_offering_id = co.id
  JOIN public.course_offering_group_professor cogp ON cogp.course_offering_group_id = cog.id
  WHERE cogp.professor_id::text = p_professor_id
    AND co.is_active = TRUE
  ORDER BY at.year DESC, at.period_number DESC, at.id DESC
  LIMIT GREATEST(1, LEAST(COALESCE(p_limit, 200), 500));
$$;

-- ============================================================================
-- 4. PERMISSIONS
-- ============================================================================

GRANT EXECUTE ON FUNCTION public.get_active_academic_terms() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_academic_terms_by_plan(BIGINT, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_professor_offering_terms(TEXT, INTEGER) TO anon, authenticated;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT EXECUTE ON FUNCTION public.get_active_academic_terms() TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_academic_terms_by_plan(BIGINT, BIGINT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_professor_offering_terms(TEXT, INTEGER) TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT EXECUTE ON FUNCTION public.get_active_academic_terms() TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_academic_terms_by_plan(BIGINT, BIGINT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_professor_offering_terms(TEXT, INTEGER) TO hyperdrive_user;
  END IF;
END $$;

COMMIT;
