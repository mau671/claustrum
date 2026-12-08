-- 0177_reviews_public_filters.sql
-- Make public review reads ignore soft-deleted reviews.
--
-- get_professor_reviews_public and get_professor_review_summary read
-- professor_review directly: they get an explicit pr.is_active filter.
--
-- search_professor_review_stats reads the pre-aggregated professor_stats table
-- (0161), so the filter belongs in the aggregation: refresh_professor_stats_for_professor
-- now only counts active approved reviews, and the incremental trigger also
-- fires on is_active so a soft delete or restore updates the aggregates.
-- Existing rows are all active after 0175, so no stats backfill is needed.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ============================================================================
-- 1. get_professor_reviews_public
-- ============================================================================

DROP FUNCTION IF EXISTS public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[]);

CREATE OR REPLACE FUNCTION public.get_professor_reviews_public(
  p_professor_id TEXT,
  p_limit INTEGER DEFAULT 10,
  p_offset INTEGER DEFAULT 0,
  p_user_id UUID DEFAULT NULL,
  p_course_ids INTEGER[] DEFAULT NULL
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
  WITH rows AS (
    SELECT
      pr.id AS review_id,
      pr.professor_id::text AS professor_id,
      COALESCE(course_list.courses, '[]'::jsonb) AS courses,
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
    LEFT JOIN LATERAL (
      SELECT jsonb_agg(
        jsonb_build_object('id', c.id, 'code', c.code, 'name', c.name)
        ORDER BY c.code, c.name, c.id
      ) AS courses
      FROM public.professor_review_course prc
      JOIN public.course c ON c.id = prc.course_id
      WHERE prc.review_id = pr.id
    ) course_list ON true
    WHERE pr.professor_id::text = p_professor_id
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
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
  reaction_counts AS (
    SELECT
      prr.review_id,
      COUNT(*) FILTER (WHERE prr.reaction = 'like')::BIGINT AS like_count,
      COUNT(*) FILTER (WHERE prr.reaction = 'dislike')::BIGINT AS dislike_count
    FROM public.professor_review_reaction prr
    JOIN rows r ON r.review_id = prr.review_id
    GROUP BY prr.review_id
  ),
  counted AS (
    SELECT COUNT(*)::BIGINT AS total_count FROM rows
  )
  SELECT
    r.review_id,
    r.professor_id,
    r.courses,
    r.comment,
    r.ease_score,
    r.quality_score,
    r.clarity_score,
    r.fairness_score,
    r.attendance_required,
    r.grade_received,
    r.engagement_level,
    r.tags,
    r.status,
    r.created_at,
    COALESCE(rc.like_count, 0)::BIGINT AS like_count,
    COALESCE(rc.dislike_count, 0)::BIGINT AS dislike_count,
    mr.reaction AS my_reaction,
    c.total_count
  FROM rows r
  CROSS JOIN counted c
  LEFT JOIN reaction_counts rc ON rc.review_id = r.review_id
  LEFT JOIN public.professor_review_reaction mr
    ON mr.review_id = r.review_id
   AND p_user_id IS NOT NULL
   AND mr.user_id = p_user_id
  ORDER BY r.created_at DESC, r.review_id DESC
  LIMIT LEAST(GREATEST(p_limit, 1), 100)
  OFFSET GREATEST(p_offset, 0);
$$;

-- ============================================================================
-- 2. get_professor_review_summary
-- ============================================================================

CREATE OR REPLACE FUNCTION public.get_professor_review_summary(p_professor_id text)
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
  ),
  review_scores AS (
    SELECT
      a.*,
      (
        SELECT AVG(score_value)
        FROM (
          VALUES
            (a.ease_score),
            (a.quality_score),
            (a.clarity_score),
            (a.fairness_score)
        ) AS scores(score_value)
        WHERE score_value IS NOT NULL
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
-- 3. PROFESSOR STATS: ONLY ACTIVE APPROVED REVIEWS
-- ============================================================================

CREATE OR REPLACE FUNCTION public.refresh_professor_stats_for_professor(p_professor_id BIGINT)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_prof RECORD;
BEGIN
  SELECT id, full_name, public.immutable_unaccent(full_name) AS unaccent_name
  INTO v_prof
  FROM public.professor
  WHERE id = p_professor_id;

  IF NOT FOUND OR NOT public.is_real_professor_name(v_prof.full_name) THEN
    DELETE FROM public.professor_stats WHERE professor_id = p_professor_id;
    RETURN;
  END IF;

  INSERT INTO public.professor_stats (
    professor_id,
    unaccent_full_name,
    approved_review_count,
    average_overall_score,
    average_ease_score,
    average_quality_score,
    average_clarity_score,
    courses_reviewed_count,
    last_approved_review_at,
    academic_unit_id,
    academic_unit,
    updated_at
  )
  WITH rev_stats AS (
    SELECT
      COUNT(pr.id)::BIGINT AS approved_review_count,
      ROUND(AVG(
        (COALESCE(pr.ease_score, 0) + COALESCE(pr.quality_score, 0) + COALESCE(pr.clarity_score, 0) + COALESCE(pr.fairness_score, 0))
        / NULLIF(
          (CASE WHEN pr.ease_score IS NOT NULL THEN 1 ELSE 0 END +
           CASE WHEN pr.quality_score IS NOT NULL THEN 1 ELSE 0 END +
           CASE WHEN pr.clarity_score IS NOT NULL THEN 1 ELSE 0 END +
           CASE WHEN pr.fairness_score IS NOT NULL THEN 1 ELSE 0 END), 0
        )
      )::NUMERIC, 2) AS average_overall_score,
      ROUND(AVG(pr.ease_score)::NUMERIC, 2) AS average_ease_score,
      ROUND(AVG(pr.quality_score)::NUMERIC, 2) AS average_quality_score,
      ROUND(AVG(pr.clarity_score)::NUMERIC, 2) AS average_clarity_score,
      MAX(pr.created_at) AS last_approved_review_at
    FROM public.professor_review pr
    WHERE pr.professor_id = p_professor_id
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
  ),
  course_stats AS (
    SELECT COUNT(DISTINCT prc.course_id)::BIGINT AS courses_reviewed_count
    FROM public.professor_review pr
    JOIN public.professor_review_course prc ON prc.review_id = pr.id
    WHERE pr.professor_id = p_professor_id
      AND pr.status = 'approved'
      AND pr.is_active = TRUE
  ),
  unit_stats AS (
    SELECT au.id AS academic_unit_id, au.name AS academic_unit
    FROM public.course_offering_group_professor cogp
    JOIN public.course_offering_group cog ON cog.id = cogp.course_offering_group_id
    JOIN public.course_offering co ON co.id = cog.course_offering_id
    JOIN public.academic_unit au ON au.id = co.academic_unit_id
    WHERE cogp.professor_id = p_professor_id
    GROUP BY au.id, au.name
    ORDER BY COUNT(*) DESC
    LIMIT 1
  )
  SELECT
    p_professor_id,
    v_prof.unaccent_name,
    COALESCE(rs.approved_review_count, 0),
    rs.average_overall_score,
    rs.average_ease_score,
    rs.average_quality_score,
    rs.average_clarity_score,
    COALESCE(cs.courses_reviewed_count, 0),
    rs.last_approved_review_at,
    us.academic_unit_id,
    us.academic_unit,
    NOW()
  FROM rev_stats rs
  LEFT JOIN course_stats cs ON true
  LEFT JOIN unit_stats us ON true
  ON CONFLICT (professor_id) DO UPDATE SET
    unaccent_full_name = EXCLUDED.unaccent_full_name,
    approved_review_count = EXCLUDED.approved_review_count,
    average_overall_score = EXCLUDED.average_overall_score,
    average_ease_score = EXCLUDED.average_ease_score,
    average_quality_score = EXCLUDED.average_quality_score,
    average_clarity_score = EXCLUDED.average_clarity_score,
    courses_reviewed_count = EXCLUDED.courses_reviewed_count,
    last_approved_review_at = EXCLUDED.last_approved_review_at,
    academic_unit_id = EXCLUDED.academic_unit_id,
    academic_unit = EXCLUDED.academic_unit,
    updated_at = NOW();
END;
$$;

DROP TRIGGER IF EXISTS trg_professor_review_stats_update ON public.professor_review;
CREATE TRIGGER trg_professor_review_stats_update
AFTER INSERT OR UPDATE OF status, is_active, ease_score, quality_score, clarity_score, fairness_score, professor_id OR DELETE
ON public.professor_review
FOR EACH ROW EXECUTE FUNCTION public.trg_professor_review_refresh_stats();

-- ============================================================================
-- 4. search_professor_review_stats
-- ============================================================================
-- Same signature and contract as 0161. Counts come from professor_stats, which
-- is rebuilt from active reviews only (previous section). The
-- p_only_with_approved_reviews branch also verifies is_active directly so a
-- stale aggregate cannot surface a professor whose reviews were all removed.

CREATE OR REPLACE FUNCTION public.search_professor_review_stats(
  p_query TEXT DEFAULT NULL,
  p_min_avg_score NUMERIC DEFAULT NULL,
  p_min_review_count INTEGER DEFAULT 0,
  p_academic_unit_id INTEGER DEFAULT NULL,
  p_only_with_approved_reviews BOOLEAN DEFAULT false,
  p_sort_by TEXT DEFAULT 'reviews',
  p_sort_desc BOOLEAN DEFAULT true,
  p_limit INTEGER DEFAULT 25,
  p_offset INTEGER DEFAULT 0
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
    WHERE (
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

-- Recompute aggregates for professors whose reviews were soft-deleted by
-- 0175's duplicate cleanup. Existing stats were built before is_active existed.
DO $$
DECLARE
  v_professor_id BIGINT;
BEGIN
  FOR v_professor_id IN
    SELECT DISTINCT professor_id
    FROM public.professor_review
    WHERE is_active = FALSE
  LOOP
    PERFORM public.refresh_professor_stats_for_professor(v_professor_id);
  END LOOP;
END $$;

-- ============================================================================
-- 5. GRANTS
-- ============================================================================

GRANT EXECUTE ON FUNCTION public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[]) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_professor_review_summary(TEXT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.search_professor_review_stats(TEXT, NUMERIC, INTEGER, INTEGER, BOOLEAN, TEXT, BOOLEAN, INTEGER, INTEGER) TO anon, authenticated;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_role') THEN
    GRANT EXECUTE ON FUNCTION public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[]) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.get_professor_review_summary(TEXT) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.search_professor_review_stats(TEXT, NUMERIC, INTEGER, INTEGER, BOOLEAN, TEXT, BOOLEAN, INTEGER, INTEGER) TO hyperdrive_role;
    GRANT EXECUTE ON FUNCTION public.refresh_professor_stats_for_professor(BIGINT) TO hyperdrive_role;
  END IF;

  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hyperdrive_user') THEN
    GRANT EXECUTE ON FUNCTION public.get_professor_reviews_public(TEXT, INTEGER, INTEGER, UUID, INTEGER[]) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.get_professor_review_summary(TEXT) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.search_professor_review_stats(TEXT, NUMERIC, INTEGER, INTEGER, BOOLEAN, TEXT, BOOLEAN, INTEGER, INTEGER) TO hyperdrive_user;
    GRANT EXECUTE ON FUNCTION public.refresh_professor_stats_for_professor(BIGINT) TO hyperdrive_user;
  END IF;
END $$;

COMMIT;
