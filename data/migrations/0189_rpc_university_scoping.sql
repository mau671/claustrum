-- 0189_rpc_university_scoping.sql
-- Multi-university RPC scoping (clean cut, no dual overloads): every live
-- catalog/search RPC gains a trailing p_university_id BIGINT DEFAULT NULL.
-- Why DEFAULT NULL + fail-closed instead of a bare required parameter?
-- PostgreSQL forbids a required (no-default) parameter after defaulted ones
-- ("input parameters after one with a default value must also have defaults",
-- verified on PG17) and most of these signatures are mostly-defaulted.
-- Semantics:
--   * PLpgSQL functions RAISE 'p_university_id is required' (22023) and raise
--     on anchor mismatch (campus/plan/unit/term of another university).
--   * LANGUAGE sql functions filter on university_id = p_university_id, so a
--     NULL yields zero rows (fail closed, never cross-tenant rows).
-- get_active_academic_terms is the exception: its only parameter is required
-- (old 0-arg signature DROPped).
--
-- Group payloads now carry group_number INTEGER (0187): JSON ordering uses the
-- JSON number itself (no ::int casts of text), and save_user_schedule resolves
-- by (university, course_code, group_number, term).
--
-- DELIBERATE NON-SCOPE (already tenant-anchored by id): get_academic_terms_by_plan,
-- get_suggested_academic_term, get_course_recent_professors,
-- refresh_professor_stats_for_professor (professor-anchored; search filters via
-- the professor join), get_campuses_for_university (already scoped).
-- get_user_saved_schedule_group_lookups does not exist (dropped in 0157) and is
-- not resurrected; likewise search_professor_review_courses and
-- get_course_evaluations stay dead (their API surfaces use direct SQL).
--
-- DEPLOY ORDER: apply together with the API release that passes p_university_id
-- and the groupNumber payload (schedules.ts, professors.ts, terms.ts). The
-- 0187->0189 window only degrades group ordering in the schedule trio.
--
-- LOCK RISK: DROP/CREATE FUNCTION + CREATE OR REPLACE VIEW take brief
-- ACCESS EXCLUSIVE on the objects only. No table locks.
--
-- REVERSIBILITY: signatures are contract; forward-fix only.
--
-- POST-MERGE RECONCILIATION: the remote branch landed
-- 0183_professor_reviews_pagination.sql (get_professor_reviews_public rewritten
-- pagination-first) and 0184_professor_review_summary_single_pass.sql
-- (get_professor_review_summary single-pass scores) BEFORE this refactor was
-- renumbered to 0185-0190. Sections 5 below therefore adopt those POST-0184
-- bodies verbatim and add ONLY the university anchor + p_university_id, so the
-- remote optimizations (page-before-aggregation, param-side cast, single-pass)
-- are preserved. No other live RPC was changed by the remote migrations.
--
-- POST-APPLICATION VERIFICATION QUERIES: see footer.

BEGIN;
SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 0. DROP OLD SIGNATURES (explicit; no dual overloads survive)
-- ============================================================================
DROP FUNCTION IF EXISTS public.search_professor_review_stats(TEXT, NUMERIC, INTEGER, INTEGER, BOOLEAN, TEXT, BOOLEAN, INTEGER, INTEGER);
DROP FUNCTION IF EXISTS public.get_professor_review_courses(TEXT, INTEGER);
DROP FUNCTION IF EXISTS public.get_professor_offering_terms(TEXT, INTEGER);
DROP FUNCTION IF EXISTS public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[]);
DROP FUNCTION IF EXISTS public.get_professor_review_summary(TEXT);
DROP FUNCTION IF EXISTS public.get_course_detail_related_courses(BIGINT, BIGINT, INTEGER, INTEGER);
DROP FUNCTION IF EXISTS public.is_schedule_placeholder_course(BIGINT, BIGINT);
DROP FUNCTION IF EXISTS public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT);
DROP FUNCTION IF EXISTS public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT);
DROP FUNCTION IF EXISTS public.get_schedule_courses(UUID, BIGINT, BIGINT, BIGINT, BIGINT, BOOLEAN, BOOLEAN);
DROP FUNCTION IF EXISTS public.get_schedule_courses_by_study_plan(BIGINT, BIGINT, BIGINT, BOOLEAN);
DROP FUNCTION IF EXISTS public.get_schedule_courses_by_academic_unit(BIGINT, BIGINT, BIGINT, BOOLEAN);
DROP FUNCTION IF EXISTS public.get_active_academic_terms();
DROP FUNCTION IF EXISTS public.get_user_profile_with_context(UUID);
DROP FUNCTION IF EXISTS public.save_user_schedule(UUID, TEXT, BIGINT, JSONB);

-- ============================================================================
-- 1. v_schedule_courses: append university_id as the LAST column
-- ============================================================================
CREATE OR REPLACE VIEW public.v_schedule_courses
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
  ) AS groups,
  c.university_id
FROM public.course_offering co
JOIN public.course c ON co.course_id = c.id
JOIN public.academic_unit au ON co.academic_unit_id = au.id
JOIN public.academic_term at ON at.id = co.academic_term_id
WHERE co.is_active = true;

COMMENT ON VIEW public.v_schedule_courses IS 'Flat course offerings for the schedule builder. Groups carry group_number INTEGER (0187). university_id (0189, last column) comes from course.university_id; scoped schedule RPCs MUST filter on it BEFORE grouping by course_code, because codes collide across universities.';

-- ============================================================================
-- 2. get_active_academic_terms(p_university_id) -- sole required parameter.
--    University derives via academic_modality (no column on academic_term).
-- ============================================================================
CREATE FUNCTION public.get_active_academic_terms(p_university_id BIGINT)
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
    AND p_university_id IS NOT NULL
    AND am.university_id = p_university_id
  ORDER BY at.year DESC, at.period_number DESC;
END;
$$;

-- ============================================================================
-- 3. search_professor_review_stats (0181 body + university filter via professor)
-- ============================================================================
CREATE FUNCTION public.search_professor_review_stats(
  p_query TEXT DEFAULT NULL,
  p_min_avg_score NUMERIC DEFAULT NULL,
  p_min_review_count INTEGER DEFAULT 0,
  p_academic_unit_id INTEGER DEFAULT NULL,
  p_only_with_approved_reviews BOOLEAN DEFAULT false,
  p_sort_by TEXT DEFAULT 'reviews',
  p_sort_desc BOOLEAN DEFAULT true,
  p_limit INTEGER DEFAULT 25,
  p_offset INTEGER DEFAULT 0,
  p_university_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  professor_id TEXT,
  professor_name TEXT,
  approved_review_count BIGINT,
  average_overall_score NUMERIC,
  average_ease_score NUMERIC,
  average_quality_score NUMERIC,
  average_clarity_score NUMERIC,
  courses_reviewed_count BIGINT,
  last_approved_review_at TIMESTAMPTZ,
  search_rank REAL,
  academic_unit TEXT,
  total_count BIGINT
)
LANGUAGE SQL
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
  WITH query_words AS (
    SELECT public.immutable_unaccent(w) AS word
    FROM unnest(regexp_split_to_array(trim(COALESCE(p_query, '')), '\s+')) AS w
    WHERE trim(w) <> ''
  ),
  filtered AS (
    SELECT
      p.id::TEXT AS professor_id,
      p.full_name AS professor_name,
      ps.approved_review_count,
      ps.average_overall_score,
      ps.average_ease_score,
      ps.average_quality_score,
      ps.average_clarity_score,
      ps.courses_reviewed_count,
      ps.last_approved_review_at,
      CASE
        WHEN NOT EXISTS (SELECT 1 FROM query_words) THEN 0::REAL
        ELSE 1::REAL
      END AS search_rank,
      ps.academic_unit
    FROM public.professor_stats ps
    JOIN public.professor p ON p.id = ps.professor_id
    WHERE p.is_active = TRUE
      AND p.university_id = p_university_id
      AND (
        NOT EXISTS (SELECT 1 FROM query_words)
        OR NOT EXISTS (
          SELECT 1
          FROM query_words qw
          WHERE ps.unaccent_full_name NOT ILIKE '%' || qw.word || '%'
        )
      )
      AND (
        p_only_with_approved_reviews = false
        OR EXISTS (
          SELECT 1
          FROM public.professor_review pr
          WHERE pr.professor_id = ps.professor_id
            AND pr.status = 'approved'
            AND pr.is_active = TRUE
        )
      )
      AND ps.approved_review_count >= GREATEST(COALESCE(p_min_review_count, 0), 0)
      AND (
        p_min_avg_score IS NULL
        OR ps.average_overall_score >= p_min_avg_score
      )
      AND (
        p_academic_unit_id IS NULL
        OR ps.academic_unit_id = p_academic_unit_id
      )
  )
  SELECT
    f.professor_id,
    f.professor_name,
    f.approved_review_count,
    f.average_overall_score,
    f.average_ease_score,
    f.average_quality_score,
    f.average_clarity_score,
    f.courses_reviewed_count,
    f.last_approved_review_at,
    f.search_rank,
    f.academic_unit,
    COUNT(*) OVER ()::BIGINT AS total_count
  FROM filtered f
  ORDER BY
    f.search_rank DESC,
    CASE WHEN p_sort_by = 'reviews' AND p_sort_desc THEN f.approved_review_count END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'reviews' AND NOT p_sort_desc THEN f.approved_review_count END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'score' AND p_sort_desc THEN f.average_overall_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'score' AND NOT p_sort_desc THEN f.average_overall_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'ease' AND p_sort_desc THEN f.average_ease_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'ease' AND NOT p_sort_desc THEN f.average_ease_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'quality' AND p_sort_desc THEN f.average_quality_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'quality' AND NOT p_sort_desc THEN f.average_quality_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'clarity' AND p_sort_desc THEN f.average_clarity_score END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'clarity' AND NOT p_sort_desc THEN f.average_clarity_score END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'name' AND p_sort_desc THEN f.professor_name END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'name' AND NOT p_sort_desc THEN f.professor_name END ASC NULLS LAST,
    CASE WHEN p_sort_by = 'date' AND p_sort_desc THEN f.last_approved_review_at END DESC NULLS LAST,
    CASE WHEN p_sort_by = 'date' AND NOT p_sort_desc THEN f.last_approved_review_at END ASC NULLS LAST,
    f.approved_review_count DESC,
    f.professor_name ASC
  LIMIT LEAST(GREATEST(p_limit, 1), 200)
  OFFSET GREATEST(p_offset, 0);
$$;

-- ============================================================================
-- 4. get_professor_review_courses / get_professor_offering_terms
-- ============================================================================
CREATE FUNCTION public.get_professor_review_courses(
  p_professor_id TEXT,
  p_limit INTEGER DEFAULT 200,
  p_university_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  id BIGINT,
  code TEXT,
  name TEXT
)
LANGUAGE SQL
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
  SELECT
    c.id,
    c.code,
    c.name
  FROM public.course c
  WHERE c.university_id = p_university_id
    AND EXISTS (
      SELECT 1
      FROM public.professor pr
      WHERE pr.id::text = p_professor_id
        AND pr.university_id = p_university_id
    )
    AND EXISTS (
      SELECT 1
      FROM public.course_offering_group_professor cogp
      JOIN public.course_offering_group cog ON cog.id = cogp.course_offering_group_id
      JOIN public.course_offering co ON co.id = cog.course_offering_id
      WHERE cogp.professor_id::text = p_professor_id
        AND co.course_id = c.id
        AND co.is_active = TRUE
    )
  ORDER BY c.code ASC
  LIMIT GREATEST(1, LEAST(COALESCE(p_limit, 200), 500));
$$;

CREATE FUNCTION public.get_professor_offering_terms(
  p_professor_id TEXT,
  p_limit INTEGER DEFAULT 200,
  p_university_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  id BIGINT,
  academic_modality_id BIGINT,
  year INTEGER,
  period_number INTEGER,
  modality TEXT,
  display_name TEXT
)
LANGUAGE SQL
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
    AND am.university_id = p_university_id
    AND EXISTS (
      SELECT 1 FROM public.professor pr
      WHERE pr.id::text = p_professor_id AND pr.university_id = p_university_id
    )
  ORDER BY at.year DESC, at.period_number DESC, at.id DESC
  LIMIT GREATEST(1, LEAST(COALESCE(p_limit, 200), 500));
$$;

-- ============================================================================
-- 5. get_professor_reviews_public / get_professor_review_summary
--    RECONCILED post-merge: bodies are the REMOTE 0183 (pagination-first) and
--    0184 (single-pass overall score) versions verbatim, plus ONLY the
--    university anchor (professor must belong to p_university_id) and the
--    trailing p_university_id parameter. Remote optimizations are preserved:
--    page-before-aggregation, param-side cast for the index, no correlated
--    VALUES subquery in the summary.
-- ============================================================================
CREATE FUNCTION public.get_professor_reviews_public(
  p_professor_id TEXT,
  p_limit INTEGER DEFAULT 10,
  p_offset INTEGER DEFAULT 0,
  p_user_id UUID DEFAULT NULL,
  p_course_ids INTEGER[] DEFAULT NULL,
  p_university_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  review_id BIGINT,
  professor_id TEXT,
  courses JSONB,
  comment TEXT,
  ease_score NUMERIC,
  quality_score NUMERIC,
  clarity_score NUMERIC,
  fairness_score NUMERIC,
  attendance_required BOOLEAN,
  grade_received TEXT,
  engagement_level SMALLINT,
  tags TEXT[],
  status public.professor_review_status,
  created_at TIMESTAMPTZ,
  like_count BIGINT,
  dislike_count BIGINT,
  my_reaction TEXT,
  total_count BIGINT
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  WITH filtered AS (
    SELECT
      pr.id AS review_id,
      pr.professor_id::text AS professor_id,
      pr.comment,
      pr.ease_score,
      pr.quality_score,
      pr.clarity_score,
      pr.fairness_score,
      pr.attendance_required,
      pr.grade_received,
      pr.engagement_level,
      pr.tags,
      pr.status,
      pr.created_at
    FROM public.professor_review pr
    WHERE pr.professor_id = CASE
        WHEN p_professor_id ~ '^[0-9]+$' THEN p_professor_id::BIGINT
        ELSE NULL
      END
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
      AND EXISTS (
        SELECT 1 FROM public.professor p
        WHERE p.id::text = p_professor_id AND p.university_id = p_university_id
      )
      AND (
        p_course_ids IS NULL
        OR EXISTS (
          SELECT 1
          FROM public.professor_review_course prc
          WHERE prc.review_id = pr.id
            AND prc.course_id = ANY(p_course_ids)
        )
      )
  ),
  page AS (
    SELECT *
    FROM filtered
    ORDER BY created_at DESC, review_id DESC
    LIMIT LEAST(GREATEST(p_limit, 1), 100)
    OFFSET GREATEST(p_offset, 0)
  ),
  total AS (
    SELECT COUNT(*)::BIGINT AS total_count
    FROM filtered
  ),
  page_courses AS (
    SELECT
      p.review_id,
      COALESCE(
        jsonb_agg(
          jsonb_build_object('id', c.id, 'code', c.code, 'name', c.name)
          ORDER BY c.code, c.name, c.id
        ) FILTER (WHERE c.id IS NOT NULL),
        '[]'::jsonb
      ) AS courses
    FROM page p
    LEFT JOIN public.professor_review_course prc ON prc.review_id = p.review_id
    LEFT JOIN public.course c ON c.id = prc.course_id
    GROUP BY p.review_id
  ),
  page_reactions AS (
    SELECT
      prr.review_id,
      COUNT(*) FILTER (WHERE prr.reaction = 'like')::BIGINT AS like_count,
      COUNT(*) FILTER (WHERE prr.reaction = 'dislike')::BIGINT AS dislike_count
    FROM public.professor_review_reaction prr
    JOIN page p ON p.review_id = prr.review_id
    GROUP BY prr.review_id
  )
  SELECT
    p.review_id,
    p.professor_id,
    COALESCE(pc.courses, '[]'::jsonb) AS courses,
    p.comment,
    p.ease_score,
    p.quality_score,
    p.clarity_score,
    p.fairness_score,
    p.attendance_required,
    p.grade_received,
    p.engagement_level,
    p.tags,
    p.status,
    p.created_at,
    COALESCE(pr.like_count, 0)::BIGINT AS like_count,
    COALESCE(pr.dislike_count, 0)::BIGINT AS dislike_count,
    mr.reaction AS my_reaction,
    t.total_count
  FROM page p
  CROSS JOIN total t
  LEFT JOIN page_courses pc ON pc.review_id = p.review_id
  LEFT JOIN page_reactions pr ON pr.review_id = p.review_id
  LEFT JOIN public.professor_review_reaction mr
    ON mr.review_id = p.review_id
   AND p_user_id IS NOT NULL
   AND mr.user_id = p_user_id
  ORDER BY p.created_at DESC, p.review_id DESC;
$$;

CREATE FUNCTION public.get_professor_review_summary(p_professor_id text, p_university_id bigint DEFAULT NULL)
 RETURNS TABLE(professor_id text, approved_review_count bigint, average_overall_score numeric, average_ease_score numeric, average_quality_score numeric, average_clarity_score numeric, average_fairness_score numeric, would_take_again_percentage numeric, tag_counts jsonb)
 LANGUAGE sql
 STABLE
 SET search_path TO 'public'
AS $$
  WITH approved AS (
    SELECT pr.*
    FROM public.professor_review pr
    WHERE pr.professor_id = CASE WHEN p_professor_id ~ '^[0-9]+$' THEN p_professor_id::BIGINT ELSE NULL END
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
      AND EXISTS (
        SELECT 1 FROM public.professor p
        WHERE p.id::text = p_professor_id AND p.university_id = p_university_id
      )
  ),
  review_scores AS (
    SELECT
      a.*,
      (
        COALESCE(a.ease_score, 0)
        + COALESCE(a.quality_score, 0)
        + COALESCE(a.clarity_score, 0)
        + COALESCE(a.fairness_score, 0)
      ) / NULLIF(
        (CASE WHEN a.ease_score IS NOT NULL THEN 1 ELSE 0 END)
        + (CASE WHEN a.quality_score IS NOT NULL THEN 1 ELSE 0 END)
        + (CASE WHEN a.clarity_score IS NOT NULL THEN 1 ELSE 0 END)
        + (CASE WHEN a.fairness_score IS NOT NULL THEN 1 ELSE 0 END),
        0
      ) AS overall_score
    FROM approved a
  ),
  tag_agg AS (
    SELECT
      tag,
      COUNT(*)::BIGINT AS count
    FROM approved a,
    LATERAL unnest(a.tags) AS tag
    GROUP BY tag
  )
  SELECT
    p_professor_id AS professor_id,
    COUNT(*)::BIGINT AS approved_review_count,
    ROUND(AVG(rs.overall_score)::NUMERIC, 2) AS average_overall_score,
    ROUND(AVG(rs.ease_score)::NUMERIC, 2) AS average_ease_score,
    ROUND(AVG(rs.quality_score)::NUMERIC, 2) AS average_quality_score,
    ROUND(AVG(rs.clarity_score)::NUMERIC, 2) AS average_clarity_score,
    ROUND(AVG(rs.fairness_score)::NUMERIC, 2) AS average_fairness_score,
    ROUND(
      AVG(
        CASE
          WHEN 'Tomaría su clase nuevamente' = ANY(rs.tags)
            OR 'Tomaria su clase nuevamente' = ANY(rs.tags)
            THEN 1
          ELSE 0
        END
      )::NUMERIC * 100,
      2
    ) AS would_take_again_percentage,
    COALESCE(
      (
        SELECT jsonb_agg(jsonb_build_object('tag', t.tag, 'count', t.count) ORDER BY t.count DESC, t.tag ASC)
        FROM tag_agg t
      ),
      '[]'::jsonb
    ) AS tag_counts
  FROM review_scores rs;
$$;

-- ============================================================================
-- 6. is_schedule_placeholder_course / get_course_detail_related_courses /
--    get_course_offering_terms (course-anchored; placeholders university-scoped)
-- ============================================================================
CREATE FUNCTION public.is_schedule_placeholder_course(
  p_course_id BIGINT,
  p_study_plan_id BIGINT DEFAULT NULL,
  p_university_id BIGINT DEFAULT NULL
)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.course c
    JOIN public.schedule_equivalence_placeholder_course sep
      ON sep.is_active = TRUE
     AND sep.university_id = p_university_id
     AND (sep.study_plan_id IS NULL OR sep.study_plan_id = p_study_plan_id)
     AND (
       (sep.course_code IS NOT NULL AND sep.course_code = c.code)
       OR (
         sep.course_name_ilike_pattern IS NOT NULL
         AND c.name ILIKE sep.course_name_ilike_pattern
       )
     )
    WHERE c.id = p_course_id
      AND c.university_id = p_university_id
  );
$$;

CREATE FUNCTION public.get_course_detail_related_courses(
  p_study_plan_id BIGINT,
  p_course_id BIGINT,
  p_limit INTEGER DEFAULT 100,
  p_offset INTEGER DEFAULT 0,
  p_university_id BIGINT DEFAULT NULL
)
RETURNS TABLE (
  course_id BIGINT,
  course_code TEXT,
  course_name TEXT,
  course_credits INTEGER,
  course_weekly_hours INTEGER,
  relation_kind TEXT,
  is_placeholder BOOLEAN,
  has_offerings BOOLEAN,
  total_equivalents BIGINT
)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
WITH placeholder_state AS (
  SELECT public.is_schedule_placeholder_course(p_course_id, p_study_plan_id, p_university_id) AS is_placeholder
),
equivalents AS (
  SELECT DISTINCT
    c.id,
    c.code,
    c.name,
    c.default_credits,
    c.default_weekly_hours
  FROM public.course_relation cr
  JOIN public.course c ON c.id = cr.to_course_id
  WHERE p_study_plan_id IS NOT NULL
    AND cr.study_plan_id = p_study_plan_id
    AND cr.from_course_id = p_course_id
    AND cr.relation_type = 'EQUIVALENT'
    AND c.name IS DISTINCT FROM c.code
    AND c.university_id = p_university_id
),
equivalent_count AS (
  SELECT COUNT(*)::BIGINT AS total_count FROM equivalents
),
base_course AS (
  SELECT
    c.id,
    c.code,
    c.name,
    c.default_credits,
    c.default_weekly_hours
  FROM public.course c
  WHERE c.id = p_course_id
    AND c.university_id = p_university_id
),
paged_equivalents AS (
  SELECT *
  FROM equivalents
  ORDER BY code, id
  LIMIT p_limit
  OFFSET p_offset
)
SELECT
  bc.id AS course_id,
  bc.code AS course_code,
  bc.name AS course_name,
  bc.default_credits AS course_credits,
  bc.default_weekly_hours AS course_weekly_hours,
  'base'::TEXT AS relation_kind,
  ps.is_placeholder,
  EXISTS (
    SELECT 1
    FROM public.course_offering co
    WHERE co.course_id = bc.id
      AND co.is_active = TRUE
      AND EXISTS (
        SELECT 1
        FROM public.course_offering_group cog
        WHERE cog.course_offering_id = co.id
      )
  ) AS has_offerings,
  ec.total_count AS total_equivalents
FROM base_course bc
CROSS JOIN placeholder_state ps
CROSS JOIN equivalent_count ec
UNION ALL
SELECT
  eq.id AS course_id,
  eq.code AS course_code,
  eq.name AS course_name,
  eq.default_credits AS course_credits,
  eq.default_weekly_hours AS course_weekly_hours,
  'equivalent'::TEXT AS relation_kind,
  ps.is_placeholder,
  EXISTS (
    SELECT 1
    FROM public.course_offering co
    WHERE co.course_id = eq.id
      AND co.is_active = TRUE
      AND EXISTS (
        SELECT 1
        FROM public.course_offering_group cog
        WHERE cog.course_offering_id = co.id
      )
  ) AS has_offerings,
  ec.total_count AS total_equivalents
FROM paged_equivalents eq
CROSS JOIN placeholder_state ps
CROSS JOIN equivalent_count ec
ORDER BY relation_kind, course_code, course_id;
$$;

CREATE FUNCTION public.get_course_offering_terms(
  p_course_id BIGINT,
  p_campus_id BIGINT DEFAULT NULL,
  p_academic_unit_id BIGINT DEFAULT NULL,
  p_study_plan_id BIGINT DEFAULT NULL,
  p_university_id BIGINT DEFAULT NULL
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
   AND sep.university_id = p_university_id
   AND (sep.study_plan_id IS NULL OR sep.study_plan_id = p_study_plan_id)
   AND (
     (sep.course_code IS NOT NULL AND sep.course_code = c.code)
     OR (
       sep.course_name_ilike_pattern IS NOT NULL
       AND c.name ILIKE sep.course_name_ilike_pattern
     )
   )
  WHERE c.id = p_course_id
    AND c.university_id = p_university_id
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
JOIN public.campus cp ON cp.id = co.campus_id AND cp.university_id = p_university_id
WHERE co.course_id IN (SELECT course_id FROM related_courses)
  AND co.is_active = TRUE
  AND am.university_id = p_university_id
  AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
  AND (p_academic_unit_id IS NULL OR co.academic_unit_id = p_academic_unit_id)
  AND EXISTS (
    SELECT 1
    FROM public.course_offering_group cog
    WHERE cog.course_offering_id = co.id
  )
ORDER BY at.year DESC, at.period_number DESC, at.id DESC;
$$;

-- ============================================================================
-- 7. get_course_latest_term_groups (0187 body + university anchors;
--    RETURNS group_number INTEGER, natural numeric order, no text casts)
-- ============================================================================
CREATE FUNCTION public.get_course_latest_term_groups(
  p_course_id bigint,
  p_campus_id bigint DEFAULT NULL::bigint,
  p_academic_unit_id bigint DEFAULT NULL::bigint,
  p_academic_term_id bigint DEFAULT NULL::bigint,
  p_study_plan_id bigint DEFAULT NULL::bigint,
  p_university_id bigint DEFAULT NULL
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
   AND sep.university_id = p_university_id
   AND (sep.study_plan_id IS NULL OR sep.study_plan_id = p_study_plan_id)
   AND (
     (sep.course_code IS NOT NULL AND sep.course_code = c.code)
     OR (
       sep.course_name_ilike_pattern IS NOT NULL
       AND c.name ILIKE sep.course_name_ilike_pattern
     )
   )
  WHERE c.id = p_course_id
    AND c.university_id = p_university_id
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
  JOIN public.campus cp ON cp.id = co.campus_id AND cp.university_id = p_university_id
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
      AND com.is_active = TRUE
  ), '[]'::jsonb) AS meetings
FROM selected_term st
JOIN public.course_offering co ON co.academic_term_id = st.id
JOIN public.course c ON c.id = co.course_id
JOIN public.course_offering_group g ON g.course_offering_id = co.id
  AND g.is_active = TRUE
LEFT JOIN public.campus cp ON cp.id = co.campus_id
WHERE co.course_id IN (SELECT course_id FROM related_courses)
  AND co.is_active = TRUE
  AND c.university_id = p_university_id
  AND EXISTS (SELECT 1 FROM public.campus cp2 WHERE cp2.id = co.campus_id AND cp2.university_id = p_university_id)
  AND (p_campus_id IS NULL OR co.campus_id = p_campus_id)
  AND (p_academic_unit_id IS NULL OR co.academic_unit_id = p_academic_unit_id)
ORDER BY
  g.group_number,
  g.id;
$function$;

-- ============================================================================
-- 8. get_schedule_courses_by_study_plan (0132 body + guards + uni scoping).
--    DISTINCT ON (course_code) is safe ONLY because v.university_id =
--    p_university_id restricts the call to one university BEFORE grouping;
--    codes collide across universities by design after 0188. Group ordering
--    uses the JSON number itself (no text casts).
-- ============================================================================
CREATE FUNCTION public.get_schedule_courses_by_study_plan(
  p_academic_term_id bigint,
  p_campus_id bigint,
  p_study_plan_id bigint,
  p_include_other_campuses boolean DEFAULT false,
  p_university_id bigint DEFAULT NULL
)
 RETURNS TABLE(offering_id bigint, course_id bigint, course_code text, course_name text, credits integer, weekly_hours integer, course_type text, academic_unit_id bigint, academic_unit_name text, campus_id bigint, academic_term_id bigint, term_display_name text, groups json, level_number integer, level_label text, sort_order integer)
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
  v_plan_university BIGINT;
  v_campus_university BIGINT;
BEGIN
  IF p_university_id IS NULL THEN
    RAISE EXCEPTION 'p_university_id is required' USING ERRCODE = '22023';
  END IF;
  SELECT au.university_id INTO v_plan_university
  FROM public.study_plan sp JOIN public.academic_unit au ON au.id = sp.academic_unit_id
  WHERE sp.id = p_study_plan_id;
  IF v_plan_university IS DISTINCT FROM p_university_id THEN
    RAISE EXCEPTION 'El plan % no pertenece a la universidad %', p_study_plan_id, p_university_id USING ERRCODE = '22023';
  END IF;
  SELECT university_id INTO v_campus_university FROM public.campus WHERE id = p_campus_id;
  IF v_campus_university IS DISTINCT FROM p_university_id THEN
    RAISE EXCEPTION 'La sede % no pertenece a la universidad %', p_campus_id, p_university_id USING ERRCODE = '22023';
  END IF;

  RETURN QUERY
  WITH plan_courses AS (
    SELECT
      splc.course_id,
      spl.level_number,
      spl.level_label,
      splc.sort_order
    FROM public.study_plan_level_course splc
    JOIN public.study_plan_level spl ON splc.study_plan_level_id = spl.id
    WHERE spl.study_plan_id = p_study_plan_id
  ),
  placeholder_courses AS (
    SELECT pc.course_id, pc.level_number, pc.level_label, pc.sort_order
    FROM plan_courses pc
    JOIN public.course c ON c.id = pc.course_id
    JOIN public.schedule_equivalence_placeholder_course sep
      ON sep.is_active = TRUE
     AND sep.university_id = p_university_id
     AND (sep.study_plan_id IS NULL OR sep.study_plan_id = p_study_plan_id)
     AND (
       (sep.course_code IS NOT NULL AND sep.course_code = c.code)
       OR (
         sep.course_name_ilike_pattern IS NOT NULL
         AND c.name ILIKE sep.course_name_ilike_pattern
       )
     )
  ),
  equivalent_courses AS (
    SELECT DISTINCT
      cr.to_course_id AS course_id,
      pc.level_number,
      pc.level_label,
      pc.sort_order
    FROM public.course_relation cr
    JOIN placeholder_courses pc ON pc.course_id = cr.from_course_id
    WHERE cr.study_plan_id = p_study_plan_id
      AND cr.relation_type = 'EQUIVALENT'
  ),
  expanded_plan_courses AS (
    SELECT pc.course_id, pc.level_number, pc.level_label, pc.sort_order
    FROM plan_courses pc
    UNION
    SELECT ec.course_id, ec.level_number, ec.level_label, ec.sort_order
    FROM equivalent_courses ec
  ),
  schedule_courses AS (
    SELECT v.offering_id,
      v.course_id,
      v.course_code,
      v.course_name,
      v.credits_snapshot AS credits,
      v.weekly_hours_snapshot AS weekly_hours,
      v.course_type,
      v.academic_unit_id,
      v.academic_unit_name,
      v.campus_id,
      v.academic_term_id,
      v.term_display_name,
      v.groups,
      COALESCE(pc.level_number, 999) AS level_number,
      pc.level_label,
      COALESCE(pc.sort_order, 999) AS sort_order
    FROM public.v_schedule_courses v
    JOIN expanded_plan_courses pc ON pc.course_id = v.course_id
    WHERE v.academic_term_id = p_academic_term_id
      AND v.university_id = p_university_id
      AND (p_include_other_campuses OR v.campus_id = p_campus_id)
      AND (v.groups::jsonb <> '[]'::jsonb)
  ),
  base_courses AS (
    SELECT DISTINCT ON (sc.course_code)
      sc.offering_id,
      sc.course_id,
      sc.course_code,
      sc.course_name,
      sc.credits,
      sc.weekly_hours,
      sc.course_type,
      sc.academic_unit_id,
      sc.academic_unit_name,
      sc.campus_id,
      sc.academic_term_id,
      sc.term_display_name,
      sc.level_number,
      sc.level_label,
      sc.sort_order
    FROM schedule_courses sc
    ORDER BY sc.course_code, (sc.campus_id = p_campus_id) DESC, sc.offering_id
  ),
  group_rows AS (
    SELECT sc.course_code,
      (g.value || jsonb_build_object('campus_id', sc.campus_id)) AS group_obj
    FROM schedule_courses sc
    JOIN LATERAL jsonb_array_elements(sc.groups::jsonb) AS g(value) ON true
  ),
  grouped AS (
    SELECT gr.course_code,
      json_agg(group_obj ORDER BY group_obj->'group_number', (group_obj->>'campus_id')::bigint) AS groups
    FROM group_rows gr
    GROUP BY gr.course_code
  )
  SELECT bc.offering_id,
    bc.course_id,
    bc.course_code,
    bc.course_name,
    bc.credits,
    bc.weekly_hours,
    bc.course_type,
    bc.academic_unit_id,
    bc.academic_unit_name,
    bc.campus_id,
    bc.academic_term_id,
    bc.term_display_name,
    grouped.groups,
    bc.level_number,
    bc.level_label,
    bc.sort_order
  FROM base_courses bc
  JOIN grouped ON grouped.course_code = bc.course_code
  ORDER BY bc.level_number, bc.sort_order, bc.course_code;
END;
$function$;

-- ============================================================================
-- 9. get_schedule_courses_by_academic_unit (current body + guards + scoping)
-- ============================================================================
CREATE FUNCTION public.get_schedule_courses_by_academic_unit(
  p_academic_term_id bigint,
  p_campus_id bigint,
  p_academic_unit_id bigint,
  p_include_other_campuses boolean DEFAULT false,
  p_university_id bigint DEFAULT NULL
)
 RETURNS TABLE(offering_id bigint, course_id bigint, course_code text, course_name text, credits integer, weekly_hours integer, course_type text, academic_unit_id bigint, academic_unit_name text, campus_id bigint, academic_term_id bigint, term_display_name text, groups json, level_number integer, level_label text, sort_order integer)
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
  v_unit_university BIGINT;
  v_campus_university BIGINT;
BEGIN
  IF p_university_id IS NULL THEN
    RAISE EXCEPTION 'p_university_id is required' USING ERRCODE = '22023';
  END IF;
  SELECT university_id INTO v_unit_university FROM public.academic_unit WHERE id = p_academic_unit_id;
  IF v_unit_university IS DISTINCT FROM p_university_id THEN
    RAISE EXCEPTION 'La unidad % no pertenece a la universidad %', p_academic_unit_id, p_university_id USING ERRCODE = '22023';
  END IF;
  SELECT university_id INTO v_campus_university FROM public.campus WHERE id = p_campus_id;
  IF v_campus_university IS DISTINCT FROM p_university_id THEN
    RAISE EXCEPTION 'La sede % no pertenece a la universidad %', p_campus_id, p_university_id USING ERRCODE = '22023';
  END IF;

  IF p_include_other_campuses THEN
    RETURN QUERY
    WITH schedule_courses AS (
      SELECT v.offering_id,
        v.course_id,
        v.course_code,
        v.course_name,
        v.credits_snapshot AS credits,
        v.weekly_hours_snapshot AS weekly_hours,
        v.course_type,
        v.academic_unit_id,
        v.academic_unit_name,
        v.campus_id,
        v.academic_term_id,
        v.term_display_name,
        v.groups
      FROM public.v_schedule_courses v
      WHERE v.academic_term_id = p_academic_term_id
        AND v.academic_unit_id = p_academic_unit_id
        AND v.university_id = p_university_id
        AND (v.groups::jsonb <> '[]'::jsonb)
    ),
    base_courses AS (
      SELECT DISTINCT ON (sc.course_code)
        sc.offering_id,
        sc.course_id,
        sc.course_code,
        sc.course_name,
        sc.credits,
        sc.weekly_hours,
        sc.course_type,
        sc.academic_unit_id,
        sc.academic_unit_name,
        sc.campus_id,
        sc.academic_term_id,
        sc.term_display_name
      FROM schedule_courses sc
      ORDER BY sc.course_code, (sc.campus_id = p_campus_id) DESC, sc.offering_id
    ),
    group_rows AS (
      SELECT sc.course_code,
        (g.value || jsonb_build_object('campus_id', sc.campus_id)) AS group_obj
      FROM schedule_courses sc
      JOIN LATERAL jsonb_array_elements(sc.groups::jsonb) AS g(value) ON true
    ),
    grouped AS (
      SELECT gr.course_code,
        json_agg(group_obj ORDER BY group_obj->'group_number', (group_obj->>'campus_id')::bigint) AS groups
      FROM group_rows gr
      GROUP BY gr.course_code
    )
    SELECT bc.offering_id,
      bc.course_id,
      bc.course_code,
      bc.course_name,
      bc.credits,
      bc.weekly_hours,
      bc.course_type,
      bc.academic_unit_id,
      bc.academic_unit_name,
      bc.campus_id,
      bc.academic_term_id,
      bc.term_display_name,
      grouped.groups,
      999 AS level_number,
      NULL::TEXT AS level_label,
      999 AS sort_order
    FROM base_courses bc
    JOIN grouped ON grouped.course_code = bc.course_code
    ORDER BY bc.course_code;
  ELSE
    RETURN QUERY
    SELECT DISTINCT ON (v.course_code)
      v.offering_id,
      v.course_id,
      v.course_code,
      v.course_name,
      v.credits_snapshot AS credits,
      v.weekly_hours_snapshot AS weekly_hours,
      v.course_type,
      v.academic_unit_id,
      v.academic_unit_name,
      v.campus_id,
      v.academic_term_id,
      v.term_display_name,
      v.groups,
      999 AS level_number,
      NULL::TEXT AS level_label,
      999 AS sort_order
    FROM public.v_schedule_courses v
    WHERE v.academic_term_id = p_academic_term_id
      AND v.campus_id = p_campus_id
      AND v.academic_unit_id = p_academic_unit_id
      AND v.university_id = p_university_id
      AND (v.groups::jsonb <> '[]'::jsonb)
    ORDER BY v.course_code, v.offering_id;
  END IF;
END;
$function$;

-- ============================================================================
-- 10. get_schedule_courses (0135 body + guards + scoping; subcalls forward
--     p_university_id; placeholder rules university-scoped; group order by
--     the JSON number, no text casts)
-- ============================================================================
CREATE FUNCTION public.get_schedule_courses(
  p_user_id uuid,
  p_academic_term_id bigint,
  p_campus_id bigint,
  p_study_plan_id bigint DEFAULT NULL,
  p_academic_unit_id bigint DEFAULT NULL,
  p_include_other_campuses boolean DEFAULT false,
  p_show_all_courses boolean DEFAULT true,
  p_university_id bigint DEFAULT NULL
)
 RETURNS TABLE(offering_id bigint, course_id bigint, course_code text, course_name text, credits integer, weekly_hours integer, course_type text, academic_unit_id bigint, academic_unit_name text, campus_id bigint, academic_term_id bigint, term_display_name text, groups json, level_number integer, level_label text, sort_order integer)
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
  v_campus_university BIGINT;
BEGIN
  IF p_university_id IS NULL THEN
    RAISE EXCEPTION 'p_university_id is required' USING ERRCODE = '22023';
  END IF;
  SELECT university_id INTO v_campus_university FROM public.campus WHERE id = p_campus_id;
  IF v_campus_university IS DISTINCT FROM p_university_id THEN
    RAISE EXCEPTION 'La sede % no pertenece a la universidad %', p_campus_id, p_university_id USING ERRCODE = '22023';
  END IF;

  IF p_user_id IS NULL THEN
    IF p_study_plan_id IS NOT NULL THEN
      RETURN QUERY
      SELECT *
      FROM public.get_schedule_courses_by_study_plan(
        p_academic_term_id,
        p_campus_id,
        p_study_plan_id,
        p_include_other_campuses,
        p_university_id
      );
      RETURN;
    END IF;

    IF p_academic_unit_id IS NOT NULL THEN
      RETURN QUERY
      SELECT *
      FROM public.get_schedule_courses_by_academic_unit(
        p_academic_term_id,
        p_campus_id,
        p_academic_unit_id,
        p_include_other_campuses,
        p_university_id
      );
      RETURN;
    END IF;

    RETURN;
  END IF;

  IF p_study_plan_id IS NOT NULL THEN
    RETURN QUERY
    WITH plan_courses AS (
      SELECT
        splc.course_id,
        spl.level_number,
        spl.level_label,
        splc.sort_order
      FROM public.study_plan_level_course splc
      JOIN public.study_plan_level spl ON splc.study_plan_level_id = spl.id
      WHERE spl.study_plan_id = p_study_plan_id
    ),
    placeholder_courses AS (
      SELECT pc.course_id, pc.level_number, pc.level_label, pc.sort_order
      FROM plan_courses pc
      JOIN public.course c ON c.id = pc.course_id
      JOIN public.schedule_equivalence_placeholder_course sep
        ON sep.is_active = TRUE
       AND sep.university_id = p_university_id
       AND (sep.study_plan_id IS NULL OR sep.study_plan_id = p_study_plan_id)
       AND (
         (sep.course_code IS NOT NULL AND sep.course_code = c.code)
         OR (
           sep.course_name_ilike_pattern IS NOT NULL
           AND c.name ILIKE sep.course_name_ilike_pattern
         )
       )
    ),
    equivalent_courses AS (
      SELECT DISTINCT
        cr.to_course_id AS course_id,
        pc.level_number,
        pc.level_label,
        pc.sort_order
      FROM public.course_relation cr
      JOIN placeholder_courses pc ON pc.course_id = cr.from_course_id
      WHERE cr.study_plan_id = p_study_plan_id
        AND cr.relation_type = 'EQUIVALENT'
    ),
    course_status AS (
      SELECT es.course_id, es.status
      FROM public.get_user_course_effective_statuses(p_user_id, p_study_plan_id) es
    ),
    candidate_courses AS (
      SELECT
        pc.course_id,
        pc.level_number,
        pc.level_label,
        pc.sort_order,
        cs.status
      FROM plan_courses pc
      LEFT JOIN course_status cs ON cs.course_id = pc.course_id
      WHERE cs.status IS NULL OR cs.status IN ('FAILED', 'WITHDRAWN', 'IN_PROGRESS')
    ),
    prereq_status AS (
      SELECT
        cr.from_course_id AS course_id,
        prereq.code AS prereq_code,
        cs.status AS prereq_status
      FROM public.course_relation cr
      JOIN plan_courses pc ON pc.course_id = cr.from_course_id
      JOIN public.course prereq ON cr.to_course_id = prereq.id
      LEFT JOIN course_status cs ON cs.course_id = cr.to_course_id
      WHERE cr.study_plan_id = p_study_plan_id
        AND cr.relation_type = 'PREREQUISITE'
    ),
    prereq_eligible AS (
      SELECT
        c.course_id,
        c.level_number,
        c.level_label,
        c.sort_order,
        c.status
      FROM candidate_courses c
      LEFT JOIN prereq_status p ON p.course_id = c.course_id
      GROUP BY c.course_id, c.level_number, c.level_label, c.sort_order, c.status
      HAVING COUNT(p.prereq_code) FILTER (WHERE p.prereq_code IS NOT NULL)
           = COUNT(p.prereq_code) FILTER (WHERE p.prereq_status = 'APPROVED')
    ),
    coreq_check AS (
      SELECT
        cr.from_course_id AS course_id,
        cr.to_course_id AS coreq_course_id
      FROM public.course_relation cr
      JOIN plan_courses pc ON pc.course_id = cr.from_course_id
      WHERE cr.study_plan_id = p_study_plan_id
        AND cr.relation_type = 'COREQUISITE'
    ),
    eligible_courses AS (
      SELECT DISTINCT ON (e.course_id)
        e.course_id,
        e.level_number,
        e.level_label,
        e.sort_order
      FROM prereq_eligible e
      WHERE NOT EXISTS (
        SELECT 1
        FROM coreq_check cc
        WHERE cc.course_id = e.course_id
          AND cc.coreq_course_id NOT IN (SELECT pe.course_id FROM prereq_eligible pe)
          AND cc.coreq_course_id NOT IN (
            SELECT cs.course_id FROM course_status cs WHERE cs.status = 'APPROVED'
          )
      )
    ),
    eligible_equivalents AS (
      SELECT DISTINCT
        cr.to_course_id AS course_id,
        pc.level_number,
        pc.level_label,
        pc.sort_order
      FROM eligible_courses e
      JOIN placeholder_courses pc ON pc.course_id = e.course_id
      JOIN public.course_relation cr ON cr.study_plan_id = p_study_plan_id
        AND cr.from_course_id = pc.course_id
        AND cr.relation_type = 'EQUIVALENT'
    ),
    final_courses AS (
      SELECT pc.course_id, pc.level_number, pc.level_label, pc.sort_order
      FROM plan_courses pc
      WHERE p_show_all_courses = true
      UNION
      SELECT ec.course_id, ec.level_number, ec.level_label, ec.sort_order
      FROM eligible_courses ec
      UNION
      SELECT eq.course_id, eq.level_number, eq.level_label, eq.sort_order
      FROM equivalent_courses eq
      WHERE p_show_all_courses = true
      UNION
      SELECT ee.course_id, ee.level_number, ee.level_label, ee.sort_order
      FROM eligible_equivalents ee
    ),
    ordered_courses AS (
      SELECT DISTINCT ON (fc.course_id)
        fc.course_id,
        fc.level_number,
        fc.level_label,
        fc.sort_order
      FROM final_courses fc
      ORDER BY fc.course_id, fc.level_number, fc.sort_order
    ),
    schedule_courses AS (
      SELECT v.offering_id,
        v.course_id,
        v.course_code,
        v.course_name,
        v.credits_snapshot AS credits,
        v.weekly_hours_snapshot AS weekly_hours,
        v.course_type,
        v.academic_unit_id,
        v.academic_unit_name,
        v.campus_id,
        v.academic_term_id,
        v.term_display_name,
        v.groups,
        COALESCE(oc.level_number, 999) AS level_number,
        oc.level_label,
        COALESCE(oc.sort_order, 999) AS sort_order
      FROM public.v_schedule_courses v
      JOIN ordered_courses oc ON oc.course_id = v.course_id
      WHERE v.academic_term_id = p_academic_term_id
        AND v.university_id = p_university_id
        AND (p_include_other_campuses OR v.campus_id = p_campus_id)
        AND (v.groups::jsonb <> '[]'::jsonb)
    ),
    base_courses AS (
      SELECT DISTINCT ON (sc.course_code)
        sc.offering_id,
        sc.course_id,
        sc.course_code,
        sc.course_name,
        sc.credits,
        sc.weekly_hours,
        sc.course_type,
        sc.academic_unit_id,
        sc.academic_unit_name,
        sc.campus_id,
        sc.academic_term_id,
        sc.term_display_name,
        sc.level_number,
        sc.level_label,
        sc.sort_order
      FROM schedule_courses sc
      ORDER BY sc.course_code, (sc.campus_id = p_campus_id) DESC, sc.offering_id
    ),
    unique_group_rows AS (
      SELECT DISTINCT ON (sc.course_code, (g.value->>'group_id'), sc.campus_id)
        sc.course_code,
        (g.value || jsonb_build_object('campus_id', sc.campus_id)) AS group_obj
      FROM schedule_courses sc
      JOIN LATERAL jsonb_array_elements(sc.groups::jsonb) AS g(value) ON true
      ORDER BY sc.course_code, (g.value->>'group_id'), sc.campus_id
    ),
    grouped AS (
      SELECT ugr.course_code,
        json_agg(
          ugr.group_obj
          ORDER BY ugr.group_obj->'group_number', (ugr.group_obj->>'campus_id')::bigint
        ) AS groups
      FROM unique_group_rows ugr
      GROUP BY ugr.course_code
    )
    SELECT bc.offering_id,
      bc.course_id,
      bc.course_code,
      bc.course_name,
      bc.credits,
      bc.weekly_hours,
      bc.course_type,
      bc.academic_unit_id,
      bc.academic_unit_name,
      bc.campus_id,
      bc.academic_term_id,
      bc.term_display_name,
      grouped.groups,
      bc.level_number,
      bc.level_label,
      bc.sort_order
    FROM base_courses bc
    JOIN grouped ON grouped.course_code = bc.course_code
    ORDER BY bc.level_number, bc.sort_order, bc.course_code;
    RETURN;
  END IF;

  IF p_academic_unit_id IS NOT NULL THEN
    RETURN QUERY
    SELECT *
    FROM public.get_schedule_courses_by_academic_unit(
      p_academic_term_id,
      p_campus_id,
      p_academic_unit_id,
      p_include_other_campuses,
      p_university_id
    );
    RETURN;
  END IF;

  RETURN;
END;
$function$;

-- ============================================================================
-- 11. save_user_schedule (p_university_id; resolves by university + course
--     code + group_number INTEGER + term — the collision-safe resolution)
-- ============================================================================
CREATE FUNCTION public.save_user_schedule(
  p_user_id uuid,
  p_name text,
  p_academic_term_id bigint,
  p_group_lookups jsonb,
  p_university_id bigint DEFAULT NULL
)
RETURNS TABLE(id bigint, name text, academic_term_id bigint, created_at timestamp with time zone, updated_at timestamp with time zone)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public'
AS $function$
DECLARE
  v_schedule_id BIGINT;
  v_inserted_count INTEGER;
  v_term_university BIGINT;
BEGIN
  IF p_user_id IS NULL THEN
    RAISE EXCEPTION 'User ID is required' USING ERRCODE = '28000';
  END IF;

  IF p_university_id IS NULL THEN
    RAISE EXCEPTION 'p_university_id is required' USING ERRCODE = '22023';
  END IF;

  SELECT am.university_id INTO v_term_university
  FROM public.academic_term at_
  JOIN public.academic_modality am ON am.id = at_.academic_modality_id
  WHERE at_.id = p_academic_term_id;
  IF v_term_university IS DISTINCT FROM p_university_id THEN
    RAISE EXCEPTION 'El periodo % no pertenece a la universidad %', p_academic_term_id, p_university_id USING ERRCODE = '22023';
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
     AND c.university_id = p_university_id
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

-- ============================================================================
-- 12. get_user_profile_with_context: signature kept (uuid). carnet now comes
--     from user_university(main). RETURNS appends at the END:
--     default_university_id (main affiliation), main_university_slug.
--     NO primary_* names.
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
  entry_year integer,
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
    usp.entry_year,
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

-- ============================================================================
-- 13. GRANTS for the new signatures
-- ============================================================================
GRANT EXECUTE ON FUNCTION public.get_active_academic_terms(BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.search_professor_review_stats(TEXT, NUMERIC, INTEGER, INTEGER, BOOLEAN, TEXT, BOOLEAN, INTEGER, INTEGER, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_professor_review_courses(TEXT, INTEGER, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_professor_offering_terms(TEXT, INTEGER, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[], BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_professor_review_summary(TEXT, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_course_detail_related_courses(BIGINT, BIGINT, INTEGER, INTEGER, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.is_schedule_placeholder_course(BIGINT, BIGINT, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_schedule_courses(UUID, BIGINT, BIGINT, BIGINT, BIGINT, BOOLEAN, BOOLEAN, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_schedule_courses_by_study_plan(BIGINT, BIGINT, BIGINT, BOOLEAN, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_schedule_courses_by_academic_unit(BIGINT, BIGINT, BIGINT, BOOLEAN, BIGINT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.save_user_schedule(UUID, TEXT, BIGINT, JSONB, BIGINT) TO authenticated;
GRANT EXECUTE ON FUNCTION public.get_user_profile_with_context(UUID) TO anon, authenticated;

DO $$
DECLARE
  v_sig TEXT;
  v_sigs TEXT[] := ARRAY[
    'public.get_active_academic_terms(BIGINT)',
    'public.search_professor_review_stats(TEXT, NUMERIC, INTEGER, INTEGER, BOOLEAN, TEXT, BOOLEAN, INTEGER, INTEGER, BIGINT)',
    'public.get_professor_review_courses(TEXT, INTEGER, BIGINT)',
    'public.get_professor_offering_terms(TEXT, INTEGER, BIGINT)',
    'public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[], BIGINT)',
    'public.get_professor_review_summary(TEXT, BIGINT)',
    'public.get_course_detail_related_courses(BIGINT, BIGINT, INTEGER, INTEGER, BIGINT)',
    'public.is_schedule_placeholder_course(BIGINT, BIGINT, BIGINT)',
    'public.get_course_offering_terms(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT)',
    'public.get_course_latest_term_groups(BIGINT, BIGINT, BIGINT, BIGINT, BIGINT, BIGINT)',
    'public.get_schedule_courses(UUID, BIGINT, BIGINT, BIGINT, BIGINT, BOOLEAN, BOOLEAN, BIGINT)',
    'public.get_schedule_courses_by_study_plan(BIGINT, BIGINT, BIGINT, BOOLEAN, BIGINT)',
    'public.get_schedule_courses_by_academic_unit(BIGINT, BIGINT, BIGINT, BOOLEAN, BIGINT)',
    'public.save_user_schedule(UUID, TEXT, BIGINT, JSONB, BIGINT)',
    'public.get_user_profile_with_context(UUID)'
  ];
BEGIN
  FOREACH v_sig IN ARRAY v_sigs LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
      EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO hyperdrive_role', v_sig);
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
      EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO hyperdrive_user', v_sig);
    END IF;
  END LOOP;
END $$;

-- ============================================================================
-- 14. VERIFY: old unscoped signatures gone; scoped ones present
-- ============================================================================
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND proname = 'get_active_academic_terms'
             AND pg_get_function_identity_arguments(oid) = '') THEN
    RAISE EXCEPTION '0189 VERIFY FAILED: old get_active_academic_terms() still exists.';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND proname = 'get_active_academic_terms'
                 AND pg_get_function_identity_arguments(oid) LIKE '%bigint%') THEN
    RAISE EXCEPTION '0189 VERIFY FAILED: scoped get_active_academic_terms(bigint) missing.';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND proname = 'save_user_schedule'
             AND pronargs <> 5) THEN
    RAISE EXCEPTION '0189 VERIFY FAILED: unscoped/legacy save_user_schedule overload still exists.';
  END IF;
END $$;

COMMIT;

-- ============================================================================
-- POST-APPLICATION VERIFICATION QUERIES:
--   SELECT proname, pg_get_function_identity_arguments(oid) FROM pg_proc
--     WHERE pronamespace='public'::regnamespace AND proname LIKE 'get_%' ORDER BY 1;
--   SELECT * FROM public.get_active_academic_terms(<ITCR id>);
--   SELECT * FROM public.get_active_academic_terms(NULL);  -- expect 0 rows
--   SELECT user_id, carnet, default_university_id, main_university_slug
--     FROM public.get_user_profile_with_context('<user uuid>');
-- ============================================================================

