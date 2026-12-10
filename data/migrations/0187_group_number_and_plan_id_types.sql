-- 0187_group_number_and_plan_id_types.sql
-- Multi-university TYPES phase (clean cut, no legacy compatibility):
--   * course_offering_group.group_code (SMALLINT since 0146) is RENAMED and
--     widened to group_number INTEGER NOT NULL. UNIQUE (course_offering_id,
--     group_number) survives the rename (constraint course_offering_group_unique).
--     Alphanumeric group codes from other universities are represented by the
--     sync as integers up front (there is deliberately no TEXT fallback).
--   * study_plan.external_plan_id INTEGER -> TEXT (non-numeric plan ids such
--     as 'B06-2025' from a second university; numeric ids migrate losslessly).
--   * Dependents recreated on the new names/types with NO casts of text to int:
--     v_schedule_courses (JSON key group_number, natural numeric order),
--     get_course_latest_term_groups (RETURNS group_number INTEGER),
--     save_user_schedule (resolves by course code + groupNumber JSON integer;
--     university scoping lands in 0189), get_study_plans_for_* x2 (TEXT).
--   NOTE: get_user_saved_schedule_group_lookups does NOT exist (dropped in
--   0157) and is intentionally not resurrected.
--   * room: drop 0148's room_building_format_check (^[A-Z0-9]{1,5}$) and
--     room_number_range_check; building becomes length-only (1..20 trimmed),
--     number becomes >= 0. UNIQUE (campus_id, building, number) unchanged.
--
-- PRECONDITIONS: 0185/0186 applied.
--
-- LOCK RISK:
--   DROP VIEW/FUNCTIONS ... ACCESS EXCLUSIVE on those objects, instant.
--   RENAME COLUMN ......... ACCESS EXCLUSIVE, metadata-only, instant.
--   ALTER TYPE SMALLINT->INTEGER on group_number: may rewrite the column/index
--                           (ACCESS EXCLUSIVE for the rewrite; table is the
--                           largest touched here — schedule off-peak).
--   ALTER TYPE INTEGER->TEXT on external_plan_id: rewrite of study_plan
--                           (small catalog table).
--   The SMALLINT range CHECK is dropped BEFORE the type change: otherwise
--   Postgres re-evaluates (group_code >= 0) against the new type and fails.
--
-- WINDOW WARNING (0187 -> 0189 must deploy together): get_schedule_courses*
-- still order JSON groups by the removed 'group_code' key until 0189 recreates
-- them on 'group_number'. Existing ITCR schedules keep working (missing key
-- sorts as NULL); do not leave the window open.
--
-- REVERSIBILITY: INTEGER->SMALLINT rollback possible house-of-cards only while
-- every value fits; TEXT->INTEGER rollback impossible for non-numeric ids.
-- Forward-fix only.
--
-- POST-APPLICATION VERIFICATION QUERIES: see footer.

BEGIN;
SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. DROP DEPENDENT OBJECTS (column rename/type + RETURNS changes)
-- ============================================================================
DROP VIEW IF EXISTS public.v_schedule_courses;
DROP FUNCTION IF EXISTS public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT);
DROP FUNCTION IF EXISTS public.save_user_schedule(UUID, TEXT, BIGINT, JSONB);
DROP FUNCTION IF EXISTS public.get_study_plans_for_academic_unit(BIGINT);
DROP FUNCTION IF EXISTS public.get_study_plans_for_campus_and_academic_unit(BIGINT, BIGINT);

-- ============================================================================
-- 2. group_code SMALLINT -> group_number INTEGER (rename, widen, new CHECK)
--    UNIQUE (course_offering_id, group_number) is preserved across the rename.
-- ============================================================================
ALTER TABLE public.course_offering_group
  DROP CONSTRAINT IF EXISTS course_offering_group_code_range_check;

ALTER TABLE public.course_offering_group
  RENAME COLUMN group_code TO group_number;

ALTER TABLE public.course_offering_group
  ALTER COLUMN group_number TYPE INTEGER;

ALTER TABLE public.course_offering_group
  ADD CONSTRAINT course_offering_group_number_nonnegative
  CHECK (group_number >= 0);

COMMENT ON COLUMN public.course_offering_group.group_number IS 'Group number within the offering (INTEGER >= 0 since 0187; was group_code SMALLINT since 0146). Unique per offering via course_offering_group_unique.';

-- ============================================================================
-- 3. external_plan_id INTEGER -> TEXT
-- ============================================================================
ALTER TABLE public.study_plan
  ALTER COLUMN external_plan_id TYPE TEXT
  USING (external_plan_id::TEXT);

COMMENT ON COLUMN public.study_plan.external_plan_id IS 'External plan identifier from the upstream system. TEXT since 0187: other universities use non-numeric plan ids (e.g. ''B06-2025''); numeric ids migrate losslessly (''412'').';

-- ============================================================================
-- 4. RECREATE v_schedule_courses (group_number INTEGER in JSON, natural order)
-- ============================================================================
CREATE VIEW public.v_schedule_courses
WITH (security_invoker = true)
AS
SELECT
  co.id AS offering_id,
  co.course_id,
  c.code AS course_code,
  c.name AS course_name,
  co.credits_snapshot,
  co.weekly_hours_snapshot,
  co.course_type,
  co.academic_unit_id,
  au.name AS academic_unit_name,
  co.campus_id,
  co.academic_term_id,
  at.display_name AS term_display_name,
  COALESCE(
    (SELECT json_agg(
      jsonb_build_object(
        'group_id', g.id,
        'group_number', g.group_number,
        'group_type', g.group_type,
        'capacity', g.capacity,
        'professors', (
          SELECT json_agg(
            jsonb_build_object('id', p.id, 'name', p.full_name)
            ORDER BY p.full_name
          )
          FROM public.professor p
          JOIN public.course_offering_group_professor cogp ON cogp.professor_id = p.id
          WHERE cogp.course_offering_group_id = g.id
            AND cogp.is_active = true
        ),
        'meetings', (
          SELECT json_agg(
            jsonb_build_object(
              'weekday', com.weekday,
              'starts_at', com.starts_at::text,
              'ends_at', com.ends_at::text,
              'classroom', com.classroom
            ) ORDER BY com.weekday, com.starts_at
          )
          FROM public.course_offering_meeting com
          WHERE com.course_offering_group_id = g.id
            AND com.is_active = true
        )
      ) ORDER BY g.group_number
    )
    FROM public.course_offering_group g
    WHERE g.course_offering_id = co.id
      AND g.is_active = true),
    '[]'::json
  ) AS groups
FROM public.course_offering co
JOIN public.course c ON co.course_id = c.id
JOIN public.academic_unit au ON co.academic_unit_id = au.id
JOIN public.academic_term at ON at.id = co.academic_term_id
WHERE co.is_active = true;

COMMENT ON VIEW public.v_schedule_courses IS 'Flat course offerings for the schedule builder. Groups carry group_number INTEGER (since 0187). university_id column added in 0189.';

-- ============================================================================
-- 5. RECREATE get_course_latest_term_groups (RETURNS group_number INTEGER;
--    placeholder rule must share the course's university)
-- ============================================================================
CREATE FUNCTION public.get_course_latest_term_groups(
  p_course_id bigint,
  p_campus_id bigint DEFAULT NULL::bigint,
  p_academic_unit_id bigint DEFAULT NULL::bigint,
  p_academic_term_id bigint DEFAULT NULL::bigint,
  p_study_plan_id bigint DEFAULT NULL::bigint
)
 RETURNS TABLE(
  academic_term_id bigint,
  term_display_name text,
  term_year integer,
  term_period_number integer,
  source_course_id bigint,
  source_course_code text,
  source_course_name text,
  group_id bigint,
  group_number integer,
  group_type text,
  capacity integer,
  campus_id bigint,
  campus_name text,
  professors jsonb,
  meetings jsonb
 )
 LANGUAGE sql
 STABLE
 SET search_path TO 'public'
AS $function$
WITH placeholder_course AS (
  SELECT c.id AS course_id
  FROM public.course c
  JOIN public.schedule_equivalence_placeholder_course sep
    ON sep.is_active = TRUE
   AND sep.university_id = c.university_id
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
),
selected_term AS (
  SELECT
    at.id,
    at.display_name,
    at.year,
    at.period_number
  FROM public.course_offering co
  JOIN public.academic_term at ON at.id = co.academic_term_id
  WHERE co.course_id IN (SELECT course_id FROM related_courses)
    AND co.is_active = TRUE
    AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
    AND (p_academic_unit_id IS NULL OR co.academic_unit_id = p_academic_unit_id)
    AND EXISTS (
      SELECT 1
      FROM public.course_offering_group g
      WHERE g.course_offering_id = co.id
        AND g.is_active = TRUE
    )
    AND (p_academic_term_id IS NULL OR at.id = p_academic_term_id)
  ORDER BY at.year DESC, at.period_number DESC, at.id DESC
  LIMIT 1
)
SELECT
  st.id AS academic_term_id,
  st.display_name AS term_display_name,
  st.year AS term_year,
  st.period_number AS term_period_number,
  c.id AS source_course_id,
  c.code AS source_course_code,
  c.name AS source_course_name,
  g.id AS group_id,
  g.group_number,
  g.group_type,
  g.capacity,
  co.campus_id,
  cp.name AS campus_name,
  COALESCE((
    SELECT jsonb_agg(
      jsonb_build_object(
        'id', p.id,
        'name', p.full_name
      )
      ORDER BY p.full_name
    )
    FROM public.course_offering_group_professor cogp
    JOIN public.professor p ON p.id = cogp.professor_id
    WHERE cogp.course_offering_group_id = g.id
      AND cogp.is_active = TRUE
  ), '[]'::jsonb) AS professors,
  COALESCE((
    SELECT jsonb_agg(
      jsonb_build_object(
        'weekday', com.weekday,
        'starts_at', com.starts_at::TEXT,
        'ends_at', com.ends_at::TEXT,
        'classroom', com.classroom
      )
      ORDER BY com.weekday, com.starts_at
    )
    FROM public.course_offering_meeting com
    WHERE com.course_offering_group_id = g.id
      AND com.is_active = true
  ), '[]'::jsonb) AS meetings
FROM selected_term st
JOIN public.course_offering co ON co.academic_term_id = st.id
JOIN public.course c ON c.id = co.course_id
JOIN public.course_offering_group g ON g.course_offering_id = co.id
  AND g.is_active = TRUE
LEFT JOIN public.campus cp ON cp.id = co.campus_id
WHERE co.course_id IN (SELECT course_id FROM related_courses)
  AND co.is_active = TRUE
  AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
  AND (p_academic_unit_id IS NULL OR co.academic_unit_id = p_academic_unit_id)
ORDER BY
  g.group_number,
  g.id;
$function$;

COMMENT ON FUNCTION public.get_course_latest_term_groups IS 'Returns groups (group_number INTEGER since 0187) for a course in the selected term. Placeholder expansion is university-scoped. p_university_id scoping lands in 0189.';

-- ============================================================================
-- 6. RECREATE save_user_schedule (old signature; groupNumber JSON integer;
--    university scoping lands in 0189 — same release train)
-- ============================================================================
CREATE FUNCTION public.save_user_schedule(
  p_user_id uuid,
  p_name text,
  p_academic_term_id bigint,
  p_group_lookups jsonb
)
RETURNS TABLE(id bigint, name text, academic_term_id bigint, created_at timestamp with time zone, updated_at timestamp with time zone)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public'
AS $function$
DECLARE
  v_schedule_id BIGINT;
  v_inserted_count INTEGER;
BEGIN
  IF p_user_id IS NULL THEN
    RAISE EXCEPTION 'User ID is required' USING ERRCODE = '28000';
  END IF;

  IF p_name IS NULL OR trim(p_name) = '' THEN
    RAISE EXCEPTION 'El nombre del horario es requerido' USING ERRCODE = '22023';
  END IF;

  IF p_group_lookups IS NULL OR jsonb_typeof(p_group_lookups) <> 'array' THEN
    RAISE EXCEPTION 'Los grupos seleccionados son invalidos' USING ERRCODE = '22023';
  END IF;

  INSERT INTO public.saved_schedule (user_id, name, academic_term_id)
  VALUES (p_user_id, trim(p_name), p_academic_term_id)
  RETURNING saved_schedule.id INTO v_schedule_id;

  WITH requested_groups AS (
    SELECT DISTINCT
      upper(trim(item->>'courseCode')) AS course_code,
      (trim(item->>'groupNumber'))::INTEGER AS group_number,
      CASE
        WHEN item ? 'campusId' AND item->>'campusId' ~ '^\d+$'
          THEN (item->>'campusId')::BIGINT
        ELSE NULL
      END AS campus_id
    FROM jsonb_array_elements(p_group_lookups) AS item
    WHERE item ? 'courseCode'
      AND item ? 'groupNumber'
      AND trim(item->>'courseCode') <> ''
      AND trim(item->>'groupNumber') ~ '^\d+$'
  ),
  resolved_groups AS (
    SELECT DISTINCT ON (rg.course_code, rg.group_number)
      cog.id AS course_offering_group_id
    FROM requested_groups rg
    JOIN public.course c
      ON c.code = rg.course_code
    JOIN public.course_offering co
      ON co.course_id = c.id
     AND co.academic_term_id = p_academic_term_id
     AND co.is_active = true
    JOIN public.course_offering_group cog
      ON cog.course_offering_id = co.id
     AND cog.group_number = rg.group_number
     AND (cog.is_active IS NULL OR cog.is_active = true)
    ORDER BY
      rg.course_code,
      rg.group_number,
      (rg.campus_id IS NOT NULL AND co.campus_id = rg.campus_id) DESC,
      co.id
  ),
  inserted_items AS (
    INSERT INTO public.saved_schedule_item (
      saved_schedule_id,
      course_offering_group_id
    )
    SELECT DISTINCT
      v_schedule_id,
      rg.course_offering_group_id
    FROM resolved_groups rg
    ON CONFLICT (saved_schedule_id, course_offering_group_id) DO NOTHING
    RETURNING 1
  )
  SELECT count(*) INTO v_inserted_count
  FROM inserted_items;

  IF v_inserted_count = 0 THEN
    DELETE FROM public.saved_schedule WHERE saved_schedule.id = v_schedule_id;
    RAISE EXCEPTION 'No se encontraron grupos validos para guardar' USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  SELECT
    s.id,
    s.name,
    s.academic_term_id,
    s.created_at,
    s.updated_at
  FROM public.saved_schedule s
  WHERE s.id = v_schedule_id;
END;
$function$;

COMMENT ON FUNCTION public.save_user_schedule(uuid, text, bigint, jsonb) IS 'Creates a saved schedule; groups resolve by (courseCode, groupNumber INTEGER, term). University scoping via p_university_id lands in 0189. Fails and rolls back when no group matches.';

-- ============================================================================
-- 7. RECREATE study-plan listing functions (external_plan_id TEXT; newest-first
--    ordering preserved for numeric ids via numeric-aware DESC)
-- ============================================================================
CREATE FUNCTION public.get_study_plans_for_academic_unit(p_academic_unit_id bigint)
 RETURNS TABLE(id bigint, academic_unit_id bigint, external_plan_id text, name text, academic_degree text, modality_name text)
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
BEGIN
  RETURN QUERY
  SELECT
    sp.id,
    sp.academic_unit_id,
    sp.external_plan_id,
    sp.external_plan_id || ' - ' || sp.name AS name,
    sp.academic_degree,
    am.name AS modality_name
  FROM public.study_plan sp
  LEFT JOIN public.academic_modality am ON sp.academic_modality_id = am.id
  WHERE sp.academic_unit_id = p_academic_unit_id
    AND sp.is_active = true
    AND (am.id IS NULL OR am.is_active = true)
  ORDER BY
    CASE WHEN sp.external_plan_id ~ '^[0-9]+$' THEN sp.external_plan_id::bigint ELSE NULL END DESC NULLS LAST,
    sp.external_plan_id DESC;
END;
$function$;

CREATE FUNCTION public.get_study_plans_for_campus_and_academic_unit(p_academic_unit_id bigint, p_campus_id bigint)
 RETURNS TABLE(id bigint, academic_unit_id bigint, external_plan_id text, name text, academic_degree text)
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
BEGIN
  RETURN QUERY
  SELECT
    sp.id,
    sp.academic_unit_id,
    sp.external_plan_id,
    sp.external_plan_id || ' - ' || sp.name AS name,
    sp.academic_degree
  FROM public.study_plan sp
  WHERE sp.academic_unit_id = p_academic_unit_id
    AND sp.is_active = true
    AND (
      sp.id IN (
        SELECT study_plan_id
        FROM public.study_plan_campus
        WHERE campus_id = p_campus_id
          AND is_active = true
      )
      OR NOT EXISTS (
        SELECT 1
        FROM public.study_plan_campus
        WHERE study_plan_id = sp.id
          AND is_active = true
      )
    )
  ORDER BY
    CASE WHEN sp.external_plan_id ~ '^[0-9]+$' THEN sp.external_plan_id::bigint ELSE NULL END DESC NULLS LAST,
    sp.external_plan_id DESC;
END;
$function$;

-- ============================================================================
-- 8. ROOM: retire the ITCR-only building shape from 0148.
--    Drops room_building_format_check (^[A-Z0-9]{1,5}$) and
--    room_number_range_check (BETWEEN 0 AND 999). Replaced by:
--      * building length 1..20 after btrim (the API accepts a relaxed shape
--        ^[A-Z0-9 _./-]{1,20}$; the DB enforces only the length bound, the same
--        posture as other free-text identifiers);
--      * number >= 0 (SMALLINT storage still bounds the top at 32767).
--    The UNIQUE (campus_id, building, number) constraint is untouched, so
--    relaxing the number CHECK cannot create duplicate rooms.
-- ============================================================================
ALTER TABLE public.room
  DROP CONSTRAINT IF EXISTS room_building_format_check;
ALTER TABLE public.room
  DROP CONSTRAINT IF EXISTS room_number_range_check;

ALTER TABLE public.room
  ADD CONSTRAINT room_building_length_check
  CHECK (char_length(btrim(building)) BETWEEN 1 AND 20) NOT VALID;
ALTER TABLE public.room VALIDATE CONSTRAINT room_building_length_check;

ALTER TABLE public.room
  ADD CONSTRAINT room_number_nonnegative
  CHECK (number >= 0) NOT VALID;
ALTER TABLE public.room VALIDATE CONSTRAINT room_number_nonnegative;

COMMENT ON COLUMN public.room.building IS 'Building identifier as published by the owning university (length 1..20 after trim since 0187; no longer restricted to the ITCR ^[A-Z0-9]{1,5}$ shape from 0148).';
COMMENT ON COLUMN public.room.number IS 'Room number within the building (>= 0 since 0187; was BETWEEN 0 AND 999 in 0148). Uniqueness stays (campus_id, building, number).';

-- ============================================================================
-- 9. GRANTS (guarded hyperdrive pattern + anon/authenticated where prior code granted)
-- ============================================================================
GRANT SELECT ON public.v_schedule_courses TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT) TO anon, authenticated;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT SELECT ON public.v_schedule_courses TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.save_user_schedule(UUID, TEXT, BIGINT, JSONB) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_study_plans_for_academic_unit(BIGINT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_study_plans_for_campus_and_academic_unit(BIGINT, BIGINT) TO hyperdrive_role;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT SELECT ON public.v_schedule_courses TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.save_user_schedule(UUID, TEXT, BIGINT, JSONB) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_study_plans_for_academic_unit(BIGINT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_study_plans_for_campus_and_academic_unit(BIGINT, BIGINT) TO hyperdrive_user;
  END IF;
END $$;

-- ============================================================================
-- 10. VERIFY
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname IN ('room_building_format_check','room_number_range_check')) THEN
    RAISE EXCEPTION '0187 VERIFY FAILED: legacy room CHECK constraints still exist.';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'room_building_length_check' AND convalidated) THEN
    RAISE EXCEPTION '0187 VERIFY FAILED: room_building_length_check missing or not validated.';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='course_offering_group' AND column_name='group_code') THEN
    RAISE EXCEPTION '0187 VERIFY FAILED: group_code column still exists after rename.';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema='public' AND table_name='course_offering_group'
                   AND column_name='group_number' AND data_type='integer' AND is_nullable='NO') THEN
    RAISE EXCEPTION '0187 VERIFY FAILED: group_number is not INTEGER NOT NULL.';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema='public' AND table_name='study_plan'
               AND column_name='external_plan_id' AND data_type <> 'text') THEN
    RAISE EXCEPTION '0187 VERIFY FAILED: study_plan.external_plan_id is not TEXT.';
  END IF;
  IF EXISTS (SELECT 1 FROM public.course_offering_group WHERE group_number < 0) THEN
    RAISE EXCEPTION '0187 VERIFY FAILED: negative group_number present.';
  END IF;
END $$;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT column_name, data_type, is_nullable FROM information_schema.columns
--     WHERE table_name='course_offering_group' AND column_name IN ('group_code','group_number');
--   SELECT group_number FROM public.course_offering_group LIMIT 5;  -- integers
--   SELECT external_plan_id, pg_typeof(external_plan_id) FROM public.study_plan LIMIT 3;
--   -- duplicate group_number in one offering must fail (rolled-back tx):
--   BEGIN; INSERT INTO public.course_offering_group (course_offering_id, group_number, group_type, capacity)
--     SELECT course_offering_id, group_number, 'REGULAR', 10 FROM public.course_offering_group LIMIT 1; ROLLBACK;
-- ============================================================================
